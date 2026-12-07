"""Todo app (the course project).
GET /healthz (liveness) and GET /readyz (readiness) are for the kubelet's probes; POST /break makes the app unhealthy
on purpose (4.2), and the livenessProbe then restarts the container."""
import html
import json
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse


def require_env(name: str) -> str:
    """All configuration comes from env variables (a ConfigMap in Kubernetes); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


PORT = int(require_env("PORT"))
CACHE_DIR = Path(require_env("CACHE_DIR"))  # a persistent volume in Kubernetes
IMAGE_URL = require_env("IMAGE_URL")
IMAGE_TTL_SECONDS = int(require_env("IMAGE_TTL_SECONDS"))
TODO_BACKEND_URL = require_env("TODO_BACKEND_URL")  # the todo-backend service
TODO_MAX_LENGTH = int(require_env("TODO_MAX_LENGTH"))

IMAGE_FILE = CACHE_DIR / "image.jpg"
META_FILE = CACHE_DIR / "image-meta.json"
image_lock = threading.Lock()  # one request at a time decides whether to fetch
is_healthy = True  # set to False by the "Break the app" button; only a restart makes it True again

BROKEN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Todo app</title></head>
<body style="font-family: sans-serif; max-width: 640px; margin: 2rem auto;">
<h1>The app is broken</h1>
<p>Someone pressed "Break the app". The livenessProbe notices it within ~15 s and Kubernetes restarts the container.</p>
</body></html>
"""

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Todo app</title>
    <style>
      body {{ font-family: sans-serif; max-width: 640px; margin: 2rem auto; padding: 0 1rem; }}
      img {{ width: 100%; height: auto; }}
      form {{ display: flex; gap: 0.5rem; margin-top: 1rem; }}
      input {{ flex: 1; padding: 0.4rem; }}
      #counter {{ font-size: 0.85rem; color: #555; }}
      li {{ margin: 0.3rem 0; }}
      li form {{ display: inline; margin: 0 0 0 0.5rem; }}
    </style>
  </head>
  <body>
    <h1>The project App</h1>
    <img src="/image" alt="Random image, changes every {image_minutes} minutes">

    <form id="todo-form" action="/todos" method="post">
      <input id="todo-input" name="content" type="text" maxlength="{max_length}" required
             placeholder="What needs to be done?" aria-label="New todo">
      <button type="submit">Send</button>
    </form>
    <div id="counter">0/{max_length}</div>

    {backend_error}
    <h2>Todo ({open_count})</h2>
    <ul>
{todo_items}
    </ul>
    <h2>Done ({done_count})</h2>
    <ul>
{done_items}
    </ul>

    <p>DevOps with Kubernetes 2026 · deployed with GitOps (ArgoCD, separate configuration repository)</p>

    <form action="/break" method="post">
      <button type="submit">Break the app</button>
    </form>

    <script>
      // maxlength already stops typing past the limit; this only shows the count.
      const input = document.getElementById("todo-input");
      const counter = document.getElementById("counter");
      input.addEventListener("input", () => {{
        counter.textContent = input.value.length + "/{max_length}";
      }});
    </script>
  </body>
</html>
"""


def read_meta() -> dict:
    try:
        return json.loads(META_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)  # rename is atomic: no half-written files after a crash


def fetch_new_image() -> None:
    with urllib.request.urlopen(IMAGE_URL, timeout=15) as resp:  # follows Picsum's redirect
        data = resp.read()
    write_atomic(IMAGE_FILE, data)
    write_atomic(META_FILE, json.dumps({"fetched_at": time.time(), "served_after_expiry": False}).encode())
    print(f"Fetched a new image ({len(data)} bytes)", flush=True)


def ensure_image() -> None:
    """Keep one image for IMAGE_TTL_SECONDS. After it expires, serve the old one once more,
    then fetch a new one on the next request."""
    with image_lock:
        meta = read_meta()
        if not IMAGE_FILE.exists() or not meta:
            fetch_new_image()
            return
        if time.time() - meta["fetched_at"] < IMAGE_TTL_SECONDS:
            return  # still fresh
        if not meta.get("served_after_expiry"):
            meta["served_after_expiry"] = True  # the old image is shown one more time
            write_atomic(META_FILE, json.dumps(meta).encode())
            return
        try:
            fetch_new_image()
        except OSError as err:  # Picsum unreachable: keep showing the old image
            print(f"Image fetch failed, keeping the old image: {err}", flush=True)


class NoProbeLogs(logging.Filter):
    """Keep the kubelet's probe requests (every few seconds) out of the access log."""
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return "/healthz" not in message and "/readyz" not in message


