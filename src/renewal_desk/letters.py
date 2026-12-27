"""The draft notice letter and the calendar file."""
from __future__ import annotations

import re
from datetime import date, timedelta

from renewal_desk.reader import Reading
from renewal_desk.terms import Deadline


def nice_name(title: str) -> str:
    """"ACMEINC_03_22_2000-EX-10.8-HOSTING AGREEMENT" becomes "Acme Inc, Hosting agreement, 2000"."""
    name = re.sub(r"[\s_]+", " ", title).strip()
    year = re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)|(?<!\d)(?:19|20)\d{2}(?=\d{4}(?!\d))", name)
    company, *rest = re.split(r"\s*(?: \d{2} \d{2} \d{4}| \d{8}|-\s*EX\b| EX-| - )", name, maxsplit=1)
    kind = re.split(r"\bEX-\s*[\d.]*(?:\([\w ]+\))*(?:\.[A-Z\d]+)*[\s-]*(?:\d+\s*)?", rest[0])[-1] if rest else ""
    kind = re.sub(r"^[\s\d.-]+|[\s\d.~-]+$", "", kind)
    company = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", company.strip(" -,."))
    if company.isupper():
        company = company.title()
    company = re.sub(r"(?i)(?<=[a-z]{3})[, ]*(inc|(?<!ban)corp|ltd|llc|co)\.?$", lambda m: " " + (m[1].upper() if m[1].lower() == "llc" else m[1].title()), company)
    return ", ".join(p for p in (company, kind[:70].strip().capitalize() if len(kind) > 3 else "", year.group() if year else "") if p)


def letter(title: str, reading: Reading, deadline: Deadline) -> str:
    clause = reading.quotes.get("notice") or reading.quotes.get("renewal")
    quoted = " ".join(clause.text.split()) if clause else ""
    return f"""DRAFT FOR LEGAL REVIEW

Subject: Notice of non-renewal, {nice_name(title)}

To whom it may concern,

We are writing about the agreement named above. We do not wish to renew it.

This is our written notice under the following clause:

"{quoted}"

By our reading, the current term ends on {deadline.term_ends:%d %B %Y}, and notice is due by {deadline.notice_by:%d %B %Y}.

Please confirm in writing that you have received this notice, and that the agreement will end on that date.

Yours faithfully,
[Name and title of the signatory]
"""


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Calendar files allow 75 bytes a line. Longer ones continue on the next line after a space."""
    out, current = [], ""
    for ch in line:
        if len((current + ch).encode()) > 73:
            out.append(current)
            current = ""
        current += ch
    return "\r\n ".join([*out, current])


def calendar_file(contracts: list[dict], today: date) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Renewal Desk//EN", "X-WR-CALNAME:Renewal Desk"]
    for c in contracts:
        day = c["deadline"]["notice_by"]
        lines += ["BEGIN:VEVENT", f"UID:{c['slug']}-{day}@renewal-desk", f"DTSTAMP:{today:%Y%m%d}T000000Z",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  _fold("SUMMARY:" + _escape(f"Last day to stop renewal: {c['name']}")),
                  _fold("DESCRIPTION:" + _escape(" ".join(c["deadline"]["steps"]))),
                  "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Renewal deadline", "TRIGGER:-P14D", "END:VALARM", "END:VEVENT"]
    return "\r\n".join([*lines, "END:VCALENDAR", ""])
