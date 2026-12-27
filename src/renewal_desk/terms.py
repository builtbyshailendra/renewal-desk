"""Periods, dates and the deadline sum. No model touches this file: it is plain arithmetic.

Whenever a contract leaves room for two readings, the earlier deadline wins. Sending notice a day
early costs nothing. A day late costs another term.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty".split())} | {"thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60,
    "seventy": 70, "seventy-five": 75, "eighty": 80, "ninety": 90, "ninety-nine": 99, "one hundred": 100,
    "one hundred twenty": 120, "one hundred and twenty": 120, "one hundred eighty": 180, "one hundred and eighty": 180,
    "one hundred fifty": 150, "twenty-four": 24, "twenty-five": 25, "thirty-six": 36, "a": 1, "an": 1}
UNITS = {"day": ("day", 1), "week": ("day", 7), "month": ("month", 1), "quarter": ("month", 3), "year": ("month", 12), "annual": ("month", 12)}

_NUMBER = "|".join(sorted((re.escape(w).replace(r"\ ", r"\s+").replace(r"\-", r"[-\s]") for w in NUMBERS), key=len, reverse=True))
PERIOD = re.compile(
    rf"(?<![\w.$])(?:(?P<word>{_NUMBER})\b[\s\-~]*(?:\(\s*(?P<paren>\d{{1,3}}|[Il])\s*\)[\s\-~]*)?|(?P<digits>\d{{1,3}})[\s\-~]*(?:\(\s*\d{{1,3}}\s*\)[\s\-~]*)?)"
    r"(?:(?:additional|successive|consecutive|further|more|full|calendar|business|working|renewal|contract)[\s\-,~]+){0,3}"
    r"(?P<unit>day|week|month|quarter|year)(?:s|ly)?\b", re.I)


@dataclass(frozen=True)
class Period:
    count: int
    unit: str  # "day" or "month"

    def __str__(self) -> str:
        if self.unit == "month" and self.count % 12 == 0:
            n, name = self.count // 12, "year"
        else:
            n, name = self.count, self.unit
        return f"{n} {name}{'' if n == 1 else 's'}"

    def after(self, start: date, times: int = 1) -> date:
        """`times` periods after `start`, counted from the start, so that month ends don't drift."""
        n = self.count * times
        if self.unit == "day":
            return start + timedelta(days=n)
        year, month = divmod(start.year * 12 + start.month - 1 + n, 12)
        return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1]))

    def before(self, end: date) -> date:
        return Period(-self.count, self.unit).after(end)


ORDINALS = {w: i for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split(), 1)} | {
    "fifteenth": 15, "twentieth": 20}
ANNIVERSARY = re.compile(rf"\b(?:(?P<ordinal>{'|'.join(ORDINALS)})|(?P<count>{_NUMBER}|\d{{1,2}})[\s\-]*(?:\(\s*\d{{1,2}}\s*\)[\s\-]*)?years?)\s+anniversary\b", re.I)


def anniversary_of(match: re.Match) -> Period:
    """"The second anniversary" and "the two-year anniversary" are both two years."""
    if match["ordinal"]:
        return Period(12 * ORDINALS[match["ordinal"].lower()], "month")
    count = match["count"].lower()
    return Period(12 * (int(count) if count.isdigit() else NUMBERS[count]), "month")


def period_of(match: re.Match) -> tuple[Period, bool]:
    """The period, and whether the words and the digits agree: "thirty (60) days" does not."""
    unit, factor = UNITS[match["unit"].lower()]
    if match["digits"]:
        return Period(int(match["digits"]) * factor, unit), True
    word = NUMBERS[re.sub(r"\s+", " ", match["word"].lower()) if " " in match["word"] else match["word"].lower()]
    paren = {"I": 1, "l": 1}.get(match["paren"]) or int(match["paren"]) if match["paren"] else word  # scanned contracts say "one (I) year"
    return Period(paren * factor, unit), paren == word


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m} | {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m} | {"sept": 9}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
DATE = re.compile(
    rf"\b(?P<m1>{_MONTH})\.?\s+(?P<d1>\d{{1,2}})\s*(?:s\s?t|n\s?d|r\s?d|t\s?h)?\s*,?\s+(?P<y1>(?:19|20)\d{{2}})\b"
    rf"|\b(?P<d2>\d{{1,2}})\s*(?:s\s?t|n\s?d|r\s?d|t\s?h)?\s*(?:day\s+)?(?:of\s+)?(?P<m2>{_MONTH})\.?\s*,?\s*(?P<y2>(?:19|20)\d{{2}})\b"
    r"|\b(?P<m3>\d{1,2})[/\-](?P<d3>\d{1,2})[/\-](?P<y3>(?:19|20)?\d{2})\b", re.I)


def date_of(match: re.Match) -> date | None:
    for i in "12":
        if match[f"y{i}"]:
            parts = int(match[f"y{i}"]), _MONTHS[match[f"m{i}"].lower()], int(match[f"d{i}"])
            break
    else:
        year = int(match["y3"])
        parts = (year if year > 99 else year + (1900 if year > 50 else 2000)), int(match["m3"]), int(match["d3"])
    try:
        return date(*parts)
    except ValueError:
        return None


@dataclass(frozen=True)
class Deadline:
    term_ends: date
    notice_by: date
    renewal_number: int  # 0 while still in the first term
    steps: tuple[str, ...]  # the sum, in words, for the person who has to trust it


def next_deadline(today: date, *, start: date | None, first_term: Period | None, first_end: date | None,
                  every: Period | None, times: int | None, notice: Period | None) -> Deadline | None:
    """The next day by which notice has to be sent, or None if the contract has run out or can't be worked out."""
    if first_end is None:
        if start is None or first_term is None:
            return None
        anniversary = first_term.after(start)
        steps = [f"Started {start:%d %b %Y}. The first term is {first_term}."]
    else:
        anniversary = first_end + timedelta(days=1)
        steps = [f"The first term ends on {first_end:%d %b %Y}."]
    number = 0
    while True:
        begins = every.after(anniversary, number) if every and number else anniversary
        ends = begins - timedelta(days=1)
        by = notice.before(ends) if notice else ends
        if by >= today:
            break
        number += 1
        if every is None or every.count <= 0 or (times is not None and number > times) or number > 2000:
            return None
    if number:
        steps.append(f"It has renewed {number} time{'s' if number > 1 else ''}, {every} each time.")
    steps.append(f"The current term ends on {ends:%d %b %Y}.")
    steps.append(f"Notice is due {notice} before that." if notice else "No notice period was found, so this is the last day of the term.")
    return Deadline(ends, by, number, tuple(steps))
