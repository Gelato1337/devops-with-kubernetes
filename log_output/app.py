"""Log output: print a random string with a timestamp every 5 seconds."""
import signal
import sys
import time
import uuid
from datetime import datetime, timezone

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set,
# so without this Kubernetes would wait 30 s and then SIGKILL the pod on shutdown.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

RANDOM_STRING = str(uuid.uuid4())  # generated once at startup, kept in memory


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


while True:
    print(f"{now_iso()}: {RANDOM_STRING}", flush=True)
    time.sleep(5)
