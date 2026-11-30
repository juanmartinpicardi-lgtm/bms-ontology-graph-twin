"""The Data tables page (F1, from app/views/data_tables.py): the project's points, equipment and links, flat, with
every row's provenance (source, file, row or path, method, confidence, status, who confirmed it, revision).

    GET /api/projects/{site}/{input}/tables                  the row count of each table
    GET /api/projects/{site}/{input}/tables/{name}           one table's rows: points, equipment or links
    GET /api/projects/{site}/{input}/tables/{name}/csv       the same rows as a CSV download

Nothing here writes.
"""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..db.store import Store
from ..tree import rel_source
from .deps import project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["tables"])

NODE_COLS = ["id", "label", "class", "confidence", "method", "status", "confirmed_by", "source", "source_file",
             "source_ref", "revision"]
EDGE_COLS = ["src", "rel", "dst", "confidence", "method", "status", "confirmed_by", "source", "source_file",
             "source_ref", "revision"]
TABLES = {"points": ["equipment", *NODE_COLS], "equipment": NODE_COLS, "links": EDGE_COLS}


def _rows(s: Store, project: str, name: str) -> list[dict]:
    if name == "links":
        return [{k: rel_source(e[k]) if k == "source_file" else e[k] for k in EDGE_COLS} for e in s.edges(project)]
    if name not in TABLES:
        raise HTTPException(404, f"No table {name}; tables: {', '.join(TABLES)}")
    on = {e["dst"]: e["src"] for e in s.edges(project, "hasPoint") if e["status"] != "rejected"}
    kind = "point" if name == "points" else "equipment"
    out = []
    for n in s.nodes(project, kind):
        row = {k: rel_source(n[k]) if k == "source_file" else n[k] for k in NODE_COLS}
        out.append({"equipment": on.get(n["id"], ""), **row} if kind == "point" else row)
    return sorted(out, key=lambda r: (r.get("equipment", ""), r["label"] or "", r["id"]))


@router.get("/{site}/{input}/tables")
def tables(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    n = dict(s.conn.execute("SELECT kind, COUNT(*) FROM nodes WHERE project = ? AND kind IN ('point', 'equipment')"
                            " GROUP BY kind", (p,)).fetchall())
    links = s.conn.execute("SELECT COUNT(*) FROM edges WHERE project = ?", (p,)).fetchone()[0]
    return {"tables": [{"name": "points", "rows": n.get("point", 0)}, {"name": "equipment", "rows": n.get("equipment", 0)},
                       {"name": "links", "rows": links}]}


@router.get("/{site}/{input}/tables/{name}")
def table(site: str, input: str, name: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    rows = _rows(s, p, name)
    return {"name": name, "columns": TABLES[name], "rows": rows}


@router.get("/{site}/{input}/tables/{name}/csv")
def table_csv(site: str, input: str, name: str, q: str = "", s: Store = Depends(store)) -> Response:
    """`q` keeps the rows that hold every word of it somewhere (case-insensitive), as the page's search does."""
    p = require_project(s, project_id(site, input))
    rows = _rows(s, p, name)
    if q:
        words = q.lower().split()
        rows = [r for r in rows
                if all(w in " ".join(str(v) for v in r.values() if v is not None).lower() for w in words)]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=TABLES[name])
    w.writeheader()
    w.writerows(rows)
    fname = f"{p.replace('/', '_')}_{name}.csv"
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})
