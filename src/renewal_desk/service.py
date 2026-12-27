"""What people can do in Renewal Desk. Every rule about who may do what, and when, is in this file.

Two ideas run through it:
- A change only counts if the thing is still in the state the person saw. The check is part of the
  UPDATE, so two people clicking at once can't both win.
- A message to the outside world is saved in the same transaction as the decision behind it, and
  sent later by the worker with a key that makes repeats harmless.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from renewal_desk import register as registers
from renewal_desk.db import record
from renewal_desk.letters import letter, nice_name
from renewal_desk.reader import Reading

REMIND_DAYS = (30, 14, 7, 1)
LISTED = "id, slug, title, status, why_review, version, department, owner, yearly_value, reading, confirmed"  # all but the text
SPOT_CHECK = 10  # one in ten contracts without a renewal goes to a person anyway


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Forbidden(Exception):
    pass


@dataclass(frozen=True)
class User:
    name: str
    role: str  # "reader", "reviewer" or "approver"

    def must_be(self, *roles: str) -> None:
        if self.role not in roles:
            raise Forbidden(f"this needs a {' or '.join(roles)}")


class Desk:
    def __init__(self, pool: ConnectionPool, read: Callable[[str, str], Reading], today: Callable[[], date] = date.today):
        self.pool, self.read, self.today = pool, read, today

    # Contracts come in

    def add(self, slug: str, title: str, body: str, who: str = "import") -> int | None:
        """Read a contract and file it. None if this exact text is already here."""
        body_hash = hashlib.sha256(body.encode()).hexdigest()
        reading = self.read(body, title)
        spot = int(body_hash[:8], 16) % SPOT_CHECK == 0
        why = "renewal" if reading.renews in ("automatic", "unclear") else "spot check" if spot else None
        with self.pool.connection() as conn:
            row = conn.execute(
                """INSERT INTO contracts (slug, title, body, body_hash, status, why_review, reading)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (slug) DO NOTHING RETURNING id""",
                (slug, title, body, body_hash, "to review" if why else "no automatic renewal", why, Jsonb(reading.to_json()))).fetchone()
            if row:
                record(conn, who, "contract read", contract=row["id"], text=body_hash[:16], reader=reading.reader, renews=reading.renews)
        return row and row["id"]

    def import_register(self, user: User, text: str) -> dict:
        user.must_be("reviewer", "approver")
        rows = registers.parse(text)
        with self.pool.connection() as conn:
            titles = {r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM contracts")}
            matched, unsure = registers.match(rows, titles)
            for id_, row in matched.items():
                conn.execute("UPDATE contracts SET department = %s, owner = %s, yearly_value = %s WHERE id = %s",
                             (row.department, row.owner, row.value, id_))
            record(conn, user.name, "register imported", rows=len(rows), matched=len(matched), unsure=len(unsure))
        return {"rows": len(rows), "matched": len(matched), "unsure": [vars(r) for r in unsure]}

    # People look at them

    def _view(self, row: dict, full: bool = False) -> dict:
        reading = Reading.from_json(row["confirmed"] or row["reading"])
        deadline = reading.deadline(self.today())
        view = {k: row[k] for k in ("id", "slug", "title", "status", "why_review", "version", "department", "owner")}
        view |= {"name": nice_name(row["title"]), "yearly_value": float(row["yearly_value"]) if row["yearly_value"] is not None else None,
                 "reading": reading.to_json(), "clear": reading.clear, "confirmed": row["confirmed"] is not None,
                 "deadline": deadline and {"notice_by": deadline.notice_by, "term_ends": deadline.term_ends,
                                           "days_left": (deadline.notice_by - self.today()).days, "steps": deadline.steps}}
        return view | ({"body": row["body"], "as_read": row["reading"]} if full else {})

    def contracts(self) -> list[dict]:
        """Everything, soonest deadline first."""
        with self.pool.connection() as conn:
            views = [self._view(r) for r in conn.execute(f"SELECT {LISTED} FROM contracts")]
        return sorted(views, key=lambda v: (v["deadline"]["notice_by"] if v["deadline"] else date.max, v["id"]))

    def contract(self, id_: int) -> dict:
        with self.pool.connection() as conn:
            row = conn.execute("SELECT * FROM contracts WHERE id = %s", (id_,)).fetchone()
            if row is None:
                raise NotFound(f"no contract {id_}")
            history = conn.execute("SELECT id, at, who, what, detail FROM audit WHERE detail @> %s ORDER BY id", (Jsonb({"contract": id_}),)).fetchall()
            decisions = conn.execute("SELECT * FROM decisions WHERE contract_id = %s ORDER BY id DESC", (id_,)).fetchall()
        return self._view(row, full=True) | {"history": history, "decisions": decisions}

    def confirm(self, user: User, id_: int, version: int, values: dict[str, Any]) -> dict:
        """A person confirms or corrects a reading. `version` is the one they were looking at."""
        user.must_be("reviewer", "approver")
        current = self.contract(id_)
        before = Reading.from_json(current["as_read"])
        after = replace(Reading.from_json(before.to_json() | values), doubts=(), reader="person")
        if after.renews not in ("automatic", "by choice", "not found"):
            raise Conflict("say whether it renews automatically, by choice or not at all")
        if after.renews == "automatic" and after.every and after.deadline(self.today()) is None and after.times is None:
            raise Conflict("a deadline can't be worked out from these values")
        changed = [k for k in ("renews", "every", "times", "notice", "first_term", "first_end", "start") if getattr(before, k) != getattr(after, k)]
        with self.pool.connection() as conn:
            row = conn.execute(
                """UPDATE contracts SET confirmed = %s, status = %s, version = version + 1
                   WHERE id = %s AND version = %s RETURNING id""",
                (Jsonb(after.to_json()), "confirmed" if after.renews == "automatic" else "no automatic renewal", id_, version)).fetchone()
            if row is None:
                raise Conflict("somebody changed this contract after you opened it; look again")
            record(conn, user.name, "reading confirmed", contract=id_, corrected=changed)
        return self.contract(id_)

    # Decisions need two people

    def propose(self, user: User, id_: int, kind: str) -> dict:
        user.must_be("reviewer", "approver")
        c = self.contract(id_)
        if c["status"] != "confirmed" or not c["deadline"]:
            raise Conflict("confirm the reading first")
        reading = Reading.from_json(c["reading"])
        text = letter(c["title"], reading, reading.deadline(self.today())) if kind == "send notice" else None
        notice_by = c["deadline"]["notice_by"]
        seen = hashlib.sha256(json.dumps([id_, kind, notice_by.isoformat(), text, c["version"]]).encode()).hexdigest()[:16]
        with self.pool.connection() as conn:
            row = conn.execute(
                """INSERT INTO decisions (contract_id, contract_version, kind, notice_by, letter, hash, requested_by) VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (contract_id, notice_by) WHERE status <> 'refused' DO NOTHING RETURNING *""",
                (id_, c["version"], kind, notice_by, text, seen, user.name)).fetchone()
            if row is None:
                raise Conflict("there is already a decision for this deadline")
            record(conn, user.name, "decision proposed", contract=id_, decision=row["id"], kind=kind, notice_by=notice_by)
        return row

    def decide(self, user: User, decision_id: int, approve: bool, seen_hash: str, reason: str = "") -> dict:
        """The second person. Approving a notice queues exactly one letter."""
        user.must_be("approver")
        with self.pool.connection() as conn:
            row = conn.execute(
                """UPDATE decisions d SET status = %s, decided_by = %s, decided_at = now(), reason = %s FROM contracts c
                   WHERE d.id = %s AND d.status = 'waiting' AND d.hash = %s AND d.requested_by <> %s AND c.id = d.contract_id
                     AND (c.version = d.contract_version OR NOT %s)
                   RETURNING d.*, c.title, c.owner, c.department""",
                ("approved" if approve else "refused", user.name, reason, decision_id, seen_hash, user.name, approve)).fetchone()
            if row is None:
                self._why_not(conn, user, decision_id, seen_hash)
            record(conn, user.name, "decision approved" if approve else "decision refused", contract=row["contract_id"], decision=decision_id, reason=reason)
            if approve and row["kind"] == "send notice":
                self._queue(conn, f"notice-{decision_id}", to="legal", subject=f"Notice of non-renewal: {row['title']}", body=row["letter"])
        return row

    def _why_not(self, conn, user: User, decision_id: int, seen_hash: str) -> None:
        now = conn.execute("SELECT * FROM decisions WHERE id = %s", (decision_id,)).fetchone()
        if now is None:
            raise NotFound(f"no decision {decision_id}")
        if now["status"] != "waiting":
            raise Conflict(f"{now['decided_by']} already {now['status']} this")
        if now["requested_by"] == user.name:
            raise Forbidden("a second person has to approve your own proposal")
        raise Conflict("the contract's reading changed after this was proposed; refuse it and propose again")

    def decisions(self) -> list[dict]:
        with self.pool.connection() as conn:
            rows = conn.execute("""SELECT d.*, c.title, c.owner, c.department, o.sent_at, o.attempts, o.last_error
                                   FROM decisions d JOIN contracts c ON c.id = d.contract_id LEFT JOIN outbox o ON o.key = 'notice-' || d.id
                                   ORDER BY d.status = 'waiting' DESC, d.notice_by, d.id""").fetchall()
        return [r | {"name": nice_name(r["title"])} for r in rows]

    # Reminders and numbers

    def _queue(self, conn, key: str, **message: str) -> bool:
        return conn.execute("INSERT INTO outbox (key, message) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING key", (key, Jsonb(message))).fetchone() is not None

    def remind(self) -> int:
        """Run once a day, or as often as you like: each reminder is only ever queued once."""
        queued = 0
        with self.pool.connection() as conn:
            decided = {(r["contract_id"], r["notice_by"]) for r in conn.execute("SELECT contract_id, notice_by FROM decisions WHERE status = 'approved'")}
            for row in conn.execute(f"SELECT {LISTED} FROM contracts WHERE status = 'confirmed'").fetchall():
                deadline = Reading.from_json(row["confirmed"]).deadline(self.today())
                if deadline is None or (row["id"], deadline.notice_by) in decided:
                    continue
                left = (deadline.notice_by - self.today()).days
                due = [d for d in REMIND_DAYS if left <= d]
                if due and self._queue(conn, f"reminder-{row['id']}-{deadline.notice_by}-{min(due)}", to=row["owner"] or "contracts team",
                                       subject=f"{left} days left to stop a renewal: {row['title']}", body=" ".join(deadline.steps)):
                    queued += 1
        return queued

    def quality(self) -> dict:
        """How often people agreed with what was read. This is the measure to watch before trusting it with more."""
        fields = ("renews", "every", "notice", "first_term", "start")
        with self.pool.connection() as conn:
            rows = conn.execute("""SELECT c.reading, c.confirmed, max(a.id) AS checked FROM contracts c
                                   JOIN audit a ON a.what = 'reading confirmed' AND (a.detail->>'contract')::bigint = c.id
                                   WHERE c.confirmed IS NOT NULL GROUP BY c.id ORDER BY checked""").fetchall()
        same = {f: sum(r["reading"].get(f) == r["confirmed"].get(f) for r in rows) for f in fields}
        clear = [r for r in rows if r["reading"]["renews"] == "automatic" and not r["reading"]["doubts"]]
        kept = [all(r["reading"].get(f) == r["confirmed"].get(f) for f in (*fields, "times", "first_end")) for r in clear]
        in_a_row = next((i for i, k in enumerate(reversed(kept)) if not k), len(kept))
        return {"reviewed": len(rows), "agreed": same, "clear": len(clear), "clear_and_untouched": sum(kept), "clear_in_a_row": in_a_row}

    def calendar(self) -> list[dict]:
        soon = self.today() + timedelta(days=366)
        return [c for c in self.contracts() if c["status"] == "confirmed" and c["deadline"] and c["deadline"]["notice_by"] <= soon]
