"""The HTTP API and the web app. All the rules live in service.py; this file only translates."""
import io
import json
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict

from renewal_desk.config import Settings
from renewal_desk.db import check_audit
from renewal_desk.letters import calendar_file
from renewal_desk.service import Conflict, Desk, Forbidden, NotFound, User

log = logging.getLogger("renewal_desk.api")
LARGEST_UPLOAD = 10_000_000


class Login(BaseModel):
    name: str
    password: str


class Length(BaseModel):
    count: int
    unit: Literal["day", "month"]


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    renews: Literal["automatic", "by choice", "not found"]
    every: Length | None = None
    times: int | None = None
    notice: Length | None = None
    first_term: Length | None = None
    first_end: str | None = None
    start: str | None = None


class Propose(BaseModel):
    kind: Literal["send notice", "let it renew"]


class Decide(BaseModel):
    approve: bool
    hash: str
    reason: str = ""


def create_app(desk: Desk, settings: Settings) -> FastAPI:
    app = FastAPI(title="Renewal Desk", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(GZipMiddleware, minimum_size=2000)
    registry = CollectorRegistry()
    calls = Counter("renewal_desk_requests_total", "HTTP requests", ["method", "route", "code"], registry=registry)
    seconds = Histogram("renewal_desk_request_seconds", "Time to answer", ["route"], registry=registry)
    gauges = {name: Gauge(f"renewal_desk_{name}", text, registry=registry) for name, text in {
        "contracts_to_review": "Contracts waiting for a person", "unreviewed_due_30_days": "Unreviewed contracts whose deadline is within 30 days",
        "undecided_due_14_days": "Confirmed contracts with a deadline within 14 days and no approved decision", "messages_waiting": "Messages not sent yet",
        "oldest_message_seconds": "Age of the oldest unsent message"}.items()}

    def user(authorization: Annotated[str, Header()] = "") -> User:
        try:
            claims = jwt.decode(authorization.removeprefix("Bearer "), settings.secret, algorithms=["HS256"], options={"require": ["exp"]})
        except jwt.PyJWTError:
            raise HTTPException(401, "sign in first") from None
        return User(claims["sub"], claims["role"])

    Someone = Annotated[User, Depends(user)]

    for error, code in ((NotFound, 404), (Conflict, 409), (Forbidden, 403), (ValueError, 422)):
        app.add_exception_handler(error, lambda request, e, code=code: JSONResponse({"detail": str(e)}, code))

    @app.middleware("http")
    async def watch(request: Request, call_next):
        started, request_id = time.perf_counter(), request.headers.get("X-Request-ID") or secrets.token_hex(8)
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "other")
        took = time.perf_counter() - started
        calls.labels(request.method, route, response.status_code).inc()
        seconds.labels(route).observe(took)
        if route.startswith("/api"):  # who asked for what, never what the contract says
            log.info(json.dumps({"request": request_id, "method": request.method, "route": route, "code": response.status_code, "ms": round(took * 1000)}))
        response.headers.update({"X-Request-ID": request_id, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"})
        return response

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True}  # says nothing about the database, so a database outage doesn't restart every copy

    @app.get("/readyz")
    def readyz() -> dict:
        try:
            with desk.pool.connection(timeout=2) as conn:
                conn.execute("SELECT 1 FROM contracts LIMIT 1")
        except Exception:  # noqa: BLE001
            raise HTTPException(503, "the database isn't reachable") from None
        return {"ok": True}

    @app.get("/metrics")
    def metrics() -> Response:
        contracts = desk.contracts()
        approved = {(d["contract_id"], d["notice_by"]) for d in desk.decisions() if d["status"] == "approved"}
        due = lambda c, days: c["deadline"] and c["deadline"]["days_left"] <= days  # noqa: E731
        gauges["contracts_to_review"].set(sum(c["status"] == "to review" for c in contracts))
        gauges["unreviewed_due_30_days"].set(sum(c["status"] == "to review" and bool(due(c, 30)) for c in contracts))
        gauges["undecided_due_14_days"].set(sum(c["status"] == "confirmed" and bool(due(c, 14)) and (c["id"], c["deadline"]["notice_by"]) not in approved for c in contracts))
        with desk.pool.connection() as conn:
            row = conn.execute("SELECT count(*) AS n, coalesce(extract(epoch FROM now() - min(created_at)), 0) AS age FROM outbox WHERE sent_at IS NULL").fetchone()
        gauges["messages_waiting"].set(row["n"])
        gauges["oldest_message_seconds"].set(float(row["age"]))
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.post("/api/login")
    def login(body: Login) -> dict:
        role = settings.check_password(body.name, body.password)
        if role is None:
            time.sleep(0.3)
            raise HTTPException(401, "wrong name or password")
        token = jwt.encode({"sub": body.name, "role": role, "exp": datetime.now(UTC) + timedelta(hours=8)}, settings.secret, algorithm="HS256")
        return {"token": token, "name": body.name, "role": role}

    @app.get("/api/contracts")
    def contracts(who: Someone) -> list[dict]:
        return desk.contracts()

    @app.get("/api/contracts/{id_}")
    def contract(id_: int, who: Someone) -> dict:
        return desk.contract(id_)

    @app.post("/api/contracts", status_code=201)
    async def upload(file: UploadFile, who: Someone) -> dict:
        who.must_be("reviewer", "approver")
        data = await file.read(LARGEST_UPLOAD + 1)
        if len(data) > LARGEST_UPLOAD:
            raise HTTPException(413, "the file is larger than 10 MB")
        name = Path(file.filename or "contract").name
        text = _text(name, data)
        id_ = desk.add(f"{Path(name).stem.lower().replace(' ', '-')[:60]}-{secrets.token_hex(3)}", Path(name).stem, text, who.name)
        return desk.contract(id_)

    @app.post("/api/contracts/{id_}/confirm")
    def confirm(id_: int, body: Confirm, who: Someone) -> dict:
        values: dict[str, Any] = body.model_dump()
        return desk.confirm(who, id_, values.pop("version"), values)

    @app.post("/api/contracts/{id_}/decisions", status_code=201)
    def propose(id_: int, body: Propose, who: Someone) -> dict:
        return desk.propose(who, id_, body.kind)

    @app.get("/api/decisions")
    def decisions(who: Someone) -> list[dict]:
        return desk.decisions()

    @app.post("/api/decisions/{id_}")
    def decide(id_: int, body: Decide, who: Someone) -> dict:
        return desk.decide(who, id_, body.approve, body.hash, body.reason)

    @app.post("/api/register")
    async def register(file: UploadFile, who: Someone) -> dict:
        return desk.import_register(who, (await file.read(LARGEST_UPLOAD)).decode("utf-8", "replace"))

    @app.get("/api/quality")
    def quality(who: Someone) -> dict:
        return desk.quality()

    @app.get("/api/audit")
    def audit(who: Someone) -> dict:
        with desk.pool.connection() as conn:
            checked, broken = check_audit(conn)
            lines = conn.execute("SELECT id, at, who, what, detail FROM audit ORDER BY id DESC LIMIT 200").fetchall()
        return {"checked": checked, "broken_at": broken, "lines": lines}

    @app.get("/api/calendar.ics")
    def calendar(who: Someone) -> Response:
        return Response(calendar_file(desk.calendar(), desk.today()), media_type="text/calendar")

    web = Path(settings.web)
    if (web / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(404)
            return FileResponse(web / "index.html")

    return app


def _text(name: str, data: bytes) -> str:
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        try:
            text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)
        except PyPdfError:
            raise HTTPException(422, "this PDF can't be opened") from None
        if len(text.strip()) < 200:
            raise HTTPException(422, "this PDF has no text in it; it is probably a scan and needs OCR first")
        return text.replace("\x00", "")
    try:
        return data.decode("utf-8").replace("\x00", "")
    except UnicodeDecodeError:
        raise HTTPException(422, "send a PDF or a plain text file") from None
