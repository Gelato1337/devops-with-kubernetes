"""Todo backend: stores the todos of the project in Postgres. GET /todos lists them, POST /todos adds one,
PUT /todos/<id> updates one (marks it done). Every created or updated todo is also published to NATS (4.6), where the
broadcaster picks it up.
GET /healthz answers 200 only while the database works (readiness probe).
Every request and every todo sent to it is logged to stdout (collected by Loki in the cluster)."""
import asyncio
import json
import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager

import anyio.from_thread
import nats
import psycopg
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from psycopg.rows import dict_row
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
log = logging.getLogger("todo-backend")


def require_env(name: str) -> str:
    """All configuration comes from env variables (a ConfigMap in Kubernetes); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


PORT = int(require_env("PORT"))
TODO_MAX_LENGTH = int(require_env("TODO_MAX_LENGTH"))
NATS_URL = require_env("NATS_URL")  # e.g. nats://my-nats.nats:4222
NATS_SUBJECT = require_env("NATS_SUBJECT")  # one subject per environment, e.g. todos.production
LOGGED_CONTENT_MAX = 300  # a huge todo is cut in the log so that it cannot flood the logs
# The database connection uses the standard libpq env variables, which psycopg reads by itself:
# PGHOST, PGPORT, PGUSER, PGDATABASE (ConfigMap) and PGPASSWORD (Secret).
for name in ("PGHOST", "PGPORT", "PGUSER", "PGDATABASE", "PGPASSWORD"):
    require_env(name)


def connect() -> psycopg.Connection:
    return psycopg.connect("", autocommit=True, connect_timeout=5, row_factory=dict_row)


def init_db() -> None:
    """Create the table if it is missing. Wait until the database accepts connections.
    Runs in a background thread, so the HTTP server (and its /healthz) is up from the start."""
    while True:
        try:
            with connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS todos (
                        id SERIAL PRIMARY KEY,
                        content TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )""")
                # 4.5: the "done" field; ADD COLUMN IF NOT EXISTS also upgrades a table made by an older version
                conn.execute("ALTER TABLE todos ADD COLUMN IF NOT EXISTS done BOOLEAN NOT NULL DEFAULT false")
            print("Database ready", flush=True)
            return
        except psycopg.OperationalError as err:
            print(f"Database not ready, retrying in 3 s: {err}".strip(), flush=True)
            time.sleep(3)


class NewTodo(BaseModel):
    content: str


class TodoUpdate(BaseModel):
    done: bool


nats_client = None  # set once the first connection to NATS works; nats-py reconnects by itself after that


async def connect_nats() -> None:
    """Connect to NATS in the background, so the backend works (without events) even while NATS is down."""
    global nats_client
    while True:
        try:
            nats_client = await nats.connect(NATS_URL, name="todo-backend", max_reconnect_attempts=-1,
                                             connect_timeout=3)
            print(f"Connected to NATS at {NATS_URL}, publishing to {NATS_SUBJECT}", flush=True)
            return
        except Exception as err:  # noqa: BLE001  (nats-py raises several kinds of errors here)
            print(f"NATS not reachable at {NATS_URL}, retrying in 3 s: {err}", flush=True)
            await asyncio.sleep(3)


def publish(event: str, todo: dict) -> None:
    """Publish a todo event to NATS. Called from the (sync) endpoints, which FastAPI runs in worker threads, so the
    coroutine is handed to the event loop with anyio.from_thread.run. Core NATS is "at most once": if NATS is down,
    the event is lost (the course allows a missing message, not a duplicate)."""
    if nats_client is None or not nats_client.is_connected:
        log.warning("nats_publish_skipped event=%s id=%d reason=not_connected", event, todo["id"])
        return
    data = json.dumps({"event": event, "todo": todo}).encode()
    try:
        anyio.from_thread.run(nats_client.publish, NATS_SUBJECT, data)
    except Exception as err:  # noqa: BLE001
        log.warning("nats_publish_failed event=%s id=%d error=%s", event, todo["id"], err)


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=init_db, daemon=True).start()
    nats_task = asyncio.create_task(connect_nats())
    print(f"Server started in port {PORT}", flush=True)
    yield
    nats_task.cancel()
    if nats_client is not None:
        await nats_client.drain()


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict:
    """Readiness probe: 200 only when the database answers and the todos table exists. Read-only."""
    try:
        with connect() as conn:
            conn.execute("SELECT 1 FROM todos LIMIT 1")
    except psycopg.Error as err:
        raise HTTPException(status_code=500, detail=f"Database not available: {err}".strip())
    return {"status": "ok"}


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Request log: one line per request with method, path, status and duration (not for the probes)."""
    if request.url.path == "/healthz":
        return await call_next(request)  # kubelet probes every few seconds would flood the log
    start = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - start) * 1000
    log.info('request method=%s path=%s status=%d duration_ms=%.1f client=%s',
             request.method, request.url.path, response.status_code, ms,
             request.client.host if request.client else "-")
    return response


def shown(content: str) -> str:
    """The todo text for the log, quoted, and cut if very long."""
    if len(content) > LOGGED_CONTENT_MAX:
        content = content[:LOGGED_CONTENT_MAX] + "...(cut)"
    return repr(content)


@app.get("/todos")
def list_todos() -> list[dict]:
    with connect() as conn:
        return conn.execute("SELECT id, content, done FROM todos ORDER BY id").fetchall()


@app.post("/todos", status_code=201)
def create_todo(todo: NewTodo) -> dict:
    length = len(todo.content)
    if not todo.content.strip():
        log.warning("todo_rejected reason=empty length=%d content=%s", length, shown(todo.content))
        raise HTTPException(status_code=400, detail="A todo cannot be empty")
    if length > TODO_MAX_LENGTH:
        log.warning("todo_rejected reason=too_long length=%d max=%d content=%s",
                    length, TODO_MAX_LENGTH, shown(todo.content))
        raise HTTPException(status_code=400, detail=f"A todo can be at most {TODO_MAX_LENGTH} characters")
    with connect() as conn:
        # %s placeholders: psycopg sends the value separately, so a todo can never inject SQL
        row = conn.execute("INSERT INTO todos (content) VALUES (%s) RETURNING id, content, done",
                           (todo.content,)).fetchone()
    log.info("todo_created id=%d length=%d content=%s", row["id"], length, shown(todo.content))
    publish("created", row)
    return row


@app.put("/todos/{todo_id}")
def update_todo(todo_id: int, update: TodoUpdate) -> dict:
    """Mark a todo done (or not done again): PUT /todos/<id> with {"done": true}."""
    with connect() as conn:
        row = conn.execute("UPDATE todos SET done = %s WHERE id = %s RETURNING id, content, done",
                           (update.done, todo_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"No todo with id {todo_id}")
    log.info("todo_updated id=%d done=%s content=%s", row["id"], str(row["done"]).lower(), shown(row["content"]))
    publish("updated", row)
    return row


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, access_log=False)  # the middleware above logs requests
