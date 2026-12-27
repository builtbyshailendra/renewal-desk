import os
from datetime import date

import psycopg
import pytest

from renewal_desk import db, reader
from renewal_desk.finder import Finder
from renewal_desk.service import Desk, User

SERVER = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")
TODAY = date(2027, 1, 4)

HEAD = """SERVICES AGREEMENT

This Services Agreement (the "Agreement") is made and entered into as of March 1, 2020 (the "Effective Date") by and between Alder Ltd and Birch Inc.

1. SERVICES. Birch shall provide the hosting services described in Schedule A, in a professional manner, for the fees set out in Schedule B.

"""
TAIL = """

9. GOVERNING LAW. This Agreement is governed by the laws of the State of New York, without regard to its conflict of law rules.
"""


def contract(term: str, renewal: str, head: str = HEAD) -> str:
    return f"{head}2. TERM. {term}\n\n3. RENEWAL. {renewal}{TAIL}"


ORDINARY = contract("The initial term of this Agreement shall commence on the Effective Date and continue for a period of three (3) years.",
                    "This Agreement shall automatically renew for successive one (1) year terms unless either party gives the other "
                    "written notice of non-renewal at least sixty (60) days prior to the end of the then-current term.")


@pytest.fixture(scope="session")
def finder():
    return Finder.load()


@pytest.fixture(scope="session")
def database():
    name = "renewal_desk_test"
    try:
        conn = psycopg.connect(SERVER, autocommit=True, connect_timeout=2)
    except psycopg.OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip("needs PostgreSQL: set TEST_DATABASE_URL")
    with conn:
        conn.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {name}")
    url = SERVER.rsplit("/", 1)[0] + f"/{name}"
    db.migrate(url)
    pool = db.pool(url, 12)
    yield url, pool
    pool.close()


@pytest.fixture()
def desk(database, finder):
    _, pool = database
    with pool.connection() as conn:
        conn.execute("TRUNCATE contracts, decisions, outbox, audit RESTART IDENTITY CASCADE")
    return Desk(pool, lambda text, name: reader.read(text, finder, name), lambda: TODAY)


ana, ben, cho = User("ana", "reviewer"), User("ben", "approver"), User("cho", "reader")


def confirmed(desk, slug="alder", text=ORDINARY):
    id_ = desk.add(slug, "Alder and Birch", text)
    c = desk.contract(id_)
    values = {k: c["reading"][k] for k in ("renews", "every", "times", "notice", "first_term", "first_end", "start")}
    return desk.confirm(ana, id_, c["version"], values)
