"""Log output reader: at GET / serve the content of a config file, the env variable MESSAGE,
the latest line of the shared log file, the Ping-pong request count (asked from Ping-pong over HTTP) and, when
GREETER_URL is set, a greeting from the greeter service (5.3, service mesh).
GET /healthz answers 200 only when the count can be fetched from Ping-pong (readiness probe)."""
import json
import os
import signal
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))
LOG_FILE = os.environ.get("LOG_FILE", "/usr/src/app/files/log.txt")
# Kubernetes DNS: the Service name resolves to the Ping-pong Service's cluster IP.
PINGPONG_URL = os.environ.get("PINGPONG_URL", "http://ping-pong-svc:2345/pings")
INFO_FILE = os.environ.get("INFO_FILE", "/usr/src/app/config/information.txt")  # from a ConfigMap
MESSAGE = os.environ.get("MESSAGE", "")  # from a ConfigMap
# The greeter Service (5.3). Not set = no greeting line (the GitOps deployment on k3s-default has no greeter).
GREETER_URL = os.environ.get("GREETER_URL", "")


def info_file_content() -> str:
    # Read on every request: a mounted ConfigMap file is updated in place when the ConfigMap changes.
    try:
        with open(INFO_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return "(no file)"


def latest_line() -> str:
    try:
        with open(LOG_FILE) as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return "no log lines yet"
    return lines[-1] if lines else "no log lines yet"


def pingpong_count() -> str:
    try:
        with urllib.request.urlopen(PINGPONG_URL, timeout=3) as resp:
            return str(json.load(resp)["pongs"])
    except (OSError, ValueError, KeyError) as err:
        print(f"Could not get the count from {PINGPONG_URL}: {err}", flush=True)
        return "unknown (Ping-pong not reachable)"


def pingpong_ok() -> bool:
    """For the readiness probe: does Ping-pong answer with a count? (Ping-pong itself is ready only with a database.)"""
    try:
        with urllib.request.urlopen(PINGPONG_URL, timeout=3) as resp:
            json.load(resp)["pongs"]
        return True
    except (OSError, ValueError, KeyError) as err:
        print(f"Health check: no data from {PINGPONG_URL}: {err}", flush=True)
        return False


def greeting() -> str:
    try:
        with urllib.request.urlopen(GREETER_URL, timeout=3) as resp:
            return resp.read().decode().strip()
    except OSError as err:
        print(f"Could not get a greeting from {GREETER_URL}: {err}", flush=True)
        return "unknown (greeter not reachable)"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            ok = pingpong_ok()
            body = b"ok\n" if ok else b"Ping-pong not reachable\n"
            self.send_response(200 if ok else 500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path != "/":
            self.send_error(404)
            return
        body = (
            f"file content: {info_file_content()}\n"
            f"env variable: MESSAGE={MESSAGE}\n"
            f"{latest_line()}.\n"
            f"Ping / Pongs: {pingpong_count()}\n"
        )
        if GREETER_URL:
            body += f"greetings: {greeting()}\n"
        body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"Log output reader: server started in port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
