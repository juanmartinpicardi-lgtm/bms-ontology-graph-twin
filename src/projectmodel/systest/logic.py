"""This building's control logic for one system: the numbers (setpoints, timers, limits) and the behaviours the system
test needs, each with where it comes from.

Order of evidence, per param:
    1. the building's sequence: a sentence of the sequence the rules read (intake/sequence_text.py), found by the
       param's `find` words, with the number in the right unit ("within 30 seconds of command" -> 30 s)
    2. the unit's schedule data (`attr`, e.g. a VAV box's cooling cfm)
    3. the default the library gives: ASHRAE Guideline 36 where it has one (source g36), else a stated library
       default (source library)
Per behaviour:
    stated     a sentence says it (topic and effect words): on, cited
    omitted    sentences speak of the topic but none says the effect: off, as the sequence is written; the step that
               needs it cites the default rule and the sentence that leaves it out
    default    the sequence is silent on the topic: on, per Guideline 36 (or the library)
The structured logic of W8 (intake/sequence_ai.py, `sequence_logic` in the setup's state) adds its relations as
evidence: a behaviour whose relation the model read is stated, cited to that relation.

`overrides` are the programmed logic when it differs from the sequence (a wrong timer in the controller, an
interlock not programmed). The expected values stay the sequence's; only the simulation uses the overrides.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .library import TIME_UNITS

WORD_NUMBERS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "sixty": 60, "every": 1}
UNIT_RX = [
    ("%RH", r"%\s*RH\b"),
    ("°F", r"(?:°\s*F?|deg(?:ree)?s?\.?(?:\s*F\b)?|def\s*F\b)"),
    ("in.wc", r"(?:in\.?\s*w\.?\s*c\.?|[”\"](?:\s*w\.?\s*c\.?)?)"),
    ("%", r"%"),
    ("gpm", r"gpm\b"), ("cfm", r"cfm\b"),
    ("s", r"(?:seconds?|secs?)\b"), ("min", r"(?:minutes?|mins?)\b"), ("h", r"(?:hours?|hrs?)\b"),
    ("day", r"days?\b"), ("week", r"weeks?\b"),
]
NUMBER = re.compile(r"(?P<neg>\bnegative\s+|\bminus\s+)?(?P<v>(?<![A-Za-z0-9.])[-+]?\d+(?:\.\d+)?|\b(?:" +
                    "|".join(WORD_NUMBERS) + r")\b)\s*(?P<u>" + "|".join(f"(?:{rx})" for _, rx in UNIT_RX) + r")?",
                    re.I)
CATEGORY = {"s": "time", "min": "time", "h": "time", "day": "time", "week": "time"}


def _unit_of(text: str) -> str | None:
    for unit, rx in UNIT_RX:
        if re.fullmatch(rx, text.strip(), re.I):
            return unit
    return None


def numbers(sentence: str) -> list[dict]:
    """Every number with a unit in a sentence: {value, unit, at} (times in their own unit). "zero" and "one week"
    count; a word number needs a unit or the word "zero" (minimum airflow set to zero)."""
    out = []
    for m in NUMBER.finditer(sentence):
        raw, u = m.group("v"), m.group("u")
        if raw.lower() in WORD_NUMBERS:
            v = float(WORD_NUMBERS[raw.lower()])
            if not u and raw.lower() != "zero":
                continue
        else:
            v = float(raw)
        unit = _unit_of(u) if u else None
        if m.group("neg"):
            v = -abs(v)
        out.append({"value": v, "unit": unit, "at": m.start(), "end": m.end()})
    return out


def to_unit(value: float, unit: str | None, want: str) -> float | None:
    """A found value in the param's unit; times convert (one week -> 604800 s), others must match."""
    if want in TIME_UNITS:
        if unit not in TIME_UNITS:
            return None
        return value * TIME_UNITS[unit] / TIME_UNITS[want]
    if want == "cfm" and unit is None:  # "minimum primary airflows set to zero": zero needs no unit
        return value if value == 0 else None
    return value if unit == want else None


def sentences(text: str) -> list[str]:
    """A section's sentences: numbered items (1. 2.), lettered items (a. b.) and full stops, keeping "(adj.)"."""
    text = " ".join(text.split())
    parts = re.split(r"(?:(?<=[a-z0-9%)”\"])\.\s+(?=[A-Z0-9(])|(?:^|\s)\d{1,2}\.\s+|(?:^|\s)[a-h]\.\s+)", text)
    return [p.strip(" .") for p in parts if p and len(p.strip()) > 3]


def _has(s: str, phrases) -> bool:
    low = s.lower()
    return any(p.lower() in low for p in ([phrases] if isinstance(phrases, str) else phrases))


