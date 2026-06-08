from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.network_info import format_lan_ipv4_summary, list_lan_ipv4_addresses


def test_list_lan_ipv4_addresses_filters_loopback_link_local_and_duplicates():
    def fake_getaddrinfo(hostname, port, family=0, type=0):  # noqa: A002 - mirrors socket API.
        del hostname, port, family, type
        return [
            (socket.AF_INET, 0, 0, "", ("127.0.0.1", 0)),
            (socket.AF_INET, 0, 0, "", ("169.254.1.2", 0)),
            (socket.AF_INET, 0, 0, "", ("192.168.1.45", 0)),
            (socket.AF_INET, 0, 0, "", ("192.168.1.45", 0)),
            (socket.AF_INET6, 0, 0, "", ("fe80::1", 0)),
        ]

    assert list_lan_ipv4_addresses(getaddrinfo=fake_getaddrinfo, hostname=lambda: "pc") == ["192.168.1.45"]


def test_format_lan_ipv4_summary_reports_missing_address():
    assert format_lan_ipv4_summary([]) == "Not detected"
    assert format_lan_ipv4_summary(["192.168.1.45", "10.0.0.8"]) == "192.168.1.45, 10.0.0.8"
