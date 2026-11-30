"""The station steps 3 and 4 build on: its equipment folders and points, each point with its ord, its class and what
it says, in one shape whether the station is our own skeleton (step 2) or an existing station a person uploaded.

    host = from_skeleton(st, doc)              # step 2's station, built from the confirmed I/O plan
    host = from_store(store, project, data)    # an existing station registered for write-back (writeback.register):
                                               # classes from the graph project its points were mapped into
    host.units[0].points[0].ord                # "station:|slot:/Drivers/BacnetNetwork/MSTP_1/AHU01_C/points/AHU01/SF_C"

Wiresheet logic (wiresheet.py) links to these points; the graphics (graphics.py) bind to their ords. Only what the
station really holds is here, so neither can point at a slot that does not exist.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import bog
from .model import find, station_graph


@dataclass
class HostPoint:
    path: str                 # slot path in the station
    name: str                 # slot name ("SF-C")
    label: str                # what it is in words ("Supply fan start/stop"); the name when nothing better
    cls: str | None           # Brick class from the graph
    kind: str                 # numeric | boolean | enum | string | other
    type: str                 # Niagara type ("control:BooleanWritable")
    writable: bool
    units: str | None = None
    status: str = "confirmed"
    id: str = ""              # our id (iolist row id, or the graph node id)

    @property
    def ord(self) -> str:
        return f"station:|slot:{self.path}"


@dataclass
class HostUnit:
    tag: str                  # the unit's tag ("AHU01")
    cls: str | None           # its class
    family: str               # the setup's family (ahu, vav, fvav, chiller, pump, system...) or the template's id
    path: str                 # its equipment folder's slot path
    points: list[HostPoint] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)   # a plant: the units it runs
    status: str = "confirmed"


@dataclass
class Host:
    name: str                 # station name for file names ("troop_d", "nhaystack_simple")
    data: bytes               # the station file (.bog) as it is
    units: list[HostUnit]
    source: str = ""          # where it came from, in words

    def tree(self) -> tuple[bog.Comp, dict]:
        return bog.read(self.data)

    def unit(self, tag: str) -> HostUnit | None:
        n = norm(tag)
        return next((u for u in self.units if norm(u.tag) == n), None)


def norm(tag: str) -> str:
    """Tags as the I/O plan compares them: letters and digits, leading zeros dropped (VAV01 = VAV-1)."""
    s = re.sub(r"[^A-Z0-9]", "", str(tag).upper())
    return re.sub(r"(?<=[A-Z])0+(?=\d)", "", s)


def from_skeleton(st, doc: dict) -> Host:
    """Step 2's station: every equipment folder with its confirmed points (skeleton.Station rows)."""
    fam = {u["tag"]: u.get("family") or "" for u in doc.get("units", [])}
    parts = {u["tag"]: list(u.get("parts") or []) for u in doc.get("units", [])}
    units: dict[str, HostUnit] = {}
    for e in st.equipment:
        units[e["path"]] = HostUnit(e["unit"], e["class"], fam.get(e["unit"], ""), e["path"],
                                    parts=parts.get(e["unit"], []))
    for r in st.rows:
        path = r["ord"].split("|slot:", 1)[1]
        folder = path.rsplit("/", 1)[0]
        u = units.get(folder)
        if u is None:
            continue
        kind = st.expected["points"][path]["kind"]
        u.points.append(HostPoint(path, r["name"], r.get("label") or r["name"], r.get("brick_class") or None, kind,
                                  r["type"], r["type"].endswith("Writable"), r.get("units") or None, r["status"],
                                  r["id"]))
    return Host(doc["project"].split("/")[0], st.data, list(units.values()), "station skeleton (step 2)")


def from_store(store, project: str, data: bytes, name: str, km=None) -> Host:
    """An existing station whose points were mapped into the graph project `project` (writeback.register): each
    equipment folder with the points the graph puts on it, their class and status from the graph (rejected ones are
    left out). A unit's family is its template's id, from its class (equipment_view.template_for)."""
    root, _ = bog.read(data)
    g = station_graph(root)
    nodes = {r["id"]: dict(r) for r in store.nodes(project)}
    units: dict[str, HostUnit] = {}
    for path, pt in sorted(g["points"].items()):
        n = nodes.get(f"pt:{path}")
        if n is None or n["status"] == "rejected":
            continue
        folder = pt["equipment"] or path.rsplit("/", 1)[0] or "/"
        if folder not in units:
            eq_name = g["equipment"].get(folder, {}).get("name") or bog.unescape(folder.rsplit("/", 1)[-1]) or name
            eq = _equipment_node(store, project, n["id"], nodes)
            cls = eq["class"] if eq else None
            fam = ""
            if km is not None:
                from ..equipment_view import template_for
                t = template_for(cls, eq_name, None, km)
                fam = t.id if t else ""
            units[folder] = HostUnit(eq_name, cls, fam, folder, status=eq["status"] if eq else "proposed")
        c = find(root, path)
        label = (pt["tags"].get("hs:dis") or pt["tags"].get("n:displayName") or n.get("label") or pt["name"])
        units[folder].points.append(HostPoint(path, pt["name"], label, n["class"] or None, pt["kind"], c.type,
                                              bool(c.type and c.type.endswith("Writable")), pt["units"],
                                              n["status"], n["id"]))
    return Host(name, data, list(units.values()), f"existing station {name}")


def mapped(km, name: str, data: bytes, *, person: str = "steps 3 and 4 (scripted)", confirm_all: bool = True) -> Host:
    """An existing station read and mapped in a throwaway store, as writeback.register maps an uploaded one, its
    classified points confirmed (a stand-in for a person's review: the test pack and the tests)."""
    import tempfile
    from pathlib import Path

    from .. import review
    from ..db import blobs
    from ..db.store import Store
    from . import writeback as wb
    with tempfile.TemporaryDirectory() as tmp:
        old = blobs.get_blobs
        blobs.get_blobs = lambda: blobs.LocalBlobs(Path(tmp))
        try:
            st = Store(":memory:")
            rec = wb.register(st, km, "steps34", name, data, person=person, source="scripted")
            if confirm_all:
                ids = [n["id"] for n in st.nodes(rec["project"]) if n["status"] == "proposed" and n["class"]]
                review.accept(st, rec["project"], ids, person)
            return from_store(st, rec["project"], data, name, km)
        finally:
            blobs.get_blobs = old


def _equipment_node(store, project: str, point_id: str, nodes: dict) -> dict | None:
    for e in store.edges(project, "hasPoint"):
        if e["dst"] == point_id and e["status"] != "rejected":
            return nodes.get(e["src"])
    return None


def logic_parent(root: bog.Comp) -> tuple[bog.Comp, str]:
    """Where generated logic goes: the station's root, or in a template, the component holding its Drivers."""
    queue = [(root, "")]
    while queue:
        c, path = queue.pop(0)
        if c.child("Drivers") is not None:
            return c, path
        queue += [(k, f"{path}/{bog.escape(k.name)}") for k in c.children if k.tag == "p" and k.type and k.name]
    return root, ""
