"""Log output: print a random string with a timestamp every 5 seconds,
and serve the current status (timestamp + random string) over HTTP."""
import os
import signal
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set,
# so without this Kubernetes would wait 30 s and then SIGKILL the pod on shutdown.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))
RANDOM_STRING = str(uuid.uuid4())  # generated once at startup, kept in memory


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def status() -> str:
    return f"{now_iso()}: {RANDOM_STRING}"


def log_forever() -> None:
    while True:
        print(status(), flush=True)
        time.sleep(5)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            self.send_error(404)
            return
        body = (status() + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep the pod log for the 5 s status lines only
        pass


if __name__ == "__main__":
    threading.Thread(target=log_forever, daemon=True).start()
    print(f"Server started in port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
