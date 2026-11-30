"""The colleague's test pack (plan-delivery §6.7): the files to open in Workbench, a one-page checklist that follows
§6.7 points 1 to 6, and a results form. Their screenshots and the station diff come back into `returned/`; each
failure becomes a test before it is fixed.

    uv run python scripts/niagara_test_pack.py          # writes reports/niagara/test-pack/

Built offline from the dev sets only: Troop D's confirmed I/O plan (step 1 tag file, step 2 station), the stand-in
owner station built from Troop D's BMS export, and a real Niagara 4 station (nhaystack_simple) for the write-back test.
Steps 3 and 4 (wiresheet logic, graphics) on Troop D's station, from its sequences, and on nhaystack_simple.
"""
from __future__ import annotations

import csv
import io
import json
import tempfile
from collections import Counter
from pathlib import Path

from ..db import blobs
from ..db.store import Store
from ..knowledge_model import KnowledgeModel
from . import bog, fixtures, package
from . import writeback as wb
from .model import station_graph

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "reports/niagara/test-pack"
PERSON = "test-pack builder (D8, scripted)"

# Tag searches the colleague runs in Workbench (Search side bar, NEQL), with the count our station must give.
SEARCHES = [
    ("Discharge air temperature sensors", "hs:discharge and hs:air and hs:temp and hs:sensor",
     lambda t: all(f"hs:{x}" in t for x in ("discharge", "air", "temp", "sensor"))),
    ("Zone air temperature sensors", "hs:zone and hs:air and hs:temp and hs:sensor",
     lambda t: all(f"hs:{x}" in t for x in ("zone", "air", "temp", "sensor"))),
    ("VAV boxes (equipment folders)", "hs:vav and hs:equip", lambda t: "hs:vav" in t and "hs:equip" in t),
    ("Points with a Brick class of Damper_Position_Command", "brick:class = 'Damper_Position_Command'",
     lambda t: t.get("brick:class") == "Damper_Position_Command"),
]


def _csv(rows: list[dict], cols: list) -> bytes:
    """CSV with a header row; a column is a key or (key, header label)."""
    keys = [c[0] if isinstance(c, tuple) else c for c in cols]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([c[1] if isinstance(c, tuple) else c for c in cols])
    w.writerows([[r.get(k, "") for k in keys] for r in rows])
    return buf.getvalue().encode("utf-8")


def _writeback(km: KnowledgeModel, name: str, data: bytes, confirm_all: bool) -> dict:
    """Register a station in a throwaway store, confirm what a person would, write the tags into its copy."""
    with tempfile.TemporaryDirectory() as tmp:
        old = blobs.get_blobs
        blobs.get_blobs = lambda: blobs.LocalBlobs(Path(tmp))
        try:
            st = Store(":memory:")
            rec = wb.register(st, km, "testpack", name, data, person=PERSON, source="test pack")
            if confirm_all:  # a stand-in for a person's review: the points the mapper classified at all
                from .. import review
                ids = [n["id"] for n in st.nodes(rec["project"]) if n["status"] == "proposed" and n["class"]]
                review.accept(st, rec["project"], ids, PERSON)
            p = wb.preview(st, km, "testpack", name)
            w = wb.apply(st, km, "testpack", name, p["hash"], person=PERSON)
            return {"preview": p, "write": w, "copy": wb.copy("testpack", name), "log": wb.history(st, "testpack")}
        finally:
            blobs.get_blobs = old


def _steps34(files: Path, km: KnowledgeModel, host, targets) -> dict:
    """Step 3 (wiresheet logic) and step 4 (graphics) on one station: the files and what our checks said."""
    from . import graphics as G
    from . import wiresheet as W
    lg = W.build(host, targets, km)
    gx = G.build(host, km, lg["bog"])   # the graphics bind to the points of the station that holds the logic
    n = host.name
    (files / f"{n}_logic.bog").write_bytes(lg["bog"])
    (files / f"{n}_logic_map.json").write_text(json.dumps(lg["map"], default=str, ensure_ascii=False))
    (files / f"{n}_logic_blocks.csv").write_bytes(_csv(lg["rows"], W.MAP_COLUMNS))
    (files / f"{n}_graphics.zip").write_bytes(G.zip_files(gx["files"], f"{n}_graphics"))
    # what to open first: the biggest unit of each system, the first graphic of each template
    first: dict = {}
    for u in sorted(lg["map"]["units"], key=lambda u: -len(u["blocks"])):
        first.setdefault(u["system"], u)
    shown: dict = {}
    for u in gx["units"]:
        shown.setdefault(u["template"] or "", u["file"])
    return {"logic": lg["summary"], "graphics": gx["summary"],
            "checks": {"logic": lg["checks"], "graphics": gx["checks"]},
            "examples": [{"unit": u["tag"], "system": u["system"], "blocks": len(u["blocks"]), "folder": u["folder"]}
                         for u in first.values()],
            "graphics_units": list(shown.values())[:4]}


