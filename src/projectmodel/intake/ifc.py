"""The building read from the floor plans, as an IFC4 file other tools can open (Revit, BlenderBIM, any IFC viewer).

What is written is what was read, no more:

    IfcBuildingStorey   one per floor that has a scale, in the common frame the floors were lined up in
    IfcSpace            one per room that has an outline: its outline from the drawing's lines, as a solid
    IfcAnnotation       the floor's wall lines as drawn (a footprint curve set): the plan shows a wall's faces, and
                        a wall's make-up and thickness are not invented here
    property sets       where each thing came from: sheet, method, confidence, how the room closed

Lengths are metres. The storey height is not on a mechanical plan: STOREY_FT is assumed and the file says so in
each storey's description. This is an output file (CLAUDE.md §8), not a write-back.
"""
from __future__ import annotations

import base64
import uuid
from array import array
from datetime import datetime, timezone

from .twin import STOREY_FT

FT = 0.3048
B64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
NS = uuid.UUID("6f1f0d0a-3c0b-4a55-9a65-70726f6a6d64")


def guid(*parts) -> str:
    """An IFC GlobalId (22 characters) that stays the same for the same thing on every export."""
    n = uuid.uuid5(NS, "|".join(str(p) for p in parts)).int
    out = []
    for _ in range(22):
        out.append(B64[n & 63])
        n >>= 6
    out[-1] = B64[B64.index(out[-1]) & 3]  # the first character of a GlobalId carries 2 bits
    return "".join(reversed(out))


def _s(text) -> str:
    t = str(text or "").replace("\\", "\\\\").replace("'", "''")
    return "'" + "".join(c if 32 <= ord(c) < 127 else f"\\X2\\{ord(c):04X}\\X0\\" for c in t) + "'"


def _f(v: float) -> str:
    t = f"{v:.4f}".rstrip("0")
    return t + "0" if t.endswith(".") else t


def unpack(b64: str, crop) -> list[tuple[float, float, float, float]]:
    """Segments packed by floor_geometry.pack, back in PDF points."""
    a = array("h")
    a.frombytes(base64.b64decode(b64 or ""))
    w, h = crop[2] - crop[0], crop[3] - crop[1]
    return [(crop[0] + a[i] / 32767 * w, crop[1] + a[i + 1] / 32767 * h, crop[0] + a[i + 2] / 32767 * w,
             crop[1] + a[i + 3] / 32767 * h) for i in range(0, len(a) - 3, 4)]


class _File:
    def __init__(self):
        self.lines: list[str] = []

    def add(self, text: str) -> str:
        self.lines.append(f"#{len(self.lines) + 1}={text};")
        return f"#{len(self.lines)}"


