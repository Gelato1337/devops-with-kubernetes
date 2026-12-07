"""Log output reader: at GET / serve the latest line of the shared log file
and the Ping-pong request count read from the persistent volume."""
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))
LOG_FILE = os.environ.get("LOG_FILE", "/usr/src/app/files/log.txt")
COUNTER_FILE = os.environ.get("COUNTER_FILE", "/usr/src/app/shared/pingpong-count.txt")


def latest_line() -> str:
    try:
        with open(LOG_FILE) as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return "no log lines yet"
    return lines[-1] if lines else "no log lines yet"


def pingpong_count() -> int:
    try:
        with open(COUNTER_FILE) as f:
            return int(f.read().strip() or 0)
    except FileNotFoundError:
        return 0  # Ping-pong has not been called yet


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = f"{latest_line()}.\nPing / Pongs: {pingpong_count()}\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Server started in port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
