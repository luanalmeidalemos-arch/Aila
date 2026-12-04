"""
Controle de monitores — ligar e desligar as telas do PC do Sr Luan.

Duas operações, com naturezas bem diferentes:

- DESLIGAR (standby): usa WM_SYSCOMMAND / SC_MONITORPOWER = 2, o mesmo
  comando do menu Iniciar > Desligar > Suspender tela. O PC NÃO dorme:
  a máquina continua rodando, o áudio continua saindo e a AILA segue
  viva. Só o monitor entra em standby por falta de sinal.

- LIGAR (acordar): o monitor em standby acorda ao detectar sinal novo
  na entrada de vídeo. Geramos um movimento sintético de cursor de 1
  pixel (e devolvemos o cursor ao lugar) — isso basta. Também tentamos
  SC_MONITORPOWER = -1, que ajuda em alguns drivers, mas não é o que
  faz o trabalho de fato.

LIMITAÇÃO CONHECIDA: isto NÃO liga monitor que foi desligado no botão
físico. Isso seria DDC/CI (VCP 0xD6) via ControlMyMonitor e depende do
modelo aceitar o comando. Não implementado aqui — se o Sr Luan quiser,
é um passo separado.

Não pede confirmação: o efeito é reversível com um toque no mouse ou
no teclado, e pedir "sim" no terminal anularia o uso por voz.
"""

import ctypes
import threading
import sys
import time
from ctypes import wintypes

# Constantes do Win32
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
HWND_BROADCAST = 0xFFFF

MONITOR_ON = -1
MONITOR_OFF = 2

MOUSEEVENTF_MOVE = 0x0001

# Envio sem risco de travar: abandona janela que não responder em 1s.
SMTO_ABORTIFHUNG = 0x0002
TIMEOUT_MS = 1000

_SO_WINDOWS = "O controle de monitores usa APIs do Windows e não está disponível nesta plataforma."


def _user32():
    """Devolve o handle do user32 com as assinaturas já declaradas."""
    dll = ctypes.WinDLL("user32", use_last_error=True)

    dll.SendMessageW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    dll.SendMessageW.restype = wintypes.LPARAM

    # Variante com timeout — é a que usamos de fato. Se uma janela estiver
    # travada (janela fantasma, app congelado), o Windows desiste dela em
    # vez de bloquear a thread da AILA, que era a causa do travamento.
    dll.SendMessageTimeoutW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
    ]
    dll.SendMessageTimeoutW.restype = wintypes.LPARAM

    dll.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    dll.SetCursorPos.restype = wintypes.BOOL

    dll.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    dll.GetCursorPos.restype = wintypes.BOOL

    dll.mouse_event.argtypes = [
        wintypes.DWORD, wintypes.LONG, wintypes.LONG, wintypes.DWORD,
        ctypes.c_void_p,
    ]
    dll.mouse_event.restype = None

    return dll


def _enviar_comando_monitor(estado: int) -> None:
    """Dispara o comando de energia de monitor sem prender o turno da AILA.

    A entrega em si é feita em thread daemon (com timeout curto dentro
    dela), então a função retorna na hora: o monitor apaga mesmo que o
    envio demore o teto de 1s do send message timeout.
    """
    threading.Thread(
        target=_comando_monitor_com_timeout, args=(estado,), daemon=True
    ).start()


def _comando_monitor_com_timeout(estado: int) -> None:
    """Envia o WM_SYSCOMMAND/SC_MONITORPOWER de fato, com timeout de 1s."""
    dll = _user32()
    dll.SendMessageTimeoutW(
        HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, estado,
        SMTO_ABORTIFHUNG, TIMEOUT_MS, ctypes.byref(ctypes.c_size_t()),
    )


def _acordar_com_input(dll) -> None:
    """
    Gera sinal de entrada para o monitor detectar e sair do standby.

    Move o cursor 1 pixel à direita e devolve, e ainda emite um movimento
    relativo — o relativo cobre o caso de o cursor já estar exatamente
    onde o SetCursorPos o colocaria (sem alteração real de posição).
    """
    ponto = wintypes.POINT()
    if dll.GetCursorPos(ctypes.byref(ponto)):
        dll.SetCursorPos(ponto.x + 1, ponto.y)
        dll.SetCursorPos(ponto.x, ponto.y)

    dll.mouse_event(MOUSEEVENTF_MOVE, 1, 0, 0, None)
    dll.mouse_event(MOUSEEVENTF_MOVE, -1, 0, 0, None)


def desligar_monitores() -> str:
    """Coloca todos os monitores em standby (tela apaga, PC continua ligado)."""
    if sys.platform != "win32":
        return f"Erro: {_SO_WINDOWS}"

    try:
        _enviar_comando_monitor(MONITOR_OFF)
        return (
            "Monitores desligados (standby). O PC continua ligado e rodando — "
            "para acender de novo, use ligar_monitores."
        )
    except Exception as e:
        return f"Erro ao desligar os monitores: {e}"


def ligar_monitores() -> str:
    """Acorda os monitores em standby gerando sinal de entrada."""
    if sys.platform != "win32":
        return f"Erro: {_SO_WINDOWS}"

    try:
        dll = _user32()
        # Tentativa direta (funciona em alguns drivers) + sinal de input
        _enviar_comando_monitor(MONITOR_ON)
        time.sleep(0.05)
        _acordar_com_input(dll)
        time.sleep(0.05)
        _acordar_com_input(dll)
        return "Monitores acordados. A tela deve voltar em até 2 segundos."
    except Exception as e:
        return f"Erro ao ligar os monitores: {e}"


desligar_monitores_schema = {
    "type": "function",
    "function": {
        "name": "desligar_monitores",
        "description": (
            "Apaga as telas colocando todos os monitores em standby. O PC "
            "continua ligado, rodando e com áudio — apenas a imagem some. "
            "Reversível com ligar_monitores ou qualquer movimento de mouse/"
            "teclado. Não liga monitor desligado no botão físico."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

ligar_monitores_schema = {
    "type": "function",
    "function": {
        "name": "ligar_monitores",
        "description": (
            "Acende as telas que estão em standby, gerando sinal de entrada "
            "(movimento sintético de cursor). Use para reverter "
            "desligar_monitores. Não religa monitor desligado no botão físico."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}
