"""Ping-pong: GET /pingpong answers "pong N", N = number of earlier requests.
The count is saved to a file (on a persistent volume) after every request."""
import os
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))
COUNTER_FILE = os.environ.get("COUNTER_FILE", "/usr/src/app/shared/pingpong-count.txt")

lock = threading.Lock()  # requests run in parallel threads


def load_count() -> int:
    try:
        with open(COUNTER_FILE) as f:
            return int(f.read().strip() or 0)
    except FileNotFoundError:
        return 0


def save_count(n: int) -> None:
    # write to a temp file and rename, so a reader never sees a half-written file
    tmp = COUNTER_FILE + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{n}\n")
    os.replace(tmp, COUNTER_FILE)


os.makedirs(os.path.dirname(COUNTER_FILE), exist_ok=True)
counter = load_count()  # continue from the saved count after a restart


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global counter
        if self.path != "/pingpong":
            self.send_error(404)
            return
        with lock:
            body = f"pong {counter}\n".encode()
            counter += 1
            save_count(counter)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(f"Server started in port {PORT}, count starts at {counter}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
