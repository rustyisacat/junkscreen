"""The only thing on the network: one page, one video stream, one touch endpoint."""
import hmac
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, urlsplit

PAGE = Path(__file__).with_name("page.html")
PAIR = Path(__file__).with_name("pair.html")
TRIES = 5
LIMIT = 65536


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, limit):
        self.slots = threading.BoundedSemaphore(limit)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)  # too many connections
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if not isinstance(error, OSError):  # a device dropping off is normal
            print(f"junkscreen: request failed: {error}")

    def server_bind(self):
        TCPServer.server_bind(self)  # HTTPServer adds a name lookup that can take seconds
        self.server_name, self.server_port = self.server_address[:2]


def make(key, on_touch, source, host="0.0.0.0", port=8730, code=None, limit=32, on_typed=None):
    wrong = 0
    counting = threading.Lock()

    def check(typed):
        """None if the typed code is right, otherwise what to tell the person."""
        nonlocal wrong
        with counting:
            if not code or wrong >= TRIES:
                return "Typing is off. Restart junkscreen for a new code."
            if hmac.compare_digest(typed.replace(" ", "").encode(), code.encode()):
                return None
            wrong += 1
            return "Wrong code." if wrong < TRIES else "Typing is off. Restart junkscreen for a new code."

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 20

        def log_message(self, *args):  # request lines contain the key
            pass

        def reply(self, status, body=b"", kind="text/plain"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            if status >= 400:
                self.close_connection = True
            self.end_headers()
            self.wfile.write(body)

        def url(self):
            try:
                return urlsplit(self.path)
            except ValueError:
                return urlsplit("/refused")

        def pair(self, typed):
            message = "" if typed is None else check(typed)
            if message is None:
                if on_typed:
                    on_typed()
                self.send_response(303)
                self.send_header("Location", "/?k=" + key)
                self.send_header("Content-Length", "0")
                self.send_header("Cache-Control", "no-store")
                return self.end_headers()
            page = PAIR.read_text().replace("<!--message-->", message)
            self.reply(200, page.encode(), "text/html; charset=utf-8")

        def path_if_allowed(self):
            url = self.url()
            given = parse_qs(url.query).get("k", [""])[0]
            if hmac.compare_digest(given.encode(), key.encode()):
                return url.path
            self.reply(403, b"scan the QR code again")

        def do_GET(self):
            url = self.url()
            query = parse_qs(url.query, keep_blank_values=True)
            if url.path == "/" and "k" not in query:
                return self.pair(query.get("c", [None])[0])
            path = self.path_if_allowed()
            if path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/stream":
                self.stream()
            elif path == "/ping":
                self.reply(204)
            elif path:
                self.reply(404)

        def stream(self):
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            seen, data = 0, None
            try:
                with source.viewer():
                    self.wfile.write(b"--frame\r\n")
                    while True:
                        frame = source.next(seen, timeout=5)
                        if frame:
                            seen, data = frame
                        elif data is None:
                            break  # nothing to show yet: ending makes the page retry
                        # otherwise repeat the last picture, since ending would freeze the page
                        # the closing boundary goes with the picture so the browser shows it at once
                        self.wfile.write(b"Content-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n--frame\r\n"
                                         % (len(data), data))
            except OSError:
                pass  # viewer left

        def do_POST(self):
            path = self.path_if_allowed()
            if not path:
                return
            if path != "/touch":
                return self.reply(404)
            length = self.headers.get("Content-Length", "0")
            if not length.isdigit() or int(length) > LIMIT:
                return self.reply(413)
            try:
                msg = json.loads(self.rfile.read(int(length)))
                if not isinstance(msg, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                return self.reply(400)
            on_touch(msg)
            self.reply(204)

    return Server((host, port), Handler, limit)
