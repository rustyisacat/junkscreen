"""The app's connection: TLS, length-prefixed messages, video down and touches up."""
import json
import queue
import select
import socket
import ssl
import struct
import subprocess
import threading
import time

from . import h264

HELLO, TOUCH = 1, 2       # from the app
OK, VIDEO, NO = 1, 2, 3   # to the app
LIMIT = 4096
BACKLOG = 30            # frames waiting to be sent: half a second


class Server:
    def __init__(self, pairing, on_touch, record, host, port, cert, size, release, limit, patience, report):
        self.pairing, self.on_touch, self.record = pairing, on_touch, record
        self.size, self.release, self.patience, self.report = size, release, patience, report
        self.limit, self.hello_time = limit, 10
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(*cert)
        self.listener = socket.create_server((host, port))
        self.server_address = self.listener.getsockname()
        self.waiting = []   # connections that have not said who they are, oldest first
        self.viewers = 0
        self.live, self.lock, self.closed, self.said = set(), threading.Lock(), False, None
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            # TLS wrapping empties the socket object, so keep a second handle for hanging up
            try:
                handle = raw.dup()
            except OSError:
                raw.close()
                continue
            with self.lock:
                self.waiting.append(handle)
                oldest = self.waiting.pop(0) if len(self.waiting) > self.limit else None
            if oldest:  # strangers make way for newcomers, never for paired devices
                _hang_up(oldest)
            threading.Thread(target=self._client, args=(raw, handle), daemon=True).start()

    def _known(self, handle):
        with self.lock:
            if handle in self.waiting:
                self.waiting.remove(handle)

    def _client(self, raw, handle):
        deadline = threading.Timer(self.hello_time, _hang_up, (handle,))
        deadline.daemon = True
        deadline.start()  # one limit for the whole handshake and greeting, however slowly it trickles
        sock = None
        try:
            raw.settimeout(self.hello_time)
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)  # no seconds of video hiding here
            sock = self.context.wrap_socket(raw, server_side=True)
            kind, hello = _receive(sock)
            deadline.cancel()
            allowed, token = self.pairing.check(hello) if kind == HELLO else (False, None)
            self._known(handle)
            if not allowed:
                return _send(sock, NO, b'{"why":"not paired or wrong code"}')
            self._view(sock, token)
        except (OSError, EOFError, ValueError, RecursionError):
            pass  # a device dropping off or talking nonsense only ends its own connection
        finally:
            deadline.cancel()
            self._known(handle)
            if sock:
                sock.close()
            raw.close()
            handle.close()

    def _view(self, sock, token):
        with self.lock:
            if self.viewers >= self.limit:
                return
            self.viewers += 1
        try:
            reply = {"width": self.size[0], "height": self.size[1]}
            if token:
                reply["token"] = token
            _send(sock, OK, json.dumps(reply).encode())
            try:
                proc = self.record()
            except OSError as error:
                self.report(f"junkscreen: cannot record the screen: {error}")
                return
            with self.lock:
                if self.closed:
                    proc.terminate()
                    return
                self.live.add(proc)
            frames, done = queue.Queue(BACKLOG), threading.Event()
            threading.Thread(target=self._collect, args=(proc, frames, done), daemon=True).start()
            try:
                self._exchange(sock, frames, done)
            finally:
                done.set()
                self._stop(proc)
                self.release()
        finally:
            with self.lock:
                self.viewers -= 1

    def _collect(self, proc, frames, done):
        """Drain the recorder; if the device falls behind, start over at a keyframe."""
        try:
            for chunk in h264.chunks(proc.stdout.fileno()):
                frames.put_nowait(chunk)
        except queue.Full:
            pass
        except (OSError, ValueError):
            pass
        else:
            with self.lock:
                died = proc in self.live  # the recorder ended and we did not stop it
            if died and proc.wait() != 0:  # 0 means it was asked to stop, as when the monitor moves
                self._explain(getattr(proc, "log", None))
        done.set()

    def _explain(self, log):
        lines = []
        if log:
            log.seek(0)
            lines = log.read().decode(errors="replace").strip().splitlines()[-4:]
        text = "junkscreen: the app's video recorder stopped:\n  " + "\n  ".join(lines or ["(it printed nothing)"])
        if text != self.said:
            self.said = text
            self.report(text)

    def _exchange(self, sock, frames, done):
        """One thread does all reading and writing, so neither can starve the other."""
        sock.setblocking(False)
        incoming, outgoing = bytearray(), None
        moved = time.monotonic()
        while not done.is_set():
            try:
                while True:  # everything that has arrived
                    part = sock.recv(LIMIT)
                    if not part:
                        return
                    incoming += part
                    if len(incoming) > 16 * LIMIT:
                        break
            except (ssl.SSLWantReadError, ssl.SSLWantWriteError, BlockingIOError):
                pass
            if not self._touches(incoming):
                return
            if outgoing is None:
                try:
                    chunk = frames.get_nowait()
                    outgoing, moved = memoryview(struct.pack(">BI", VIDEO, len(chunk)) + chunk), time.monotonic()
                except queue.Empty:
                    pass
            blocked = False
            if outgoing is not None:
                try:
                    sent = sock.send(outgoing)
                    outgoing = outgoing[sent:] or None
                    moved = time.monotonic()
                except (ssl.SSLWantWriteError, ssl.SSLWantReadError, BlockingIOError):
                    blocked = True
                    if time.monotonic() - moved > self.patience:
                        return  # too slow to keep up: drop it, the app reconnects
            if not sock.pending() and (outgoing is None or blocked):
                select.select([sock], [sock] if blocked else [], [], 0.003)

    def _touches(self, incoming):
        while len(incoming) >= 5:
            kind, size = struct.unpack_from(">BI", incoming)
            if kind != TOUCH or size > LIMIT:
                return False
            if len(incoming) < 5 + size:
                break
            msg = json.loads(bytes(incoming[5:5 + size]))
            del incoming[:5 + size]
            if isinstance(msg, dict):
                self.on_touch(msg)
        return True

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
            proc.wait()

    def shutdown(self):
        with self.lock:
            self.closed = True
            live = list(self.live)
        self.listener.close()
        for proc in live:
            self._stop(proc)


def _hang_up(raw):
    try:
        raw.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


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


def serve(pairing, on_touch, record, host, port, cert, size, release, limit=8, patience=2, report=print):
    return Server(pairing, on_touch, record, host, port, cert, size, release, limit, patience, report)
