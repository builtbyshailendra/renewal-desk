"""Cut a contract into passages of a sentence or two, keeping the exact position of each one."""
from __future__ import annotations

import re
from dataclasses import dataclass

# A sentence ends at . ; or : before a capital, a digit or a bracket, or at a blank line.
_BREAK = re.compile(r"(?<=[.;:])[\"”')]*\s+(?=[\"“(]?[A-Z0-9(])|\n\s*\n")
_NOT_AN_END = re.compile(r"(?:\b(?:No|Inc|Corp|Co|Ltd|Mr|Ms|Dr|St|vs|Sec|Section|Art|Exh|Ex|U\.S|L\.P|N\.A|[A-Z])|\b\d{1,2}(?:\.\d{1,2})*)\.$")


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    text: str


def passages(text: str, longest: int = 900, shortest: int = 60) -> list[Passage]:
    cuts = [0]
    for match in _BREAK.finditer(text):
        before = text[cuts[-1]:match.start()].rstrip()
        if "\n" in match.group() and "\n\n" in re.sub(r"[ \t]", "", match.group()):
            cuts.append(match.end())
        elif not _NOT_AN_END.search(before[-14:]):
            cuts.append(match.end())
    cuts.append(len(text))
    out: list[Passage] = []
    start = 0
    for right in cuts[1:]:
        if right - start >= shortest or right == len(text):  # glue headings and scraps to what follows
            for s in range(start, right, longest):
                e = min(s + longest, right)
                if text[s:e].strip():
                    out.append(Passage(s, e, text[s:e]))
            start = right
    return out
