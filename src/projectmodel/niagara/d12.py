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


# steps 3 and 4 -------------------------------------------------------------------------------------------------------

def host_of(project: str, km, doc: dict | None = None):
    """Step 2's station for the project, as steps 3 and 4 build on it."""
    from . import host as H
    from . import skeleton
    doc = doc or load(project)
    return H.from_skeleton(skeleton.build(doc, km), doc)


def logic_targets(site: str, host) -> tuple[list, list[str]]:
    """The units to write logic for: the guided setup's sequences (as the system test reads them), or, with no
    sequence read, each unit with a recipe on the library's defaults alone."""
    from pathlib import Path

    from ..intake import state
    from . import wiresheet as W
    it = state.Intake(site, root=Path(state.INTAKE_DIR))
    if it.s and it.done("sequences"):
        site, statuses = W.site_from_intake(it)
        targets = W.targets_from_site(site, statuses)
        if targets:
            return targets, []
    return W.targets_by_class(host), ["No sequence of operation read for this building: the logic rests on the "
                                      "Guideline 36 and library defaults alone, every block saying so."]


def build_logic(ctx) -> Built:
    from . import wiresheet as W
    host = host_of(ctx.project, ctx.km)
    targets, notes = logic_targets(ctx.site, host)
    out = W.build(host, targets, ctx.km)
    site = ctx.site
    sheet = ctx.sheet("niagara_logic", "Wiresheet logic (step 3)", W.MAP_COLUMNS, out["rows"])
    files = [ctx.file(f"{site}_logic.bog", out["bog"], "Station with wiresheet logic (.bog, step 3)")]
    files += ctx.tables("niagara_logic", [sheet], formats=("csv",))
    files.append(ctx.file("logic_map.json", W.map_json(out), "Every block with the sequence facts it came from (JSON)"))
    files.append(ctx.file("logic_checks.json", json.dumps(out["checks"], indent=1, default=str),
                          "Checks run on the logic station (JSON)"))
    sm = out["summary"]
    notes = notes + list(out["plan"].notes)
    notes.append(f"{sm['blocks']} blocks and {sm['links']} links for {sm['units']} units; {sm['open_inputs']} "
                 f"inputs left open (no point or fact for them), listed in logic_map.json.")
    if not out["checks"]["ok"]:
        notes.insert(0, "A check failed: see logic_checks.json before sending the station anywhere.")
    return Built(files, unconfirmed=sm["proposed"], total=sm["blocks"], notes=notes)


def build_graphics(ctx) -> Built:
    from . import graphics as G
    host = host_of(ctx.project, ctx.km)
    out = G.build(host, ctx.km)
    site = ctx.site
    files = [ctx.file(f"{site}_graphics.zip", G.zip_files(out["files"], f"{site}_graphics"),
                      "Px and HTML5 graphics, one per unit (zip, step 4)")]
    sheet = ctx.sheet("niagara_graphics", "Graphic bindings (step 4)", G.BINDING_COLUMNS, out["rows"])
    files += ctx.tables("niagara_graphics", [sheet], formats=("csv",))
    files.append(ctx.file("graphics_checks.json", out["files"]["checks.json"], "Checks run on the graphics (JSON)"))
    sm = out["summary"]
    notes = [f"{sm['units']} graphics, {sm['points']} bound points, {sm['with_template']} drawn from an equipment "
             "template."]
    if not out["checks"]["ok"]:
        notes.insert(0, "A check failed: see graphics_checks.json.")
    return Built(files, unconfirmed=sm["proposed"], total=sm["points"], notes=notes)


register(Output(id="niagara_logic", title="Niagara wiresheet logic", package="D8", group="Tool imports",
                description="Step 3: the station skeleton with kitControl logic per unit (loops, enables, resets, "
                            "setpoints) linked to its points, each block citing the sequence statement it came from. "
                            "Blocks from a proposed sequence are marked proposed.",
                formats=("bog", "csv", "json"), depends=DEPENDS, build=build_logic,
                available=_available, order=41))

register(Output(id="niagara_graphics", title="Niagara graphics", package="D8", group="Tool imports",
                description="Step 4: a Px graphic and an HTML5 page per unit, drawn from the equipment templates and "
                            "bound to the station's point ords.",
                formats=("zip", "csv", "json"), depends=DEPENDS, build=build_graphics, available=_available,
                order=42))