def export(b: dict, name: str = "Building") -> tuple[str, dict]:
    """(the IFC4 file as text, counts). `b` is intake.model.building()."""
    f = _File()
    origin = f.add("IFCCARTESIANPOINT((0.,0.,0.))")
    up = f.add("IFCDIRECTION((0.,0.,1.))")
    axis = f.add(f"IFCAXIS2PLACEMENT3D({origin},$,$)")
    ctx = f.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-5,{axis},$)")
    units = f.add("IFCUNITASSIGNMENT(({},{},{},{}))".format(
        f.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)"), f.add("IFCSIUNIT(*,.AREAUNIT.,$,.SQUARE_METRE.)"),
        f.add("IFCSIUNIT(*,.VOLUMEUNIT.,$,.CUBIC_METRE.)"), f.add("IFCSIUNIT(*,.PLANEANGLEUNIT.,$,.RADIAN.)")))
    project = f.add(f"IFCPROJECT('{guid(name, 'project')}',$,{_s(name)},$,$,$,$,({ctx}),{units})")
    world = f.add(f"IFCLOCALPLACEMENT($,{axis})")
    site = f.add(f"IFCSITE('{guid(name, 'site')}',$,'Site',$,$,{world},$,$,.ELEMENT.,$,$,$,$,$)")
    bldg = f.add(f"IFCBUILDING('{guid(name, 'building')}',$,{_s(name)},$,$,{world},$,$,.ELEMENT.,$,$,$)")
    f.add(f"IFCRELAGGREGATES('{guid(name, 'rel-site')}',$,$,$,{project},({site}))")
    f.add(f"IFCRELAGGREGATES('{guid(name, 'rel-bldg')}',$,$,$,{site},({bldg}))")

    def props(owner: str, key: str, values: dict) -> None:
        ps = [f.add(f"IFCPROPERTYSINGLEVALUE({_s(k)},$,IFCLABEL({_s(v)}),$)") for k, v in values.items() if v not in (None, "")]
        if ps:
            pset = f.add(f"IFCPROPERTYSET('{guid(name, key, 'pset')}',$,'ProjectModel_Source',$,({','.join(ps)}))")
            f.add(f"IFCRELDEFINESBYPROPERTIES('{guid(name, key, 'rel-pset')}',$,$,$,({owner}),{pset})")

    counts = {"storeys": 0, "spaces": 0, "wall_lines": 0, "skipped_floors": []}
    storeys = []
    level = 0
    order = sorted(b["floors"], key=lambda fl: (fl["id"] == "RF", fl["id"].startswith("L"), fl["id"]))
    for fl in order:
        geo = fl.get("geo") or {}
        ppf = (geo.get("scale") or {}).get("pt_per_ft")
        crop = fl.get("crop")
        if not ppf or not crop:
            counts["skipped_floors"].append(fl["name"])
            continue
        k = FT / ppf                                    # metres per PDF point
        X = lambda x: (x - crop[0]) * k                 # noqa: E731
        Y = lambda y: (crop[3] - y) * k                 # noqa: E731 - a PDF's y runs down the page
        elev = level * STOREY_FT * FT
        level += 1
        height = STOREY_FT * FT
        at = f.add(f"IFCCARTESIANPOINT((0.,0.,{_f(elev)}))")
        place = f.add(f"IFCLOCALPLACEMENT({world},{f.add(f'IFCAXIS2PLACEMENT3D({at},$,$)')})")
        scale = geo["scale"]
        note = (f"Sheet {fl.get('sheet') or fl['page'] + 1}, scale {scale.get('text') or 'assumed'}; storey height "
                f"assumed {STOREY_FT:g} ft, not read from the drawings")
        st = f.add(f"IFCBUILDINGSTOREY('{guid(name, fl['id'])}',$,{_s(fl['name'])},{_s(note)},$,{place},$,$,.ELEMENT.,{_f(elev)})")
        storeys.append(st)
        counts["storeys"] += 1
        props(st, fl["id"], {"File": fl["file"], "Sheet": fl.get("sheet"), "Page": fl["page"] + 1,
                             "Scale": scale.get("text") or "assumed 1/4 inch to the foot",
                             "ScaleMethod": scale.get("method"), "StoreyHeight": "assumed"})
        spaces = []
        for r in b["rooms"]:
            o = r.get("outline") or {}
            poly = o.get("polygon") or []
            if r["floor"] != fl["id"] or len(poly) < 3 or o.get("status") == "open":
                continue
            pts = [f.add(f"IFCCARTESIANPOINT(({_f(X(x))},{_f(Y(y))}))") for x, y in poly]
            line = f.add(f"IFCPOLYLINE(({','.join(pts + pts[:1])}))")
            prof = f.add(f"IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,{line})")
            solid = f.add(f"IFCEXTRUDEDAREASOLID({prof},{axis},{up},{_f(height)})")
            rep = f.add(f"IFCSHAPEREPRESENTATION({ctx},'Body','SweptSolid',({solid}))")
            shape = f.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")
            sp_place = f.add(f"IFCLOCALPLACEMENT({place},{axis})")
            sp = f.add(f"IFCSPACE('{guid(name, fl['id'], r['number'])}',$,{_s(r['number'])},$,$,{sp_place},{shape},"
                       f"{_s(r['name'])},.ELEMENT.,.SPACE.,$)")
            spaces.append(sp)
            props(sp, f"{fl['id']}/{r['number']}", {
                "Method": o.get("method"), "Confidence": o.get("conf"), "Outline": o.get("status"),
                "AreaSqFt": o.get("area_sqft"), "OnDrawnLines": o.get("on_lines"), "Why": o.get("why"),
                "SharesAreaWith": ", ".join(o.get("shares_with") or []), "Units": ", ".join(r.get("units") or []),
                "Status": r.get("status")})
        if spaces:
            f.add(f"IFCRELAGGREGATES('{guid(name, fl['id'], 'spaces')}',$,$,$,{st},({','.join(spaces)}))")
            counts["spaces"] += len(spaces)
        segs = unpack(geo.get("walls", ""), crop)
        if segs:
            lines = []
            for a, c, d, e in segs:
                p1 = f.add(f"IFCCARTESIANPOINT(({_f(X(a))},{_f(Y(c))}))")
                p2 = f.add(f"IFCCARTESIANPOINT(({_f(X(d))},{_f(Y(e))}))")
                lines.append(f.add(f"IFCPOLYLINE(({p1},{p2}))"))
            cs = f.add(f"IFCGEOMETRICCURVESET(({','.join(lines)}))")
            rep = f.add(f"IFCSHAPEREPRESENTATION({ctx},'FootPrint','GeometricCurveSet',({cs}))")
            shape = f.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")
            an_place = f.add(f"IFCLOCALPLACEMENT({place},{axis})")
            an = f.add(f"IFCANNOTATION('{guid(name, fl['id'], 'walls')}',$,'Wall lines',"
                       f"{_s('The faces of the walls as drawn on ' + str(fl.get('sheet') or 'the plan'))},$,{an_place},{shape})")
            f.add(f"IFCRELCONTAINEDINSPATIALSTRUCTURE('{guid(name, fl['id'], 'contains')}',$,$,$,({an}),{st})")
            roles = ", ".join(f"{g['id']} {g['role']} ({g['method']})" for g in geo.get("groups", [])[:8])
            props(an, f"{fl['id']}/walls", {"Lines": len(segs), "DrawingStyles": roles})
            counts["wall_lines"] += len(segs)
    if storeys:
        f.add(f"IFCRELAGGREGATES('{guid(name, 'rel-storeys')}',$,$,$,{bldg},({','.join(storeys)}))")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    head = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView_V1.2]'),'2;1');\n"
            f"FILE_NAME({_s(name + '.ifc')},'{stamp}',(''),(''),'projectmodel','projectmodel','');\n"
            "FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n")
    return head + "\n".join(f.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n", counts
