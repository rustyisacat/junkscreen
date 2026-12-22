"""A virtual mouse on the extra monitor, spoken in the raw Wayland protocol."""
import os
import socket
import struct
import threading
import time

LEFT = 0x110
EXTENT = 65535


def message(obj, opcode, payload=b""):
    return struct.pack("=II", obj, ((8 + len(payload)) << 16) | opcode) + payload


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


def read_string(data, offset=0):
    size = struct.unpack_from("=I", data, offset)[0]
    return data[offset + 4:offset + 3 + size].decode(), offset + 4 + size + (-size % 4)


class Pointer:
    def __init__(self, output_name):
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ.get("WAYLAND_DISPLAY", "wayland-0"))
        self._sock = socket.socket(socket.AF_UNIX)
        self._sock.settimeout(5)
        self._sock.connect(path)
        self._buf, self._next = b"", 2
        registry = self._new()
        self._send(1, 1, struct.pack("=I", registry))
        offers = []

        def on_global(obj, opcode, data):
            if obj == registry and opcode == 0:
                name = struct.unpack_from("=I", data)[0]
                interface, end = read_string(data, 4)
                offers.append((name, interface, struct.unpack_from("=I", data, end)[0]))

        self._roundtrip(on_global)

        def bind(name, interface, version):
            obj = self._new()
            self._send(registry, 0, struct.pack("=I", name) + string(interface) + struct.pack("=II", version, obj))
            return obj

        def first(interface, version):
            for name, offered, have in offers:
                if offered == interface and have >= version:
                    return bind(name, interface, version)
            raise RuntimeError(f"the compositor has no {interface} {version}")

        seat = first("wl_seat", 1)
        manager = first("zwlr_virtual_pointer_manager_v1", 2)
        outputs = [bind(name, i, 4) for name, i, have in offers if i == "wl_output" and have >= 4]
        found = []

        def on_name(obj, opcode, data):
            if obj in outputs and opcode == 4 and read_string(data)[0] == output_name:
                found.append(obj)

        self._roundtrip(on_name)
        if not found:
            raise RuntimeError(f"monitor {output_name} not found")
        self._id = self._new()
        self._send(manager, 2, struct.pack("=III", seat, found[0], self._id))
        self._roundtrip(lambda *a: None)

    def _new(self):
        self._next += 1
        return self._next - 1

    def _send(self, obj, opcode, payload=b""):
        self._sock.sendall(message(obj, opcode, payload))

    def _roundtrip(self, handle):
        callback = self._new()
        self._send(1, 0, struct.pack("=I", callback))
        while True:
            while len(self._buf) >= 8:
                obj, head = struct.unpack_from("=II", self._buf)
                size, opcode = head >> 16, head & 0xFFFF
                if len(self._buf) < size:
                    break
                data, self._buf = self._buf[8:size], self._buf[size:]
                if obj == callback:
                    return
                if obj == 1 and opcode == 0:
                    raise RuntimeError("Wayland error: " + read_string(data, 8)[0])
                handle(obj, opcode, data)
            chunk = self._sock.recv(65536)
            if not chunk:
                raise RuntimeError("the compositor closed the connection")
            self._buf += chunk

    def _event(self, opcode, payload):
        self._send(self._id, opcode, payload)
        self._send(self._id, 4)  # frame
        self._roundtrip(lambda *a: None)  # also drains anything the compositor sent

    def _now(self):
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(self, x, y):
        self._event(1, struct.pack("=IIIII", self._now(), round(x * EXTENT), round(y * EXTENT), EXTENT, EXTENT))

    def down(self):
        self._event(2, struct.pack("=III", self._now(), LEFT, 1))

    def up(self):
        self._event(2, struct.pack("=III", self._now(), LEFT, 0))

    def close(self):
        self._sock.close()


def _fraction(n):
    return type(n) in (int, float) and 0 <= n <= 1  # also false for nan and huge numbers


class Touch:
    """Turns messages from the page into mouse actions, and never leaves the button stuck."""

    def __init__(self, pointer, timeout=1.5, clock=time.monotonic, close=None, home=None):
        self.pointer, self.timeout, self.clock = pointer, timeout, clock
        self.held, self.heard = False, 0.0
        self.close_window, self.closed_at = close, None
        self.home, self.back = home, None  # home() remembers the cursor and returns how to put it back
        self.lock = threading.Lock()

    def handle(self, msg):
        kind, x, y = msg.get("t"), msg.get("x"), msg.get("y")
        if kind not in ("down", "move", "up", "close") or not (_fraction(x) and _fraction(y)):
            return
        if kind == "close":
            return self._close(x, y)
        with self.lock:
            if kind != "down" and not self.held:
                return
            self.heard = self.clock()
            if kind == "down" and not self.held and self.home:
                self.back = self.home()
            self.pointer.move(x, y)
            if kind == "down" and not self.held:
                self.pointer.down()
                self.held = True
            elif kind == "up":
                self._up()

    def _close(self, x, y):
        with self.lock:
            self._up()
            now = self.clock()
            if not self.close_window or (self.closed_at is not None and now - self.closed_at < 0.5):
                return
            self.closed_at = now
        self.close_window(x, y)

    def _up(self):
        if self.held:
            self.pointer.up()
            self.held = False
            if self.back:
                self.back()
                self.back = None

    def tick(self):
        with self.lock:
            if self.held and self.clock() - self.heard > self.timeout:
                self._up()

    def release(self):
        with self.lock:
            self._up()
