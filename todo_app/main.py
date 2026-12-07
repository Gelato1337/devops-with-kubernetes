"""Todo app (the course project)."""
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

INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <title>Todo app</title>
    <style>
      body { font-family: sans-serif; max-width: 640px; margin: 2rem auto; padding: 0 1rem; }
      img { width: 100%; height: auto; }
    </style>
  </head>
  <body>
    <h1>The project App</h1>
    <img src="/image" alt="Random image from Lorem Picsum, changes every 10 minutes">
    <p>DevOps with Kubernetes 2026</p>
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
    return INDEX_HTML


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