@dataclass
class Fact:
    name: str
    kind: str                  # param | behaviour
    text: str                  # what it is, in plain words
    value: object              # number (times in seconds) or bool
    unit: str | None
    status: str                # stated | schedule | default | omitted | override
    source: str                # sequence | schedule | g36 | library | logic | override
    cites: list[dict] = field(default_factory=list)
    shown: str = ""            # the value as written ("30 s", "1 week", "on")

    def as_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "text": self.text, "value": self.value, "unit": self.unit,
                "shown": self.shown, "status": self.status, "source": self.source, "cites": self.cites}


def show(value, unit: str | None) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    if unit in TIME_UNITS:
        s = float(value)
        if s >= 86400 * 7 and s % (86400 * 7) == 0:
            w = int(s // (86400 * 7))
            return f"{w} week" + ("s" if w > 1 else "")
        if s >= 86400 and s % 86400 == 0:
            return f"{int(s // 86400)} days"
        if s >= 60 and s % 60 == 0:
            return f"{int(s // 60)} min"
        return f"{s:g} s"
    v = f"{float(value):g}"
    return f"{v} {unit}" if unit and unit != "-" else v


@dataclass
class Sequence:
    """The sequence of one system, as the rules read it: title, sections, extra full sentences, and where it is."""
    id: str
    title: str
    sections: list[dict]                 # {letter, title, text, bbox}
    extra: list[dict] = field(default_factory=list)   # {section, text}: full sentences (the reader's setpoints)
    src: dict = field(default_factory=dict)            # {file, page (0-based), sheet, bbox}
    relations: list[dict] = field(default_factory=list)  # W8 structured logic: {from, rel, to, section, why, ...}

    def sentences(self) -> list[tuple[dict, str]]:
        out, seen = [], []
        for sec in self.sections:
            for s in sentences(f"{sec['text']}"):
                out.append((sec, s))
                seen.append(s.lower())
        by_letter = {s["letter"]: s for s in self.sections}
        for x in self.extra:  # the reader keeps full sentences of the setpoints it saw; the section text may be cut
            s = " ".join(x["text"].split()).strip(" .")
            if not any(s.lower() in t for t in seen):
                out.append((by_letter.get(x["section"], {"letter": x["section"], "title": ""}), s))
                seen.append(s.lower())
        return out

    def cite(self, sec: dict, sentence: str) -> dict:
        page = self.src.get("page")
        return {"source": "sequence", "sequence": self.title, "section": sec.get("letter", ""),
                "section_title": sec.get("title", ""), "text": sentence, "file": self.src.get("file"),
                "page": page + 1 if isinstance(page, int) else None, "sheet": self.src.get("sheet"),
                "bbox": sec.get("bbox") or self.src.get("bbox")}


def _default_cite(d: dict) -> dict:
    return {"source": d["source"], "text": d["cite"]}


def _matches(sec: dict, s: str, find: dict) -> bool:
    if find.get("section") and not _has(sec.get("title", ""), find["section"]):
        return False
    if any(_has(s, w) for w in find.get("none", [])):
        return False
    return all(_has(s, group) for group in find.get("all", []))


def find_param(name: str, spec: dict, seq: Sequence | None) -> Fact | None:
    find = spec.get("find")
    if not find or seq is None:
        return None
    want = spec["unit"]
    for sec, s in seq.sentences():
        if not _matches(sec, s, find):
            continue
        nums = numbers(s)
        if near := find.get("near"):
            at = min((s.lower().find(p.lower()) for p in ([near] if isinstance(near, str) else near)
                      if p.lower() in s.lower()), default=-1)
            nums = [n for n in nums if n["at"] >= at] if at >= 0 else nums
        if after := find.get("followed_by"):  # the number must come just before one of these words ("20 °F outdoors")
            words = [after] if isinstance(after, str) else after
            nums = [n for n in nums if any(w.lower() in s[n["end"]:n["end"] + 12].lower() for w in words)]
        for n in nums if find.get("take", "first") == "first" else reversed(nums):
            v = to_unit(n["value"], n["unit"], want)
            if v is None:
                continue
            value = v * TIME_UNITS[want] if want in TIME_UNITS else v  # times in seconds
            return Fact(name, "param", spec["text"], value, want, "stated", "sequence", [seq.cite(sec, s)],
                        show(value, want))
    return None


def find_behaviour(name: str, spec: dict, seq: Sequence | None) -> Fact | None:
    find = spec.get("find") or {}
    if seq is None:
        return None
    topic_hits, stated = [], None
    span = int(find.get("span", 1))  # read the sentence with the next ones of its section ("... shut down. The
    sents = seq.sentences()          # cooling coil valve shall open ...")
    joined = [(sec, " ".join(x for (sc2, x) in sents[i:i + span] if sc2 is sec)) for i, (sec, _) in enumerate(sents)]
    for sec, s in joined:
        if find.get("section") and not _has(sec.get("title", ""), find["section"]):
            continue
        if find.get("topic") and not _has(s, find["topic"]):
            continue
        if not find.get("topic") and not find.get("effect"):
            continue
        topic_hits.append((sec, s))
        if all(_has(s, g) for g in find.get("effect", [])) and not any(_has(s, w) for w in find.get("none", [])):
            stated = (sec, s)
            break
    rel = find.get("relation")
    w8 = []
    if rel:
        for r in seq.relations:
            if r.get("rel") in rel.get("rel", [r.get("rel")]) and \
                    any(r.get("from", "").endswith("." + x) for x in rel.get("from", [])) and \
                    any(r.get("to", "").endswith("." + x) for x in rel.get("to", [])):
                w8.append({"source": "logic", "text": f"{r['from']} {r['rel']} {r['to']}" +
                           (f": {r['why']}" if r.get("why") else ""), "section": r.get("section", ""),
                           "sequence": seq.title, "method": r.get("method"), "confidence": r.get("confidence")})
    if stated:
        return Fact(name, "behaviour", spec["text"], True, None, "stated", "sequence",
                    [seq.cite(*stated), *w8], "on")
    if w8:
        return Fact(name, "behaviour", spec["text"], True, None, "stated", "logic", w8, "on")
    if topic_hits:
        sec, s = topic_hits[0]
        d = spec["default"]
        return Fact(name, "behaviour", spec["text"], False, None, "omitted", "sequence",
                    [_default_cite(d), seq.cite(sec, s) | {"note": "the sequence speaks of this but does not say it"}],
                    "off")
    return None


@dataclass
class Logic:
    system: str
    facts: dict[str, Fact]
    programmed: dict[str, object]       # what the simulation uses: the facts' values plus the overrides
    overrides: dict[str, object]

    def expected(self) -> dict[str, object]:
        return {k: f.value for k, f in self.facts.items()}

    def params(self) -> dict[str, float]:
        return {k: float(f.value) for k, f in self.facts.items() if f.kind == "param"}

    def as_dict(self) -> dict:
        return {"system": self.system, "facts": {k: f.as_dict() for k, f in self.facts.items()},
                "overrides": self.overrides}


def build(system: dict, seq: Sequence | None, attrs: dict | None = None, overrides: dict | None = None) -> Logic:
    """The logic for one system (one unit's schedule data for unit params)."""
    attrs = attrs or {}
    facts: dict[str, Fact] = {}
    for name, spec in system["params"].items():
        f = find_param(name, spec, seq)
        if f is None and spec.get("attr") and attrs.get(spec["attr"]) not in (None, ""):
            v = float(attrs[spec["attr"]])
            f = Fact(name, "param", spec["text"], v, spec["unit"], "schedule", "schedule",
                     [{"source": "schedule", "text": f"{attrs.get('tag', 'the unit')}: {spec['attr'].replace('_', ' ')} "
                       f"{show(v, spec['unit'])} ({attrs.get('schedule') or 'equipment schedule'})"}],
                     show(v, spec["unit"]))
        if f is None:
            d = spec["default"]
            v = float(d["value"]) * (TIME_UNITS[spec["unit"]] if spec["unit"] in TIME_UNITS else 1)
            f = Fact(name, "param", spec["text"], v, spec["unit"], "default", d["source"], [_default_cite(d)],
                     d.get("shown") or show(v, spec["unit"]))
        facts[name] = f
    for name, spec in system["behaviours"].items():
        f = find_behaviour(name, spec, seq)
        if f is None:
            d = spec["default"]
            f = Fact(name, "behaviour", spec["text"], bool(d.get("value", True)), None, "default", d["source"],
                     [_default_cite(d)], "on" if d.get("value", True) else "off")
        facts[name] = f
    overrides = dict(overrides or {})
    unknown = set(overrides) - set(facts)
    if unknown:
        raise KeyError(f"overrides for unknown params or behaviours: {sorted(unknown)}")
    programmed = {k: f.value for k, f in facts.items()}
    for k, v in overrides.items():
        f = facts[k]
        programmed[k] = bool(v) if f.kind == "behaviour" else float(v) * (
            TIME_UNITS[f.unit] if f.unit in TIME_UNITS else 1)
    return Logic(system["system"], facts, programmed, overrides)
