"""Run once: ask Wikipedia for a random article and add the todo "Read <URL>" to the todo backend.
Meant to be started by a Kubernetes CronJob; exits 0 on success, 1 on failure (so the Job can retry)."""
import http.client
import json
import os
import sys
import urllib.parse
import urllib.request


def require_env(name: str) -> str:
    """All configuration comes from env variables (a ConfigMap in Kubernetes); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


RANDOM_ARTICLE_URL = require_env("RANDOM_ARTICLE_URL")  # answers with a redirect to a random article
TODO_BACKEND_URL = require_env("TODO_BACKEND_URL")
TODO_MAX_LENGTH = int(require_env("TODO_MAX_LENGTH"))
USER_AGENT = require_env("USER_AGENT")  # Wikimedia asks automated clients for a descriptive User-Agent
MAX_TRIES = 5


def random_article_url() -> str:
    """Do NOT follow the redirect: the article's address is in the Location header of the answer."""
    url = urllib.parse.urlsplit(RANDOM_ARTICLE_URL)
    conn = http.client.HTTPSConnection(url.netloc, timeout=10)
    try:
        conn.request("GET", url.path + (f"?{url.query}" if url.query else ""), headers={"User-Agent": USER_AGENT})
        resp = conn.getresponse()
        location = resp.getheader("Location")
        if resp.status not in (301, 302, 303, 307, 308) or not location:
            raise RuntimeError(f"expected a redirect, got HTTP {resp.status}")
        return urllib.parse.urljoin(RANDOM_ARTICLE_URL, location)  # in case the Location is relative
    finally:
        conn.close()


def create_todo(content: str) -> dict:
    req = urllib.request.Request(
        f"{TODO_BACKEND_URL}/todos",
        data=json.dumps({"content": content}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def main() -> int:
    for _ in range(MAX_TRIES):
        article = random_article_url()
        content = f"Read {article}"
        if len(content) <= TODO_MAX_LENGTH:
            break
        print(f"Too long for a todo ({len(content)} characters), trying another article: {article}", flush=True)
    else:
        print(f"No article with a short enough URL in {MAX_TRIES} tries", flush=True)
        return 1
    todo = create_todo(content)
    print(f"Created todo {todo['id']}: {todo['content']}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError) as err:
        print(f"Failed: {err}", flush=True)
        sys.exit(1)
