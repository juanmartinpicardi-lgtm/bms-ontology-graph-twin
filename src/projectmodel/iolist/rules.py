"""Edit rules of the I/O plan (area `io_plan`): a person's edit made twice becomes a rule the next estimate applies.

An edit to a row is journaled (kind `io_plan`) with a signature that says what changed for which kind of point, not
for which unit: "on ahu units, Fan_Status rows have io NET". The second time the same signature is seen in a project,
the curator proposes the rule and the page shows the quiet line "Save this as a rule? This project / contractor X /
everywhere / No" (curator.asks / answer). A saved rule lives in that scope's learned-conventions skill
(rules/edits.yaml) as

    {id, area: io_plan, when: {family, brick_class[, field]}, then: {<field>: <value>} | {delete: true} | {add: {...}}}

and `apply_rules` applies the rules of a project's scopes (everywhere, its contractor, its listed scopes, its site;
the most specific scope wins) to the rows the estimate made, naming the rule in each changed row's provenance.

Saving for everywhere is checked first (`dev_check`): the Troop D estimate (rules plus the saved model answers,
offline) is scored with and without the rule, and a rule that lowers any unit type's recall or precision is refused.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

AREA = "io_plan"
FIELDS = ("io", "brick_class", "label", "units", "name")   # cells whose edit can become a rule
DEV_SITE = "troop_d"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


# signatures ----------------------------------------------------------------------------------------------------------

def edit_rule(action: str, row: dict, field: str | None = None, value=None) -> dict | None:
    """The rule an edit would become, or None when the edit is not pattern-like (a count, a confirm, a free note)."""
    fam, cls = row.get("family"), row.get("brick_class")
    if not fam or not cls:
        return None
    if action == "edit" and field in FIELDS and value not in (None, ""):
        return {"area": AREA, "when": {"family": fam, "brick_class": cls, "field": field}, "then": {field: value}}
    if action == "delete":
        return {"area": AREA, "when": {"family": fam, "brick_class": cls}, "then": {"delete": True}}
    if action == "add":
        return {"area": AREA, "when": {"family": fam},
                "then": {"add": {"brick_class": cls, "io": row.get("io"), "label": row.get("label") or cls}}}
    return None


def signature(rule: dict) -> str:
    """The same change to the same kind of point, whatever the unit: two of these make a proposal."""
    w, t = rule["when"], rule["then"]
    if "add" in t:
        return f"{AREA}|add|{w['family']}|{t['add']['brick_class']}|{t['add'].get('io')}"
    if t.get("delete"):
        return f"{AREA}|delete|{w['family']}|{w['brick_class']}"
    f = w.get("field")
    return f"{AREA}|edit|{w['family']}|{w['brick_class']}|{f}|{t.get(f)}"


def describe(rule: dict) -> str:
    w, t = rule["when"], rule["then"]
    if "add" in t:
        return f"every {w['family']} unit gets a {t['add']['brick_class']} ({t['add'].get('io')}) row"
    if t.get("delete"):
        return f"{w['family']} units have no {w['brick_class']} row"
    f = w.get("field")
    return f"on {w['family']} units, {w['brick_class']} rows have {f} {t.get(f)!r}"


# reading and applying ------------------------------------------------------------------------------------------------

def scopes(project: str, contractor: str | None = None) -> list[str]:
    """The project's scopes, broadest first: everywhere, its contractor, its listed scopes, its site."""
    from ..conventions import CONV_DIR, _listed
    out = ["global"]
    if contractor:
        out.append(f"contractor/{slug(contractor)}")
    out += [s for s in _listed(project, CONV_DIR) if s not in out]
    out.append(f"site/{project.split('/')[0]}")
    return out


def load_rules(project: str, contractor: str | None = None, *, knowledge: Path | None = None) -> list[dict]:
    """The saved io_plan edit rules of the project's scopes, the most specific scope last (it is applied last)."""
    from ..memory import knowledge_dir, rule_files
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    order = scopes(project, contractor)
    out = []
    for scope, path in rule_files(root):
        if path.name != "edits.yaml" or scope not in order:
            continue
        for er in (yaml.safe_load(path.read_text()) or {}).get("edits") or []:
            if er.get("area") == AREA and isinstance(er.get("when"), dict) and isinstance(er.get("then"), dict):
                out.append({"scope": scope, **er})
    return sorted(out, key=lambda r: order.index(r["scope"]))


