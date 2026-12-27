"""Measure the reader against what lawyers marked, on contracts its rules were not written on.

    python evals/run.py CUAD_FOLDER           measure, and write evals/results.json and results.md
    python evals/run.py CUAD_FOLDER --gate    also fail if a number drops below its floor

The first run on the locked contracts is kept in first_contact.json and never overwritten. The
numbers below it come after fixing what that run found, so they are no longer from unseen contracts.
"""
from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

from renewal_desk import cuad, reader, register
from renewal_desk.finder import Finder, touches
from renewal_desk.passages import passages

HERE = Path(__file__).parent
FLOORS = {"clause_in_top_3": 0.98, "automatic_found_or_flagged": 0.95, "clear_and_right": 0.90, "register_precision": 0.98}


def fields(r: reader.Reading) -> dict:
    text = lambda x: None if x is None else str(x)  # noqa: E731
    return {"every": text(r.every), "times": r.times, "notice": text(r.notice), "first_term": text(r.first_term),
            "first_end": text(r.first_end), "start": text(r.start)}


def share(part: int, whole: int) -> dict:
    return {"right": part, "of": whole, "share": round(part / whole, 3) if whole else None}


def measure(folder: Path) -> dict:
    finder = Finder.load()
    everything = cuad.load(folder)
    _, locked = cuad.split(everything, folder)
    gold = json.loads((HERE / "gold_locked.json").read_text())
    out: dict = {"contracts": len(locked)}

    out["finder"] = {}
    for question in reader.QUESTIONS:
        marked = [c for c in locked if question in c.marks]
        ranks = [next((i for i, h in enumerate(finder.find(passages(c.text), question, 5)) if touches(h.passage, c.marks[question])), 99) for c in marked]
        out["finder"][question] = {f"top_{k}": share(sum(r < k for r in ranks), len(marked)) for k in (1, 3, 5)}

    read = {c.name: reader.read(c.text, finder, c.name) for c in locked}
    automatic = [n for n, g in gold.items() if g["renews"] == "automatic"]
    out["automatic_found"] = share(sum(read[n].renews == "automatic" for n in automatic), len(automatic))
    out["automatic_found_or_flagged"] = share(sum(read[n].renews in ("automatic", "unclear") for n in automatic), len(automatic))
    others = [n for n in read if n not in automatic]
    out["false_alarms"] = share(sum(read[n].renews == "automatic" for n in others), len(others))
    out["sent_to_a_person"] = share(sum(r.renews in ("automatic", "unclear") for r in read.values()), len(read))

    def right(name: str) -> bool:
        g, f = gold.get(name, {}), fields(read[name])
        return g.get("renews") == "automatic" and not g["needs_person"] and all(
            f[k] == g[k] for k in ("every", "times", "notice", "first_term", "first_end")) and (bool(g["first_end"]) or f["start"] == g["start"])

    clear = [n for n, r in read.items() if r.clear]
    out["clear_and_right"] = share(sum(map(right, clear)), len(clear))
    computable = [n for n in automatic if not gold[n]["needs_person"]]
    out["computable_and_clear_and_right"] = share(sum(n in clear and right(n) for n in computable), len(computable))
    out["filled_in_right"] = {}
    for field in ("every", "notice", "first_term", "start"):
        have = [n for n in automatic if gold[n][field]]
        out["filled_in_right"][field] = share(sum(read[n].renews == "automatic" and fields(read[n])[field] == gold[n][field] for n in have), len(have))
    out["wrong_but_clear"] = {n: {k: [v, gold.get(n, {}).get(k)] for k, v in fields(read[n]).items() if v != gold.get(n, {}).get(k)} for n in clear if not right(n)}

    rows = register.parse((HERE.parent / "data/register.csv").read_text(encoding="utf-8"))
    truth = json.loads((HERE.parent / "data/register.truth.json").read_text())
    titles = {i: c.name for i, c in enumerate(everything)}
    matched, unsure = register.match(rows, titles)
    good = sum(truth[str(row.line)] == titles[i] for i, row in matched.items())
    out["register_precision"] = share(good, len(matched))
    out["register_coverage"] = share(good, len({t for t in truth.values() if t}))
    out["register_for_a_person"] = len(unsure)
    return out


def report(now: dict, first: dict) -> str:
    def cell(s: dict) -> str:
        return f"{s['right']} of {s['of']} ({s['share']:.1%})"

    rows = [("Automatic renewals found", "automatic_found"), ("Found, or flagged for a person", "automatic_found_or_flagged"),
            ("False alarms among the other contracts", "false_alarms"), ("Readings without a doubt that are fully right", "clear_and_right")]
    lines = ["# Results", "", f"{now['contracts']} contracts that the rules were not written on, checked against what lawyers marked.", "",
             "| | First contact | After fixing what it found |", "|---|---|---|",
             *(f"| {label} | {cell(first[key]) if key in first else 'not measured'} | {cell(now[key])} |" for label, key in rows),
             *(f"| Filled in right: {f.replace('_', ' ')} | {cell(first['filled_in_right'][f])} | {cell(now['filled_in_right'][f])} |" for f in now["filled_in_right"]),
             "", "Only the first column is from unseen contracts.", "", "## Finding the right passage (unseen; the finder never changed)", "",
             "| Question | First choice | Top 3 | Top 5 |", "|---|---|---|---|",
             *(f"| {q} | {cell(v['top_1'])} | {cell(v['top_3'])} | {cell(v['top_5'])} |" for q, v in now["finder"].items()),
             "", "## Matching the customer's register (made-up data)", "",
             f"Matched rows that are right: {cell(now['register_precision'])}. Contracts matched: {cell(now['register_coverage'])}. Rows sent back to a person: {now['register_for_a_person']}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    now = measure(args.folder)
    text = report(now, json.loads((HERE / "first_contact.json").read_text()))
    (HERE / "results.json").write_text(json.dumps(now | {"python": platform.python_version()}, indent=1) + "\n")
    (HERE / "results.md").write_text(text)
    print(text)
    if args.gate:
        scores = {"clause_in_top_3": now["finder"][reader.RENEWAL]["top_3"]["share"]} | {k: now[k]["share"] for k in FLOORS if k in now}
        low = {k: v for k, v in scores.items() if v < FLOORS[k]}
        print("Gate:", f"FAILED {low}" if low else "all floors met")
        raise SystemExit(bool(low))


if __name__ == "__main__":
    main()
