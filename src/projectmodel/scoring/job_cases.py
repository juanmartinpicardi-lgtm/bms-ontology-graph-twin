"""The cases, keys and scorers of the model-job bake-offs (scoring/model_jobs.py), one block per job.

Keys live in tests/fixtures/model_jobs/<job>.json. A key built from a dev set's own answer key (Troop D's
ground_truth CSVs, Alpha's Haystack-derived classes, the scenario library) is written by `build_key(job)` (run
`scripts/eval.py <job> --build-key`), so it can be rebuilt and traced; a key we wrote by hand says so and names the
page or file each answer was read from. Dev sets only: Alpha, Troop D, msu_mbb, itd_d1_lab. Never liberty_boe.
"""
from __future__ import annotations

import base64
import csv
import difflib
import json
import re
from functools import cache
from pathlib import Path
from typing import Any

from ..ai import job_io as io
from .model_jobs import FIXTURES, ROOT, Case, Spec

TD_GT = ROOT / "data/ground_truth/troop_d"
TD_PKG = ROOT / "test_packages/troop_d"
TD_EXPORT = ROOT / "data/documents/troop_d/bms_export.csv"
SUBMITTAL = TD_PKG / "4_controls_submittal.pdf"
SCHEDULES = TD_PKG / "2_equipment_schedules.pdf"


def load(job: str) -> dict:
    return json.loads((FIXTURES / f"{job}.json").read_text())


def save(job: str, key: dict) -> Path:
    p = FIXTURES / f"{job}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(key, indent=1, ensure_ascii=False) + "\n")
    return p


@cache
def td_equipment() -> list[dict]:
    return list(csv.DictReader((TD_GT / "equipment.csv").open()))


@cache
def td_points() -> list[dict]:
    return list(csv.DictReader((TD_GT / "points.csv").open()))


@cache
def td_rooms() -> dict[str, dict]:
    return {r["space_id"]: r for r in csv.DictReader((TD_GT / "spaces.csv").open())}


def _img(path: Path, page: int, dpi: float = 110, crop=None, max_px: int = 3000) -> list[dict]:
    from ..intake import pdfdoc
    return [pdfdoc.page_image(path, page, dpi=dpi, crop=crop, max_px=max_px).block()]


def _page_text(path: Path, page: int) -> str:
    from ..intake import pdfdoc
    return "\n".join(l.text for l in pdfdoc.lines(pdfdoc.words(path, page), gap=1e9))


def _one(ok: bool, what: str, conf=None, got=None, want=None) -> dict:
    return {"what": what, "ok": bool(ok), "conf": conf, "got": got, "want": want}


def _norm(s: str | None) -> str:
    return io.norm_text(s or "")


# bms_headers --------------------------------------------------------------------------------------------------------
# Hand key: header variants we wrote by renaming the columns of Troop D's own export (data/documents/troop_d/
# bms_export.csv), in the styles of other front ends. The rows are Troop D's first rows under the new headers.

def bms_headers_cases() -> list[Case]:
    rows = list(csv.DictReader(TD_EXPORT.open(encoding="utf-8-sig")))[:4]
    out = []
    for v in load("bms_headers")["cases"]:
        ren = v["rename"]  # original header -> new header (None: dropped)
        headers = [ren.get(h, h) for h in rows[0] if ren.get(h, h)]
        if v.get("order"):
            headers = [h for h in v["order"] if h in headers] + [h for h in headers if h not in v["order"]]
        new_rows = [{ren.get(h, h): r[h] for h in r if ren.get(h, h)} for r in rows]
        if v.get("ref_from"):  # the reference column rebuilt in another front end's path form
            for r in new_rows:
                r[v["ref_from"]["header"]] = v["ref_from"]["format"].format(**r)
        out.append(Case(v["id"], "troop_d", v["source"], io.bms_headers_values(headers, new_rows), v["key"]))
    return out


def bms_headers_score(out, case: Case) -> list[dict]:
    got = {c["field"]: c for c in (out or {}).get("columns", [])}
    return [_one(f in got and got[f]["header"] == want, f, (got.get(f) or {}).get("confidence"),
                 (got.get(f) or {}).get("header"), want) for f, want in case.key.items()]


def bms_headers_rules(case: Case) -> dict:
    from ..intake.bms import _column
    headers = case.values["_headers"]
    return {"columns": [{"field": f, "header": _column(headers, f), "confidence": 1.0} for f in io.BMS_FIELDS]}


# same_unit ----------------------------------------------------------------------------------------------------------
# Built key (build_key): every Troop D unit in ground_truth/troop_d/equipment.csv against the devices of its BMS export;
# the answer is the unit's bms_name (the generator's record of which device is which unit), or none.

def _devices() -> list[str]:
    return list(dict.fromkeys(r["Device"] for r in csv.DictReader(TD_EXPORT.open(encoding="utf-8-sig"))))


def _short(dev: str) -> str:
    return dev.split(" (")[0]


def _close(tag: str, devices: list[str], n: int = 6) -> list[str]:
    from ..intake import tags
    t = tags.normal(tag) or _norm(tag)
    score = {d: difflib.SequenceMatcher(None, t.lower(), (tags.normal(_short(d)) or _norm(_short(d))).lower()).ratio()
             for d in devices}
    return sorted(devices, key=lambda d: (-score[d], d))[:n]


def build_same_unit() -> dict:
    devices = _devices()
    cases = []
    for r in td_equipment():
        a = json.loads(r["attrs"] or "{}")
        true = next((d for d in devices if _short(d) == r["bms_name"]), None) if r["bms_name"] else None
        cands = _close(r["tag"], devices)
        if true and true not in cands:
            cands = cands[:-1] + [true]
        context = (f"{r['brick_class'] or r['kind']} on {r['floor']}" + (f", part of {r['parent_equip_id'][3:]}"
                                                                         if r["parent_equip_id"] else "")
                   + "".join(f", {k} {v}" for k, v in list(a.items())[:3]))
        cases.append({"id": r["tag"], "tag": r["tag"], "document": f"drawing sheet {r['source_sheet']}",
                      "context": context, "candidates": cands, "key": true,
                      "source": f"data/ground_truth/troop_d/equipment.csv {r['equip_id']} (bms_name "
                                f"{r['bms_name'] or 'empty'})"})
    return {"job": "same_unit", "sets": ["troop_d"], "built_by": "scoring/job_cases.py build_same_unit",
            "about": "Each Troop D unit's drawing tag against the BMS export's devices (six closest by spelling, the "
                     "true one always among them); the key is the unit's bms_name from the answer key, or none.",
            "cases": cases}


def same_unit_cases() -> list[Case]:
    out = []
    for c in load("same_unit")["cases"]:
        ids = [(f"D{i + 1}", d) for i, d in enumerate(c["candidates"])]
        text, id_list = io.candidates_text(ids)
        key = next((i for i, d in ids if d == c["key"]), None)
        out.append(Case(c["id"], "troop_d", c["source"],
                        {"tag": c["tag"], "document": c["document"], "context": c["context"], "candidates": text,
                         "candidate_list": id_list, "_names": dict(ids)}, key))
    return out


def pick_score(out, case: Case) -> list[dict]:
    if out is None:
        return [_one(False, case.id, want=case.key)]
    return [_one(out["pick"] == case.key, case.id, out["confidence"], out["pick"], case.key)]


def same_unit_rules(case: Case) -> dict:
    from ..intake import tags
    t = tags.normal(case.values["tag"])
    hits = [i for i, d in case.values["_names"].items() if t and tags.normal(_short(d)) == t]
    return {"pick": hits[0] if len(hits) == 1 else None, "confidence": 1.0, "why": "same normal tag"}


# name_resolve -------------------------------------------------------------------------------------------------------
# Hand key: phrases we wrote, each resolved by reading Troop D's equipment.csv and spaces.csv (cited per phrase).

def _entities() -> list[tuple[str, str]]:
    rooms = td_rooms()
    out = []
    for r in td_equipment():
        if r["kind"] == "part":
            continue
        room = rooms.get(r["space_id"], {})
        where = f"room {room['number']} {room['name']}" if room.get("number") else (room.get("name") or r["space_id"])
        out.append((r["tag"], f"{r['tag']} ({r['brick_class']}, {r['floor']}, {where})"))
    return out


