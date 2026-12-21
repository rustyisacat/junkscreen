"""Which devices may use the app connection, and the certificate they pin."""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import threading

TRIES = 5


def _private(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Pairing:
    def __init__(self, folder, code):
        self.path, self.code, self.wrong = folder / "devices.json", code, 0
        self.lock = threading.Lock()

    def _load(self):
        try:
            found = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return []
        return [h for h in found if isinstance(h, str)] if isinstance(found, list) else []

    def _save(self, hashes):
        _private(self.path.parent)
        temp = self.path.with_suffix(".new")
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
            json.dump(hashes, out)
        temp.replace(self.path)

    def check(self, hello):
        """(allowed, new token to hand the device or None)."""
        token, code = hello.get("token"), hello.get("code")
        with self.lock:
            if isinstance(token, str):
                wanted = _hash(token)
                return any(hmac.compare_digest(wanted, h) for h in self._load()), None
            if not isinstance(code, str) or self.wrong >= TRIES:
                return False, None
            if not hmac.compare_digest(code.replace(" ", "").encode(), self.code.encode()):
                self.wrong += 1
                return False, None
            token = secrets.token_urlsafe(32)
            self._save(self._load() + [_hash(token)])
            return True, token

    def stop_pairing(self):
        """No new devices this run; ones already paired still work."""
        with self.lock:
            self.wrong = TRIES

    def forget(self):
        with self.lock:
            self._save([])


def certificate(folder):
    cert, key = _private(folder) / "cert.pem", folder / "key.pem"
    if not (cert.exists() and key.exists()):
        old = os.umask(0o077)
        try:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                            "-subj", "/CN=junkscreen", "-keyout", str(key), "-out", str(cert)],
                           check=True, capture_output=True)
        finally:
            os.umask(old)
    return cert, key
