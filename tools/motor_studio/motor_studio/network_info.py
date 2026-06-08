from __future__ import annotations

from collections.abc import Callable
import ipaddress
import socket


def list_lan_ipv4_addresses(
    getaddrinfo: Callable[..., list[tuple]] = socket.getaddrinfo,
    hostname: Callable[[], str] = socket.gethostname,
) -> list[str]:
    addresses: set[str] = set()
    try:
        entries = getaddrinfo(hostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []

    for entry in entries:
        sockaddr = entry[4]
        if not sockaddr:
            continue
        address_text = str(sockaddr[0])
        try:
            address = ipaddress.ip_address(address_text)
        except ValueError:
            continue
        if not isinstance(address, ipaddress.IPv4Address):
            continue
        if address.is_loopback or address.is_link_local or address.is_multicast or address.is_unspecified:
            continue
        addresses.add(address_text)

    return sorted(addresses)


def format_lan_ipv4_summary(addresses: list[str]) -> str:
    return ", ".join(addresses) if addresses else "Not detected"


def detect_lan_ipv4_summary() -> str:
    return format_lan_ipv4_summary(list_lan_ipv4_addresses())