@asynccontextmanager
async def lifespan(app: FastAPI):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    logging.getLogger("uvicorn.access").addFilter(NoProbeLogs())
    print(f"Server started in port {PORT}", flush=True)
    yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def broken_app(request: Request, call_next):
    """After "Break the app" every normal request fails; only the probe endpoints still answer (with 500)."""
    if not is_healthy and request.url.path not in ("/healthz", "/readyz"):
        return HTMLResponse(BROKEN_HTML, status_code=500)
    return await call_next(request)


@app.get("/healthz")
def healthz() -> JSONResponse:
    """livenessProbe: is this process still working? Fails only after "Break the app" (then the kubelet restarts
    the container). It does not check the backend: a database outage must not restart the todo app."""
    if not is_healthy:
        return JSONResponse({"status": "unhealthy"}, status_code=500)
    return JSONResponse({"status": "ok"})


@app.get("/readyz")
def readyz() -> JSONResponse:
    """readinessProbe: healthy, and the backend answers its own /healthz (= the backend is connected to the
    database). While not ready, the Service sends no traffic here."""
    if not is_healthy:
        return JSONResponse({"status": "unhealthy"}, status_code=500)
    try:
        backend_request("GET", "/healthz")
    except OSError as err:
        return JSONResponse({"status": "backend or database not available", "error": str(err)}, status_code=500)
    return JSONResponse({"status": "ok"})


@app.post("/break")
def break_app() -> RedirectResponse:
    global is_healthy
    is_healthy = False
    print("The app was broken on purpose (POST /break); /healthz answers 500 from now on", flush=True)
    return RedirectResponse("/", status_code=303)


def backend_request(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(TODO_BACKEND_URL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.load(resp)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    # Server-side rendering: the todos are fetched from the backend and put into the HTML here.
    backend_error = ""
    try:
        todos = backend_request("GET", "/todos")
    except OSError as err:
        print(f"Could not fetch todos from {TODO_BACKEND_URL}: {err}", flush=True)
        todos = []
        backend_error = "<p><strong>The todo list is not available right now.</strong></p>"
    todo_items = "\n".join(
        f'      <li>{html.escape(todo["content"])}'
        f'<form action="/todos/{int(todo["id"])}/done" method="post"><button type="submit">Mark as done</button></form>'
        f"</li>"
        for todo in todos if not todo.get("done"))
    done_items = "\n".join(f"      <li>{html.escape(todo['content'])}</li>" for todo in todos if todo.get("done"))
    done_count = sum(1 for todo in todos if todo.get("done"))
    return INDEX_HTML.format(max_length=TODO_MAX_LENGTH, todo_items=todo_items, done_items=done_items,
                             open_count=len(todos) - done_count, done_count=done_count,
                             backend_error=backend_error, image_minutes=round(IMAGE_TTL_SECONDS / 60))


@app.post("/todos")
def create_todo(content: str = Form(...)) -> RedirectResponse:
    # The HTML form posts here; the todo is passed on to the backend as JSON.
    try:
        backend_request("POST", "/todos", {"content": content})
    except urllib.error.HTTPError as err:
        if 400 <= err.code < 500:  # the backend refused the todo (e.g. too long): pass its message on
            detail = json.load(err).get("detail", "The todo was not accepted")
            raise HTTPException(status_code=err.code, detail=detail)
        print(f"Could not send the todo to {TODO_BACKEND_URL}: {err}", flush=True)
        raise HTTPException(status_code=502, detail="The todo could not be saved")
    except OSError as err:
        print(f"Could not send the todo to {TODO_BACKEND_URL}: {err}", flush=True)
        raise HTTPException(status_code=502, detail="The todo could not be saved")
    return RedirectResponse("/", status_code=303)  # Post/Redirect/Get: reload shows the list, no resubmit


@app.post("/todos/{todo_id}/done")
def mark_done(todo_id: int) -> RedirectResponse:
    # An HTML form can only POST, so the "Mark as done" button posts here and the todo app sends the backend the
    # real update: PUT /todos/<id> {"done": true}.
    try:
        backend_request("PUT", f"/todos/{todo_id}", {"done": True})
    except urllib.error.HTTPError as err:
        if err.code == 404:
            raise HTTPException(status_code=404, detail=f"No todo with id {todo_id}")
        print(f"Could not update todo {todo_id} at {TODO_BACKEND_URL}: {err}", flush=True)
        raise HTTPException(status_code=502, detail="The todo could not be updated")
    except OSError as err:
        print(f"Could not update todo {todo_id} at {TODO_BACKEND_URL}: {err}", flush=True)
        raise HTTPException(status_code=502, detail="The todo could not be updated")
    return RedirectResponse("/", status_code=303)


@app.get("/image")
def image() -> FileResponse:
    # A plain (sync) endpoint: FastAPI runs it in a worker thread, so the blocking download is fine.
    try:
        ensure_image()
    except OSError as err:
        raise HTTPException(status_code=503, detail=f"No image available: {err}")
    return FileResponse(IMAGE_FILE, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