def build(doc: dict, km: KnowledgeModel, out: Path = OUT, logic_site=None) -> dict:
    """`logic_site`: (site, statuses) of the system test (wiresheet.site_from_package), the sequences step 3 turns into
    logic. Without it the logic rests on the library defaults alone."""
    from . import host as H
    from . import wiresheet as W
    out = Path(out)
    files = out / "files"
    files.mkdir(parents=True, exist_ok=True)
    (out / "returned").mkdir(exist_ok=True)
    pk = package.build(doc, km)
    st = pk["station"]
    site = doc["project"].split("/")[0]
    (files / f"{site}_station.bog").write_bytes(pk["bog"])
    (files / f"{site}_tags.csv").write_bytes(_csv(pk["tag_rows"], package.TAG_COLUMNS))
    (files / f"{site}_points.csv").write_bytes(_csv(pk["point_rows"], package.POINT_COLUMNS))
    graph = station_graph(bog.read(pk["bog"])[0])
    per_folder = Counter(p["equipment"] for p in graph["points"].values())
    hist = Counter(p["equipment"] for p in graph["points"].values() if p["history"])
    alarm = Counter(p["equipment"] for p in graph["points"].values() if p["alarm"])
    folder_rows = [{"folder": f, "equipment": graph["equipment"][f]["name"], "points": n, "histories": hist[f],
                    "alarms": alarm[f]} for f, n in sorted(per_folder.items())]
    (files / f"{site}_folder_counts.csv").write_bytes(_csv(folder_rows, ["folder", "equipment", "points", "histories",
                                                                          "alarms"]))
    searches = [{"search": s, "neql": q, "expected": sum(bool(f(p["tags"])) for p in
                                                         [*graph["points"].values(), *graph["equipment"].values()])}
                for s, q, f in SEARCHES]
    (files / "checks.json").write_text(json.dumps(pk["checks"], indent=1, default=str))

    # write-back: a stand-in owner station and a real Niagara 4 station, original and tagged copy side by side
    wbs = {}
    owner = fixtures.from_bms_export(ROOT / "test_packages/troop_d/5_bms_export.csv")
    real = (ROOT / "data/raw/niagara/nhaystack/templates/nhaystack_simple.ntpl").read_bytes()
    real_root, real_meta = bog.read(real)
    real_bog = bog.write(real_root, real_meta)  # the template's station as a plain .bog, unchanged
    for name, data, confirm_all in (("owner_station", owner, False), ("nhaystack_simple", real_bog, True)):
        r = _writeback(km, name, data, confirm_all)
        (files / f"writeback_{name}_original.bog").write_bytes(data)
        (files / f"writeback_{name}_tagged_copy.bog").write_bytes(r["copy"])
        (files / f"writeback_{name}_diff.csv").write_bytes(_csv(r["preview"]["changes"],
                                                                ["path", "what", "name", "tag", "old", "new", "op",
                                                                 "class"]))
        wbs[name] = {"tags": r["write"]["changes"], "points": r["preview"]["summary"]["points"],
                     "equipment": r["preview"]["summary"]["equipment"], "skipped": r["preview"]["summary"]["skipped"],
                     "original_sha": wb.sha(data), "copy_sha": wb.sha(r["copy"]), "write": r["write"]["id"]}

    # steps 3 and 4: on our skeleton (logic from Troop D's sequences) and on the real station (library defaults)
    host = H.from_skeleton(st, doc)
    targets = W.targets_from_site(*logic_site) if logic_site else W.targets_by_class(host)
    real_host = H.mapped(km, "nhaystack_simple", real_bog, person=PERSON)
    s34 = {site: _steps34(files, km, host, targets),
           "nhaystack_simple": _steps34(files, km, real_host, W.targets_by_class(real_host))}
    s34[site]["from"] = "Troop D's sequences of operation" if logic_site else "library defaults (no sequence given)"
    s34["nhaystack_simple"]["from"] = "library defaults (an existing station has no sequence)"
    (files / "steps34_checks.json").write_text(json.dumps({k: v["checks"] for k, v in s34.items()}, indent=1,
                                                          default=str))
    for v in s34.values():
        del v["checks"]

    summary = {"site": site, "points": len(st.rows), "left_out": len(st.left_out), "equipment": len(st.equipment),
               "devices": len(st.devices), "trunks": sorted({d["trunk"] for d in st.devices}),
               "tags": pk["checks"]["tags"], "histories": sum(bool(r["history"]) for r in st.rows),
               "alarms": sum(bool(r["alarm"]) for r in st.rows), "checks_ok": pk["checks"]["ok"],
               "searches": searches, "writeback": wbs, "steps34": s34,
               "steps34_ok": all(v["logic"]["checks_ok"] and v["graphics"]["checks_ok"] for v in s34.values())}
    (out / "pack.json").write_text(json.dumps(summary, indent=1))
    (out / "CHECKLIST.md").write_text(checklist(summary))
    (out / "RESULTS.md").write_text(results_form(summary))
    (out / "README.md").write_text(readme(summary))
    (out / "returned" / ".gitkeep").write_text("")
    return summary


