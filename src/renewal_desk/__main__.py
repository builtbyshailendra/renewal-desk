"""Command line: `python -m renewal_desk migrate | load | register | serve | work | remind | audit`."""
from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(prog="renewal-desk")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="create or update the tables")
    load = sub.add_parser("load", help="read the CUAD contracts into the database")
    load.add_argument("folder", type=Path)
    load.add_argument("--limit", type=int)
    register = sub.add_parser("register", help="import the customer's contract register")
    register.add_argument("file", type=Path)
    serve = sub.add_parser("serve", help="run the API and the web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    work = sub.add_parser("work", help="send queued messages")
    work.add_argument("--once", action="store_true")
    sub.add_parser("remind", help="queue the reminders that are due; run it daily")
    sub.add_parser("audit", help="check that the audit log is complete and unchanged")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    from renewal_desk import db
    from renewal_desk.config import Settings

    settings = Settings.from_env()
    if args.command == "migrate":
        return db.migrate(settings.database_url)
    desk = build(settings)
    if args.command == "load":
        from renewal_desk import cuad

        added = sum(desk.add(c.slug, c.name, c.text) is not None for c in cuad.load(args.folder)[: args.limit])
        print(f"{added} contracts added")
    elif args.command == "register":
        from renewal_desk.service import User

        result = desk.import_register(User("import", "approver"), args.file.read_text())
        print(f"{result['matched']} of {result['rows']} rows matched; {len(result['unsure'])} need a person")
    elif args.command == "serve":
        import uvicorn

        from renewal_desk.api import create_app

        uvicorn.run(create_app(desk, settings), host=args.host, port=args.port, log_level="warning")
    elif args.command == "work":
        from renewal_desk.worker import send_due

        while True:
            send_due(desk.pool, settings.mail_url)
            if args.once:
                break
            time.sleep(5)
    elif args.command == "remind":
        print(f"{desk.remind()} reminders queued")
    elif args.command == "audit":
        with desk.pool.connection() as conn:
            checked, broken = db.check_audit(conn)
        print(f"{checked} lines checked, " + ("all good" if broken is None else f"line {broken} is broken"))
        raise SystemExit(broken is not None)
    desk.pool.close()


def build(settings):
    from renewal_desk import claude_reader, db, reader
    from renewal_desk.finder import Finder
    from renewal_desk.service import Desk

    finder = Finder.load()
    if settings.reader == "rules":
        read = lambda text, name: reader.read(text, finder, name)  # noqa: E731
    else:
        import anthropic

        client = anthropic.Anthropic()
        read = ((lambda text, name: claude_reader.read(text, finder, client)) if settings.reader == "claude"
                else (lambda text, name: claude_reader.both(text, finder, client, name)))
    return Desk(db.pool(settings.database_url), read, settings.today)


if __name__ == "__main__":
    main()
