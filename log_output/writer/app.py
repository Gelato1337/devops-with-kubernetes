"""Log output writer: generate a random string on startup and append
"<timestamp>: <random string>" to a file every 5 seconds."""
import os
import signal
import sys
import time
import uuid
from datetime import datetime, timezone

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

LOG_FILE = os.environ.get("LOG_FILE", "/usr/src/app/files/log.txt")
RANDOM_STRING = str(uuid.uuid4())  # generated once at startup, kept in memory


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
while True:
    line = f"{now_iso()}: {RANDOM_STRING}"
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)
    time.sleep(5)
