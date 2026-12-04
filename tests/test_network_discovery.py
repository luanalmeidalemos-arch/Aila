import unittest
from types import SimpleNamespace

from api.network_discovery import LanAddressError, _select_candidate, _valid_lan_ipv4


class LanAddressSelectionTests(unittest.TestCase):
    def test_route_address_selects_physical_lan_interface(self):
        candidates = [
            {
                "alias": "vEthernet (WSL)",
                "description": "Hyper-V Virtual Ethernet Adapter",
                "hardware": True,
                "address": "172.28.96.1",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "Wi-Fi",
                "description": "Intel Wi-Fi Adapter",
                "hardware": True,
                "address": "192.168.0.3",
                "routeMetric": 25,
                "interfaceMetric": 35,
            },
        ]
        self.assertEqual(_select_candidate(candidates, "192.168.0.3"), "192.168.0.3")

    def test_excludes_loopback_link_local_public_and_virtual_adapters(self):
        candidates = [
            {
                "alias": "Ethernet 2",
                "description": "Disconnected hardware adapter",
                "hardware": False,
                "address": "192.168.0.9",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "Loopback",
                "description": "Loopback",
                "hardware": True,
                "address": "127.0.0.1",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "Ethernet",
                "description": "Physical adapter",
                "hardware": True,
                "address": "169.254.1.2",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "WSL",
                "description": "WSL virtual adapter",
                "hardware": True,
                "address": "172.20.0.1",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "WAN",
                "description": "Physical adapter",
                "hardware": True,
                "address": "8.8.8.8",
                "routeMetric": 1,
                "interfaceMetric": 1,
            },
            {
                "alias": "Wi-Fi",
                "description": "Physical adapter",
                "hardware": True,
                "address": "10.0.0.8",
                "routeMetric": 10,
                "interfaceMetric": 20,
            },
        ]
        self.assertEqual(_select_candidate(candidates, None), "10.0.0.8")

    def test_ambiguous_equal_routes_fail_instead_of_picking_arbitrarily(self):
        candidates = [
            {
                "alias": "Ethernet",
                "description": "Adapter",
                "hardware": True,
                "address": "192.168.1.2",
                "routeMetric": 10,
                "interfaceMetric": 20,
            },
            {
                "alias": "Wi-Fi",
                "description": "Adapter",
                "hardware": True,
                "address": "192.168.0.2",
                "routeMetric": 10,
                "interfaceMetric": 20,
            },
        ]
        with self.assertRaises(LanAddressError):
            _select_candidate(candidates, None)

    def test_route_source_wins_over_interface_metric_when_it_matches(self):
        candidates = [
            {
                "alias": "Ethernet",
                "description": "Adapter",
                "hardware": True,
                "address": "192.168.1.2",
                "routeMetric": 10,
                "interfaceMetric": 20,
            },
            {
                "alias": "Wi-Fi",
                "description": "Adapter",
                "hardware": True,
                "address": "192.168.0.2",
                "routeMetric": 100,
                "interfaceMetric": 100,
            },
        ]
        self.assertEqual(_select_candidate(candidates, "192.168.0.2"), "192.168.0.2")

    def test_only_private_routable_ipv4_addresses_are_accepted(self):
        self.assertTrue(_valid_lan_ipv4("192.168.0.3"))
        self.assertTrue(_valid_lan_ipv4("10.0.0.8"))
        self.assertFalse(_valid_lan_ipv4("127.0.0.1"))
        self.assertFalse(_valid_lan_ipv4("169.254.1.2"))
        self.assertFalse(_valid_lan_ipv4("8.8.8.8"))
        self.assertFalse(_valid_lan_ipv4("::1"))


class ApiStatusTests(unittest.TestCase):
    def test_status_exposes_current_address_and_discovery_without_credentials(self):
        from api.router import status

        request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
            lan_discovery=SimpleNamespace(
                ipv4="192.168.0.3",
                is_advertised=True,
            ),
            porta=8000,
        )))

        result = status(request)

        self.assertEqual(result["ip_local"], "192.168.0.3")
        self.assertEqual(result["porta"], 8000)
        self.assertEqual(result["mdns_service"], "_aila._tcp.local.")
        self.assertTrue(result["mdns_ativo"])
        self.assertFalse(any("token" in key.lower() for key in result))


if __name__ == "__main__":
    unittest.main()