def readme(s: dict) -> str:
    site = s["site"]
    t, r = s["steps34"][site], s["steps34"]["nhaystack_simple"]
    return f"""# Niagara test pack (D8, steps 1 to 4)

For a colleague with Niagara Workbench (4.10 or later), on their own machine. About 45 minutes. Follow
`CHECKLIST.md`, write the outcome in `RESULTS.md`, and put screenshots and the station diff in `returned/`.
Nothing here needs our app: every file opens in Workbench on its own.

| File (in `files/`) | What it is |
|---|---|
| `{site}_station.bog` | Step 2: a new station skeleton from Troop D's confirmed I/O plan: {s['points']} points, {s['equipment']} equipment folders, {s['devices']} controllers on {len(s['trunks'])} MS/TP trunks, {s['histories']} histories, {s['alarms']} alarms, {s['tags']:,} tags |
| `{site}_tags.csv` | Step 1: every equipment folder and point with its Haystack tags and Brick class; the {s['left_out']} points still proposed are listed with status `proposed` and no slot path (they are not in the station) |
| `{site}_points.csv` | Where each point went: controller, trunk, BACnet object, history and alarm, and the rule that placed them |
| `{site}_folder_counts.csv` | Points, histories and alarms per equipment folder (checklist point 4) |
| `checks.json` | Our own checks, run without Workbench: unzips and parses, only types Niagara ships, every point and tag present, reads back as the same graph |
| `writeback_owner_station_original.bog` / `_tagged_copy.bog` / `_diff.csv` | Write-back test on a stand-in owner station (built from Troop D's BMS export, no tags): the original, the copy after the tags were written, and the diff that was confirmed |
| `writeback_nhaystack_simple_original.bog` / `_tagged_copy.bog` / `_diff.csv` | The same on a real Niagara 4 station (the nhaystack test station, data/raw/SOURCES.md) |
| `{site}_logic.bog` | Step 3: the station skeleton plus a `Logic` folder: {t['logic']['blocks']:,} kitControl blocks and {t['logic']['links']:,} links for {t['logic']['units']} units, made from {t['from']}. Each block carries the sequence statement it came from in its `pm:cite` tag |
| `{site}_logic_map.json` / `_logic_blocks.csv` | Every block, the facts it rests on, their source and citation (file, page, section); the inputs left open and why |
| `{site}_graphics.zip` | Step 4: one Px graphic (`px/`) and one HTML5 page (`html/`) per unit, {t['graphics']['units']} units, {t['graphics']['points']} bound points, each value bound to the point's ord in the station; `index.html` lists them |
| `nhaystack_simple_logic.bog` / `_logic_map.json` / `_logic_blocks.csv` / `_graphics.zip` | Steps 3 and 4 on the real Niagara 4 station: {r['logic']['blocks']} blocks for its AHU from the library defaults (it has no sequence), graphics for {r['graphics']['units']} folders |
| `steps34_checks.json` | Our checks on steps 3 and 4, run without Workbench: unzips, parses, only known types, every link joins existing slots, reads back as the same logic, the station is otherwise unchanged, every block cites its source; every graphic ord is a point of the station |

Why these stations: the Reflow demo station named in `CLAUDE.md` §5 needs a sign-in to download, so the write-back is
tested on the stand-in and on a real public station instead. If you have the Reflow demo or any real station you may
share, add it to `returned/` and we will run the write-back on it too.

The station `.bog` is a skeleton to start programming from, not a running station: it has no users, no platform
settings and no device addresses yet. Open it as a file, or paste its `Drivers/BacnetNetwork` into a new station.

The logic and graphics are generated outputs to check and finish, not a commissioned program. Block and slot names
follow the kitControl and kitPx documentation; we have not opened them in Workbench ourselves, which is what point 6
is for. Blocks from a sequence not yet confirmed carry `pm:status = proposed`.
"""


