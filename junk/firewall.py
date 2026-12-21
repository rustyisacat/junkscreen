"""Says how to let the device in, for whichever firewall is running."""
import subprocess


def _active(name):
    return subprocess.run(["systemctl", "is-active", "--quiet", name]).returncode == 0


def help_text(net, port, active=_active):
    start = "Page will not load? "
    if active("ufw"):
        return start + (f"Allow your network through the firewall once:\n"
                        f"  sudo ufw allow from {net} to any port {port} proto tcp")
    if active("firewalld"):
        rule = f"rule family=ipv4 source address={net} port port={port} protocol=tcp accept"
        return start + (f"Allow your network through the firewall (until it restarts):\n"
                        f"  sudo firewall-cmd --add-rich-rule='{rule}'")
    return start + f"If you run a firewall, allow TCP port {port} from {net}."
