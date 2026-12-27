"""PostgreSQL: a connection pool, the schema, and the audit log."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

_MIGRATE, _AUDIT = 0x52440001, 0x52440002  # advisory lock numbers


def pool(url: str, size: int = 10) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=size, kwargs={"row_factory": dict_row}, open=True)


def migrate(url: str) -> None:
    """Safe to run from several copies starting at once: they take turns."""
    with psycopg.connect(url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_MIGRATE,))
        conn.execute(Path(__file__).with_name("schema.sql").read_text())


def _line_hash(id_: int, at: datetime, who: str, what: str, detail: dict, previous: str) -> str:
    line = json.dumps([id_, at.astimezone(UTC).isoformat(), who, what, detail, previous], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(line.encode()).hexdigest()


def record(conn: psycopg.Connection, who: str, what: str, **detail: Any) -> None:
    """Add a line to the audit log, in the caller's transaction: no change without its line, and no line without its change."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_AUDIT,))
    last = conn.execute("SELECT id, hash FROM audit ORDER BY id DESC LIMIT 1").fetchone() or {"id": 0, "hash": "start"}
    detail = json.loads(json.dumps(detail, default=str))
    at = datetime.now(UTC)
    conn.execute("INSERT INTO audit VALUES (%s, %s, %s, %s, %s, %s, %s)",
                 (last["id"] + 1, at, who, what, Jsonb(detail), last["hash"],
                  _line_hash(last["id"] + 1, at, who, what, detail, last["hash"])))


def check_audit(conn: psycopg.Connection) -> tuple[int, int | None]:
    """(lines checked, first broken line or None)"""
    previous, expected = "start", 1
    for row in conn.execute("SELECT * FROM audit ORDER BY id"):
        good = row["id"] == expected and row["previous"] == previous and row["hash"] == _line_hash(
            row["id"], row["at"], row["who"], row["what"], row["detail"], row["previous"])
        if not good:
            return expected - 1, expected
        previous, expected = row["hash"], expected + 1
    return expected - 1, None