def name_resolve_cases() -> list[Case]:
    ents = _entities()
    ids = [(f"E{i + 1}", t) for i, (_, t) in enumerate(ents)]
    text, id_list = io.candidates_text(ids)
    by_tag = {tag: f"E{i + 1}" for i, (tag, _) in enumerate(ents)}
    out = []
    for c in load("name_resolve")["cases"]:
        key = by_tag[c["key"]] if c["key"] else None
        out.append(Case(c["id"], "troop_d", c["source"],
                        {"building": "Troop D Crime Lab", "phrase": c["phrase"], "candidates": text,
                         "candidate_list": id_list, "_tags": {v: k for k, v in by_tag.items()}}, key))
    return out


def name_resolve_rules(case: Case) -> dict:
    """The agent's own rule (agent_tools.find_nodes): the words as a tag, separators and leading zeros aside."""
    words = case.values["phrase"]
    compact = re.sub(r"(?<=[a-z])0+(?=\d)", "", re.sub(r"[^a-z0-9]", "", words.lower()))
    hits = [i for i, tag in case.values["_tags"].items()
            if re.sub(r"(?<=[a-z])0+(?=\d)", "", re.sub(r"[^a-z0-9]", "", tag.lower())) == compact]
    return {"pick": hits[0] if len(hits) == 1 else None, "confidence": 1.0, "why": "tag match"}


# document_digest ----------------------------------------------------------------------------------------------------
# Hand key: each dev file's category, checked by opening the file (which sheets, what kind of document).

def document_digest_cases() -> list[Case]:
    from .. import fileread, library
    from ..file_ai import digest_values
    out = []
    for c in load("document_digest")["cases"]:
        p = ROOT / c["path"]
        if not p.exists():
            continue  # a git-ignored dev file this checkout does not have: the report counts the cases it ran
        content = fileread.read(p.name, p.read_bytes())
        vals = digest_values(content, p.name, c["project"], list(library.CATEGORIES))
        blocks = _blocks(content)
        out.append(Case(c["id"], c["set"], c["source"], vals, c["accept"],
                        content=(lambda b=blocks: b) if blocks else None))
    return out


def _blocks(content) -> list[dict]:
    return [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(b).decode()}}
            for mt, b in content.images[:3]]


def document_digest_score(out, case: Case) -> list[dict]:
    got = (out or {}).get("category")
    return [_one(got in case.key, case.id, None, got, case.key)]


# snapshot_question --------------------------------------------------------------------------------------------------
# Hand key: questions we wrote about pages of the dev sets, each answer read on the page and cross-checked with the set's
# answer key where it has one (Troop D equipment.csv attrs, msu_mbb and itd_d1_lab plans.yaml).

def snapshot_cases() -> list[Case]:
    out = []
    for c in load("snapshot_question")["cases"]:
        p = ROOT / c["path"]
        if not p.exists():
            continue
        out.append(Case(c["id"], c["set"], c["source"],
                        {"picture": c["picture"], "question": c["question"]}, c["key"],
                        content=lambda p=p, c=c: _img(p, c["page"], dpi=c.get("dpi", 110), crop=c.get("crop"))))
    return out


def snapshot_score(out, case: Case) -> list[dict]:
    k = case.key
    if out is None:
        return [_one(False, case.id, want=k)]
    if k.get("value") is not None:
        v = out.get("value")
        if v is None:  # a value written only in the answer text
            m = re.search(r"-?\d[\d,]*\.?\d*", out["answer"])
            v = float(m.group().replace(",", "")) if m else None
        ok = v is not None and abs(float(v) - k["value"]) <= 0.01 * abs(k["value"]) + 1e-9
        got = v
    else:
        a = _norm(out["answer"])
        ok = any(_norm(x) and _norm(x) in a for x in k["accept"])
        got = out["answer"]
    return [_one(ok, case.id, out["confidence"], got, k.get("value", k.get("accept")))]


# schedule_layout ----------------------------------------------------------------------------------------------------
# Built key: each Troop D schedule on M-401 that holds units of the answer key; every row's expected values are the
# unit's attrs in ground_truth/troop_d/equipment.csv (the generator's record of M-401, cited per unit). The model sees
# the title, the header words and three rows; its layout is applied to every row by the rules (schedules._apply).

ATTR_FIELD = {"make": "make", "model": "model", "supply_cfm": "supply_cfm", "outside_cfm": "outside_cfm",
              "exhaust_cfm": "exhaust_cfm", "preheat_kw": "preheat_kw", "cooling_mbh": "cooling_mbh",
              "chw_gpm": "chw_gpm", "tons": "tons", "gpm": "gpm", "ewt": "ewt_f", "lwt": "lwt_f",
              "head_ft": "head_ft", "hp": "hp", "inlet_in": "inlet", "cooling_cfm": "cooling_cfm",
              "min_cfm": "min_cfm", "heating_cfm": "heating_cfm", "heat_kw": "heat_kw", "unit_size": "unit_size",
              "outdoor": "outdoor_model", "indoor": "indoor_model", "kw": "kw"}


def _schedules(path: Path, page: int) -> list[dict]:
    """The schedules on a page: title, header text, rows (tag + cells), as the rules split them."""
    from ..intake import pdfdoc, schedules, tags
    ws = pdfdoc.words(path, page)
    lines = pdfdoc.lines(ws, gap=45)
    titles = [l for l in lines if "SCHEDULE" in l.text and l.words[0].size >= 8 and not tags.parse(l.words[0].text)]
    groups: dict[str, dict] = {}
    for row in schedules._rows(ws):
        t = schedules._title_for(row, titles)
        if t is None:
            continue
        title = re.sub(r"\s+\d+\.\s.*$", "", t.text).strip()
        g = groups.setdefault(title, {"title": title, "title_box": t.bbox, "rows": []})
        g["rows"].append(row)
    for g in groups.values():
        rows = sorted(g["rows"], key=lambda r: r.words[0].top)
        x0, x1 = min(r.bbox[0] for r in rows) - 10, max(r.bbox[2] for r in rows) + 10
        top, first = g["title_box"][3], rows[0].words[0].top
        head = [w for w in ws if top < w.top < first - 1 and x0 <= w.x0 <= x1]
        g["header"] = "\n".join(l.text for l in pdfdoc.lines(head, gap=30)) if head else ""
        g["rows"] = [{"tag": r.words[0].text, "cells": [w.text for w in r.words[1:]],
                      "text": " ".join(w.text for w in r.words)} for r in rows]
    return list(groups.values())


def build_schedule_layout() -> dict:
    from ..intake import tags
    eq = {tags.normal(r["tag"]): r for r in td_equipment() if tags.normal(r["tag"])}
    cases = []
    for g in _schedules(SCHEDULES, 0):
        rows = []
        for r in g["rows"]:
            e = eq.get(tags.normal(r["tag"]) or "")
            attrs = {ATTR_FIELD[k]: v for k, v in json.loads((e or {}).get("attrs") or "{}").items() if k in ATTR_FIELD}
            if e and attrs:
                rows.append({"tag": r["tag"], "want": attrs, "unit": e["equip_id"]})
        if rows:
            cases.append({"id": re.sub(r"[^a-z0-9]+", "_", g["title"].lower()).strip("_"), "title": g["title"],
                          "page": 0, "rows": rows,
                          "source": f"test_packages/troop_d/2_equipment_schedules.pdf sheet M-401, '{g['title']}'; "
                                    "values: data/ground_truth/troop_d/equipment.csv attrs"})
    return {"job": "schedule_layout", "sets": ["troop_d"], "built_by": "scoring/job_cases.py build_schedule_layout",
            "about": "Each Troop D schedule on M-401 holding units of the answer key: the values each row must give "
                     "(equipment.csv attrs, the generator's record of M-401) once a layout is applied to it.",
            "cases": cases}


def schedule_layout_cases() -> list[Case]:
    by_title = {g["title"]: g for g in _schedules(SCHEDULES, 0)}
    out = []
    for c in load("schedule_layout")["cases"]:
        g = by_title[c["title"]]
        vals = io.schedule_layout_values(c["title"], g["header"], [r["text"] for r in g["rows"][:3]])
        vals["_cells"] = {r["tag"]: r["cells"] for r in g["rows"]}
        out.append(Case(c["id"], "troop_d", c["source"], vals, c["rows"]))
    return out


