"""The Niagara package of a project: step 1's tag file and step 2's station skeleton, built from the confirmed point
schedule and I/O plan (D3), with the checks' report. The Outputs hub (d12.py) and the colleague's test pack
(testpack.py) both ship it.

    files = build(doc, km)      # {"station.bog": bytes, "tags.csv": rows, "points.csv": rows, "checks.json": dict, ...}

What happens to unconfirmed points (plan-delivery §2.3, nothing unconfirmed ships unmarked): they are LEFT OUT of the
station, and listed in the tag file with status "proposed" and no slot path, so a person sees what is missing and
confirms it on the Point schedule page; the next build puts them in.
"""
from __future__ import annotations

from ..knowledge_model import KnowledgeModel
from . import checks, skeleton
from .tags import Tagger, as_text

TAG_COLUMNS = [("ord", "Slot path (ord)"), ("kind", "Kind"), ("equipment", "Equipment"), ("name", "Point"),
               ("label", "Description"), ("brick", "Brick class"), ("haystack", "Haystack tags (hs)"),
               ("status", "Status"), ("confidence", "Confidence"), ("method", "Method"), ("id", "Our id")]
POINT_COLUMNS = [("ord", "Slot path (ord)"), ("unit", "Equipment"), ("name", "Point"), ("label", "Description"),
                 ("brick_class", "Brick class"), ("io", "I/O type"), ("units", "Units"), ("type", "Niagara type"),
                 ("device", "Controller"), ("trunk", "Trunk"), ("object", "BACnet object"),
                 ("history", "History extension"), ("history_rule", "History rule"), ("alarm", "Alarm algorithm"),
                 ("alarm_rule", "Alarm rule"), ("status", "Status"), ("id", "Our id")]
LEFT_OUT_NOTE = ("Unconfirmed points are left out of the station and listed in the tag file with status 'proposed' "
                 "and no slot path; confirm them on the Point schedule page and rebuild to add them.")


def tag_rows(st: skeleton.Station, doc: dict, km: KnowledgeModel) -> list[dict]:
    """Step 1's tag file: every equipment folder and point with its tags, then the points left out, marked."""
    out = [{"ord": f"station:|slot:{e['path']}", "kind": "equipment", "equipment": e["unit"], "name": "",
            "label": "", "brick": e["class"] or "", "haystack": " ".join(t for t in e["tags"].split()
                                                                         if t.startswith("hs:")),
            "status": "confirmed", "confidence": "", "method": "", "id": e["unit"]} for e in st.equipment]
    out += [{"ord": r["ord"], "kind": "point", "equipment": r["unit"], "name": r["name"], "label": r["label"],
             "brick": r["brick"], "haystack": r["haystack"], "status": r["status"], "confidence": r["confidence"],
             "method": r["method"], "id": r["id"]} for r in st.rows]
    by_id = {r["id"]: r for r in doc["rows"]}
    tagger = Tagger(km)
    for lo in st.left_out:
        r = by_id.get(lo["id"], {})
        hs = as_text({k: v for k, v in tagger.point(r.get("brick_class")).items() if k.startswith("hs:")})
        out.append({"ord": "", "kind": "point", "equipment": lo["unit"], "name": lo["name"],
                    "label": r.get("label", ""), "brick": r.get("brick_class") or "", "haystack": hs,
                    "status": lo["status"], "confidence": r.get("confidence", ""), "method": r.get("method", ""),
                    "id": lo["id"]})
    return out


def build(doc: dict, km: KnowledgeModel, *, include_proposed: bool = False) -> dict:
    st = skeleton.build(doc, km, include_proposed=include_proposed)
    data = st.data
    report = checks.check_bog(data, st.expected)
    rows = tag_rows(st, doc, km)
    unconfirmed = sum(r["status"] != "confirmed" for r in rows if r["kind"] == "point")
    return {"station": st, "bog": data, "tag_rows": rows, "point_rows": st.rows, "checks": report,
            "unconfirmed": unconfirmed, "total": sum(r["kind"] == "point" for r in rows),
            "notes": [LEFT_OUT_NOTE, *st.notes] if st.left_out else list(st.notes)}
