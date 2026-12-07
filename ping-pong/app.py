"""Ping-pong: GET / answers "pong N" (N = number of earlier requests),
GET /pings returns the current count as JSON for the Log output app, and GET /healthz answers "ok" only while the
database can be reached (readiness probe). The count is kept in Postgres, so it survives restarts."""
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

PORT = int(os.environ.get("PORT", "3000"))
# The database connection is configured with the standard libpq env variables
# PGHOST, PGPORT, PGUSER, PGPASSWORD and PGDATABASE; connect("") reads them.


def connect() -> psycopg.Connection:
    return psycopg.connect("", autocommit=True, connect_timeout=5)


def init_db() -> None:
    """Create the table and its single row. Wait until the database accepts connections.
    Runs in a background thread, so the HTTP server (and its /healthz) is up from the start."""
    while True:
        try:
            with connect() as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS pingpong (id INT PRIMARY KEY, count BIGINT NOT NULL)")
                conn.execute("INSERT INTO pingpong (id, count) VALUES (1, 0) ON CONFLICT (id) DO NOTHING")
            print(f"Database ready, count starts at {current_count()}", flush=True)
            return
        except psycopg.OperationalError as err:
            print(f"Database not ready, retrying in 3 s: {err}".strip(), flush=True)
            time.sleep(3)


def database_ok() -> bool:
    """For the readiness probe: can we reach the database and read the counter? Read-only, changes nothing."""
    try:
        current_count()
        return True
    except (psycopg.Error, TypeError) as err:  # TypeError: the row does not exist yet (init_db not done)
        print(f"Health check: database not available: {err}".strip(), flush=True)
        return False


def next_pong() -> int:
    # One atomic UPDATE: two parallel requests can never get the same number.
    with connect() as conn:
        return conn.execute("UPDATE pingpong SET count = count + 1 WHERE id = 1 RETURNING count - 1").fetchone()[0]


def current_count() -> int:
    with connect() as conn:
        return conn.execute("SELECT count FROM pingpong WHERE id = 1").fetchone()[0]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            if self.path == "/":
                # The game is at the root: the cluster's HTTPRoute maps the public /pingpong here (3.4).
                self.reply(f"pong {next_pong()}\n".encode(), "text/plain; charset=utf-8")
            elif self.path == "/healthz":
                # Readiness probe (and the GKE load balancer's health check): 200 only with a working database
                # connection (4.1). Must not count as a ping.
                if database_ok():
                    self.reply(b"ok\n", "text/plain; charset=utf-8")
                else:
                    self.send_error(500, "No database connection")
            elif self.path == "/pings":
                self.reply(json.dumps({"pongs": current_count()}).encode(), "application/json")
            else:
                self.send_error(404)
        except psycopg.Error as err:
            print(f"Database error: {err}", flush=True)
            self.send_error(503, "Database not available")

    def reply(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    threading.Thread(target=init_db, daemon=True).start()
    print(f"Server started in port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