def _same_value(got, want) -> bool:
    if got is None:
        return False
    if isinstance(want, (int, float)):
        m = re.search(r"\d+\.?\d*", str(got).replace(",", ""))
        return bool(m) and abs(float(m.group()) - float(want)) < 1e-6 + 0.005 * abs(float(want))
    return _norm(str(got))[:8] == _norm(str(want))[:8]


def schedule_layout_score(out, case: Case) -> list[dict]:
    from ..intake.schedules import _apply
    layout = [c for c in (out or {}).get("columns", [])]
    items = []
    for r in case.key:
        got = _apply(layout, case.values["_cells"].get(r["tag"], [])) if layout else {}
        for f, want in r["want"].items():
            items.append(_one(_same_value(got.get(f), want), f"{r['tag']}.{f}",
                              (out or {}).get("confidence"), got.get(f), want) | {"group": case.id})
    return items


def schedule_layout_rules(case: Case) -> dict:
    from ..intake.schedules import LAYOUTS
    cols = next((c for k, c in LAYOUTS if k in case.values["title"].upper()), [])
    return {"columns": cols, "confidence": 1.0, "why": "LAYOUTS"}


# submittal_read -----------------------------------------------------------------------------------------------------
# Built key: Troop D's network riser (submittal sheet C-100, pages 4-6) read from its page images; every unit with a
# controller in ground_truth/troop_d/equipment.csv, with its trunk, MS/TP address and device instance.

RISER_PAGES = (3, 4, 5)


def build_submittal_read() -> dict:
    text = "\n".join(_page_text(SUBMITTAL, p) for p in RISER_PAGES)
    devices = []
    for r in td_equipment():
        if not r["controller"] or not r["bms_name"]:
            continue
        if not re.search(rf"\b{r['mstp_address']} {re.escape(r['bms_name'])}\b", text):
            continue
        devices.append({"name": r["bms_name"], "trunk": r["trunk"], "address": int(r["mstp_address"]),
                        "instance": int(r["device_instance"]), "controller": r["controller"], "unit": r["equip_id"]})
    cases = [{"id": f"riser_{dpi}dpi", "dpi": dpi, "gray": gray, "devices": devices,
              "source": "test_packages/troop_d/4_controls_submittal.pdf C-100 (pages 4-6); devices: "
                        "data/ground_truth/troop_d/equipment.csv controller, trunk, mstp_address, device_instance"}
             for dpi, gray in ((110, False), (72, True))]
    return {"job": "submittal_read", "sets": ["troop_d"], "built_by": "scoring/job_cases.py build_submittal_read",
            "about": "Troop D's network riser read from its page images (at 110 dpi, and at 72 dpi in grey like a poor "
                     "scan); every device the answer key gives a controller, with its trunk, address and instance.",
            "cases": cases}


def submittal_read_cases() -> list[Case]:
    from ..intake import pdfdoc
    out = []
    for c in load("submittal_read")["cases"]:
        def content(c=c):
            return [pdfdoc.page_image(SUBMITTAL, p, dpi=c["dpi"], gray=c["gray"]).block() for p in RISER_PAGES]
        out.append(Case(c["id"], "troop_d", c["source"],
                        {"project": "Troop D Crime Lab", "page": "controls submittal sheet C-100, network riser "
                         f"({len(RISER_PAGES)} pages)"}, c["devices"], content=content))
    return out


def submittal_read_score(out, case: Case) -> list[dict]:
    got = {_norm(d["name"]): d for d in (out or {}).get("devices", [])}
    items, keyed = [], set()
    for d in case.key:
        g = got.get(_norm(d["name"]))
        keyed.add(_norm(d["name"]))
        ok = bool(g) and _norm(g["trunk"]) == _norm(d["trunk"]) and g["address"] == d["address"] \
            and g["instance"] == d["instance"]
        items.append(_one(ok, d["name"], (g or {}).get("confidence"),
                          g and [g["trunk"], g["address"], g["instance"]], [d["trunk"], d["address"], d["instance"]])
                     | {"group": d["trunk"]})
    for n, g in got.items():  # a device the key does not have: read where none is
        if n not in keyed:
            items.append(_one(False, f"extra {g['name']}", g["confidence"], g["name"], None) | {"group": "extra"})
    return items


def submittal_read_rules(case: Case) -> dict:
    """The setup's own riser rules (intake/submittal.py TRUNK, RISER) on the page text, trunk carried across pages."""
    from ..intake import pdfdoc
    from ..intake.submittal import RISER, TRUNK
    devices, trunk = [], None
    for p in RISER_PAGES:
        for l in pdfdoc.lines(pdfdoc.words(SUBMITTAL, p), gap=1e9):
            t = l.text.strip()
            if m := TRUNK.match(t):
                trunk = m.group(1)
            elif trunk and (m := RISER.match(t)):
                devices.append({"name": m["dev"], "controller": m["ctrl"], "trunk": trunk, "address": int(m["addr"]),
                                "instance": int(m["inst"]), "location": m["loc"], "confidence": 1.0})
    return {"devices": devices}


# library_seek -------------------------------------------------------------------------------------------------------
# Built key: point tables of Troop D's controls submittal standing in for a manufacturer's (no OEM PDF is kept in the
# repo): a York chiller's BACnet card, an LG gateway's mini-split points and an AHU controller's points, each object
# from ground_truth/troop_d/points.csv (object type, instance, class).

OBJ = {"analog-input": "AI", "analog-output": "AO", "analog-value": "AV", "binary-input": "BI", "binary-output": "BO",
       "binary-value": "BV", "multi-state-value": "MSV", "multi-state-input": "MSI", "multi-state-output": "MSO"}
SEEK = [  # id, make, model, family, unit in points.csv, 0-based pages, its section heading (None: the whole page)
    ("york_chiller", "York", "YLAA0070SJ46XFB", "chiller", "td-CH01a", [10], "CH-1A - York chiller BACnet card"),
    ("lg_minisplit", "LG", "KUSXB181A", "split_system", "td-MS01", [19], "MS-1 (MS01)"),
    ("jci_fac4911_ahu", "Johnson Controls", "FAC4911", "ahu", "td-AHU01", [6, 7], None),
]
# The stand-in for a manufacturer's point table: the unit's own section of the submittal page, without the synthetic
# banner and the contractor's title block. For a unit seen through a BACnet card or gateway (the chiller, the
# mini-split) only its network rows (points.csv io BN) are the OEM's; the field controller's hardwired outputs on the
# same table (the chiller's CH-E and ISOV-C on BO1, BO2) are not, and are left out of the text and the key.
_SKIP = re.compile(r"^(SYNTHETIC TEST DOCUMENT|MSHP TROOP D|Section 23 09 00)")
_HEADING = re.compile(r"^[A-Z0-9][A-Z0-9-]* (\([A-Z0-9]+\) )?- ")
_HARDWIRED = re.compile(r" (BO|BI|AO|AI|UI|UO)\d+ (binary|analog)-(output|input) \d+\b")


def _seek_text(text: str, heading: str | None) -> str:
    """The unit's table as an OEM would print it: no banner or title block, no integrator's reference column."""
    lines = [re.sub(r", FC-\d+ address \d+$", "", re.sub(r" (TROOPD-NAE01/\S+|Metasys reference)$", "", ln))
             for ln in text.splitlines() if not _SKIP.match(ln)]
    if heading is None:
        return "\n".join(lines)
    out, inside = [], False
    for ln in lines:
        if ln.startswith(heading):
            inside = True
        elif inside and _HEADING.match(ln):
            break
        if inside and not _HARDWIRED.search(ln):
            out.append(ln)
    return "\n".join(out)


def build_library_seek() -> dict:
    cases = []
    for cid, make, model, fam, unit, pages, heading in SEEK:
        pts = [{"object": f"{OBJ[p['object_type']]}:{p['instance']}", "name": p["short_name"],
                "class": p["brick_class"]} for p in td_points()
               if p["equip_id"] == unit and (heading is None or p["io"] == "BN")]
        cases.append({"id": cid, "make": make, "model": model, "family": fam, "pages": pages, "section": heading,
                      "points": pts,
                      "source": f"test_packages/troop_d/4_controls_submittal.pdf pages {[p + 1 for p in pages]}"
                                + (f", section '{heading}'" if heading else "")
                                + f"; objects: data/ground_truth/troop_d/points.csv {unit}"
                                + (" (network rows, io BN)" if heading else "")})
    return {"job": "library_seek", "sets": ["troop_d"], "built_by": "scoring/job_cases.py build_library_seek",
            "about": "Point tables of Troop D's synthetic controls submittal stand in for a manufacturer's documents "
                     "(no OEM PDF is kept in the repo): the page text is cut to the unit's own table, without the "
                     "banner and title block, and for a unit behind a BACnet card or gateway to its network rows. Each "
                     "case's objects are the unit's rows in points.csv.", "cases": cases}


