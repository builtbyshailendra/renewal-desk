"""The contracts: CUAD v1, 510 real commercial contracts with clauses marked by lawyers (CC BY 4.0).

Split into 306 development contracts and a locked set. The locked set is CUAD's own 102 test
contracts plus 102 drawn at random from the rest. Rules and thresholds only ever saw the first group.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

SPLIT_SEED = 20261227


@dataclass(frozen=True)
class Labelled:
    """One contract, with the passages lawyers marked for each question: {question: [(start, end), ...]}."""

    name: str
    text: str
    marks: dict[str, list[tuple[int, int]]]

    @property
    def slug(self) -> str:
        short = re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")[:60].strip("-")
        return f"{short}-{hashlib.sha256(self.name.encode()).hexdigest()[:6]}"


def load(folder: Path) -> list[Labelled]:
    out = []
    for item in json.loads((folder / "CUADv1.json").read_text())["data"]:
        paragraph = item["paragraphs"][0]
        marks = {}
        for qa in paragraph["qas"]:
            question = qa["id"].rsplit("__", 1)[1]
            if qa["answers"]:
                marks[question] = [(a["answer_start"], a["answer_start"] + len(a["text"])) for a in qa["answers"]]
        out.append(Labelled(item["title"], paragraph["context"], marks))
    return out


# These locked contracts share more than a quarter of their text with a development contract.
NEAR_COPIES = ("NETGEAR,INC_04_21_2003-EX-10.16- AMENDMENT #2", "LejuHoldingsLtd_20140121_DRS", "ARMSTRONGFLOORING,INC_01_07_2019-EX-10.2-INTE",
               "GALERATHERAPEUTICS,INC_02_14_2020-EX-99.A-JOI", "SPOKHOLDINGS,INC_06_19_2020-EX-10.1-COOPERATI",
               "FEDERATEDGOVERNMENTINCOMESECURITIESINC_04_28_")


def split(contracts: list[Labelled], folder: Path) -> tuple[list[Labelled], list[Labelled]]:
    """(development, locked). Near copies are left out of the locked set, which leaves 195."""
    official = {item["title"] for item in json.loads((folder / "test.json").read_text())["data"]}
    rest = sorted(c.name for c in contracts if c.name not in official)
    locked = official | set(random.Random(SPLIT_SEED).sample(rest, 102))
    return ([c for c in contracts if c.name not in locked],
            [c for c in contracts if c.name in locked and not c.name.startswith(NEAR_COPIES)])
