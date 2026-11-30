"""The verified point-class score: right when the answer is the key's class, or a narrower Brick class that the
point's own Haystack tags agree with.

Why. Alpha's answer key was converted from Haystack tags by brickschema. Tags often cannot say as much as a Brick
class: Haystack has no tag for a damper's "position", so a 0-100% damper command is keyed Damper_Command, while the
mapper says Damper_Position_Command. The exact score counts that as wrong. The verified score counts it right, but
only when a check against the hidden tags passes, so a narrower class is never right on the mapper's say-so.

The check (one point):
  1. The answer is the key's class, or a class Brick declares the same (owl:equivalentClass: Brick 1.4 says
     Discharge_Air_Temperature_Sensor and Supply_Air_Temperature_Sensor are one class).              -> right
  2. The answer is a strict Brick subclass of the key's class, and every Brick tag of the answer's class is on the
     point: one of its Haystack tags, translated with brickschema's own table (the one the key was built with) and
     the few Haystack meanings below, or a tag Haystack has no word for (SILENT).                    -> right
  3. Anything else (another class, a broader class, a narrower class one of whose tags the point lacks) -> wrong.
So a Supply_Air_Temperature_Sensor needs air, temp, sensor and discharge (or supply) on the point: on a point tagged
"return air temp sensor" it is wrong, even though it is a subclass of the key's Air_Temperature_Sensor.

The tags are read from the ground truth (data/ground_truth/<site>/points.csv, column haystack_tags), which the mapper
never sees: the blind exports carry names and folders only. The ground-truth files are not changed. Sets whose key
has no Haystack tags (Troop D's key is hand-built from the submittal) have no verified score.
"""

from __future__ import annotations

from functools import lru_cache

from rdflib import Namespace
from rdflib.namespace import OWL

SH = Namespace("http://www.w3.org/ns/shacl#")
BRICK = Namespace("https://brickschema.org/schema/Brick#")

# Haystack tags whose meaning includes a Brick tag the tag table does not give (Haystack 4 tag definitions).
HAYSTACK_MEANS = {
    "discharge": {"supply"},   # Brick: Discharge_* classes are equivalent to Supply_* classes
    "supply": {"discharge"},
    "hotdeck": {"supply", "discharge", "hot", "deck"},   # "the duct that supplies heated air" in a dual-duct unit
    "colddeck": {"supply", "discharge", "cold", "deck"},  # "the duct that supplies cooled air"
    "occupied": {"occupancy"},  # Brick's Occupancy_* classes carry the tag Occupancy
}
# Brick tags Haystack has no tag for: a class carrying one can never be confirmed by tags, so it is not held against
# the answer. Kept short on purpose: every entry is a word Haystack 4 does not define.
SILENT = {
    "position": "Haystack has no position tag: a 0-100% damper or valve cmd is its position command",
}


def class_tags(km, cls: str) -> frozenset[str]:
    """A Brick class's tags (its sh:rule hasTag triples in Brick 1.4.4), lower case."""
    return _class_tags(km.graph, cls)


@lru_cache(maxsize=None)
def _class_tags(graph, cls: str) -> frozenset[str]:
    out = set()
    for rule in graph.objects(BRICK[cls], SH.rule):
        if (rule, SH.predicate, BRICK.hasTag) in graph:
            out |= {str(o).rsplit("#", 1)[-1].lower() for o in graph.objects(rule, SH.object)}
    return frozenset(out)


def same_class(km, a: str | None, b: str) -> bool:
    """The same class, or classes Brick declares equivalent."""
    if not a:
        return False
    g = km.graph
    return a == b or (BRICK[a], OWL.equivalentClass, BRICK[b]) in g or (BRICK[b], OWL.equivalentClass, BRICK[a]) in g


def point_tags(haystack_tags: str | list[str]) -> set[str]:
    """A point's Haystack markers as Brick tags: brickschema's table (as the key was built), plus HAYSTACK_MEANS."""
    from brickschema.tagmap import tagmap

    tags = haystack_tags.split() if isinstance(haystack_tags, str) else list(haystack_tags)
    out = set()
    for t in (x.lower() for x in tags):
        out |= {x.lower() for x in tagmap.get(t, [t])}
        out |= HAYSTACK_MEANS.get(t, set())
    return out


def verify(km, pred: str | None, key: str, haystack_tags: str | list[str] | None) -> tuple[bool, str]:
    """(right, why) for one point. `haystack_tags`: the point's hidden tags; None means the key has none, so only
    the same class (or a Brick equivalent) is right."""
    if same_class(km, pred, key):
        return True, "exact" if pred == key else "equivalent"
    if not pred or pred not in km.classes or key not in km.classes or not km.is_a(pred, key):
        return False, "other class"
    if haystack_tags is None:
        return False, "narrower, no tags to check"
    missing = sorted(class_tags(km, pred) - point_tags(haystack_tags) - set(SILENT))
    if missing:
        return False, "narrower, the tags do not say " + ", ".join(missing)
    return True, "narrower, the tags agree"
