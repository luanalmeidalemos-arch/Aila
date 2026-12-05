"""Detecção do IPv4 LAN e anúncio DNS-SD da API AILA."""

import ipaddress
import json
import logging
import platform
import re
import socket
import subprocess
import threading
from typing import Optional


log = logging.getLogger("aila.network")
LAN_SERVICE_TYPE = "_aila._tcp.local."
LAN_PORT = 8000
_POLL_INTERVAL_SECONDS = 20
_VIRTUAL_ADAPTER = re.compile(
    r"virtual|hyper-v|vethernet|wsl|loopback|tunnel|teredo|isatap|"
    r"vpn|docker|vmware|virtualbox|bluetooth|hamachi|zerotier|"
    r"tailscale|wireguard|tap-|host-only",
    re.IGNORECASE,
)


class LanAddressError(RuntimeError):
    """Não foi possível escolher com segurança um IPv4 LAN para a AILA."""


def _windows_candidates():
    script = r"""
$items = foreach ($adapter in (Get-NetAdapter -ErrorAction SilentlyContinue |
    Where-Object { $_.Status -eq 'Up' -and $_.HardwareInterface })) {
    $ipInterface = Get-NetIPInterface -InterfaceIndex $adapter.ifIndex `
        -AddressFamily IPv4 -ErrorAction SilentlyContinue
    $defaultRoutes = @(Get-NetRoute -InterfaceIndex $adapter.ifIndex `
        -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' `
        -ErrorAction SilentlyContinue)
    $routeMetric = 999999
    if ($defaultRoutes.Count -gt 0) {
        $routeMetric = ($defaultRoutes | Measure-Object -Property RouteMetric -Minimum).Minimum
    }
    $interfaceMetric = 999999
    if ($null -ne $ipInterface) {
        $interfaceMetric = $ipInterface.InterfaceMetric
    }
    foreach ($address in (Get-NetIPAddress -InterfaceIndex $adapter.ifIndex `
        -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.AddressState -eq 'Preferred' })) {
        [pscustomobject]@{
            alias = $adapter.Name
            description = $adapter.InterfaceDescription
            hardware = $adapter.HardwareInterface
            address = $address.IPAddress
            routeMetric = $routeMetric
            interfaceMetric = $interfaceMetric
        }
    }
}
$items | ConvertTo-Json -Compress
"""
    executable = "powershell.exe" if platform.system() == "Windows" else "pwsh"
    try:
        result = subprocess.run(
            [executable, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            check=False,
            text=True,
            timeout=25,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LanAddressError("Falha ao consultar as interfaces de rede do Windows.") from error
    if result.returncode != 0:
        raise LanAddressError("O Windows não retornou a configuração das interfaces LAN.")
    if not result.stdout.strip():
        return []
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise LanAddressError("Resposta inválida ao consultar interfaces de rede.") from error
    return data if isinstance(data, list) else [data]


def _valid_lan_ipv4(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return (
        isinstance(address, ipaddress.IPv4Address)
        and address.is_private
        and not address.is_loopback
        and not address.is_link_local
        and not address.is_multicast
        and not address.is_unspecified
    )


def _route_source_ipv4() -> Optional[str]:
    """Obtém o endereço escolhido pela tabela de rotas sem enviar tráfego."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("1.1.1.1", 53))
        return probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()


def _select_candidate(candidates, route_address: Optional[str]) -> str:
    usable = []
    for candidate in candidates:
        if not isinstance(candidate, dict) or candidate.get("hardware") is not True:
            continue
        name = " ".join(
            str(candidate.get(key) or "")
            for key in ("alias", "description")
        )
        address = str(candidate.get("address") or "")
        if _VIRTUAL_ADAPTER.search(name) or not _valid_lan_ipv4(address):
            continue
        usable.append(candidate)

    if route_address and any(item["address"] == route_address for item in usable):
        return route_address
    if not usable:
        raise LanAddressError(
            "Nenhum adaptador físico ativo com IPv4 privado foi encontrado."
        )

    def metric(item):
        try:
            return int(item.get("routeMetric", 999999)) + int(
                item.get("interfaceMetric", 999999)
            )
        except (TypeError, ValueError):
            return 2_000_000

    usable.sort(key=lambda item: metric(item))
    best_metric = metric(usable[0])
    best = [item for item in usable if metric(item) == best_metric]
    addresses = sorted({item["address"] for item in best})
    if len(addresses) != 1:
        raise LanAddressError(
            "Há mais de uma interface LAN elegível e a rota não permitiu "
            "identificar uma única interface."
        )
    return addresses[0]


def detect_lan_ipv4() -> str:
    if platform.system() != "Windows":
        raise LanAddressError(
            "A detecção automática de interfaces está configurada para Windows."
        )
    rota = _route_source_ipv4()
    try:
        return _select_candidate(_windows_candidates(), rota)
    except LanAddressError as erro:
        if rota and _valid_lan_ipv4(rota):
            log.warning(
                "Consulta ao Windows falhou (%s). Usando o IPv4 da rota: %s",
                erro,
                rota,
            )
            return rota
        raise


class LanDiscovery:
    def __init__(self, port: int = LAN_PORT):
        self.port = port
        self.ipv4: Optional[str] = None
        self._zeroconf = None
        self._service_info = None
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.RLock()

    @property
    def is_advertised(self) -> bool:
        return self._zeroconf is not None

    def start(self) -> str:
        address = detect_lan_ipv4()
        with self._lock:
            self.ipv4 = address
            try:
                self._publish(address)
            except Exception:
                log.exception("Falha ao anunciar a AILA por mDNS.")
        self._thread = threading.Thread(
            target=self._monitor, name="aila-lan-discovery", daemon=True
        )
        self._thread.start()
        return address

    def _publish(self, address: str) -> None:
        from zeroconf import IPVersion, ServiceInfo, Zeroconf

        self._close_advertisement()
        instance = re.sub(r"[^A-Za-z0-9-]", "-", socket.gethostname())[:40]
        host_label = instance or "aila-pc"
        name = f"AILA-{host_label}._aila._tcp.local."
        service = Zeroconf(interfaces=[address], ip_version=IPVersion.V4Only)
        info = ServiceInfo(
            type_=LAN_SERVICE_TYPE,
            name=name,
            addresses=[socket.inet_aton(address)],
            port=self.port,
            properties={b"version": b"2"},
            server=f"{host_label}.local.",
        )
        try:
            service.register_service(info, allow_name_change=True)
            if info.name != name:
                log.warning(
                    "Nome mDNS %s ja estava em uso na rede; anunciado como %s",
                    name,
                    info.name,
                )
        except Exception:
            service.close()
            raise
        self._zeroconf = service
        self._service_info = info

    def _close_advertisement(self) -> None:
        service = self._zeroconf
        info = self._service_info
        self._zeroconf = None
        self._service_info = None
        if service is not None:
            try:
                if info is not None:
                    service.unregister_service(info)
            except Exception:
                log.exception("Falha ao remover o anúncio mDNS anterior.")
            finally:
                service.close()

    def _monitor(self) -> None:
        while not self._stop_event.wait(_POLL_INTERVAL_SECONDS):
            try:
                address = detect_lan_ipv4()
            except LanAddressError as error:
                with self._lock:
                    self.ipv4 = None
                    self._close_advertisement()
                log.warning("Não foi possível atualizar o IPv4 LAN: %s", error)
                continue
            with self._lock:
                if address == self.ipv4 and self.is_advertised:
                    continue
                previous = self.ipv4
                try:
                    self._publish(address)
                except Exception:
                    self.ipv4 = address
                    log.exception("Falha ao atualizar o anúncio mDNS da AILA.")
                    continue
                self.ipv4 = address
                if previous == address:
                    log.info("Anúncio mDNS da AILA restaurado em %s.", address)
                else:
                    log.info("IPv4 LAN da AILA alterado: %s -> %s", previous, address)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        with self._lock:
            self._close_advertisement()
