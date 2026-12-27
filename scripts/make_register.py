"""Make up the customer's contract register, with the mistakes that real ones have.

The departments, owners and money are invented. The right answers are saved next to it, so the
matching can be measured.

    python scripts/make_register.py CUAD_FOLDER data/register.csv
"""
import csv
import json
import random
import re
import sys
from pathlib import Path

from renewal_desk import cuad

DEPARTMENTS = {"IT": "Technology", "Mktg": "Marketing", "Ops": "Operations", "Facilities": "Facilities", "R&D": "Research", "Sales": "Sales"}
OWNERS = ["Priya Nair", "Tom Becker", "Lucía Ortega", "Sam Whitfield", "Aiko Mori", "Dele Adeyemi", "Hanna Lind", "Marc Dubois"]


def loosely(name: str, pick: random.Random) -> str:
    """How a busy person writes a contract's name."""
    company, _, rest = re.sub(r"[_]+", " ", name).partition("EX")
    company = re.sub(r"\b\d{2} \d{2} \d{4}\b|\b\d{8}\b|-+\s*$", "", company).strip(" -")
    kind = re.sub(r"^[-\d.\sA-Z]*?-\s*|\d+", "", rest).strip(" -") or "Agreement"
    text = f"{company} {kind}".strip()
    roll = pick.random()
    if roll < 0.25:
        text = text.lower()
    elif roll < 0.45 and len(text) > 14:  # a slip of the finger
        i = pick.randrange(3, len(text) - 3)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    elif roll < 0.6:
        text = re.sub(r"(?i)agreement", "Agmt", text)
    elif roll < 0.68:
        text = company  # just the company: often not enough
    return text


def amount(value: int, pick: random.Random) -> str:
    return pick.choice([f"£{value:,}.00", f"{value:,}".replace(",", ".") + ",00", f"{value / 1000:g}k", str(value), f"GBP {value:,}", f"£{value:,} p.a."])


def main(folder: Path, out: Path) -> None:
    pick = random.Random(7)
    rows, truth = [], {}
    for contract in cuad.load(folder):
        if pick.random() < 0.08:
            continue  # nobody ever wrote this one down
        value = pick.choice([2, 5, 8, 12, 18, 24, 40, 65, 90, 140, 220, 380]) * 1000 + pick.randrange(0, 10) * 100
        short = pick.choice(list(DEPARTMENTS))
        rows.append([loosely(contract.name, pick), pick.choice([short, DEPARTMENTS[short]]), pick.choice(OWNERS),
                     pick.choice(["n/a", "tbc", ""]) if pick.random() < 0.07 else amount(value, pick), contract.name])
        if pick.random() < 0.03:
            rows.append([*rows[-1][:3], "", contract.name])  # typed in twice
    for extra in ("Office plants (rolling)", "Coffee machine lease", "Old Vodafone deal - ask Tom"):
        rows.append([extra, "Facilities", "Tom Becker", "n/a", None])
    pick.shuffle(rows)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["Contract Name ", "Dept", "Contract Owner", "Annual Value"])
        for line, row in enumerate(rows, 2):
            writer.writerow(row[:4])
            truth[line] = row[4]
    out.with_suffix(".truth.json").write_text(json.dumps(truth, indent=0, ensure_ascii=False))
    print(f"{len(rows)} rows")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
