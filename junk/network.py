"""Which of this computer's addresses the device on the Wi-Fi can reach."""
import ipaddress
import json
import socket
import subprocess

HOME = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
NOT_WIFI = ("lo", "docker", "br-", "veth", "virbr", "tailscale", "tun", "tap", "wg", "zt", "ppp", "proton", "nordlynx")


def pick(links, route):
    """(address, its network), preferring a home network card over VPNs and containers."""
    found = []
    for link in links:
        if link.get("ifname", "").startswith(NOT_WIFI):
            continue
        for a in link.get("addr_info", []):
            address = a.get("local")
            if address and any(ipaddress.ip_address(address) in n for n in HOME):
                net = ipaddress.ip_network(f"{address}/{a['prefixlen']}", strict=False)
                found.append((address, str(net)))
    return next((f for f in found if f[0] == route), found[0] if found else None)


def links():
    done = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True)
    return json.loads(done.stdout or "[]")


def route():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("1.1.1.1", 80))  # picks the route; sends nothing
        except OSError:
            return None
        return s.getsockname()[0]


def app_hosts(address, usb):
    """Where the app listens. The USB cable arrives on 127.0.0.1."""
    hosts = [address]
    if usb and address not in ("127.0.0.1", "0.0.0.0"):
        hosts.append("127.0.0.1")
    return hosts


def pick_windows(addresses, route):
    """Windows has no `ip`; take the address traffic leaves by, assuming a usual home /24."""
    home = [a for a in addresses if any(ipaddress.ip_address(a) in n for n in HOME)]
    if not home:
        return None
    address = route if route in home else home[0]
    return address, str(ipaddress.ip_network(f"{address}/24", strict=False))


def addresses():
    return socket.gethostbyname_ex(socket.gethostname())[2]
