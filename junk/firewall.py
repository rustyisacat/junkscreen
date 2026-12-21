"""Says how to let the device in, for whichever firewall is running."""
import subprocess


def _active(name):
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", name], capture_output=True).returncode == 0
    except FileNotFoundError:  # a Linux without systemd
        return False


def help_text(net, ports, active=_active):
    start = "Page or app will not connect? "
    if active("ufw"):
        return start + "Allow your network through the firewall once:" + "".join(
            f"\n  sudo ufw allow from {net} to any port {p} proto tcp" for p in ports)
    if active("firewalld"):
        return start + "Allow your network through the firewall (until it restarts):" + "".join(
            f"\n  sudo firewall-cmd --add-rich-rule='rule family=ipv4 source address={net} "
            f"port port={p} protocol=tcp accept'" for p in ports)
    listed = " and ".join(str(p) for p in ports)
    return start + f"If you run a firewall, allow TCP port {listed} from {net}."


def windows_help(net, ports):
    listed = ",".join(str(p) for p in ports)
    return ("Page or app will not connect? install.ps1 adds this rule; to add it by hand, as administrator:\n"
            f"  netsh advfirewall firewall add rule name=JunkScreen dir=in action=allow protocol=TCP "
            f"localport={listed} remoteip={net}")
