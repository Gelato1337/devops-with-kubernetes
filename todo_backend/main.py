"""Todo backend: stores the todos of the project. GET /todos lists them, POST /todos adds one."""
import os
import sys
import threading

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel


def require_env(name: str) -> str:
    """All configuration comes from env variables (a ConfigMap in Kubernetes); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


PORT = int(require_env("PORT"))

todos: list[dict] = []  # in memory for now; a database comes later
todos_lock = threading.Lock()


class NewTodo(BaseModel):
    content: str


app = FastAPI()


@app.get("/todos")
def list_todos() -> list[dict]:
    with todos_lock:
        return list(todos)


@app.post("/todos", status_code=201)
def create_todo(todo: NewTodo) -> dict:
    with todos_lock:
        item = {"id": len(todos) + 1, "content": todo.content}
        todos.append(item)
    return item


if __name__ == "__main__":
    print(f"Server started in port {PORT}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=PORT)
