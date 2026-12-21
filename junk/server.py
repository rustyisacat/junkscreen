"""The only thing on the network: one page, one video stream, one touch endpoint."""
import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, urlsplit

PAGE = Path(__file__).with_name("page.html")
LIMIT = 65536


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        TCPServer.server_bind(self)  # HTTPServer adds a name lookup that can take seconds
        self.server_name, self.server_port = self.server_address[:2]


def make(key, on_touch, source, host="0.0.0.0", port=8730):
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

        def path_if_allowed(self):
            url = urlsplit(self.path)
            given = parse_qs(url.query).get("k", [""])[0]
            if hmac.compare_digest(given.encode(), key.encode()):
                return url.path
            self.reply(403, b"scan the QR code again")

        def do_GET(self):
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

    return Server((host, port), Handler)