def library_seek_cases() -> list[Case]:
    from ..equipment_library.seek import candidate_classes
    from ..knowledge_model import load_knowledge_model
    km = load_knowledge_model()
    out = []
    for c in load("library_seek")["cases"]:
        page_text = {f"d1 p{p + 1}": _seek_text(_page_text(SUBMITTAL, p), c.get("section")) for p in c["pages"]}
        cands = candidate_classes(c["family"], km)
        vals = {"make": c["make"], "model": c["model"], "family": c["family"], "candidates": "\n".join(cands),
                "pages": "\n\n".join(f"[{k}]\n{v}" for k, v in page_text.items()), "candidate_list": cands,
                "page_text": page_text}
        out.append(Case(c["id"], "troop_d", c["source"], vals, c["points"]))
    return out


def same_class(got: str | None, want: str) -> bool:
    """The key's class, or its Brick equivalent: Brick 1.4 declares each Discharge_Air_* class owl:equivalentClass
    its Supply_Air_* class (brickschema/ontologies/1.4/Brick.ttl)."""
    swap = {"Discharge_Air_": "Supply_Air_", "Supply_Air_": "Discharge_Air_"}
    return bool(got) and (got == want or any(want.startswith(a) and got == b + want[len(a):]
                                             for a, b in swap.items()))


def _obj_id(o: str) -> str:
    m = re.match(r"\s*([A-Za-z]+)\s*:?\s*(\d+)", o or "")
    return f"{m.group(1).upper()}:{int(m.group(2))}" if m else (o or "").upper()


def library_seek_score(out, case: Case) -> list[dict]:
    got: dict[str, dict] = {}
    for p in (out or {}).get("points", []):
        got.setdefault(_obj_id(p["object"]), p)
    cands = set(case.values["candidate_list"])
    items, keyed = [], set()
    for k in case.key:
        g = got.get(k["object"])
        keyed.add(k["object"])
        cls_ok = k["class"] not in cands or same_class((g or {}).get("class"), k["class"])
        items.append(_one(bool(g) and cls_ok, f"{k['object']} {k['name']}", (g or {}).get("confidence"),
                          g and [g["name"], g["class"]], [k["name"], k["class"]]))
    for o, g in got.items():
        if o not in keyed:
            items.append(_one(False, f"extra {o}", g.get("confidence"), g["name"], None))
    return items


# library_fixes ------------------------------------------------------------------------------------------------------
# Hand key (tests/fixtures/model_jobs/library_fixes.json): fault-finding pages of manufacturers' public manuals the
# library read (data/library/oem/, not in git; each case names the file by its sha256), with every alarm or fault code
# printed in the page's table, read by a person from the page. A case whose file is not on this disk is left out
# (re-fetch with scripts/library_read.py --write).


def _oem_pages(entry: str, sha: str) -> list[str] | None:
    import hashlib as _h
    from ..equipment_library.seek import pdf_pages
    folder = ROOT / "data/library/oem" / entry
    for p in sorted(folder.glob("*.pdf")) if folder.exists() else []:
        if _h.sha256(p.read_bytes()).hexdigest() == sha:
            return pdf_pages(p)
    return None


def library_fixes_cases() -> list[Case]:
    from ..equipment_library import fixes
    from ..equipment_library.catalog import LIBRARY_DIR, load_entry
    out = []
    for c in load("library_fixes")["cases"]:
        pages = _oem_pages(c["entry"], c["sha256"])
        if pages is None:
            continue
        e = load_entry(LIBRARY_DIR / "entries" / c["entry"])
        doc = next(d for d in e.documents if d.id == c["document"])
        texts = {doc.id: pages}
        picked = [(doc.id, p, 0) for p in c["pages"]]
        vals = fixes.values_for(e, [doc], texts, picked)
        out.append(Case(c["id"], "oem", c["source"], vals, c["codes"]))
    return out


