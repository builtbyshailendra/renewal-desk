"""Reads the renewal terms of one contract. Runs offline, and every value keeps the sentence it came from.

`read` returns a Reading for a person to confirm. Each doubt is a plain sentence telling the reviewer
what to look at.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from renewal_desk.finder import Finder, Hit
from renewal_desk.passages import passages
from renewal_desk.terms import ANNIVERSARY, DATE, PERIOD, Deadline, Period, anniversary_of, date_of, next_deadline, period_of

RENEWAL, NOTICE, TERM = "Renewal Term", "Notice Period To Terminate Renewal", "Expiration Date"
AGREED, EFFECTIVE = "Agreement Date", "Effective Date"
QUESTIONS = [RENEWAL, NOTICE, TERM, AGREED, EFFECTIVE]


@dataclass(frozen=True)
class Quote:
    """An exact stretch of the contract."""

    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Reading:
    renews: str = "not found"  # "automatic", "by choice", "unclear" or "not found"
    every: Period | None = None
    times: int | None = None  # None: no limit
    notice: Period | None = None
    first_term: Period | None = None
    first_end: date | None = None
    start: date | None = None
    quotes: dict[str, Quote] = field(default_factory=dict)
    doubts: tuple[str, ...] = ()
    score: float = 0.0  # the finder's score for the renewal passage
    reader: str = "rules"

    @property
    def clear(self) -> bool:
        """No doubts. A person still confirms it: on unseen contracts, a third of these were wrong at first."""
        return self.renews == "automatic" and not self.doubts

    def deadline(self, today: date) -> Deadline | None:
        if self.renews != "automatic":
            return None
        return next_deadline(today, start=self.start, first_term=self.first_term, first_end=self.first_end,
                             every=self.every, times=self.times, notice=self.notice)

    def to_json(self) -> dict:
        plain = {k: v.isoformat() if isinstance(v, date) else asdict(v) if isinstance(v, Period) else v for k, v in vars(self).items()}
        return plain | {"quotes": {k: asdict(q) for k, q in self.quotes.items()}, "doubts": list(self.doubts)}

    @classmethod
    def from_json(cls, data: dict) -> Reading:
        data = dict(data)
        for key in ("every", "notice", "first_term"):
            data[key] = Period(**data[key]) if data.get(key) else None
        for key in ("first_end", "start"):
            data[key] = date.fromisoformat(data[key]) if data.get(key) else None
        return cls(**data | {"quotes": {k: Quote(**q) for k, q in data.get("quotes", {}).items()}, "doubts": tuple(data.get("doubts", ()))})


_RENEW = re.compile(r"\b(?:auto-?\s*)?(?:renew\w*|exten(?:d|sion)\w*|continu\w+|roll\w*\s+over|successive|consecutive|successor|remain\w*|in\s+force)\b", re.I)
_AUTO = re.compile(r"\b(?:auto(?:matic(?:ally)?)?|tacit(?:ly)?)\b[\w\s,()'’-]{0,60}?\b(?:renew|exten|continu|successive|annual)|\b(?:renew|exten|continu)\w*\s+(?:\w+\s+){0,3}?(?:automatic|tacit)"
                   r"|\b(?:month[\s-]+to[\s-]+month|year[\s-]+to[\s-]+year)\b"
                   r"|\b(?:shall|will)\s+(?:be\s+)?(?:thereafter\s+)?(?:renew|exten|continue\s+thereafter)\w*\b(?=.{0,250}\bunless\b)"
                   r"|\bunless\b(?=.{0,250}\b(?:shall|will)\s+be\s+(?:renewed|extended)\b)|\bunless\b(?=.{0,80}\bnon-?\s*renewal\b)"
                   r"|\bcontinu\w+\s+(?:in\s+(?:full\s+)?(?:force\s+and\s+)?effect\s+)?thereafter\s+until\s+terminated", re.I | re.S)
_CHOICE = re.compile(r"\boption(?:s)?\b[^.;]{0,60}\b(?:to|of|for)\b|\bmay\s+(?:be\s+|also\s+be\s+)?(?:mutually\s+)?(?:renew|exten|elect|negotiate|request)|\brights?\s+to\s+(?:\w+\s+){0,2}(?:renew|exten|obtain)"
                     r"|\bmutual(?:ly)?\b[^.;]{0,40}\b(?:agree|consent)|\brenewable\b|\bspecifically\s+approved\b|\bsole\s+discretion\b|\bnegotiate\b|\bmay\s+agree\b", re.I)
_NEVER = re.compile(r"\b(?:shall|will|does|may)\s+not\s+(?:be\s+)?(?:automatically\s+)?(?:renew|exten)|\bnot\s+(?:be\s+)?automatically\b|\bno\s+(?:automatic\s+)?(?:renewal|extension)", re.I)
_HIDDEN = re.compile(r"\[\s*[*•_]+[^\]]{0,20}\]|\*{3,}|_{4,}|\[\s*(?:redacted|omitted)", re.I)
_YEARLY = re.compile(r"\b(?:annual(?:ly)?|yearly|year[\s-]+to[\s-]+year|(?:for\s+)?(?:each|every)\s+(?:subsequent\s+)?year)\b", re.I)
_MONTHLY = re.compile(r"\bmonth[\s-]+to[\s-]+month\b|\bmonthly\s+(?:periods|terms|basis)\b", re.I)
_CLASH = re.compile(r"\b(?:ten|fifteen|thirty|forty|sixty|ninety)\s+\d{2,3}\b", re.I)
_TIMES = re.compile(r"\b(?:for\s+)?(?:up\s+to\s+)?(?:an?\s+additional|(?P<w>one|two|three|four|five|1|2|3|4|5)\s*(?:\(\s*\d\s*\)\s*)?(?:additional|successive|consecutive|further))\b", re.I)
_MANY = re.compile(r"\b(?:successive|consecutive|subsequent|annual(?:ly)?|yearly|each|every|terms(?!\s+(?:and|or|&)\s+)|periods|renewals|increments|to[\s-]+(?:month|year)|periodic|then[\s-]+current|any\s+(?:renew\w*|exten\w*))\b", re.I)
_BEFORE_NOTICE = re.compile(r"\b(?:prior|before|advance|notice|notif\w+|preced\w+|in\s+writing|written)\b", re.I)
_ENDS = re.compile(r"\b(?:until|through|thru|expir\w*(?:\s+on)?|end(?:s|ing)?(?:\s+on)?|terminat\w*\s+on|conclud\w*(?:\s+on)?)\b[\s:,]*(?:and\s+including\s+)?(?:midnight\s+(?:on\s+)?)?$", re.I)


def read(text: str, finder: Finder, name: str = "") -> Reading:
    cut = passages(text)
    hits = finder.find_all(cut, top=3)
    best = _renewal(hits[RENEWAL])
    if best is None:
        top = hits[RENEWAL][0]
        if top.score < 0.3:
            return Reading(score=top.score)
        return Reading(renews="unclear", quotes={"renewal": _quote(top)}, score=top.score,
                       doubts=("This passage looks like a renewal clause, but its wording isn't one the rules know.",))
    hit, renews = best
    quotes = {"renewal": _quote(hit)}
    doubts: list[str] = []
    if renews != "automatic":
        return Reading(renews=renews, quotes=quotes, score=hit.score)

    every, times = _every(hit.passage.text, doubts)
    same = re.search(r"\b(?:same|equal|like)\s+(?:duration|length|period|term)", hit.passage.text, re.I)
    notice = _notice([hit, *hits[NOTICE]], quotes, doubts)
    first_term, first_end = _first_term([*hits[TERM], hit], quotes, doubts)
    every = every or (first_term if same else None)
    start = None if first_end else _start(text, hits, quotes, doubts)
    _check_what_it_covers(quotes, doubts)
    for other in hits[RENEWAL]:
        if other is not hit and other.score > 0.3 and _AUTO.search(other.passage.text):
            also, _ = _every(other.passage.text, [])
            if also and every and also != every:
                doubts.append("Two different renewal lengths are mentioned.")
    if every is None:
        doubts.append("The length of each renewal isn't clear, or it runs on until someone ends it.")
    if notice is None:
        doubts.append("No notice period was found.")
    if first_term is None and first_end is None:
        doubts.append("The length of the first term isn't clear.")
    if start is None and first_end is None:
        doubts.append("The start date isn't clear.")
    if start and first_end and first_end <= start:
        doubts.append("The end date comes before the start date.")
    if any(_CLASH.search(q.text) for q in quotes.values()):
        doubts.append("Words and digits disagree in a number.")
    if any(_HIDDEN.search(q.text) for q in quotes.values()):
        doubts.append("Part of the clause is blacked out.")
    if re.search(r"\bprovided\s+(?:that\s+)?(?!either|neither)(?=.{0,160}\b(?:payment|sales|revenue|milestone|achiev|receiv|threshold))|\bin\s+the\s+event\s+that\b(?=.{0,160}\b(?:sales|revenue|milestone|achiev))", quotes["renewal"].text, re.I | re.S):
        doubts.append("It renews only if a condition is met.")
    if re.search(r"\bamendment\b", name + " " + text[:400], re.I):
        doubts.append("This is an amendment. The original contract may say something else.")
    if hit.score < 0.5:
        doubts.append("The renewal clause is worded in an unusual way.")
    return Reading(renews, every, times, notice, first_term, first_end, start, quotes, tuple(dict.fromkeys(doubts)), hit.score)


def _quote(hit: Hit) -> Quote:
    p = hit.passage
    left = len(p.text) - len(p.text.lstrip())
    return Quote(p.start + left, p.start + len(p.text.rstrip()), p.text.strip())


def _renewal(hits: list[Hit]) -> tuple[Hit, str] | None:
    """The passage that says how the contract renews. An automatic renewal anywhere outweighs an option."""
    choice = None
    for hit in hits:
        text = hit.passage.text
        if hit.score < 0.08 or not _RENEW.search(text) and not _AUTO.search(text):
            continue
        promise = re.split(r"\b(?:unless|until|notice)\b", text, maxsplit=1, flags=re.I)[0]
        if _AUTO.search(text) and not _NEVER.search(promise) and not re.search(r"specifically\s+approved", text, re.I):
            return hit, "automatic"
        if _CHOICE.search(text) and choice is None:
            choice = hit, "by choice"
    return choice


def _every(text: str, doubts: list[str]) -> tuple[Period | None, int | None]:
    anchor = _AUTO.search(text)
    after = text[anchor.start():] if anchor else text
    clause = after if re.match("unless", after, re.I) else re.split(r"\b(?:unless|until|provided)\b", after, maxsplit=1, flags=re.I)[0]
    if _MONTHLY.search(clause):
        return Period(1, "month"), None
    every = Period(6, "month") if re.search(r"\bhalf\s+(?:a|of\s+a|of\s+one)\s+year\b", clause, re.I) else None
    for match in () if every else PERIOD.finditer(clause):
        if _BEFORE_NOTICE.search(clause[match.end():match.end() + 25]):
            continue
        every, agree = period_of(match)
        if not agree:
            doubts.append(f'Words and digits disagree: "{match.group().strip()}".')
        break
    if every is None and _YEARLY.search(clause):
        every = Period(12, "month")
    once = _TIMES.search(clause)
    times = None
    if once and not _MANY.search(text):
        times = 1
    elif once and once["w"] and re.search(r"\b(?:terms|periods|times)\b", clause[once.end():once.end() + 25], re.I):
        times = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}.get(once["w"].lower()) or int(once["w"])
    return every, times


def _notice(hits: list[Hit], quotes: dict[str, Quote], doubts: list[str]) -> Period | None:
    found: list[tuple[Period, Hit]] = []
    for hit in hits:
        text = hit.passage.text
        if hit is not hits[0] and (hit.score < 0.25 or not re.search(r"renew|expir|then[\s-]+current|end\s+of\s+(?:the|any|such|each)|anniversary", text, re.I)):
            continue
        for match in PERIOD.finditer(text):
            if match["unit"].lower() in ("year", "quarter") and not re.search(r"notice", text[max(0, match.start() - 60):match.end() + 40], re.I):
                continue
            around = text[max(0, match.start() - 70):match.start()], text[match.end():match.end() + 60]
            if re.match(r"['’]?\s*(?:\w+\s+){0,3}(?:prior|before|advance|notice|notif|preced)|^[\s-]*(?:advance|notice)", around[1], re.I) or \
                    re.search(r"\b(?:notice|notif\w+)\b[^.;]{0,45}$", around[0], re.I) and re.search(r"\b(?:prior|before|notice|least|less|later)\b", " ".join(around), re.I):
                if re.search(r"\b(?:cure|breach|default|remed|convenience|without\s+cause)", around[0][-60:] + around[1], re.I):
                    continue
                period, agree = period_of(match)
                if not agree:
                    doubts.append(f'Words and digits disagree: "{match.group().strip()}".')
                found.append((period, hit))
        if found:
            break
    if not found:
        return None
    if len({p for p, _ in found}) > 1:
        doubts.append("More than one notice period is mentioned.")
    period, hit = found[0]
    quotes["notice"] = _quote(hit)
    return period


def _first_term(hits: list[Hit], quotes: dict[str, Quote], doubts: list[str]) -> tuple[Period | None, date | None]:
    options: list[tuple[Period | None, date | None]] = []
    where = None
    for hit in hits:
        text = hit.passage.text
        if hit.score < 0.15 or not re.search(r"\bterm\b|period|effect|expir|until|through|commenc|continu", text, re.I):
            continue
        got = _length_or_end(text, doubts)
        if got != (None, None):
            options.append(got)
            where = where or hit
    if not options:
        return None, None
    if len(set(options)) > 1:
        doubts.append("More than one first term is mentioned.")
    quotes["first_term"] = _quote(where)
    return options[0]


def _length_or_end(text: str, doubts: list[str]) -> tuple[Period | None, date | None]:
    renew = _AUTO.search(text)
    head = text[:renew.start()] if renew and renew.start() > 40 else text
    for match in DATE.finditer(head):
        if _ENDS.search(head[max(0, match.start() - 45):match.start()]) and (day := date_of(match)):
            return None, day
    if match := ANNIVERSARY.search(head):
        return anniversary_of(match), None
    for match in PERIOD.finditer(head):
        before, after = head[max(0, match.start() - 110):match.start()], head[match.end():match.end() + 30]
        if match["unit"].lower() == "day" or re.match(r"['’]?\s*(?:\w+\s+){0,2}(?:prior|before|notice|advance)", after, re.I):
            continue
        if re.search(r"\b(?:additional|successive|renew\w*|exten\w+|thereafter)\b[^.;]{0,30}$", before, re.I):
            continue
        if re.search(r"\b(?:term|period|effect|continu\w+|initial\w*|duration|remain|commenc\w+|valid)\b", before, re.I) or re.match(r"\s*(?:term|period|from|commencing|initial)", after, re.I):
            period, agree = period_of(match)
            if not agree:
                doubts.append(f'Words and digits disagree: "{match.group().strip()}".')
            return period, None
    return None, None


_NAMED_TERM = re.compile(r"\b(?!Initial|First|Renew|Exten|Current|Original|Additional|Subsequent|Each|Any|The|Then|Such|Said|This|Contract|License|Agreement|Full|One|Two|Of|And|Successive)([A-Z][a-z]+)\s+Term\b")
_COMMENCES = re.compile(r"\b(?:commenc|begin|start)\w*\s+(?:on|upon|as\s+of|from|with|at)\s+(?P<what>[^,.;()]{3,60})", re.I)
_LASTS_FROM = re.compile(r"^[\s,)]*(?:\w+\s+){0,2}?(?:from|following|after|of)\s+(?P<what>[^,.;()]{3,60})", re.I)
_KNOWN_DAY = re.compile(r"effective\s+date|(?:the|its)\s+date\s*$|date\s+(?:hereof|of\s+(?:this|the|its|execution|signature|signing)|first|set\s+forth|above|last|on\s+which\s+th|and\s+year)|hereof|execution|signature|signing|agreement\s+date|contract\s+date"
                        r"|(?:this|such|that|said)\s+(?:date|agreement)|\d{4}|initial\s+term|\bterm\b", re.I)


def _check_what_it_covers(quotes: dict[str, Quote], doubts: list[str]) -> None:
    """Doubt a sum that would start from the wrong day or belong to only part of the contract."""
    if named := _NAMED_TERM.search(quotes["renewal"].text):
        doubts.append(f"The renewal may cover only the {named.group().strip()}, not the whole contract.")
    if first := quotes.get("first_term"):
        lasts = next((m for m in PERIOD.finditer(first.text) if m["unit"].lower() != "day"), None)
        begins = [_COMMENCES.search(first.text), _LASTS_FROM.search(first.text[lasts.end():]) if lasts else None]
        for match in filter(None, begins):
            at = re.compile(r"(?:the\s+)?").match(match.string, match.start("what")).end()
            if not _KNOWN_DAY.search(match["what"]) and not DATE.match(match.string, at):
                doubts.append(f'The first term counts from "{" ".join(match["what"].split()[:7])}", and that date is not known.')
                break
        if re.search(r"\b(?:later|earlier|longer|shorter|latest|earliest)\s+(?:of|to\s+occur)\b", first.text, re.I):
            doubts.append("The first term depends on which of several events comes first or last.")


_CUE = re.compile(r"\b(?:made|entered|dated|effective|as\s+of|executed|signed|commenc\w+|begin\w*|this|means?)\b[^.;]{0,30}$", re.I)
_OTHER_PAPER = re.compile(r"[\"“][^\"”]{3,40}Agreement[\"”]\s+(?:means|shall\s+mean)", re.I)


_DEFINED = re.compile(r"Effective\s+Date[\"”']*\s+(?:shall\s+)?(?:means?|is|be)\b", re.I)


def _start(text: str, hits: dict[str, list[Hit]], quotes: dict[str, Quote], doubts: list[str]) -> date | None:
    """The stated effective date, or else the date of the agreement."""
    found: dict[str, date] = {}
    if (first := quotes.get("first_term")) and (begins := _COMMENCES.search(first.text)):
        at = re.compile(r"(?:the\s+)?").match(first.text, begins.start("what")).end()
        if (match := DATE.match(first.text, at)) and (day := date_of(match)):
            quotes["start"] = first
            return day
    for question in (EFFECTIVE, AGREED):
        for hit in hits[question]:
            passage = hit.passage.text
            if hit.score < 0.2:
                break
            if _OTHER_PAPER.search(passage):
                continue
            days = []
            for match in DATE.finditer(passage):
                before = passage[max(0, match.start() - 45):match.start()]
                if (day := date_of(match)) and not _ENDS.search(before):
                    days.append((bool(_CUE.search(before)), day))
            if days and not any(cue for cue, _ in days):
                doubts.append("Nothing in the text says that this date is the start date.")
            days = [day for cue, day in days if cue] or [day for _, day in days]
            if days:
                found[question] = days[0]
                if len(set(days)) > 1:
                    doubts.append("More than one possible start date is mentioned.")
                quotes.setdefault("start", _quote(hit))
                break
    if EFFECTIVE not in found and (said := _DEFINED.search(text)) and (match := DATE.search(text, said.end(), said.end() + 60)) and (day := date_of(match)):
        found[EFFECTIVE] = day
        quotes["start"] = Quote(said.start(), match.end(), text[said.start():match.end()])
    if len(set(found.values())) > 1:
        doubts.append("The effective date and the signing date are different.")
    return found.get(EFFECTIVE) or found.get(AGREED)
