"""Equipment library: what we know about each make and model (documents, protocols, point list with page numbers),
the representative models, and the controller profiles. A person approves an entry once; every project reuses it.
Code: src/projectmodel/equipment_library/ (api.py holds the functions this page calls)."""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import box, knowledge_model  # noqa: E402
from projectmodel.equipment_library import api, pictures  # noqa: E402

km = knowledge_model()

st.write("What we know about each make and model: its manufacturer's documents, the protocols it speaks and its "
         "point list, every row with the page it comes from. A machine proposes an entry; a person approves it once, "
         "and every later project reuses it.")

rows = api.entries(km=km)
lib = box("el_entries", "Entries", "inventory_2")
c1, c2, c3, c4 = lib.columns(4)
c1.metric("Model entries", sum(r["kind"] == "model" for r in rows))
c2.metric("With a point list", sum(r["point_list"] for r in rows))
c3.metric("Waiting for a person", sum(r["status"] == "proposed" for r in rows))
c4.metric("Stand-ins waiting", sum(r["kind"] == "representative" and r["status"] == "proposed" for r in rows),
          help="Representative entries stand in for a unit whose documents name no make or model. They are built "
               "by rule from our templates and can be used now, but show as unconfirmed until a person approves them.")
show = lib.radio("Show", ["Waiting for a person", "All"], horizontal=True, key="el_show")
kind = lib.radio("Kind", ["All kinds", "Make and model", "Representative stand-ins"], horizontal=True, key="el_kind")
view = [r for r in rows if (show == "All" or r["status"] == "proposed")
        and (kind == "All kinds" or (r["kind"] == "representative") == (kind == "Representative stand-ins"))]
lib.dataframe(pd.DataFrame(view)[["id", "kind", "manufacturer", "family", "model_family", "status", "documents",
                                  "points", "seen_in", "proposed_by"]] if view else pd.DataFrame(),
              hide_index=True, use_container_width=True)

pick = lib.selectbox("Open an entry", [r["id"] for r in view] or [r["id"] for r in rows], key="el_pick")
if pick:
    d = api.entry(pick)
    e = d["entry"]
    lib.markdown(f"**{e['model_family']}** · {e['manufacturer'] or 'ours'} · {e['family']} · status **{e['status']}**"
                 + (f" · approved by {e['approved_by']}" if e["approved_by"] else ""))
    pic, meta = pictures.picture_path(pick), pictures.index().get(pick)
    if pic and meta:
        lib.image(str(pic), width=320,
                  caption=f"Illustration, not evidence: {meta['subject']}, drawn by Nano Banana 3"
                          + (" after looking the model up" if meta["searched"] else " as a typical example")
                          + (f", checked by {meta['checked_by']} (no logo or text)" if meta["checked"] else
                             ", not passed by the check") + f". {meta['made']}.")
    if e["kind"] == "representative" and e["status"] == "proposed":
        lib.info("A stand-in waiting for a person. Units with no make or model already use it, and outputs mark them "
                 "as unconfirmed. Check its points against the template, then approve or reject it.")
    if e["notes"]:
        lib.caption(e["notes"])
    if d["documents"]:
        lib.dataframe(pd.DataFrame(d["documents"])[["id", "type", "title", "url", "pages", "fetched"]], hide_index=True)
    if e["protocols"]:
        lib.dataframe(pd.DataFrame(e["protocols"]), hide_index=True)
    if d["points"]:
        lib.dataframe(pd.DataFrame(d["points"]), hide_index=True, use_container_width=True)
    if e["status"] == "proposed":
        who = lib.text_input("Your name", key="el_who")
        why = lib.text_input("Why (optional)", key="el_why")
        a, r = lib.columns(2)
        if a.button("Approve", disabled=not who.strip(), key="el_ok"):
            api.review(pick, "approved", who, why, km=km)
            st.rerun()
        if r.button("Reject", disabled=not who.strip(), key="el_no"):
            api.review(pick, "rejected", who, why, km=km)
            st.rerun()

ctl = box("el_ctl", "Controller profiles", "memory")
ctl.write("Inputs and outputs of controllers and I/O modules, from their datasheets. The I/O plan sizes panels "
          "with these.")
ctl.dataframe(pd.DataFrame(api.controllers(km=km)), hide_index=True, use_container_width=True)
