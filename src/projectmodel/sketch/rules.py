"""Rules that check and complete what the vision model read from a sketch (knowledge_model/name_rules/sketch.yaml).

    r = SketchRules.load()
    r.tag_class("CHWP-1")                 -> ("Chilled_Water_Pump", "prefix CHWP")
    r.tag_class("CWP-1", medium="cw")     -> ("Condenser_Water_Pump", "prefix CWP on cw lines")
    r.medium_of("CHWR")                   -> "chw"

What the rules decide, in order (topology.py applies them):
  tags     a tag written two ways is one unit (CHWP-1, CHWP 1, chwp-1)
  class    a tag prefix the rules know settles the class (the model's class is kept when the rules have none, or when
           it is a more specific class of the same kind); words written with a unit refine it (AIR-COOLED)
  medium   each line's medium from the words along it, else from the legend entry of its line style, else from the
           units it joins (a chiller to a tower is condenser water)
  pumps    a pump's class from the medium it moves, when its tag does not settle it (CWP, P)
  links    the relation and direction fit the classes: a controller is on a network, a controller controls a unit,
           the unit around is the whole (hasPart); a link the classes cannot have is dropped and counted
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

KM_DIR = Path(__file__).resolve().parents[3] / "knowledge_model"
RULES_FILE = KM_DIR / "name_rules" / "sketch.yaml"

CONTROLLERS = ("Field_Controller", "Supervisory_Controller")
NETWORKS = ("Field_Network",)
SYSTEMS = ("Chilled_Water_System", "Condenser_Water_System", "Hot_Water_System", "Water_System")
RELS = ("feeds", "hasPart", "isOnNetwork", "controls")
TAG = re.compile(r"^\s*([A-Za-z]+(?:/[A-Za-z]+)?)[\s\-_.]*0*(\d+)([A-Za-z]?)(?:[\-.](\d+))?\s*$")


def normal(tag: str) -> str:
    """One spelling per tag: upper case, no spaces, one dash between prefix and number (CHWP 1 -> CHWP-1)."""
    t = (tag or "").strip().upper().replace("–", "-").replace("—", "-")
    m = TAG.match(t)
    if not m:
        return re.sub(r"\s+", "", t)
    pre, num, suf, sub = m.groups()
    return f"{pre}-{int(num)}{suf}" + (f"-{int(sub)}" if sub else "")


def kind_of(cls: str | None) -> str:
    """The graph node kind for a class (db/store.py KINDS)."""
    if cls in CONTROLLERS:
        return "controller"
    if cls in NETWORKS:
        return "network"
    return "equipment"


@dataclass
class SketchRules:
    prefixes: dict
    words: dict
    media: dict
    pumps: dict
    candidates: list[str]

    @classmethod
    def load(cls, path: Path = RULES_FILE) -> "SketchRules":
        return _load(str(path))

    def prefix(self, tag: str) -> tuple[str, object] | None:
        t = normal(tag)
        m = TAG.match(t)
        head = m.group(1) if m else re.match(r"^[A-Z/]+", t).group(0) if re.match(r"^[A-Z/]+", t) else ""
        for p in sorted(self.prefixes, key=len, reverse=True):
            if head == p:
                return p, self.prefixes[p]
        return None

    def tag_class(self, tag: str, medium: str | None = None) -> tuple[str | None, str]:
        """The class a tag's prefix means on a sketch (and why), or (None, "") when the prefix is not a rule."""
        hit = self.prefix(tag)
        if not hit:
            return None, ""
        p, v = hit
        if isinstance(v, str):
            return v, f"prefix {p}"
        if medium and medium in (v.get("by_medium") or {}):
            return v["by_medium"][medium], f"prefix {p} on {medium} lines"
        return v.get("class"), f"prefix {p} (ambiguous: the medium decides)"

    def medium_of(self, text: str | None) -> str | None:
        """The medium named by words along a line, in a legend entry or a trunk's name."""
        t = f" {(text or '').upper()} "
        best = None
        for medium, words in self.media.items():
            for w in words:
                if re.search(rf"(?<![A-Z]){re.escape(w)}(?![A-Z])", t) and (best is None or len(w) > best[1]):
                    best = (medium, len(w))
        return best[0] if best else None

    def has_words(self, words: list[str] | str, which: str) -> bool:
        t = " ".join(words) if isinstance(words, list) else (words or "")
        t = f" {t.upper()} "
        return any(re.search(rf"(?<![A-Z]){re.escape(w)}(?![A-Z])", t) for w in self.words.get(which, []))


@functools.cache
def _load(path: str) -> SketchRules:
    d = yaml.safe_load(Path(path).read_text())
    return SketchRules({k.upper(): v for k, v in d["prefixes"].items()}, d.get("words", {}), d.get("media", {}),
                       d.get("pumps", {}), list(d.get("candidates", [])))


def check(km) -> list[str]:
    """Problems with the rules file against the knowledge model (every class it names must exist)."""
    r = SketchRules.load()
    names = set(r.candidates) | set(r.pumps.values())
    for v in r.prefixes.values():
        names |= {v} if isinstance(v, str) else {v.get("class"), *(v.get("by_medium") or {}).values()}
    return [f"name_rules/sketch.yaml: {c} is not a class in the knowledge model" for c in sorted(n for n in names if n)
            if c not in km.classes]
