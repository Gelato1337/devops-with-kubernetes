"""Todo backend: stores the todos of the project in Postgres. GET /todos lists them, POST /todos adds one."""
import os
import sys
import time

import psycopg
import uvicorn
from fastapi import FastAPI
from psycopg.rows import dict_row
from pydantic import BaseModel


def require_env(name: str) -> str:
    """All configuration comes from env variables (a ConfigMap in Kubernetes); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


PORT = int(require_env("PORT"))
# The database connection uses the standard libpq env variables, which psycopg reads by itself:
# PGHOST, PGPORT, PGUSER, PGDATABASE (ConfigMap) and PGPASSWORD (Secret).
for name in ("PGHOST", "PGPORT", "PGUSER", "PGDATABASE", "PGPASSWORD"):
    require_env(name)


def connect() -> psycopg.Connection:
    return psycopg.connect("", autocommit=True, connect_timeout=5, row_factory=dict_row)


def init_db() -> None:
    """Create the table if it is missing. Wait until the database accepts connections."""
    while True:
        try:
            with connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS todos (
                        id SERIAL PRIMARY KEY,
                        content TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )""")
            return
        except psycopg.OperationalError as err:
            print(f"Database not ready, retrying in 3 s: {err}".strip(), flush=True)
            time.sleep(3)


class NewTodo(BaseModel):
    content: str


app = FastAPI()


@app.get("/todos")
def list_todos() -> list[dict]:
    with connect() as conn:
        return conn.execute("SELECT id, content FROM todos ORDER BY id").fetchall()


@app.post("/todos", status_code=201)
def create_todo(todo: NewTodo) -> dict:
    with connect() as conn:
        # %s placeholders: psycopg sends the value separately, so a todo can never inject SQL
        return conn.execute("INSERT INTO todos (content) VALUES (%s) RETURNING id, content", (todo.content,)).fetchone()


if __name__ == "__main__":
    init_db()
    print(f"Server started in port {PORT}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=PORT)
