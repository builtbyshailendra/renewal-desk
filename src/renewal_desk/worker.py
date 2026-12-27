"""Sends queued messages to the customer's mail gateway.

A message can go out twice if the worker dies between sending it and writing that down. The gateway
gets the same Idempotency-Key both times, so it can drop the repeat.
"""
from __future__ import annotations

import json
import logging
import urllib.request

from psycopg_pool import ConnectionPool

log = logging.getLogger("renewal_desk.worker")


def post(url: str, key: str, message: dict) -> None:
    request = urllib.request.Request(url, json.dumps(message).encode(), {"Content-Type": "application/json", "Idempotency-Key": key})
    with urllib.request.urlopen(request, timeout=10) as response:
        response.read()


def send_due(pool: ConnectionPool, url: str, send=post, limit: int = 50) -> tuple[int, int]:
    """(sent, failed). Several workers can run at once; each message is held by one of them."""
    sent = failed = 0
    for _ in range(limit):
        with pool.connection() as conn:
            row = conn.execute("""SELECT key, message, attempts FROM outbox WHERE sent_at IS NULL AND next_try <= now()
                                  ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if row is None:
                break
            try:
                send(url, row["key"], row["message"])
            except Exception as error:  # noqa: BLE001  any failure means: try again later
                wait = min(2 ** row["attempts"] * 30, 3600)
                conn.execute("UPDATE outbox SET attempts = attempts + 1, last_error = %s, next_try = now() + make_interval(secs => %s) WHERE key = %s",
                             (f"{type(error).__name__}: {error}"[:300], wait, row["key"]))
                log.warning("message %s failed, next try in %s s", row["key"], wait)
                failed += 1
            else:
                conn.execute("UPDATE outbox SET attempts = attempts + 1, sent_at = now(), last_error = NULL WHERE key = %s", (row["key"],))
                sent += 1
    return sent, failed
