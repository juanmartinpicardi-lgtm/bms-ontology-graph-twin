"""D8's output in the D12 Outputs hub: the Niagara package (step 1 tag file, step 2 station skeleton, the checks).

Built from the project's point schedule and I/O plan (iolist/, D3), like D3's outputs, so `depends` is the same.
Unconfirmed points are left out of the station and listed, marked "proposed", in the tag file (package.LEFT_OUT_NOTE);
the card says how many.
"""
from __future__ import annotations

import json

from ..iolist.project import load
from ..outputs import Built, Output, register
from . import package

DEPENDS = ("intake", "nodes:equipment")


def _available(ctx) -> str | None:
    doc = load(ctx.project)
    if not doc:
        return "no point schedule yet: build it on the Point schedule page (the station is made from its I/O plan)"
    return None


def _readiness(ctx):
    doc = load(ctx.project)
    if not doc:
        return None
    rows = [r for r in doc["rows"] if r.get("status") in ("confirmed", "proposed")]
    return sum(r["status"] != "confirmed" for r in rows), len(rows)


def build(ctx) -> Built:
    doc = load(ctx.project)
    pk = package.build(doc, ctx.km)
    site = ctx.site
    tags = ctx.sheet("niagara_tags", "Niagara tags (step 1)", package.TAG_COLUMNS, pk["tag_rows"])
    points = ctx.sheet("niagara_points", "Niagara points (step 2)", package.POINT_COLUMNS, pk["point_rows"])
    files = [ctx.file(f"{site}_station.bog", pk["bog"], "Station skeleton (.bog, step 2)")]
    files += ctx.tables("niagara_tags", [tags], formats=("csv",))
    files += ctx.tables("niagara_points", [points], formats=("csv",))
    files.append(ctx.file("niagara_checks.json", json.dumps(pk["checks"], indent=1, default=str),
                          "Checks run on the station (JSON)"))
    notes = list(pk["notes"])
    if not pk["checks"]["ok"]:
        notes.insert(0, "A check failed: see niagara_checks.json before sending the station anywhere.")
    return Built(files, unconfirmed=pk["unconfirmed"], total=pk["total"], notes=notes)


register(Output(id="niagara_package", title="Niagara package", package="D8", group="Tool imports",
                description="Step 1: Haystack and Brick tags for every point and equipment folder (CSV). Step 2: a "
                            "new station skeleton (.bog): a folder per equipment, BACnet proxy points per controller "
                            "and trunk, histories and alarms. Unconfirmed points are left out of the station and "
                            "listed as proposed in the tag file.",
                formats=("bog", "csv", "json"), depends=DEPENDS, build=build, available=_available,
                readiness=_readiness, order=40))
