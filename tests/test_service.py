"""The rules about who may do what, on a real PostgreSQL, including people acting at the same moment."""
import io
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import psycopg
import pytest
from conftest import ORDINARY, ana, ben, cho, confirmed
from fastapi.testclient import TestClient

from renewal_desk.api import create_app
from renewal_desk.config import Settings
from renewal_desk.db import check_audit
from renewal_desk.service import Conflict, Desk, Forbidden, User
from renewal_desk.worker import send_due


def together(calls):
    """Start every call at the same moment. Returns results and errors."""
    gate = threading.Barrier(len(calls))

    def run(call):
        gate.wait()
        try:
            return call()
        except (Conflict, Forbidden) as error:
            return error
    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def count(desk, table):
    with desk.pool.connection() as conn:
        return conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def test_from_contract_to_letter(desk):
    c = confirmed(desk)
    assert c["status"] == "confirmed" and c["deadline"]["notice_by"].isoformat() == "2027-12-31"
    d = desk.propose(ana, c["id"], "send notice")
    assert "sixty (60) days prior" in d["letter"] and "31 December 2027" in d["letter"]
    assert desk.decide(ben, d["id"], True, d["hash"])["status"] == "approved"
    sent = []
    assert send_due(desk.pool, "x", lambda url, key, message: sent.append((key, message["to"]))) == (1, 0)
    assert sent == [(f"notice-{d['id']}", "legal")] and send_due(desk.pool, "x", None) == (0, 0)


def test_importing_the_same_contract_twice_adds_it_once(desk):
    assert desk.add("a", "A", ORDINARY) and desk.add("a", "A", ORDINARY) is None and count(desk, "contracts") == 1


def test_who_may_do_what(desk):
    c = confirmed(desk)
    with pytest.raises(Forbidden):
        desk.confirm(cho, c["id"], c["version"], {})
    d = desk.propose(ben, c["id"], "send notice")
    for person in (ana, cho):
        with pytest.raises(Forbidden):
            desk.decide(person, d["id"], True, d["hash"])
    with pytest.raises(Forbidden, match="second person"):
        desk.decide(ben, d["id"], True, d["hash"])
    with desk.pool.connection() as conn, pytest.raises(psycopg.errors.CheckViolation):  # the database says no as well
        conn.execute("UPDATE decisions SET status = 'approved', decided_by = 'ben'")


def test_two_people_confirming_the_same_screen(desk):
    id_ = desk.add("a", "A", ORDINARY)
    results = together([lambda n=n: desk.confirm(User(f"r{n}", "reviewer"), id_, 1, {"renews": "automatic"}) for n in range(6)])
    assert sum(isinstance(r, dict) for r in results) == 1 and desk.contract(id_)["version"] == 2


def test_many_people_approving_at_once_send_one_letter(desk):
    c = confirmed(desk)
    d = desk.propose(ana, c["id"], "send notice")
    results = together([lambda n=n: desk.decide(User(f"a{n}", "approver"), d["id"], True, d["hash"]) for n in range(8)])
    assert sum(isinstance(r, dict) for r in results) == 1 and count(desk, "outbox") == 1
    assert all(isinstance(r, dict | Conflict) for r in results)  # the other seven are told, not ignored


def test_one_open_decision_per_deadline(desk):
    c = confirmed(desk)
    results = together([lambda n=n: desk.propose(User(f"r{n}", "reviewer"), c["id"], "send notice") for n in range(5)])
    assert sum(isinstance(r, dict) for r in results) == 1
    d = next(r for r in results if isinstance(r, dict))
    desk.decide(ben, d["id"], False, d["hash"], "price is fine")
    assert desk.propose(ana, c["id"], "let it renew")["letter"] is None  # a refusal frees the deadline again


def test_a_letter_based_on_an_old_reading_cannot_go_out(desk):
    c = confirmed(desk)
    d = desk.propose(ana, c["id"], "send notice")
    desk.confirm(ana, c["id"], c["version"], {"renews": "automatic", "notice": {"count": 90, "unit": "day"}})
    with pytest.raises(Conflict, match="changed after"):
        desk.decide(ben, d["id"], True, d["hash"])
    assert count(desk, "outbox") == 0 and desk.decide(ben, d["id"], False, d["hash"])["status"] == "refused"


def test_reminders_are_queued_once_each(desk):
    c = confirmed(desk)
    soon = Desk(desk.pool, desk.read, lambda: c["deadline"]["notice_by"] - timedelta(days=20))
    later = Desk(desk.pool, desk.read, lambda: c["deadline"]["notice_by"] - timedelta(days=6))
    assert desk.remind() == 0
    assert sum(together([soon.remind for _ in range(4)])) == 1 and soon.remind() == 0
    assert later.remind() == 1
    d = later.propose(ana, c["id"], "let it renew")
    later.decide(ben, d["id"], True, d["hash"])
    assert Desk(desk.pool, desk.read, lambda: c["deadline"]["notice_by"]).remind() == 0  # decided: nothing left to chase


