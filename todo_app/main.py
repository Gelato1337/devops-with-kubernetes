"""Todo app (the course project)."""
import html
import json
import os
import threading
import time
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

PORT = int(os.environ.get("PORT", "3000"))
CACHE_DIR = Path(os.environ.get("CACHE_DIR", "/usr/src/app/files"))  # a persistent volume in Kubernetes
IMAGE_URL = os.environ.get("IMAGE_URL", "https://picsum.photos/1200")
IMAGE_TTL_SECONDS = int(os.environ.get("IMAGE_TTL_SECONDS", "600"))  # 10 minutes

IMAGE_FILE = CACHE_DIR / "image.jpg"
META_FILE = CACHE_DIR / "image-meta.json"
image_lock = threading.Lock()  # one request at a time decides whether to fetch

TODO_MAX_LENGTH = 140

# Hardcoded for now; storing todos comes in a later exercise.
TODOS = [
    "Learn JavaScript",
    "Learn React",
    "Build a project",
]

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
    </style>
  </head>
  <body>
    <h1>The project App</h1>
    <img src="/image" alt="Random image from Lorem Picsum, changes every 10 minutes">

    <form id="todo-form">
      <input id="todo-input" name="todo" type="text" maxlength="{max_length}" required
             placeholder="What needs to be done?" aria-label="New todo">
      <button type="submit">Send</button>
    </form>
    <div id="counter">0/{max_length}</div>

    <ul>
{todo_items}
    </ul>

    <p>DevOps with Kubernetes 2026</p>

    <script>
      // maxlength already stops typing past {max_length} characters; this only shows the count.
      const input = document.getElementById("todo-input");
      const counter = document.getElementById("counter");
      input.addEventListener("input", () => {{
        counter.textContent = input.value.length + "/{max_length}";
      }});
      // The button does not send anything yet.
      document.getElementById("todo-form").addEventListener("submit", (e) => e.preventDefault());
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Server started in port {PORT}", flush=True)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    todo_items = "\n".join(f"      <li>{html.escape(todo)}</li>" for todo in TODOS)
    return INDEX_HTML.format(max_length=TODO_MAX_LENGTH, todo_items=todo_items)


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