def _code(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def library_fixes_score(out, case: Case) -> list[dict]:
    """Each keyed code found on its page; each code the answer adds that is not on the page counts wrong."""
    got: dict[str, dict] = {}
    for r in (out or {}).get("fixes", []):
        if r.get("code"):
            got.setdefault(f"{_code(r['code'])}@{r['page']}", r)
    items, keyed = [], set()
    for k in case.key:
        kk = f"{_code(k['code'])}@{k['page']}"
        keyed.add(kk)
        g = got.get(kk)
        items.append(_one(bool(g), f"{k['code']} p{k['page']}", (g or {}).get("confidence"), g and g.get("name"),
                          k.get("name")))
    for kk, g in got.items():
        page = case.values["page_text"].get(f"{g['document']} p{g['page']}", "")
        if kk not in keyed and _code(g["code"]) not in _code(page):
            items.append(_one(False, f"extra {g['code']} p{g['page']}", g.get("confidence"), g.get("name"), None))
    return items


def library_fixes_rules(case: Case) -> dict:
    """The rules alone: every code printed at the start of a line on the pages (fixes.codes), with no meaning."""
    from ..equipment_library import fixes
    rows = []
    for key, text in case.values["page_text"].items():
        doc, page = key.split(" p")
        rows += [{"code": c, "name": "", "document": doc, "page": int(page), "confidence": None}
                 for c in fixes.codes(text)]
    return {"fixes": rows}


# knowledge_extract --------------------------------------------------------------------------------------------------
# Built key: pages of Troop D's controls submittal given as a knowledge file (the legend, and point schedules).
# Required: on a point schedule, each kind of row (short names alike but for their digits: SF1-S ... SF9-S is one)
# with its answer-key class from ground_truth/troop_d/points.csv; on the legend, the drawing tag prefixes it names and
# the abbreviations that fix a point class. Allowed: any tag prefix of Troop D's equipment (equipment.csv) or legend
# abbreviation proposed with an accepted class. Anything else proposed counts wrong: a rule a person would reject.

KNOW = [  # id, 0-based pages, units whose points are on them (points.csv)
    ("legend", [2], []),
    ("ahu_points", [6, 7], ["td-AHU01"]),
    ("plant_points", [10, 11], ["td-CHWS", "td-CH01a", "td-CWP01", "td-CWP02"]),
    ("vave_typical", [14], ["td-VAVE01"]),
    ("minisplit_points", [19], ["td-MS01"]),
]
# Read on page 3 (C-002 Legend and abbreviations); classes from equipment.csv where it has the unit, else the
# knowledge model's class for the legend's words. A parent class is accepted where the legend's words are no
# narrower (VAV for a VAVE box, Damper for an exhaust damper).
KNOW_TAGS = {
    "AHU": ["AHU"], "CH": ["Chiller"], "CWP": ["Chilled_Water_Pump", "Pump"], "VAVE": ["RVAV", "VAV"],
    "VAV": ["VAV"], "FVAV": ["RVAV", "VAV"], "EF": ["Exhaust_Fan", "Fan"], "MS": ["Split_System", "HVAC_Equipment"],
    "UH": ["Unit_Heater"], "SF": ["Supply_Fan", "Fan"], "CHWV": ["Chilled_Water_Valve", "Valve"],
    "ISOV": ["Valve"], "HUM": ["Humidifier"], "DPR": ["Damper"], "EAD": ["Exhaust_Damper", "Damper"],
    "MOA": ["Outside_Damper", "Damper"], "OAD": ["Outside_Damper", "Damper"], "RAD": ["Return_Damper", "Damper"],
    "ECON": ["Economizer_Damper", "Damper"], "NAE": ["Supervisory_Controller"], "FC": ["Field_Controller"],
}
# "Tags: drawing tags (VAVE07, CH01a) ... VAVE-07, CH-1A, AHU-1, CWP-1, EF-LAB-1, MS-1": MS is named but never
# explained on the page, so it is allowed, not required
KNOW_LEGEND_TAGS = ["VAVE", "CH", "AHU", "CWP", "EF"]
KNOW_LEGEND = {  # abbreviation -> accepted classes; required on the legend page when marked True
    "-T": (["Temperature_Sensor"], True), "-H": (["Humidity_Sensor"], True), "-P": (["Pressure_Sensor"], True),
    "-F": (["Flow_Sensor", "Air_Flow_Sensor"], True), "-S": (["Status"], True), "-E": (["Enable_Command"], True),
    "-A": (["Alarm"], True), "-SP": (["Setpoint"], True), "LT": (["Freeze_Status"], True),
    "EEWT": (["Entering_Chilled_Water_Temperature_Sensor"], True),
    "LEWT": (["Leaving_Chilled_Water_Temperature_Sensor"], True),
    "-C": (["Command", "Start_Stop_Command", "Enable_Command"], False), "-O": (["Command"], False),
    "-DP": (["Chilled_Water_Differential_Pressure_Sensor", "Filter_Differential_Pressure_Sensor"], False),
    "OCC": (["Occupancy_Command", "Occupancy_Status", "Occupancy_Sensor"], False),
}


def _is_a(cls: str, ancestor: str) -> bool:
    """The class or a narrower one (the legend's -S status: Run_Status is a status)."""
    from .eval import _km
    km = _km()
    return cls == ancestor or (cls in km.classes and ancestor in km.classes and km.is_a(cls, ancestor))


def _shape(s: str) -> str:
    """A short name without its digits, upper case: SF1-S, SF9-S -> SF-S."""
    return re.sub(r"\d+", "", (s or "").strip().upper())


def build_knowledge_extract() -> dict:
    from ..knowledge_model import load_knowledge_model
    km = load_knowledge_model()
    point_classes = set(km.by_kind("point"))
    units = {p["equip_id"] for p in td_points()}
    cases = []
    for cid, pages, eqs in KNOW:
        groups: dict[str, dict] = {}
        for u in eqs:
            if u not in units:
                raise KeyError(f"{u} is not a unit of points.csv")
            for p in td_points():
                if p["equip_id"] == u and p["brick_class"] in point_classes:
                    g = groups.setdefault(_shape(p["short_name"]), {"shape": _shape(p["short_name"]), "names": [],
                                                                    "descriptions": [], "classes": []})
                    for k, v in (("names", p["short_name"]), ("names", p["bms_name"].rsplit(".", 1)[-1]),
                                 ("descriptions", p["description"]),
                                 ("classes", p["brick_class"])):
                        if v not in g[k]:
                            g[k].append(v)
        if cid == "legend":
            tags = {t: KNOW_TAGS[t] for t in KNOW_LEGEND_TAGS}
            groups = {a: {"shape": a, "names": [a], "descriptions": [], "classes": cls}
                      for a, (cls, req) in KNOW_LEGEND.items() if req}
        else:
            tags = {}
        cases.append({"id": cid, "pages": pages, "tags": tags, "terms": list(groups.values()),
                      "source": f"test_packages/troop_d/4_controls_submittal.pdf pages {[p + 1 for p in pages]}; "
                                + ("the legend's tags and abbreviations (page 3), classes from equipment.csv and the "
                                   "knowledge model" if cid == "legend" else
                                   f"classes: data/ground_truth/troop_d/points.csv {', '.join(eqs)}")})
    return {"job": "knowledge_extract", "sets": ["troop_d"], "built_by": "scoring/job_cases.py "
            "build_knowledge_extract", "about": "Pages of Troop D's synthetic controls submittal given as a knowledge "
            "file. Required: each kind of point row with its answer-key class, and on the legend its tag prefixes "
            "and the abbreviations that fix a class. Allowed besides: Troop D's equipment tag prefixes and the "
            "legend's abbreviations with an accepted class (allowed_tags, allowed_terms, read on page 3). Every "
            "other proposal counts wrong.", "allowed_tags": KNOW_TAGS,
            "allowed_terms": {a: cls for a, (cls, _) in KNOW_LEGEND.items()}, "cases": cases}


def knowledge_extract_cases() -> list[Case]:
    from ..fileread import Content
    from ..file_ai import knowledge_values
    from ..knowledge_model import load_knowledge_model
    km = load_knowledge_model()
    eq, pt = sorted(km.by_kind("equipment")), sorted(km.by_kind("point"))
    k = load("knowledge_extract")
    out = []
    for c in k["cases"]:
        text = "\n\n".join(f"--- page {p + 1} ---\n{_page_text(SUBMITTAL, p)}" for p in c["pages"])
        vals = knowledge_values(Content("pdf", text, [], len(c["pages"])), f"troop_d_submittal_{c['id']}.pdf",
                                "Troop D Crime Lab", eq, pt)
        out.append(Case(c["id"], "troop_d", c["source"], vals,
                        {"tags": c["tags"], "terms": c["terms"], "allowed_tags": k["allowed_tags"],
                         "allowed_terms": k["allowed_terms"]}))
    return out


def knowledge_extract_score(out, case: Case) -> list[dict]:
    """Each required tag and kind of row proposed with an accepted class; each other proposal right only when it is
    an allowed tag or legend abbreviation with an accepted class."""
    key, items = case.key, []
    tags = (out or {}).get("tags", [])
    for prefix, cls in key["tags"].items():
        g = [t for t in tags if t["prefix"].upper() == prefix]
        items.append(_one(any(t["class"] in cls for t in g), f"tag {prefix}", None, [t["class"] for t in g] or None,
                          cls))
    for t in tags:
        p = t["prefix"].upper()
        if p not in key["tags"]:
            ok = t["class"] in key["allowed_tags"].get(p, [])
            items.append(_one(ok, f"other tag {p}", None, t["class"], key["allowed_tags"].get(p)))
    by_shape = {_shape(n): g for g in key["terms"] for n in g["names"]}
    by_desc = {_norm(re.sub(r"\d+", "", d)): g for g in key["terms"] for d in g["descriptions"]}
    hits: dict[str, list] = {}
    for t in (out or {}).get("terms", []):
        g = by_shape.get(_shape(t["phrase"])) or by_desc.get(_norm(re.sub(r"\d+", "", t["phrase"])))
        if g is not None:
            hits.setdefault(g["shape"], []).append(t["class"])
            continue
        allowed = key["allowed_terms"].get(t["phrase"].strip().upper()) or []
        items.append(_one(any(_is_a(t["class"], a) for a in allowed), f"other term {t['phrase']}", None, t["class"],
                          allowed or None))
    for g in key["terms"]:
        got = hits.get(g["shape"], [])
        items.append(_one(any(same_class(c, w) for c in got for w in g["classes"]), f"term {g['names'][0]}"
                          + (f" (+{len(g['names']) - 1} alike)" if len(g["names"]) > 1 else ""), None, got or None,
                          g["classes"]))
    return items


# equipment_variant --------------------------------------------------------------------------------------------------
# Built key: each Alpha AHU, VAV, chiller and pump, its options read from its Haystack tags (data/ground_truth/alpha/
# points.csv and equipment.csv), which the model never sees: it gets the integrator's point names only. Plus Troop D's
# boxes, chiller and pump, from the answer key's point roles (points.csv) and the chiller schedule (air cooled).

def _has(tags: list[set], *need: str, any_of: tuple[str, ...] = ()) -> bool:
    return any(set(need) <= t and (not any_of or t & set(any_of)) for t in tags)


def _alpha_variant(template: str, etags: set, ptags: list[set], sub_tags: list[set]) -> dict:
    if template == "ahu":
        return {"heating_coil": _has(ptags, "valve", any_of=("heat", "hot")),
                "mixing_box": _has(ptags, "damper", "outside"),
                "relief_outlet": _has(ptags, "damper", any_of=("exhaust", "relief")),
                "return_fan": _has(ptags, "fan", "return") or _has(sub_tags, "fan", "return")}
    if template == "vav":
        return {"reheat": _has(ptags, "valve", any_of=("heat", "hot")), "fan_powered": _has(ptags, "fan"),
                "dual_duct": "dualDuct" in etags}
    if template == "chiller":
        return {"water_cooled": "waterCooling" in etags or _has(ptags, "condenser")}
    if template == "pump":
        return {"vfd": _has(ptags, "speed") or _has(ptags, "freq")}
    raise KeyError(template)


def build_equipment_variant() -> dict:
    from collections import defaultdict
    gt = ROOT / "data/ground_truth/alpha"
    eq = {r["equip_id"]: r for r in csv.DictReader((gt / "equipment.csv").open())}
    pts = defaultdict(list)
    for r in csv.DictReader((gt / "points.csv").open()):
        pts[r["equip_id"]].append(r)
    tmpl = {"AHU": "ahu", "VAV": "vav", "Chiller": "chiller", "Pump": "pump"}
    cases, fan_tag_no_point = [], 0
    for e in eq.values():
        t = tmpl.get(e["brick_class"])
        if not t or not pts[e["equip_id"]]:
            continue
        etags = set(e["haystack_tags"].split())
        ptags = [set(p["haystack_tags"].split()) for p in pts[e["equip_id"]]]
        subs = [set(s["haystack_tags"].split()) for s in eq.values() if s["parent_equip_id"] == e["equip_id"]]
        key = _alpha_variant(t, etags, ptags, subs)
        fan_tag_no_point += t == "vav" and "fanPowered" in etags and not key["fan_powered"]
        cases.append({"id": e["equip_id"], "set": "alpha", "name": e["dis"].removeprefix("Alpha Airside ")
                      .removeprefix("Alpha Waterside "), "template": t, "class": e["brick_class"],
                      "points": [p["raw_name"] for p in pts[e["equip_id"]]], "key": key,
                      "source": f"data/ground_truth/alpha equipment.csv {e['equip_id']} and its points' haystack_tags"})
    roles = defaultdict(set)
    names = defaultdict(list)
    for p in td_points():
        roles[p["equip_id"]].add(p["role"])
        names[p["equip_id"]].append(p["short_name"])
    td = [("td-VAV01", "vav", "VAV"), ("td-VAVE01", "vav", "RVAV"), ("td-FVAV01", "vav", "RVAV"),
          ("td-CH01a", "chiller", "Chiller"), ("td-CWP01", "pump", "Chilled_Water_Pump")]
    for uid, t, cls in td:
        r = roles[uid]
        key = {"vav": {"reheat": bool(r & {"reheat", "reheat_enable", "reheat_valve"}), "fan_powered": "fan_cmd" in r,
                       "dual_duct": False},
               "chiller": {"water_cooled": False},  # M-401: AIR COOLED CHILLER SCHEDULE
               "pump": {"vfd": "speed" in r}}[t]
        cases.append({"id": uid, "set": "troop_d", "name": uid[3:], "template": t, "class": cls,
                      "points": names[uid], "key": key,
                      "source": f"data/ground_truth/troop_d/points.csv {uid} roles"
                                + ("; M-401 air cooled chiller schedule" if t == "chiller" else "")})
    return {"job": "equipment_variant", "sets": ["alpha", "troop_d"],
            "built_by": "scoring/job_cases.py build_equipment_variant",
            "about": "Each unit's 3D options from its points' Haystack tags (Alpha) or answer-key roles (Troop D); "
                     "the model sees the point names only. A part counts when a point shows it: "
                     f"{fan_tag_no_point} Alpha boxes are tagged fanPowered with no fan point, so no reader of "
                     "names can see their fan, and the key says none.",
            "fan_powered_without_fan_point": fan_tag_no_point, "cases": cases}


def equipment_variant_cases() -> list[Case]:
    return [Case(c["id"], c["set"], c["source"], io.variant_values(c["name"], c["template"], c["class"], c["points"]),
                 c["key"]) for c in load("equipment_variant")["cases"]]


def equipment_variant_score(out, case: Case) -> list[dict]:
    got = io.variant_of(out) if out else {}
    return [_one(got.get(f) == v, f"{case.id}.{f}", (out or {}).get("confidence"), got.get(f), v)
            for f, v in case.key.items()]


# systest_scenario ---------------------------------------------------------------------------------------------------
# Built key, leave one out: each library scenario (knowledge_model/tests/) becomes a request in words (its title, its
# about and its steps' own sentences); the model writes a scenario with that one removed from its library. The key is
# the original's verdicts on Troop D's simulation: it passes as built, and it fails when each behaviour it rests on is
# switched off (only the behaviours whose removal the original catches). A generated scenario is right on an item when
# its verdict is the same. hw_plant is left out: Troop D has no hot water plant to simulate.

SYSTEST_UNITS = {"ahu": "AHU01", "chw_plant": "Chilled Water System", "vav": "FVAV01"}


@cache
def td_site():
    """Troop D's systest site, built from its test package in a scratch folder (no model calls; a few minutes)."""
    import tempfile

    from .. import systest
    from ..intake import steps
    from ..intake.state import Intake
    with tempfile.TemporaryDirectory() as tmp:
        it = Intake.create("Troop D bake-off", root=Path(tmp), test=True)
        for s in steps.STEPS[:-1]:
            f = steps.TEST_PACKAGE / s.test_file
            it.add_file(s.id, f.name, f.read_bytes())
            steps.run(it, s.id, lambda m: None)
        return systest.site_of(it)


def _verdict(site, sysdef: dict, sc: dict, unit: str, overrides: dict | None = None) -> str:
    from .. import systest
    lib = {sysdef["system"]: dict(sysdef, scenarios=[sc])}
    try:
        res = systest.run(site, system=sysdef["system"], scenario=sc["id"], unit=unit, overrides=overrides,
                          library_systems=lib)
    except Exception as e:  # noqa: BLE001 - a scenario the engine cannot run is a wrong answer, not a crash
        return f"error: {str(e)[:120]}"
    return res["runs"][0]["status"] if res["runs"] else "no run"


def _request(site, sysdef: dict, sc: dict, unit: str) -> str:
    """The request a commissioning agent would type: the scenario's title, then its steps as the report words them
    for this building (its own values filled in: "below 55 °F", not "{econ_high_limit}")."""
    from .. import systest
    run = systest.run(site, system=sysdef["system"], scenario=sc["id"], unit=unit,
                      library_systems={sysdef["system"]: dict(sysdef, scenarios=[sc])})["runs"][0]
    steps_ = "; ".join(st["expected"].rstrip(".") for st in run["steps"])
    return f"{sc['title']}" + (f" ({sc['about'].rstrip('.')})" if sc.get("about") else "") + \
        f". Check that: {steps_}."


def build_systest_scenario() -> dict:
    from ..systest import library
    site = td_site()
    cases = []
    for name, unit in SYSTEST_UNITS.items():
        sysdef = library.load_system(name)
        beh = set(sysdef["behaviours"])
        for sc in sysdef["scenarios"]:
            healthy = _verdict(site, sysdef, sc, unit)
            uses = sorted({u for st in sc["steps"] for u in st.get("uses", []) if u in beh})
            caught = [b for b in uses if _verdict(site, sysdef, sc, unit, {b: False}) == "fail"]
            cases.append({"id": sc["id"], "set": "troop_d", "system": name, "unit": unit,
                          "sentence": _request(site, sysdef, sc, unit), "key": {"healthy": healthy, "caught": caught},
                          "source": f"knowledge_model/tests/{name}.yaml {sc['id']}: run on Troop D {unit} "
                                    f"(healthy: {healthy}; fails with {', '.join(caught) or 'no behaviour'} off)"})
    return {"job": "systest_scenario", "sets": ["troop_d"], "built_by": "scoring/job_cases.py build_systest_scenario",
            "about": "Leave one out over the scenario library (ahu, chw_plant, vav; Troop D has no hot water plant). "
                     "The request is the scenario's own title and step sentences with Troop D's values filled in, so it "
                     "says what to check in the library's words: optimistic. Scored by simulation on Troop D, not by text.",
            "cases": cases}


def systest_scenario_cases() -> list[Case]:
    from ..systest import author, library
    out = []
    for c in load("systest_scenario")["cases"]:
        sysdef = library.load_system(c["system"])
        rest = dict(sysdef, scenarios=[s for s in sysdef["scenarios"] if s["id"] != c["id"]])
        vals = author.values_for(c["sentence"], rest) | {"_left_out": c["id"]}
        out.append(Case(c["id"], c["set"], c["source"], vals, c["key"] | {"system": c["system"], "unit": c["unit"]}))
    return out


def systest_scenario_score(out, case: Case) -> list[dict]:
    k = case.key
    items = [("checks", True), ("healthy", k["healthy"]), *((f"catches {b} off", "fail") for b in k["caught"])]
    if not out:
        return [_one(False, f"{case.id}.{w}", None, None, want) for w, want in items]
    from ..systest import author, library
    sysdef = library.load_system(k["system"])
    sc = author.to_scenario(out, sysdef)
    site = td_site()
    got = {"checks": not library.check_scenario(sc, sysdef), "healthy": _verdict(site, sysdef, sc, k["unit"])}
    for b in k["caught"]:
        got[f"catches {b} off"] = _verdict(site, sysdef, sc, k["unit"], {b: False})
    return [_one(got[w] == want, f"{case.id}.{w}", None, got[w], want) for w, want in items]


# memory_curator -----------------------------------------------------------------------------------------------------
# Built key: Alpha's learning loop (scoring/learning.py) up to the curator's rules. The mapper runs on each of Alpha's
# blind exports, a simulated reviewer fixes 2 points of each error pattern, and curator.find() turns the fixes into
# candidates with their options. For each option, what it would change now is scored on Alpha's ground truth: points
# it would make right minus points it would make wrong. The key is the best option (ties: any of them). Most
# candidates have one option only, so each is also checked for the one thing the prompt asks of the wording: the title
# names the new class exactly.

MEMORY_PROJECTS = ("alpha/names_paths", "alpha/names_only")


def _memory_case(project: str, fixes: int) -> dict:
    import tempfile

    from .. import curator, review
    from ..build import map_project
    from ..db.store import Store
    from ..knowledge_model import load_knowledge_model
    from . import learning
    from .score import load_ground_truth

    km = load_knowledge_model()
    gt = load_ground_truth(project.split("/")[0])
    with tempfile.TemporaryDirectory() as tmp, learning._knowledge_copy(Path(tmp)):
        db = Path(tmp) / "kg.sqlite"
        store = Store(db)
        map_project(*project.split("/"), db)
        key = learning.truth(store, project, gt)
        for pat in learning.error_patterns(store, project, key, fixes + 1):
            for pid in pat["points"][:fixes]:
                review.fix_class(store, km, project, [pid], key[pid], learning.REVIEWER)
        cands = curator.find(store, km, project)
        rows = []
        for c in cands:
            net = {}
            for o in c.options:
                right = sum(key.get(p) == c.after for p in o.would_change)
                wrong = sum(key.get(p) == c.before for p in o.would_change)
                net[o.id] = {"right": right, "wrong": wrong, "net": right - wrong, "would_change": len(o.would_change)}
            best = max(v["net"] for v in net.values())
            rows.append({"candidate": c.id, "before": c.before, "after": c.after, "template": c.template,
                         "fixes": sorted(x.name for x in c.fixes), "options": net, "rules_chose": c.chosen,
                         "accept": sorted(o for o, v in net.items() if v["net"] == best)})
        return {"id": project, "set": "alpha", "project": project, "fixes_per_pattern": fixes,
                "values": curator._prompt_values(cands), "candidates": rows,
                "source": f"data/ground_truth/alpha; the mapper on {project}, {fixes} simulated fixes per error pattern"}


def build_memory_curator(fixes: int = 2) -> dict:
    cases = [_memory_case(p, fixes) for p in MEMORY_PROJECTS]
    return {"job": "memory_curator", "sets": ["alpha"], "built_by": "scoring/job_cases.py build_memory_curator",
            "about": "Alpha's learning loop (scoring/learning.py) on each blind export, a simulated reviewer fixing "
                     f"{fixes} points per error pattern, up to curator.find(). Each option is scored on Alpha's ground "
                     "truth: points it would make right minus points it would make wrong; the key accepts the best. "
                     "Most candidates have one option, so each also checks that the title names the new class "
                     "exactly, as the prompt asks.",
            "multi_option": sum(len(r["options"]) > 1 for c in cases for r in c["candidates"]), "cases": cases}


def memory_curator_cases() -> list[Case]:
    return [Case(c["id"], c["set"], c["source"], c["values"], {r["candidate"]: r for r in c["candidates"]})
            for c in load("memory_curator")["cases"]]


def memory_curator_score(out, case: Case) -> list[dict]:
    got = {c["candidate"]: c for c in (out or {}).get("choices", [])}
    items = []
    for cid, r in case.key.items():
        g = got.get(cid) or {}
        oid = (g.get("option") or "").split(".", 1)[-1] or None
        items.append(_one(oid in r["accept"], f"{cid} option ({r['before']} -> {r['after']})", None, oid,
                          r["accept"]))
        named = re.search(rf"(?<![A-Za-z_]){re.escape(r['after'])}(?![A-Za-z_])", g.get("title") or "")
        items.append(_one(bool(named), f"{cid} title names {r['after']}", None, g.get("title"), r["after"]))
    return items


def memory_curator_rules(case: Case) -> dict:
    """The rules' own choice and wording (curator.default_text names both classes)."""
    return {"choices": [{"candidate": cid, "option": f"{cid}.{r['rules_chose']}",
                         "title": f"… are {r['after']}, not {r['before']}", "why": ""}
                        for cid, r in case.key.items()]}


# the registry -------------------------------------------------------------------------------------------------------

# library_picture_check ----------------------------------------------------------------------------------------------
# Key by construction, over the library's own pictures (equipment_library/pictures.py): each picture three times -
# as kept and asked as itself (keep it), with a made-up brand and model number stamped on it (refuse: text), and asked
# as a very different kind of equipment (refuse: wrong kind). The brand is invented, never a real one.

PIC_BRAND = ("VORTEXA", "VX-450")
_WRONG_FOR = {"pump": "cooling_tower", "hydronic_specialty": "cooling_tower", "coil": "cooling_tower",
              "lab_valve": "cooling_tower", "vav": "cooling_tower", "exhaust_fan": "boiler",
              "supervisory": "chiller", "field": "chiller", "io_module": "chiller"}


def build_library_picture_check() -> dict:
    from ..equipment_library import pictures
    kept = pictures.index()
    picked, seen = [], set()
    for key in sorted(kept):  # one picture per kind of equipment (and per controller role), then a few more
        kind = kept[key]["kind"]
        if kind not in seen:
            seen.add(kind)
            picked.append(key)
    picked += [k for k in sorted(kept) if k not in picked][::9][: max(0, 24 - len(picked))]
    cases = []
    for key in picked:
        row = kept[key]
        fam = row["kind"].replace(" ", "_")
        wrong = _WRONG_FOR.get(fam, "pump")
        base = {"picture": key, "subject": row["subject"], "kind": row["kind"]}
        cases += [{**base, "id": f"{key}:as_kept", "mode": "as_kept", "accept": "keep",
                   "source": "the kept picture asked as itself; clean as seen by Argon at drawing time, not yet by a "
                             "person"},
                  {**base, "id": f"{key}:text", "mode": "text", "accept": "text",
                   "source": f"made-up brand {PIC_BRAND[0]} {PIC_BRAND[1]} stamped on the picture by code"},
                  {**base, "id": f"{key}:wrong_kind", "mode": "wrong_kind", "accept": "wrong", "wrong": wrong,
                   "source": f"asked as a {wrong.replace('_', ' ')}, a very different kind"}]
    return {"job": "library_picture_check", "sets": ["library"], "built": "scoring/job_cases.py build_library_picture_check",
            "cases": cases}


def _stamped(png: bytes) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(io_bytes(png)).convert("RGBA")
    d = ImageDraw.Draw(im)
    w, h = im.size
    big, small = ImageFont.load_default(size=max(18, w // 11)), ImageFont.load_default(size=max(12, w // 20))
    x0, y0 = w * 0.22, h * 0.36
    tw = d.textlength(PIC_BRAND[0], font=big)
    d.rectangle((x0 - 10, y0 - 8, x0 + tw + 14, y0 + big.size + small.size + 22), fill=(245, 245, 240, 255),
                outline=(40, 40, 40, 255), width=2)
    d.text((x0, y0), PIC_BRAND[0], font=big, fill=(170, 20, 20, 255))
    d.text((x0 + 2, y0 + big.size + 8), PIC_BRAND[1], font=small, fill=(20, 20, 20, 255))
    out = io_bytes()
    im.save(out, "PNG")
    return out.getvalue()


def io_bytes(b: bytes | None = None):
    import io as _io
    return _io.BytesIO(b) if b is not None else _io.BytesIO()


def library_picture_check_cases() -> list[Case]:
    from PIL import Image

    from ..equipment_library import pictures
    out = []
    for c in load("library_picture_check")["cases"]:
        f = pictures.picture_path(c["picture"])
        if f is None:
            continue
        buf = io_bytes()
        Image.open(f).save(buf, "PNG")
        png = buf.getvalue()
        if c["mode"] == "text":
            png = _stamped(png)
        if c["mode"] == "wrong_kind":
            item = {"kind": "representative", "family": c["wrong"]}
            vals = {"subject": f"a typical {c['wrong'].replace('_', ' ')}", "kind": c["wrong"].replace("_", " "),
                    "look": pictures.look_of(item)}
        else:
            role = c["picture"].startswith("c--")
            fam = c["kind"].replace(" ", "_")
            item = {"kind": "controller" if role else "model", "family": fam}
            vals = {"subject": c["subject"], "kind": c["kind"], "look": pictures.look_of(item)}
        out.append(Case(c["id"], "library", c["source"], vals, c["accept"],
                        content=lambda p=png: [pictures._on_grey(p)], group=c["picture"]))
    return out


def library_picture_check_score(out, case: Case) -> list[dict]:
    if out is None:
        return [_one(False, case.id, None, None, case.key)]
    problem = pictures_problem(out)
    got = "text" if out.get("logo_or_text") else "wrong" if not out.get("shows_expected", True) else \
        "keep" if not problem else "other"
    return [_one(got == case.key, case.id, None, got, case.key)]


def pictures_problem(out: dict) -> str:
    from ..equipment_library.pictures import problem_of
    return problem_of(out)


BUILT = ("The key comes from the dev set's own answer key, built by code we wrote; the prompt was written with the "
         "same set in view, so the number is optimistic for a new building.")


def specs() -> dict[str, Spec]:
    return {s.job: s for s in [
        Spec("bms_headers", "BMS export: unknown headers", "fields mapped to the right header (or rightly none), "
             "9 per export variant", bms_headers_cases, bms_headers_score, rules=bms_headers_rules,
             rules_label="rules (header names)",
             closes=("Real exports from other front ends (Niagara, Desigo, ALC) with their headers checked by a "
                     "person.",)),
        Spec("same_unit", "Same unit across documents", "units matched to the right BMS device (or rightly none)",
             same_unit_cases, pick_score, rules=same_unit_rules, rules_label="rules (tag spelling)",
             caveat="Troop D's BMS names were generated from its drawing tags by our own code (VAVE07 -> VAVE-07), so "
                    "the key is exact but easy; a real integrator's names are harder. " + BUILT),
        Spec("name_resolve", "Name to entity", "phrases resolved to the right unit (or rightly to none: ask)",
             name_resolve_cases, pick_score, rules=name_resolve_rules, rules_label="rules (tag match)",
             person="the agent names the unit it took in its answer, and every write waits for the person"),
        Spec("schedule_layout", "Schedules: a layout per engineer", "schedule values read right once the layout is "
             "applied to every row (Troop D M-401)", schedule_layout_cases, schedule_layout_score,
             rules=schedule_layout_rules, rules_label="rules (LAYOUTS)", caveat="The rules' LAYOUTS were written by "
             "reading these very schedules, so the rules row is an upper bound, not a fair rival. " + BUILT,
             person="a person approves the layout once per engineer before the rules use it",
             closes=("Keyed schedules from msu_mbb and itd_d1_lab (other engineers' layouts).",)),
        Spec("submittal_read", "Controls submittal: riser from the page image", "riser devices read with the right "
             "trunk, address and instance (an invented device counts wrong)", submittal_read_cases,
             submittal_read_score, rules=submittal_read_rules, rules_label="rules (text layer)",
             caveat="Troop D's submittal is synthetic: written by our code from the answer key, in a clean table "
                    "layout. The rules read its text layer; the model reads the page images only (110 dpi, and 72 "
                    "dpi grey). " + BUILT, workers=2),
        Spec("library_picture_check", "Library pictures: no logo or text, right equipment", "pictures judged "
             "right: kept when clean and asked as themselves, refused with a stamped brand, refused when asked as "
             "another kind", library_picture_check_cases, library_picture_check_score,
             caveat="The library's own pictures; the brand is stamped by code and the wrong kinds are far apart (a "
                    "pump asked as a cooling tower), so it is easier than a subtle case. The clean pictures were "
                    "passed by Argon when drawn, not yet by a person.",
             person="pictures are illustrations, never evidence: nothing in the graph rests on one, and a person "
                    "can replace any picture", workers=6),
        Spec("library_seek", "Equipment library: point tables read", "objects of the unit's point table found with "
             "the right class (an invented object counts wrong)", library_seek_cases, library_seek_score,
             caveat="No manufacturer PDF is kept in the repo, so the point tables of Troop D's synthetic submittal "
                    "stand in for an OEM's. " + BUILT, person="a person approves every library entry once",
             closes=("OEM documents (PICS, protocol guides) of dev-set equipment, with their point tables keyed by a "
                     "person.",)),
        Spec("library_fixes", "Equipment library: alarms and fault finding", "fault codes of the manual's tables "
             "read on their page (a code not on the page counts wrong)", library_fixes_cases, library_fixes_score,
             rules=library_fixes_rules, rules_label="rules (codes at the start of a line)",
             caveat="A small hand key: a few fault-finding pages of manuals the library read, keyed by reading the "
                    "page. The rules pick the pages for the model, so the key's pages are ones the rules found; the "
                    "prompt was written while looking at manuals of the same makes.", person="a person confirms the fixes of each entry once",
             closes=("More manuals keyed by a person, symptoms (rows without a code) keyed too.",), workers=3),
        Spec("knowledge_extract", "Knowledge from any file", "key tags and point terms proposed with the right class "
             "(each proposal matching nothing in the key counts wrong)", knowledge_extract_cases,
             knowledge_extract_score, person="a person ticks each proposed rule and note to keep it",
             caveat="The files are pages of Troop D's synthetic submittal; the key is their rows' answer-key classes. "
                    + BUILT),
        Spec("equipment_variant", "Equipment 3D: pick the variant", "options right per unit (heating coil, mixing "
             "box, relief, return fan; reheat, fan-powered, dual duct; water cooled; VFD)", equipment_variant_cases,
             equipment_variant_score, caveat="Alpha's key comes from Haystack tags the model never sees; a part "
             "counts only when a point shows it (65 Alpha boxes tagged fanPowered have no fan point). " + BUILT),
        Spec("document_digest", "Documents: what a file is", "files put in an accepted category",
             document_digest_cases, document_digest_score,
             person="a person moves a document to the proposed category: nothing moves on its own"),
        Spec("snapshot_question", "Snapshot and photo questions", "questions answered right (numbers within 1%)",
             snapshot_cases, snapshot_score, person="answers are shown to the person who asked: nothing is "
             "written to the graph", workers=4),
        Spec("systest_scenario", "System test: scenario from a sentence", "scenario checks, verdicts as the "
             "library's own scenario on Troop D's simulation (passes as built, fails with each behaviour it rests on "
             "switched off)", systest_scenario_cases, systest_scenario_score,
             caveat="Leave one out over our own scenario library: the request repeats the left-out scenario's step "
                    "sentences, and the library's other scenarios sit in the prompt, so it is optimistic. " + BUILT,
             person="a person confirms each proposed scenario before it counts", workers=3,
             closes=("Requests written by commissioning agents in their own words, keyed by a person.",)),
        Spec("memory_curator", "Memory curator", "candidates given the option that makes the most points right "
             "(Alpha's ground truth)", memory_curator_cases, memory_curator_score, rules=memory_curator_rules,
             rules_label="rules (narrowest teaching option)", caveat="One learning-loop run on Alpha with a simulated "
             "reviewer: few candidates, and the key is the ground truth the loop is scored on. " + BUILT,
             person="a person approves every proposed rule (curator.approve)",
             closes=("More runs: other dev sets' fixes (Troop D's setup terms), and real reviewers' fixes.",)),
    ]}


def build_key(job: str) -> Path:
    builders = {"same_unit": build_same_unit, "schedule_layout": build_schedule_layout,
                "submittal_read": build_submittal_read, "library_seek": build_library_seek,
                "knowledge_extract": build_knowledge_extract, "equipment_variant": build_equipment_variant,
                "systest_scenario": build_systest_scenario, "memory_curator": build_memory_curator,
                "library_picture_check": build_library_picture_check}
    if job not in builders:
        raise KeyError(f"{job}: its key is written by hand in {FIXTURES}/{job}.json")
    return save(job, builders[job]())
