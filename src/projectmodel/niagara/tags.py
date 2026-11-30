"""Haystack and Brick tags for a station's points and equipment, from our classes (knowledge_model/niagara/tagging.yaml).

Rules only. A point's Haystack tags are the words of its Brick class and its Brick tags, mapped to Haystack and kept
only when Niagara's own Haystack dictionary has them (read from a real station, so a tag we write is one the station
knows); the Brick class goes in the ad hoc String tag brick:class.

    t = Tagger(km)
    t.point("Discharge_Air_Temperature_Sensor")   # {"hs:discharge": "M", "hs:air": "M", ..., "brick:class": "..."}
    t.equipment("VAV")                              # {"hs:equip": "M", "hs:vav": "M", "brick:class": "VAV"}

A tag's value is "M" for a marker (Niagara writes baja:Marker as M), else the string.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import rdflib
import yaml

from ..knowledge_model import KnowledgeModel
from . import bog

ROOT = Path(__file__).resolve().parents[3]
KM_NIAGARA = ROOT / "knowledge_model/niagara"
DICTIONARY_STATION = ROOT / "data/raw/niagara/nhaystack/importTestStation.xml"
BRICK = rdflib.Namespace("https://brickschema.org/schema/Brick#")
MARKER = "M"


@lru_cache(maxsize=1)
def haystack_dictionary() -> frozenset[str]:
    """The tag names of Niagara 4's Haystack dictionary, as a real station holds it."""
    root, _ = bog.read(DICTIONARY_STATION)
    hs = root.child("Services").child("TagDictionaryService").child("Haystack")
    return frozenset(c.name for c in hs.child("tagDefinitions").children)


@lru_cache(maxsize=1)
def rules() -> dict:
    return yaml.safe_load((KM_NIAGARA / "tagging.yaml").read_text())


class Tagger:
    def __init__(self, km: KnowledgeModel):
        self.km = km
        self.rules = rules()
        self.ns = self.rules["namespace"]
        self.brick_tag = self.rules["brick_tag"]
        self.vocab = haystack_dictionary()
        self._cache: dict[str, list[str]] = {}

    def _words(self, cls: str) -> list[str]:
        words = cls.split("_")
        try:
            words += [str(o).split("#")[-1] for o in self.km.graph.objects(BRICK[cls], BRICK.hasAssociatedTag)]
        except Exception:  # noqa: BLE001 - a BA extension class has no Brick tags
            pass
        return words

    def haystack(self, cls: str | None) -> list[str]:
        """The Haystack tag names for a point class, in a stable order, all in Niagara's dictionary."""
        if not cls:
            return ["point"]
        if cls in self._cache:
            return self._cache[cls]
        if cls in self.rules["classes"]:
            names = list(self.rules["classes"][cls])
        else:
            names = []
            for w in self._words(cls):
                m = self.rules["words"].get(w, w.lower() if w.lower() in self.vocab else None)
                if m and m not in names:
                    names.append(m)
            if "point" not in names:
                names.append("point")
            # one kind of point: a sensor, a setpoint or a command (Haystack wants exactly one)
            for kind in ("sp", "cmd", "sensor"):
                if kind in names:
                    names = [n for n in names if n not in {"sp", "cmd", "sensor"} - {kind}]
                    break
        names = [n for n in names if n in self.vocab]
        self._cache[cls] = names
        return names

    def equipment_haystack(self, cls: str | None) -> list[str]:
        table = self.rules["equipment"]
        names: list[str] = []
        if cls:
            hits = [k for k in table if k == cls or (k in self.km.classes and cls in self.km.classes
                                                      and self.km.is_a(cls, k))]
            best = next((k for k in hits if all(k == o or self.km.is_a(k, o) for o in hits)), None)
            names = list(table.get(best, [])) if best else []
        return [n for n in ["equip", *names] if n in self.vocab]

    def _with_brick(self, names: list[str], cls: str | None) -> dict[str, str]:
        tags = {f"{self.ns}:{n}": MARKER for n in names}
        if cls:
            tags[self.brick_tag] = cls
        return tags

    def point(self, cls: str | None) -> dict[str, str]:
        return self._with_brick(self.haystack(cls), cls)

    def equipment(self, cls: str | None) -> dict[str, str]:
        return self._with_brick(self.equipment_haystack(cls), cls)


def managed(tag: str) -> bool:
    """A tag D8 writes and may change: the Haystack namespace and brick:class (nothing else in a station)."""
    r = rules()
    return tag.startswith(f"{r['namespace']}:") or tag == r["brick_tag"]


def as_text(tags: dict[str, str]) -> str:
    """'hs:discharge hs:air ... brick:class=X' for a CSV cell or a diff line."""
    return " ".join(k if v == MARKER else f"{k}={v}" for k, v in tags.items())
