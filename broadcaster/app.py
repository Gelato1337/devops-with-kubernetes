"""Broadcaster: subscribes to the todo events that the todo backend publishes in NATS and sends each one on to a chat
service (Discord, Telegram or a generic webhook), or only logs it.

The subscription uses a NATS *queue group*: every message of the subject goes to exactly one member of the group, so
the broadcaster can be scaled to many replicas without sending a message twice."""
import asyncio
import json
import os
import signal
import sys
import urllib.error
import urllib.request

import nats


def require_env(name: str) -> str:
    """All configuration comes from env variables (ConfigMap / Secret); there are no defaults in the code."""
    value = os.environ.get(name)
    if not value:
        sys.exit(f"Missing required environment variable {name}")
    return value


NATS_URL = require_env("NATS_URL")
NATS_SUBJECT = require_env("NATS_SUBJECT")  # one subject per environment, e.g. todos.production
NATS_QUEUE = require_env("NATS_QUEUE")  # the queue group: all replicas share it
MODE = require_env("BROADCAST_MODE")  # discord | telegram | generic | log
MODES = ("discord", "telegram", "generic", "log")
if MODE not in MODES:
    sys.exit(f"BROADCAST_MODE must be one of {', '.join(MODES)}, not {MODE!r}")
# The webhook URL is a secret (whoever has it can post to the channel): it comes from a Secret, and is never logged.
WEBHOOK_URL = require_env("WEBHOOK_URL") if MODE != "log" else ""
TELEGRAM_CHAT_ID = require_env("TELEGRAM_CHAT_ID") if MODE == "telegram" else ""
POD = os.environ.get("HOSTNAME", "?")  # which replica handled a message, for the logs


def text_for(event: dict) -> str:
    todo = event.get("todo", {})
    content = todo.get("content", "?")
    if event.get("event") == "created":
        return f"A todo was created: {content}"
    if event.get("event") == "updated":
        state = "done" if todo.get("done") else "not done"
        return f"A todo was marked as {state}: {content}"
    return f"Todo event {event.get('event')!r}: {content}"


def payload_for(text: str) -> dict:
    if MODE == "discord":  # Discord webhook: https://discord.com/developers/docs/resources/webhook#execute-webhook
        return {"username": "broadcaster", "content": text[:2000]}
    if MODE == "telegram":  # Bot API sendMessage; WEBHOOK_URL = https://api.telegram.org/bot<token>/sendMessage
        return {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    return {"user": "bot", "message": text}  # the course's "Generic" format


def post(text: str) -> int:
    body = json.dumps(payload_for(text)).encode()
    req = urllib.request.Request(WEBHOOK_URL, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "dwk-broadcaster/1.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status


async def handle(msg) -> None:
    try:
        event = json.loads(msg.data)
    except ValueError:
        print(f"[{POD}] ignored a message that is not JSON on {msg.subject}", flush=True)
        return
    text = text_for(event)
    if MODE == "log":
        print(f"[{POD}] would broadcast (log mode): {text}", flush=True)
        return
    try:
        status = await asyncio.to_thread(post, text)  # urllib blocks: run it outside the event loop
        print(f"[{POD}] sent to {MODE} (HTTP {status}): {text}", flush=True)
    except urllib.error.HTTPError as err:
        print(f"[{POD}] {MODE} refused the message (HTTP {err.code}): {text}", flush=True)
    except OSError as err:
        print(f"[{POD}] could not send to {MODE}: {err}: {text}", flush=True)


async def main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    while True:  # wait for NATS at startup; after the first connection nats-py reconnects by itself
        try:
            nc = await nats.connect(NATS_URL, name=f"broadcaster-{POD}", max_reconnect_attempts=-1,
                                    connect_timeout=3)
            break
        except Exception as err:  # noqa: BLE001  (nats-py raises several kinds of errors here)
            print(f"NATS not reachable at {NATS_URL}, retrying in 3 s: {err}", flush=True)
            await asyncio.sleep(3)

    await nc.subscribe(NATS_SUBJECT, queue=NATS_QUEUE, cb=handle)
    print(f"[{POD}] listening on {NATS_SUBJECT} (queue group {NATS_QUEUE}), mode {MODE}", flush=True)
    await stop.wait()
    await nc.drain()  # finish the messages already received, then close


if __name__ == "__main__":
    asyncio.run(main())
