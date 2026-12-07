"""Ping-pong: GET /pingpong answers "pong N" (N = number of earlier requests) and
GET /pings returns the current count as JSON for the Log output app."""
import json
import os
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))

lock = threading.Lock()  # requests run in parallel threads
counter = 0  # in memory: resets when the pod restarts


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global counter
        if self.path == "/pingpong":
            with lock:
                body = f"pong {counter}\n".encode()
                counter += 1
            self.reply(body, "text/plain; charset=utf-8")
        elif self.path == "/pings":
            with lock:
                body = json.dumps({"pongs": counter}).encode()
            self.reply(body, "application/json")
        else:
            self.send_error(404)

    def reply(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(f"Server started in port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
