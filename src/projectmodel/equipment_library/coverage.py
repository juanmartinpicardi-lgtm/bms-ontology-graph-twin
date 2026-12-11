"""How complete the library's documents are: per document slot, how many make-and-model entries and controllers
have one, and whether the library has read it (fetched, pages counted, checksum) or holds only its link.

    table(root, km)     {"models": {...}, "controllers": {...}}: per slot, filled / read / link only / missing
    markdown(t)         the same as a Markdown table (library/coverage.md)

Representative stand-ins are ours and have no manufacturer documents, so they are left out of the counts. A "model
to confirm" entry (a make with no model) has nothing to search for: it is counted, and listed apart.
"""
from __future__ import annotations

from pathlib import Path

from .catalog import LIBRARY_DIR, load_library
from .controllers import load_controllers
from .workspace import DOC_SLOTS, SLOT_OF, _doc, controller_documents

SLOTS = [s for s in DOC_SLOTS if s["key"] != "other"]


def _count(items: list[tuple[str, list[dict]]], kind: str) -> dict:
    out = {"items": len(items), "slots": {}}
    for s in SLOTS:
        if kind not in s["for_"]:
            continue
        read = link = section = 0
        missing = []
        for iid, docs in items:
            mine = [_doc(d) for d in docs if SLOT_OF.get(d.get("type") or "other", "other") == s["key"]]
            inside = [d for d in docs if _doc(d)["read"] and any(x.get("slot") == s["key"]
                                                                  for x in d.get("sections") or [])]
            if any(d["read"] for d in mine):
                read += 1
            elif inside:
                read += 1
                section += 1
            elif mine:
                link += 1
            else:
                missing.append(iid)
        out["slots"][s["key"]] = {"label": s["label"], "filled": read + link, "read": read, "link_only": link,
                                  "in_a_section": section,
                                  "missing": missing}
    out["with_any"] = sum(1 for _, docs in items if docs)
    out["fully_read"] = sum(1 for _, docs in items if docs and all(_doc(d)["read"] for d in docs))
    return out


def table(root: Path = LIBRARY_DIR, km=None) -> dict:
    lib = load_library(root, km=km)
    models = [(e.id, [vars(d) for d in e.documents]) for e in sorted(lib.entries.values(), key=lambda e: e.id)
              if e.kind == "model"]
    ctl = [(p.id, controller_documents(p, root)) for p in load_controllers(km=km).values()]
    t = {"models": _count(models, "model"), "controllers": _count(ctl, "controller")}
    t["models"]["to_confirm"] = sorted(e.id for e in lib.entries.values() if e.kind == "model" and not e.model_codes)
    t["models"]["point_lists"] = sorted(e.id for e in lib.entries.values() if e.has_point_list)
    return t


def markdown(t: dict, title: str = "") -> str:
    lines = [f"### {title}", ""] if title else []
    for key, name in (("models", "Make-and-model entries"), ("controllers", "Controllers and I/O modules")):
        c = t[key]
        lines += [f"**{name}** ({c['items']}; {c['with_any']} with at least one document, "
                  f"{c['fully_read']} with every document read)", "",
                  "| Slot | Filled | Read | of which pages inside another document | Link only | Missing |",
                  "|---|---:|---:|---:|---:|---:|"]
        for s in c["slots"].values():
            lines.append(f"| {s['label']} | {s['filled']} | {s['read']} | {s.get('in_a_section', 0)} | "
                         f"{s['link_only']} | {len(s['missing'])} |")
        lines.append("")
    m = t["models"]
    lines.append(f"Point lists read from a document (BACnet or Modbus, page-cited): {len(m['point_lists'])}"
                 + (f" ({', '.join(m['point_lists'])})" if m["point_lists"] else "") + ".")
    lines.append("")
    return "\n".join(lines)
