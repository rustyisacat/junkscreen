"""The app's connection: TLS, length-prefixed messages, video down and touches up."""
import json
import queue
import socket
import ssl
import struct
import subprocess
import threading

from . import h264

HELLO, TOUCH = 1, 2       # from the app
OK, VIDEO, NO = 1, 2, 3   # to the app
LIMIT = 4096
BACKLOG = 30            # frames waiting to be sent: half a second


class Server:
    def __init__(self, pairing, on_touch, record, host, port, cert, size, release, limit, patience):
        self.pairing, self.on_touch, self.record = pairing, on_touch, record
        self.size, self.release, self.patience = size, release, patience
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(*cert)
        self.listener = socket.create_server((host, port))
        self.server_address = self.listener.getsockname()
        self.slots = threading.BoundedSemaphore(limit)
        self.live, self.lock, self.closed = set(), threading.Lock(), False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            if not self.slots.acquire(blocking=False):
                raw.close()
                continue
            threading.Thread(target=self._client, args=(raw,), daemon=True).start()

    def _client(self, raw):
        try:
            raw.settimeout(10)
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)  # no seconds of video hiding here
            with self.context.wrap_socket(raw, server_side=True) as sock:
                self._session(sock)
        except (OSError, EOFError, ValueError, RecursionError):
            pass  # a device dropping off or talking nonsense only ends its own connection
        finally:
            raw.close()
            self.slots.release()

    def _session(self, sock):
        kind, hello = _receive(sock)
        allowed, token = self.pairing.check(hello) if kind == HELLO else (False, None)
        if not allowed:
            return _send(sock, NO, b'{"why":"not paired or wrong code"}')
        reply = {"width": self.size[0], "height": self.size[1]}
        if token:
            reply["token"] = token
        _send(sock, OK, json.dumps(reply).encode())

        # One TLS socket must not be read and written by two threads at once, so they take turns:
        # this thread polls for touches in short slices while the other sends pictures.
        proc = self.record()
        with self.lock:
            if self.closed:
                proc.terminate()
                return
            self.live.add(proc)
        io = threading.Lock()
        done = threading.Event()
        sender = threading.Thread(target=self._pictures, args=(sock, proc, io, done), daemon=True)
        sender.start()
        try:
            self._touches(sock, io, done)
        finally:
            done.set()
            self._stop(proc)
            sender.join(timeout=3)
            self.release()

    def _collect(self, proc, waiting, done):
        """Drain the recorder; if the device falls behind, start over at a keyframe."""
        try:
            for chunk in h264.chunks(proc.stdout.fileno()):
                waiting.put_nowait(chunk)
        except (OSError, ValueError, queue.Full):
            pass
        done.set()

    def _pictures(self, sock, proc, io, done):
        waiting = queue.Queue(BACKLOG)
        threading.Thread(target=self._collect, args=(proc, waiting, done), daemon=True).start()
        try:
            while not done.is_set():
                try:
                    chunk = waiting.get(timeout=0.1)
                except queue.Empty:
                    continue
                with io:
                    if done.is_set():
                        break
                    sock.settimeout(self.patience)  # too slow to keep up: drop it, the app reconnects
                    _send(sock, VIDEO, chunk)
        except (OSError, ValueError):
            pass
        done.set()

    def _touches(self, sock, io, done):
        buf = bytearray()
        while not done.is_set():
            with io:
                sock.settimeout(0.005)
                try:
                    part = sock.recv(LIMIT)
                    if not part:
                        return
                    buf += part
                except (TimeoutError, ssl.SSLWantReadError):
                    pass
            while len(buf) >= 5:
                kind, size = struct.unpack_from(">BI", buf)
                if kind != TOUCH or size > LIMIT:
                    return
                if len(buf) < 5 + size:
                    break
                msg = json.loads(bytes(buf[5:5 + size]))
                del buf[:5 + size]
                if isinstance(msg, dict):
                    self.on_touch(msg)
            done.wait(0.003)

    def _stop(self, proc):
        with self.lock:
            if proc not in self.live:
                return
            self.live.discard(proc)
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()

    def shutdown(self):
        with self.lock:
            self.closed = True
            live = list(self.live)
        self.listener.close()
        for proc in live:
            self._stop(proc)


def _send(sock, kind, payload):
    sock.sendall(struct.pack(">BI", kind, len(payload)) + payload)


def _exactly(sock, n):
    data = bytearray()
    while len(data) < n:
        part = sock.recv(n - len(data))
        if not part:
            raise EOFError
        data += part
    return bytes(data)


def _receive(sock):
    kind, size = struct.unpack(">BI", _exactly(sock, 5))
    if size > LIMIT:
        raise ValueError("too long")
    content = json.loads(_exactly(sock, size))
    if not isinstance(content, dict):
        raise ValueError("not an object")
    return kind, content


def serve(pairing, on_touch, record, host, port, cert, size, release, limit=8, patience=2):
    return Server(pairing, on_touch, record, host, port, cert, size, release, limit, patience)