def test_the_mail_gateway_being_down(desk):
    c = confirmed(desk)
    d = desk.propose(ana, c["id"], "send notice")
    desk.decide(ben, d["id"], True, d["hash"])

    def down(url, key, message):
        raise OSError("connection refused")
    assert send_due(desk.pool, "x", down) == (0, 1) and send_due(desk.pool, "x", down) == (0, 0)  # waits before trying again
    assert "connection refused" in desk.decisions()[0]["last_error"]
    with desk.pool.connection() as conn:
        conn.execute("UPDATE outbox SET next_try = now()")
    keys = []
    results = together([lambda: send_due(desk.pool, "x", lambda url, key, message: keys.append(key)) for _ in range(4)])
    assert sum(sent for sent, _ in results) == 1 and keys == [f"notice-{d['id']}"]


def test_the_worker_dying_right_after_sending(desk):
    c = confirmed(desk)
    d = desk.propose(ana, c["id"], "send notice")
    desk.decide(ben, d["id"], True, d["hash"])
    arrived, kept = [], set()

    def gateway(url, key, message):
        arrived.append(key)
        kept.add(key)  # what the gateway does with a repeat

    def send_and_die(url, key, message):
        gateway(url, key, message)
        raise KeyboardInterrupt  # the process is gone before it can note that the letter went out

    with pytest.raises(KeyboardInterrupt):
        send_due(desk.pool, "x", send_and_die)
    assert send_due(desk.pool, "x", gateway) == (1, 0)
    assert len(arrived) == 2 and len(kept) == 1  # sent twice with one key, so one letter


def test_the_audit_log_shows_tampering(desk):
    confirmed(desk)
    with desk.pool.connection() as conn:
        assert check_audit(conn) == (2, None)
        with pytest.raises(psycopg.errors.RaiseException), conn.transaction():
            conn.execute("DELETE FROM audit")
    with desk.pool.connection() as conn, conn.transaction(force_rollback=True):  # someone with full rights gets around the trigger
        conn.execute("ALTER TABLE audit DISABLE TRIGGER audit_is_append_only")
        conn.execute("UPDATE audit SET who = 'nobody' WHERE id = 1")
        assert check_audit(conn) == (0, 1)


def test_quality_counts_corrections(desk):
    confirmed(desk, "a")
    id_ = desk.add("b", "B", ORDINARY + " ")
    desk.confirm(ana, id_, 1, {"notice": {"count": 90, "unit": "day"}})
    q = desk.quality()
    assert (q["reviewed"], q["agreed"]["notice"], q["clear"], q["clear_and_untouched"], q["clear_in_a_row"]) == (2, 1, 2, 1, 0)
    confirmed(desk, "c")
    assert desk.quality()["clear_in_a_row"] == 1  # the count starts again after a correction


# Over HTTP


@pytest.fixture()
def http(desk):
    settings = Settings(secret="s" * 40, users="ana:reviewer:pw1,ben:approver:pw2,cho:reader:pw3")
    client = TestClient(create_app(desk, settings))
    client.sign_in = lambda name, pw: {"Authorization": "Bearer " + client.post("/api/login", json={"name": name, "password": pw}).json()["token"]}
    return client


def test_the_whole_flow_over_http(http, desk):
    a, b = http.sign_in("ana", "pw1"), http.sign_in("ben", "pw2")
    new = http.post("/api/contracts", files={"file": ("Alder.txt", ORDINARY)}, headers=a)
    assert new.status_code == 201 and new.json()["clear"]
    c = new.json()
    body = {"version": c["version"]} | {k: c["reading"][k] for k in ("renews", "every", "times", "notice", "first_term", "first_end", "start")}
    assert http.post(f"/api/contracts/{c['id']}/confirm", json=body, headers=a).json()["status"] == "confirmed"
    assert http.post(f"/api/contracts/{c['id']}/confirm", json=body, headers=a).status_code == 409
    d = http.post(f"/api/contracts/{c['id']}/decisions", json={"kind": "send notice"}, headers=a).json()
    assert http.post(f"/api/decisions/{d['id']}", json={"approve": True, "hash": d["hash"]}, headers=a).status_code == 403
    assert http.post(f"/api/decisions/{d['id']}", json={"approve": True, "hash": d["hash"]}, headers=b).status_code == 200
    ics = http.get("/api/calendar.ics", headers=a).text
    assert "DTSTART;VALUE=DATE:20271231" in ics and all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    assert "renewal_desk_messages_waiting 1.0" in http.get("/metrics").text and http.get("/readyz").status_code == 200


def test_the_door_is_closed(http):
    assert http.get("/api/contracts").status_code == 401
    assert http.get("/api/contracts", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert http.post("/api/login", json={"name": "ana", "password": "pw2"}).status_code == 401
    cho_ = http.sign_in("cho", "pw3")
    assert http.post("/api/contracts", files={"file": ("a.txt", ORDINARY)}, headers=cho_).status_code == 403
    page = http.get("/healthz")
    assert page.headers["X-Frame-Options"] == "DENY" and "default-src 'self'" in page.headers["Content-Security-Policy"]


def test_uploads_that_cannot_be_read(http):
    a = http.sign_in("ana", "pw1")
    from pypdf import PdfWriter
    blank = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.write(blank)
    for name, data, words in (("scan.pdf", blank.getvalue(), "OCR"), ("broken.pdf", b"%PDF-1.7 nope", "PDF"), ("photo.jpg", b"\xff\xd8\xff\xe0", "PDF or a plain text")):
        r = http.post("/api/contracts", files={"file": (name, data)}, headers=a)
        assert r.status_code == 422 and words in r.json()["detail"]
