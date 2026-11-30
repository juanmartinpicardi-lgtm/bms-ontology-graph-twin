"""The one call a screen makes when a person does something (plan-delivery §6.4, D5): record it in the person's journal
and ask the curator whether it is worth a rule. For the packages that add actions (D3 the I/O plan, D4 agent
proposals) and for the API routes; the review, the setup and the agent already call it through their own hooks.

    from projectmodel import memory_hooks
    res = memory_hooks.action(store, "io_plan", "ana@example.com", "Set spare I/O to 20% on AHU-1",
                              project="troop-d/documents", action="edit", detail={"row": "AHU-1", ...},
                              rule={"area": "io_plan", "when": {"field": "spare_pct", "value": 10},
                                    "then": {"value": 20}})
    res["episode"]    the episode id, or None when the person has not agreed to be recorded (nothing was written)
    res["asks"]       "Save this as a rule?" asks this action touched (the same edit made twice), each with
                      {id, question, choices: [{key, scope, label}], payload: {title, ...}}. Show them with the
                      React <SaveAsRule asks={...} /> line (web/src/memory/SaveAsRule.tsx); a click posts to
                      POST /api/memory/asks/{id} {choice}

`rule` is optional: {area, when, then}, the edit written as a condition. With it the action is a *signed* edit: the
same area, condition and result twice in one project becomes a pending edit rule (curator.after_episode). Once saved,
memory.edit_rules(project, area) returns it, and the step that applies it names "<scope>:<id>" in the fact's
provenance (`rules` on a setup fact, attrs.convention on a graph node), which the screens show as "used rule X".
"""
from __future__ import annotations

import json

from . import journal
from .db.store import Store


def signature(rule: dict) -> str:
    """What makes two edits the same edit: the area, the condition and the result."""
    return f"{rule['area']}|" + json.dumps([rule.get("when"), rule.get("then")], sort_keys=True, ensure_ascii=False,
                                           default=str)


def action(store: Store, kind: str, person: str | None, summary: str, *, project: str = "", action: str = "",
           detail: dict | None = None, rule: dict | None = None, km=None) -> dict:
    """Record one action (journal.record) and run the curator on it. Returns {episode, asks} (see the docstring)."""
    from . import curator

    detail = dict(detail or {})
    sig = ""
    if rule:
        if not rule.get("area") or not isinstance(rule.get("when"), dict) or not isinstance(rule.get("then"), dict):
            raise ValueError("a rule needs an area, and `when` and `then` mappings")
        detail["rule"] = rule
        sig = signature(rule)
    eid = journal.record(store, kind, person, summary, detail, project=project, action=action, signature=sig)
    asks = curator.after_episode(store, km, eid) if eid else []
    return {"episode": eid, "asks": asks}


def asks_for(store: Store, project: str | None, person: str | None) -> list[dict]:
    """The pending "Save this as a rule?" asks this person's own edits taught on `project` (none when not recording)."""
    from . import curator
    if not person or not journal.recording(store, person):
        return []
    return curator.asks(store, project, person)
