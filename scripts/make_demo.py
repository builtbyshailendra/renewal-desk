"""Write the data for the browser demo: real readings of real contracts, with the text around each quote.

    python scripts/make_demo.py CUAD_FOLDER web/src/demo-data.json

The readings come from the same code the service runs. Departments, owners and money come from the
made-up register.
"""
import json
import sys
from pathlib import Path

from renewal_desk import cuad, reader, register
from renewal_desk.finder import Finder
from renewal_desk.letters import nice_name
from renewal_desk.passages import passages

AROUND = 420


def pieces(text: str, spans: list[tuple[int, int]]) -> list[dict]:
    """The stretches of the contract worth showing, in order, joined where they touch."""
    def word(i: int, step: int) -> int:
        while 0 < i < len(text) and not text[i - 1 if step > 0 else i].isspace():
            i += step
        return i

    wide = sorted((word(max(0, s - AROUND), 1), word(min(len(text), e + AROUND), -1)) for s, e in spans)
    out: list[list[int]] = []
    for s, e in wide:
        if out and s <= out[-1][1] + 200:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [{"start": s, "text": text[s:e]} for s, e in out]


def main(folder: Path, out: Path) -> None:
    here = Path(__file__).parent.parent
    everything, finder = cuad.load(folder), Finder.load()
    _, locked = cuad.split(everything, folder)
    unseen, gold = {c.name for c in locked}, json.loads((here / "evals/gold_locked.json").read_text())
    rows, _ = register.match(register.parse((here / "data/register.csv").read_text(encoding="utf-8")), {i: c.name for i, c in enumerate(everything)})
    contracts, exam = [], []
    for i, c in enumerate(everything):
        r = reader.read(c.text, finder, c.name)
        # The service also sends one contract in ten to a spot check. The demo shows only the renewals it found.
        waiting = r.renews in ("automatic", "unclear")
        row = rows.get(i)
        contracts.append({"id": i + 1, "name": nice_name(c.name), "title": c.name, "status": "to review" if waiting else "no automatic renewal",
                          "why_review": "renewal" if waiting else None, "department": row and row.department, "owner": row and row.owner,
                          "yearly_value": row and row.value, "reading": r.to_json(),
                          "pieces": pieces(c.text, [(q.start, q.end) for q in r.quotes.values()]) if r.quotes else []})
        if c.name in unseen and gold.get(c.name, {}).get("renews") == "automatic":
            chosen = {h.passage.start: h.passage.text for hits in finder.find_all(passages(c.text), top=3).values() for h in hits}
            exam.append({"id": i + 1, "passages": [chosen[k] for k in sorted(chosen)], "answer": gold[c.name]})
    results, first = (json.loads((here / f"evals/{n}.json").read_text()) for n in ("results", "first_contact"))
    out.write_text(json.dumps({"contracts": contracts, "exam": exam, "results": results, "first": first}, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(contracts)} contracts, {len(exam)} exam questions, {out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