def _matches(rule: dict, row: dict) -> bool:
    w = rule["when"]
    return row.get("family") == w.get("family") and (not w.get("brick_class") or row.get("brick_class") ==
                                                     w["brick_class"])


def apply_rules(rows: list[dict], rules: list[dict], units: list | None = None) -> list[dict]:
    """The rows with the rules applied. A changed row keeps its source and names the rule (rules, evidence); a rule's
    row is as sure as a person's choice made twice and saved, so it is confirmed (confirmed_by the rule)."""
    from .estimate import make_row
    out = [dict(r) for r in rows]
    for rule in rules:
        rid = rule.get("id") or "rule"
        ev = {"source": "rule", "ref": f"{rule['scope']}: {rid}", "text": describe(rule)}
        t = rule["then"]
        if "add" in t:
            a = t["add"]
            for u in units or []:
                if u.family != rule["when"].get("family"):
                    continue
                if any(r["unit"] == u.tag and r["brick_class"] == a["brick_class"] for r in out):
                    continue
                key = "r-" + slug(a["brick_class"])
                row = make_row(u, key=key, name=a.get("label") or a["brick_class"], label=a.get("label") or
                               a["brick_class"], brick_class=a["brick_class"], io=a.get("io") or "NET",
                               units=a.get("units", ""), source="human", evidence=[ev], method="rule", n=1,
                               confidence=0.95, reason=f"saved rule: {describe(rule)}")
                row["rules"] = [rid]
                row["status"], row["confirmed_by"] = "confirmed", f"rule {rid}"
                out.append(row)
            continue
        for r in out:
            if not _matches(rule, r) or r.get("status") == "suggested":
                continue
            r["rules"] = [*(r.get("rules") or []), rid]
            r["evidence"] = [*(r.get("evidence") or []), ev]
            if t.get("delete"):
                r["status"], r["reason"] = "rejected", f"saved rule: {describe(rule)}"
                continue
            for f, v in t.items():
                if f in FIELDS:
                    r[f] = v
            r["method"], r["confidence"] = "rule", max(r.get("confidence") or 0, 0.95)
            r["status"], r["confirmed_by"] = "confirmed", f"rule {rid}"
    return out


# the curator's area: where a rule can be saved, and its dev-set check -----------------------------------------------

def choices(project: str) -> list[dict]:
    """Beyond this project and its listed scopes: the contractor the project's I/O plan names."""
    from .project import contractor_of
    c = contractor_of(project)
    return [{"key": "contractor", "scope": f"contractor/{slug(c)}", "label": f"Contractor: {c}"}] if c else []


@lru_cache(maxsize=1)
def _dev_inputs():
    from .inputs import from_package
    from .project import TEST_PACKAGES
    return from_package(TEST_PACKAGES[DEV_SITE])


def dev_estimate(extra_rules: list[dict] | None = None) -> list[dict]:
    """Troop D's estimate, offline: the rules, the model answers saved in reports/iolist, and `extra_rules`."""
    from .estimate import estimate
    from .project import saved_answers_fill
    inp = _dev_inputs()
    rows = estimate(inp, ai=saved_answers_fill(DEV_SITE))["rows"]
    return apply_rules(rows, extra_rules or [], inp.units) if extra_rules else rows


def dev_check(entry: dict, pid: str = "dev-check") -> dict:
    """Score the Troop D estimate with and without the rule. Refused when any unit type's recall or precision drops."""
    from .score import load_key, score
    key = load_key(DEV_SITE)
    rule = {"scope": "global", "id": pid, **{k: entry[k] for k in ("area", "when", "then") if k in entry}}
    before = score(dev_estimate(), key)
    after = score(dev_estimate([rule]), key)
    row = {"project": DEV_SITE, "before": before["points"], "after": after["points"], "dropped": []}
    for t, b in before["per_unit_type"].items():
        a = after["per_unit_type"].get(t) or {}
        for m in ("recall_pct", "precision_pct"):
            if b.get(m) is not None and (a.get(m) or 0) < b[m]:
                row["dropped"].append(f"{t} {m.split('_')[0]} {b[m]} → {a.get(m)}")
    why = "; ".join(row["dropped"])
    return {"measured": True, "ok": not why, "sets": [row],
            "why": f"it lowers the Troop D point schedule score: {why}" if why else "no dev-set score drops"}


def _register() -> None:
    from .. import curator
    curator.EDIT_AREAS[AREA] = {"choices": choices, "dev_check": dev_check}


_register()
