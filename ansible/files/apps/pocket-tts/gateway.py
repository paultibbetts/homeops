"""Small allowlisted, authenticated gateway to the private Polyglot container."""
import hmac
import http.client
import json
import os
import signal
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

KEY = os.environ["TTS_API_KEY"]
INGRESS = os.environ["TTS_INGRESS_IP"]
SYNTHESIS = threading.Lock()
MAX_BODY = 32768


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, _format, *args):
        # Do not log bearer tokens, query strings, or script text.
        pass

    def reply(self, status, body=b"", content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/healthz" and self.client_address[0] == "127.0.0.1":
            try:
                conn = http.client.HTTPConnection("backend", 10201, timeout=5)
                conn.request("GET", "/health")
                response = conn.getresponse()
                ok = response.status == 200
                response.read()
                conn.close()
            except OSError:
                ok = False
            return self.reply(200 if ok else 503, b'{}')
        if not self.authorized():
            return
        if path == "/v1/models":
            return self.reply(200, b'{"object":"list","data":[{"id":"polyglot-1","object":"model","owned_by":"local"}]}')
        if path == "/v1/audio/voices":
            return self.forward("GET", path)
        self.reply(404, b'{}')

    def do_POST(self):
        if not self.authorized():
            return
        if urlsplit(self.path).path != "/v1/audio/speech":
            return self.reply(404, b'{}')
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
            return self.reply(400, b'{"error":"Content-Length required"}')
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= MAX_BODY:
                raise ValueError
        except ValueError:
            return self.reply(413, b'{"error":"Invalid request size"}')
        self.connection.settimeout(15)
        try:
            body = self.rfile.read(size)
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError
            if payload.get("response_format", "mp3") not in ("mp3", "wav", "opus", "flac"):
                return self.reply(400, b'{"error":"Unsupported response format"}')
        except (ValueError, UnicodeError, OSError):
            return self.reply(400, b'{"error":"Invalid JSON"}')
        if not SYNTHESIS.acquire(blocking=False):
            return self.reply(429, b'{"error":"Speech request already in progress"}')
        try:
            self.forward("POST", "/v1/audio/speech", body, payload.get("response_format", "mp3"))
        finally:
            SYNTHESIS.release()

    def authorized(self):
        if self.client_address[0] != INGRESS:
            self.reply(403, b'{}')
            return False
        values = self.headers.get_all("Authorization", [])
        if len(values) != 1 or not hmac.compare_digest(values[0].encode(), ("Bearer " + KEY).encode()):
            self.reply(401, b'{}')
            return False
        return True

    def forward(self, method, path, body=None, requested_format=None):
        conn = http.client.HTTPConnection("backend", 10201, timeout=900)
        try:
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            data = response.read()
            content_type = response.getheader("Content-Type", "application/octet-stream")
            expected = {"mp3": "audio/mpeg", "wav": "audio/wav", "opus": "audio/ogg", "flac": "audio/flac"}
            if response.status == 200 and requested_format and content_type.split(";")[0] != expected[requested_format]:
                return self.reply(502, b'{"error":"Backend returned a different audio format"}')
            self.reply(response.status, data, content_type)
        except (OSError, http.client.HTTPException, socket.timeout):
            try:
                self.reply(502, b'{"error":"Backend unavailable"}')
            except OSError:
                pass
        finally:
            conn.close()


if __name__ == "__main__":
    class Server(ThreadingHTTPServer):
        daemon_threads = False

    server = Server(("0.0.0.0", 10211), Gateway)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
    try:
        server.serve_forever()
    finally:
        server.server_close()