def checklist(s: dict) -> str:
    site = s["site"]
    rows = "\n".join(f"| {x['search']} | `{x['neql']}` | {x['expected']} |" for x in s["searches"])
    o, r = s["writeback"]["owner_station"], s["writeback"]["nhaystack_simple"]
    t = s["steps34"][site]
    ex = ", ".join(f"`{x['folder']}` ({x['system']}, {x['blocks']} blocks)" for x in t["examples"])
    gx = ", ".join(f"`{u}`" for u in t["graphics_units"])
    return f"""# Checklist (one page): Niagara package, steps 1 to 4

Follows plan-delivery §6.7. Tick each box in `RESULTS.md`; a screenshot for every point marked 📷.

**1. The files open with no errors or warnings.** 📷
- Workbench: File > Open > Open File… > `files/{site}_station.bog`. Expand Config/Drivers/BacnetNetwork. Note any
  error dialog, red icon or line in the Application Director / console.
- Also open both `writeback_*_tagged_copy.bog` files the same way.
- Optional: in a new station (New Station wizard), paste `Drivers/BacnetNetwork` from the skeleton; save and restart
  the station; note anything the station log says while starting.

**2. The folder tree matches the equipment list, and point names match the point schedule.** 📷
- Trunks `{', '.join(s['trunks'])}`, then one device per controller (`VAV01_C`…), each with `points/<unit>` folders.
- Compare 5 folders of your choice with `{site}_points.csv` (columns Slot path (ord), Point).

**3. Tags show on the points; a tag search finds the right points.** 📷
- Right-click a point > Edit Tags: Haystack tags (`hs:`) and `brick:class` show; the Haystack ones show as known
  (from the Haystack dictionary), `brick:` and `pm:` as ad hoc.
- Search side bar (NEQL), on the station or the opened file, and write the count found:

| Search | NEQL | Expected |
|---|---|---|
{rows}

**4. The point count per folder equals ours; histories and alarms are where we put them.** 📷
- For 5 folders, compare the number of points, history extensions and alarm extensions with
  `{site}_folder_counts.csv`. Open one history extension (interval 15 min, enabled) and one alarm extension
  (out of range: limits set, alarm class `defaultAlarmClass`).
- Note: the out-of-range limits are set, but whether low/high limits are *enabled* by default is to confirm here.

**5. Write-back: the tags change nothing else, and can be undone.** 📷 + station diff
- Open `writeback_owner_station_original.bog` and `writeback_owner_station_tagged_copy.bog`. Export both to XML
  (or use any compare tool on the two `file.xml` inside the zips) and save the diff to `returned/`.
- Expected: only tag slots added: {o['tags']:,} tags on {o['points']} points and {o['equipment']} folders, exactly as
  `writeback_owner_station_diff.csv` lists; {o['skipped']} points left untagged (not reviewed). Nothing else differs.
- The same on `writeback_nhaystack_simple_*` (a real Niagara 4 station): {r['tags']} tags on {r['points']} points.
- Undo: the original file is the undo (our app keeps it and restores the copy to it byte for byte). Open the original
  again and confirm it has no `hs:` tags.

**6. Wiresheet logic runs; graphics show live values.** 📷
- Logic: open `files/{site}_logic.bog` > `Logic`. Open the wiresheet of {ex}. Note any block shown as an unknown
  type (red), any link Workbench drops, and whether the block and slot names are right (kitControl `LoopPoint`,
  `Reset`, `And`, `Or`, `GreaterThan`, `LessThan`, `NumericSwitch`, `BooleanSwitch`, `Maximum`, `Minimum`,
  `Multiply`, `BooleanDelay`: names taken from the documentation, to confirm).
- On one block, Edit Tags: `pm:cite` shows the sequence statement; compare with `{site}_logic_blocks.csv`.
- Optional, in simulation: paste `Drivers` and `Logic` into a new station; the proxy points have no device, so set
  one loop's input point to a test value (override, or replace the link with a constant) and check the loop output
  moves the way the sequence says. Note what the station log says.
- Graphics: unzip `{site}_graphics.zip`. Open `px/` files {gx} in Workbench (Px editor): widgets show, no unknown type
  (kitPx `BoundLabel`, converters `ObjectToString`, to confirm). Bindings resolve when the station with the points
  is open.
- HTML5: put `html/` in that station's file space (for example `^graphics/`) and open one page in a browser through
  the station (`https://<station>/ord/file:^graphics/html/<unit>.html`): the header says connected and values show.
  Opened from disk, the page says it is not connected; that is expected.
- The same, quickly, on `nhaystack_simple_logic.bog` and `nhaystack_simple_graphics.zip` (a real Niagara 4 station).

Return: `RESULTS.md` filled in, screenshots named `1-open.png`, `2-tree.png`… and the station diff, all in
`returned/`.
"""


