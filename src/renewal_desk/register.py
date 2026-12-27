"""The customer's own list of contracts: a spreadsheet that people typed by hand.

It says who owns each contract and what it costs a year, but it names contracts loosely and writes
money in five ways. A row is only used when exactly one contract clearly fits. The rest go back to
the customer as a list, because a wrong owner means the reminder reaches the wrong person.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from rapidfuzz import fuzz

_COLUMNS = {"contract": ("contract", "contract ref", "agreement", "contract name", "ref"), "department": ("department", "dept", "business unit", "bu"),
            "owner": ("owner", "contract owner", "responsible", "contact"), "value": ("annual value", "value", "yearly value", "value p.a.", "annual spend")}
_NOISE = {"agmt", "inc", "corp", "ltd", "llc", "co", "agreement", "ex", "the", "and", "of", "contract", "company", "k", "a", "10", "8", "s", "1"}


@dataclass(frozen=True)
class Row:
    line: int
    contract: str
    department: str | None
    owner: str | None
    value: float | None
    problem: str | None = None


def money(text: str) -> float | None:
    """"£12,000.00", "12.000,00", "12k", "1.2m" and "12 000" are all numbers. "n/a" and "tbc" are not."""
    t = re.sub(r"[£$€\s]|gbp|usd|eur|p\.?a\.?$", "", text.strip().lower())
    match = re.fullmatch(r"(\d[\d.,]*)(k|m)?", t)
    if not match:
        return None
    digits, scale = match.groups()
    last = max(digits.rfind("."), digits.rfind(","))
    if last >= 0 and (len(digits) - last - 1 != 3 or scale):  # three digits after the mark: it separates thousands
        digits = re.sub(r"[.,]", "", digits[:last]) + "." + digits[last + 1:]
    else:
        digits = re.sub(r"[.,]", "", digits)
    return float(digits) * {"k": 1_000, "m": 1_000_000, None: 1}[scale]


def parse(text: str) -> list[Row]:
    text = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(text), dialect=csv.Sniffer().sniff(text[:4000], ",;\t|"))
    names = {(name or "").strip().lower(): name for name in reader.fieldnames or []}
    columns = {key: next((names[o] for o in options if o in names), None) for key, options in _COLUMNS.items()}
    if columns["contract"] is None:
        raise ValueError(f"no contract column among: {', '.join(names)}")
    get = lambda raw, key: (raw.get(columns[key]) or "").strip() or None if columns[key] else None  # noqa: E731
    return [Row(line, get(raw, "contract"), get(raw, "department"), get(raw, "owner"), money(get(raw, "value") or ""))
            for line, raw in enumerate(reader, 2) if get(raw, "contract")]


def _words(name: str) -> str:
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return " ".join(w for w in re.findall(r"[a-z]+|\d+", name.lower()) if w not in _NOISE)


def match(rows: list[Row], titles: dict[int, str], enough: float = 82, clear: float = 6) -> tuple[dict[int, Row], list[Row]]:
    """({contract id: row}, rows that need a person)"""
    known = {id_: _words(title) for id_, title in titles.items()}
    found: dict[int, tuple[float, Row]] = {}
    unsure = []
    for row in rows:
        wanted = _words(row.contract)
        scored = sorted(((0.6 * fuzz.token_set_ratio(wanted, k) + 0.4 * fuzz.ratio(wanted, k), id_) for id_, k in known.items()), reverse=True)[:2]
        best, second = scored[0], scored[1] if len(scored) > 1 else (0.0, 0)
        if best[0] < enough:
            unsure.append(Row(**{**row.__dict__, "problem": "no contract has a name like this"}))
        elif best[0] - second[0] < clear:
            unsure.append(Row(**{**row.__dict__, "problem": f'could be "{titles[best[1]]}" or "{titles[second[1]]}"'}))
        elif best[1] in found:
            unsure.append(Row(**{**row.__dict__, "problem": f"line {found[best[1]][1].line} already describes this contract"}))
        else:
            found[best[1]] = best[0], row
    return {id_: row for id_, (_, row) in found.items()}, unsure
