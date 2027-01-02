import ipaddress
import os
from pathlib import Path
import socket
import subprocess

LOCAL_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
))


def windows_lan_ip(routes):
    candidates = []
    for line in routes.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[:2] != ["0.0.0.0", "0.0.0.0"]:
            continue
        _, _, gateway, interface, metric = fields
        try:
            gateway = ipaddress.IPv4Address(gateway)
            address = ipaddress.IPv4Address(interface)
            metric = int(metric)
        except ValueError:
            continue
        if not gateway.is_unspecified and not address.is_loopback and any(
            address in network for network in LOCAL_NETWORKS
        ):
            candidates.append((metric, address))
    return str(min(candidates)[1]) if candidates else ""


def preferred_ip():
    if os.name == "nt":
        route = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "route.exe"
        try:
            table = subprocess.check_output(
                [str(route), "print", "-4"], encoding="ascii", errors="replace", timeout=3,
                creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
        # A VPN can route internet traffic through two /1 entries. Use a real
        # default route with a gateway and a LAN address to find the router-facing interface.
        return windows_lan_ip(table)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        try:
            route.connect(("192.0.2.1", 9))
            address = ipaddress.IPv4Address(route.getsockname()[0])
            if not address.is_loopback and any(address in network for network in LOCAL_NETWORKS):
                return str(address)
        except OSError:
            pass
    try:
        for record in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = ipaddress.IPv4Address(record[4][0])
            if not address.is_loopback and any(address in network for network in LOCAL_NETWORKS):
                return str(address)
    except OSError:
        pass
    return ""