def results_form(s: dict) -> str:
    lines = ["# Results form: Niagara package, steps 1 to 4", "",
             "Tester: ______________________  Date: ____________  Workbench / Niagara version: ______________", "",
             "| # | Check | Pass / Fail | What you saw (errors, counts, notes) | Screenshot file |",
             "|---|---|---|---|---|",
             "| 1a | Station skeleton opens with no errors or warnings | | | |",
             "| 1b | Both tagged copies open with no errors or warnings | | | |",
             "| 1c | (optional) Pasted into a new station; it saves and restarts cleanly | | | |",
             "| 2a | Folder tree: trunks, controllers, one folder per unit | | | |",
             "| 2b | Point names match the point list (5 folders checked) | | | |",
             "| 3a | Haystack tags and brick:class show on points (Edit Tags) | | | |"]
    for i, x in enumerate(s["searches"], 1):
        lines.append(f"| 3{chr(97 + i)} | Search: {x['search']} (expected {x['expected']}) | | found: | |")
    lines += ["| 4a | Point count per folder equals folder_counts.csv (5 folders) | | | |",
              "| 4b | History extensions: where listed, interval 15 min, enabled | | | |",
              "| 4c | Alarm extensions: where listed, limits and alarm class right | | | |",
              "| 5a | Owner station: original vs tagged copy differ only by tags | | | |",
              "| 5b | Real station: original vs tagged copy differ only by tags | | | |",
              "| 5c | Original has no hs: tags (undo restores it) | | | |",
              "| 6a | Logic station opens; wiresheets show blocks and links, no unknown types | | | |",
              "| 6b | kitControl block and slot names right (note any we got wrong) | | | |",
              "| 6c | A block's pm:cite matches the sequence statement in logic_blocks.csv | | | |",
              "| 6d | (optional) In simulation, one loop's output moves as the sequence says | | | |",
              "| 6e | Px graphics open in Workbench, no unknown widget types | | | |",
              "| 6f | HTML5 page opened through the station shows live values | | | |",
              "| 6g | nhaystack_simple logic and graphics open the same way | | | |", "",
              "Anything else we should know:", "", "", "",
              "Return this file, the screenshots and the station diff in `returned/`."]
    return "\n".join(lines) + "\n"
