"""Lets the app find this computer: avahi on Linux, the zeroconf package where there is no avahi."""
import shutil
import socket
import subprocess

TYPE = "_junkscreen._tcp"


def announce(address, port):
    """Start announcing; returns how to stop, or None if this computer cannot."""
    if shutil.which("avahi-publish"):
        return subprocess.Popen(["avahi-publish", "-s", socket.gethostname(), TYPE, str(port)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).terminate
    try:
        from zeroconf import ServiceInfo, Zeroconf
    except ImportError:
        return None
    name = socket.gethostname()
    info = ServiceInfo(f"{TYPE}.local.", f"{name}.{TYPE}.local.", addresses=[socket.inet_aton(address)], port=port,
                       server=f"{name}.local.")
    zeroconf = Zeroconf(interfaces=[address])
    zeroconf.register_service(info)
    return zeroconf.close
