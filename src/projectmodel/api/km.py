"""The knowledge model explorer in the React app (F1): the reusable model, measured against one mapped project
(km_explorer.py does the work). Read-only: the model is edited in knowledge_model/ (YAML/TTL, reviewed in git), and
conventions in conventions/; then the mapper is run again.

    GET  /api/km?project=                                  the model's size, and the project it is measured against
    GET  /api/km/explore?project=&accept=                  classes (coverage, precision and recall against the
                                                           ground truth when the site has one), templates (slot fill),
                                                           unknown words, relations, classes missing from the model
    GET  /api/km/classes/{cls}?project=                    one class: definition, parents, subclasses, examples here,
                                                           and what the mapper confused it with
    GET  /api/km/conventions?project=&scopes=a&scopes=b    the convention layers on top of the model and the points each
                                                           entry decided in this project (default: the project's layers)
"""
from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query

from .. import km_explorer as kx
from ..conventions import CONV_DIR, ConventionError, apply_conventions, load_layers, scopes_for
from ..db.store import Store
from ..projects import DEFAULT, label, list_projects
from ..scoring.score import DEFAULT_ACCEPT, GT_DIR, load_ground_truth
from .deps import knowledge_model, store

router = APIRouter(prefix="/api/km", tags=["knowledge model"])


@lru_cache(maxsize=8)
def _gt(site: str):
    return load_ground_truth(site)


def _project(s: Store, project: str | None) -> str | None:
    projects = list_projects(s)
    if project:
        if project not in projects:
            raise HTTPException(404, f"No project {project}")
        return project
    return (DEFAULT if DEFAULT in projects else projects[0]) if projects else None


def _ground_truth(project: str | None):
    site = project.split("/")[0] if project else ""
    return _gt(site) if project and (GT_DIR / site).exists() else None


@router.get("")
def summary(project: str | None = None, s: Store = Depends(store)) -> dict:
    km = knowledge_model()
    p = _project(s, project)
    classes = list(km.classes.values())
    return {"classes": len(km.classes), "equipment": sum(i.kind == "equipment" for i in classes),
            "points": sum(i.kind == "point" for i in classes), "ba": sum(i.source == "ba" for i in classes),
            "templates": len(km.templates), "abbreviations": len(km.name_rules.abbreviations),
            "words": len(km.name_rules.vocabulary), "brick_version": km.brick_version,
            "relations": list(km.relations), "ba_relations": list(km.ba_relations),
            "project": p, "project_label": label(p) if p else None, "ground_truth": _ground_truth(p) is not None,
            "projects": [{"id": x, "label": label(x)} for x in list_projects(s)], "accept": DEFAULT_ACCEPT,
            "edit_in": "knowledge_model/"}


@router.get("/explore")
def explore(project: str | None = None, accept: float = DEFAULT_ACCEPT, s: Store = Depends(store)) -> dict:
    km = knowledge_model()
    p = _project(s, project)
    if not p:
        return {"project": None}
    gt = _ground_truth(p)
    fit = kx.template_fit(km, s, p)
    return {"project": p, "accept": accept, "ground_truth": gt is not None,
            "classes": kx.class_coverage(km, s, p, gt, accept),
            "templates": [{**t, "extra classes": [{"class": c, "points": n} for c, n in t["extra classes"]]}
                          for t in fit],
            "unknown": kx.unknown_tokens(s, p, accept),
            "relations": kx.relation_usage(km, s, p),
            "missing": kx.missing_classes(km, s, p, gt) if gt is not None else None}


@router.get("/classes/{cls}")
def class_detail(cls: str, project: str | None = None, s: Store = Depends(store)) -> dict:
    km = knowledge_model()
    if cls not in km.classes:
        raise HTTPException(404, f"No class {cls} in the knowledge model")
    p = _project(s, project)
    info = km.classes[cls]
    d = kx.class_detail(km, s, p, cls, _ground_truth(p)) if p else {}
    return {"class": cls, "kind": info.kind, "source": info.source, **d,
            "truly_this": [{"mapper_said": a, "points": n} for a, n in d.get("truly this, mapper said", [])],
            "mapper_said_this": [{"true_class": a, "points": n} for a, n in d.get("mapper said this, truly", [])]}


@router.get("/conventions")
def conventions(project: str | None = None, scopes: list[str] | None = Query(default=None),
                s: Store = Depends(store)) -> dict:
    p = _project(s, project)
    available = sorted(str(f.relative_to(CONV_DIR).with_suffix("")) for f in CONV_DIR.glob("*/*.yaml"))
    configured = scopes_for(p) if p else []
    chosen = [sc for sc in configured if sc in available] if scopes is None else [sc for sc in scopes if sc]
    out = {"project": p, "available": available, "configured": configured, "scopes": chosen, "rows": [],
           "problems": []}
    if not p or not chosen:
        return out
    try:
        layers = load_layers(chosen)
        apply_conventions(knowledge_model(), layers)  # checks the layers; returns a copy, the model is left as it is
    except ConventionError as e:
        out["problems"] = e.problems
        return out
    out["rows"] = kx.convention_entries(knowledge_model(), s, p, layers)
    return out
