"""The learning loop (plan-workflow-ai §5.5, work package W10; spec-memory-skills §6; spec-tribal-knowledge T3): fixes
people make in review become proposed conventions; a person approves one; from the next run the rules do the work.

    fixes(store, project)                       every class fix and move a person made, with its features (review.py)
    find(store, km, project)                    rules only: repeated fixes -> candidate conventions, each with its
                                                possible patterns and what each would change now (a dry run)
    propose(store, km, project, router=None)    candidates -> pending proposals. The memory_curator job, when models
                                                are on, picks one of the rules' patterns and phrases the proposal:
                                                candidates in, ids out; it never writes a class or a pattern
    pending(store) · proposal(store, id) · approve(store, km, id, by) · reject(store, id, by, why)

What counts as a pattern (rules first): MIN_FIXES or more fixes of points with the same class change (before ->
after), on equipment of the same template, whose names share a word that is not the equipment's own name. The
convention it proposes is a scoped class hint: names like these, on that template, are `after` instead of `before`
({pattern, class, template, instead_of}, conventions.py). A fix on a guided-setup project proposes a setup term
(phrase -> class) instead. Moves (a point put on other equipment) and equipment class fixes are captured with their
features but propose nothing yet: no rule kind regroups points or retypes equipment from a name.

Checks before anyone sees a proposal: the class and template exist in the knowledge model (the same check as any
convention file); a pattern that contradicts a person's decision (a point a person classed otherwise, that the
pattern would change) is dropped; what each pattern would change now is counted on the project's current graph.

Approving writes the entry to knowledge/skills/<scope>/learned-conventions-<name>/ (spec-memory-skills §5.1): SKILL.md
(version bumped, approver, evidence) and rules/conventions.yaml (class hints) or rules/terms.yaml (setup terms). The
mapper and the setup read those files on their next run (conventions.load_layers, conventions.learned_terms), as
method=rule with the convention's id in the provenance. A person's decision is never overridden: review rows are not
replaced by any run (db/store.py). Rejected proposals stay rejected: the same proposal is not made again.

Proposals wait in SQLite (`proposals`, spec-memory-skills §5.2), not in git: only approved conventions are files.

Memory layer (plan-delivery §6.4, D5): the journal (journal.py) triggers the curator, and a person answers inline.

    after_episode(store, km, episode_id)        run after a hook writes an episode: a fix made twice, or the same
                                                setup answer (any edit with a signature) given twice, becomes a
                                                pending proposal. Returns the "Save this as a rule?" asks it touched
    asks(store, project, person)                the pending proposals to ask about, each with its scope choices
    scope_choices(project, kind)                this project (its site), its designer, contractor and customer,
                                                and everywhere (only for kinds that have a dev-set score)
    answer(store, km, id, by, choice)           a choice's key or scope saves the rule there; "no" refuses it
    dev_check(kind, entry)                      the dev-set score with and without the rule (Alpha, both exports)
    learn_from_notes(store, km, project)        naming notes become remembered facts, or proposed abbreviations
    learn_from_conventions(store, km, project)  convention files' descriptions become remembered facts; their
                                                abbreviations are proposed for the project's wider scopes

A rule saved "everywhere" (scope global) must not lower the dev-set score: `approve` runs `dev_check` first and
refuses when any measure drops (the proposal stays pending, so the person can save it for a narrower scope). Kinds with
no dev-set score yet (setup terms, edit rules) are not offered for everywhere. `liberty_boe` is never used here.
Saved and refused rules are episodes in the decider's journal.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from . import journal
from .db.store import REVIEW, Store
from .knowledge_model import KnowledgeModel
from .review import name_words

MIN_FIXES = 2   # the same fix made twice is a pattern (plan §7, W10)
EXAMPLES = 5
JOB = "memory_curator"

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id          TEXT PRIMARY KEY,
    project     TEXT NOT NULL,
    scope       TEXT NOT NULL,
    op          TEXT NOT NULL,              -- rules.patch
    target      TEXT,                       -- the skill the entry goes into
    payload     TEXT NOT NULL,              -- JSON: kind, entry, file, options, chosen, title
    why         TEXT NOT NULL,
    evidence    TEXT NOT NULL,              -- JSON: the fixes (node, name, before, after, by, template)
    lane        TEXT NOT NULL DEFAULT 'approve',
    checks      TEXT NOT NULL,              -- JSON: would_change, examples, contradicted options, model
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    model       TEXT,
    llm_call    INTEGER,
    decided_by  TEXT,
    decided_at  TEXT,
    reason      TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def ensure_schema(store: Store) -> None:
    store.conn.executescript(SCHEMA)


# 1. capture --------------------------------------------------------------------------------------------------------

@dataclass
class Fix:
    project: str
    node: str
    kind: str                 # class | move
    before: str | None        # the machine's class, or the equipment the point left
    after: str | None         # the person's class, or the equipment the point went to
    by: str
    at: str
    f: dict = field(default_factory=dict)   # features (review.features)

    @property
    def name(self) -> str:
        return self.f.get("name", "")


def fixes(store: Store, project: str) -> list[Fix]:
    """Every class fix and every move a person made on `project`, oldest first."""
    out = []
    for r in store.conn.execute("SELECT * FROM nodes WHERE project = ? AND source = ? AND method = 'human'",
                                (project, REVIEW)):
        rv = json.loads(r["attrs"] or "{}").get("review") or {}
        before = (rv.get("previous") or {}).get("class")
        if rv.get("action") == "fix" and before != r["class"]:
            out.append(Fix(project, r["id"], "class", before, r["class"], rv.get("by", ""), rv.get("at", ""),
                           rv.get("features") or {"name": r["label"], "words": name_words(r["label"]),
                                                  "kind": r["kind"]}))
    for e in store.conn.execute("SELECT * FROM edges WHERE project = ? AND rel = 'hasPoint' AND method = 'human'"
                                " AND status = 'confirmed'", (project,)):
        rv = json.loads(e["attrs"] or "{}").get("review") or {}
        if rv.get("action") == "move":
            left = (rv.get("previous") or {}).get("equipment") or [None]
            out.append(Fix(project, e["dst"], "move", left[0], e["src"], rv.get("by", ""), rv.get("at", ""),
                           rv.get("features") or {}))
    return sorted(out, key=lambda x: (x.at, x.node))


# 2. find the pattern (rules) -----------------------------------------------------------------------------------------

def _w(word: str) -> str:
    """A regex for one name word, not inside a longer word."""
    return rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])"


def _name_regex(name: str) -> str:
    """The name itself, case-insensitive, any number where it has a number."""
    return re.sub(r"\d+", r"\\d+", re.escape(name.strip()))


@dataclass
class Option:
    id: str
    pattern: str              # regex on the point name (class hints) or the phrase (setup terms)
    says: str                 # in words
    would_change: list[str] = field(default_factory=list)   # point ids this would change now (not the evidence)
    examples: list[str] = field(default_factory=list)
    adds: int | None = None   # points it changes that the narrower option before it does not (None: the first)


@dataclass
class Candidate:
    id: str                   # C1, C2... in one find() run
    project: str
    kind: str                 # class_hints | terms
    before: str
    after: str
    template: str | None
    fixes: list[Fix]
    options: list[Option]
    chosen: str               # the option the rules pick
    dropped: list[dict] = field(default_factory=list)   # options that contradict a person's decision

    def option(self, oid: str) -> Option:
        return next(o for o in self.options if o.id == oid)


def _is_setup(project: str, fx: list[Fix]) -> bool:
    return project.endswith("/documents") or any(str(x.f.get("source", "")).startswith("setup:") for x in fx)


def _graph(store: Store, project: str) -> dict[str, dict]:
    """Point id -> name, class, description, method, source and its equipment's template, as the graph is now."""
    equip = {r["id"]: json.loads(r["attrs"] or "{}").get("template")
             for r in store.conn.execute("SELECT id, attrs FROM nodes WHERE project = ? AND kind = 'equipment'",
                                         (project,))}
    on = {e["dst"]: e["src"] for e in store.conn.execute(
        "SELECT src, dst FROM edges WHERE project = ? AND rel = 'hasPoint' AND status != 'rejected'"
        " ORDER BY method = 'human'", (project,))}  # a person's placement last, so it wins
    out = {}
    for r in store.conn.execute("SELECT * FROM nodes WHERE project = ? AND kind = 'point'", (project,)):
        a = json.loads(r["attrs"] or "{}")
        out[r["id"]] = {"name": r["label"], "class": r["class"], "description": a.get("description", ""),
                        "human": r["method"] == "human" or r["source"] == REVIEW, "template": equip.get(on.get(r["id"]))}
    return out


def _effect(pattern: str, kind: str, template: str | None, before: str, after: str, graph: dict, evidence: set
            ) -> tuple[list[str], list[str]]:
    """(points this would change now, people's decisions it contradicts), evidence left out."""
    change, contra = [], []
    if kind == "terms":
        def hit(p):
            return p["name"].lower() == pattern.lower() or re.search(rf"(?<!\w){re.escape(pattern)}(?!\w)",
                                                                     p["description"], re.I)
    else:
        rx = re.compile(pattern)

        def hit(p):
            return (template is None or p["template"] == template) and rx.search(p["name"])
    for pid, p in graph.items():
        if pid in evidence or not hit(p):
            continue
        if p["human"]:
            if p["class"] != after:
                contra.append(pid)
        elif p["class"] == before or kind == "terms":
            if p["class"] != after:
                change.append(pid)
    return sorted(change), sorted(contra)


def _components(fx: list[Fix], key) -> list[list[Fix]]:
    """Fixes linked when they share a key word (union-find), in order."""
    parent = list(range(len(fx)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    words = [key(x) for x in fx]
    for i in range(len(fx)):
        for j in range(i + 1, len(fx)):
            if words[i] & words[j]:
                parent[root(j)] = root(i)
    groups = defaultdict(list)
    for i, x in enumerate(fx):
        groups[root(i)].append(x)
    return list(groups.values())


def _key_words(x: Fix) -> set[str]:
    own = set(name_words(x.f.get("equipment_label") or ""))
    return {w for w in x.f.get("words") or name_words(x.name) if w not in own and len(w) > 1 or w == "%"}


def _class_options(comp: list[Fix], template: str | None) -> list[tuple[str, str]]:
    names = sorted({x.name.strip() for x in comp}, key=str.lower)
    out = [("names", "(?i)^(?:" + "|".join(_name_regex(n) for n in names) + ")$",
            "named " + " or ".join(f"“{n}”" for n in names)
            + (" (any number)" if any(re.search(r"\d", n) for n in names) else ""))]
    shared = set.intersection(*(_key_words(x) for x in comp))
    order = [w for w in (comp[0].f.get("words") or name_words(comp[0].name)) if w in shared]
    order = list(dict.fromkeys(order))
    if order:
        out.append(("words", "(?i)^" + "".join(f"(?=.*{_w(w)})" for w in order),
                    "whose name has the word" + ("s " if len(order) > 1 else " ")
                    + " and ".join(f"“{w}”" for w in order)))
    where = f" on {template.upper()} equipment" if template else ""
    return [(i, p, f"points {s}{where}") for i, p, s in out]


def _term_options(comp: list[Fix]) -> list[tuple[str, str, str]]:
    out = []
    shorts = {x.name.strip() for x in comp}
    if len(shorts) == 1:
        out.append(("short", shorts.pop(), "points whose short name is that"))
    descs = [str(x.f.get("description") or "").strip() for x in comp]
    if all(descs):
        if len(set(d.lower() for d in descs)) == 1:
            out.append(("description", descs[0], "points whose description has that phrase"))
        else:
            run = _common_run([d.split() for d in descs])
            if run and (len(run) > 1 or len(run[0]) > 3):
                out.append(("phrase", " ".join(run), "points whose description has that phrase"))
    return [(i, p, f"{s}: “{p}”") for i, p, s in out]


def _common_run(seqs: list[list[str]]) -> list[str]:
    """The longest run of words (case-insensitive) every sequence has."""
    first, best = seqs[0], []
    low = [[w.lower() for w in s] for s in seqs]
    for i in range(len(first)):
        for j in range(len(first), i + len(best), -1):
            run = low[0][i:j]
            if all(any(s[k:k + len(run)] == run for k in range(len(s) - len(run) + 1)) for s in low[1:]):
                best = first[i:j]
                break
    return best


def find(store: Store, km: KnowledgeModel, project: str, min_fixes: int = MIN_FIXES) -> list[Candidate]:
    """Repeated fixes on `project` as candidate conventions. Rules only, no model."""
    fx = [x for x in fixes(store, project) if x.kind == "class" and x.before and x.after
          and x.f.get("kind", "point") == "point" and km.classes.get(x.after) and km.classes[x.after].kind == "point"]
    setup = _is_setup(project, fx)
    graph = _graph(store, project)
    groups = defaultdict(list)
    for x in fx:
        groups[(x.before, x.after, None if setup else x.f.get("template"))].append(x)
    out = []
    for (before, after, template), members in sorted(groups.items(), key=lambda kv: [str(k) for k in kv[0]]):
        key = (lambda x: {w.lower() for w in str(x.f.get("description") or "").split()} | {x.name.lower()}) \
            if setup else _key_words
        for comp in _components(members, key):
            if len(comp) < min_fixes:
                continue
            kind = "terms" if setup else "class_hints"
            evidence = {x.node for x in comp}
            options, dropped = [], []
            raw = _term_options(comp) if setup else _class_options(comp, template)
            seen = set()
            for oid, pattern, says in raw:
                change, contra = _effect(pattern, kind, template, before, after, graph, evidence)
                if contra:
                    dropped.append({"option": oid, "pattern": pattern, "contradicts": contra[:EXAMPLES],
                                    "n": len(contra)})
                    continue
                if tuple(change) in seen and options:
                    continue  # the same points as a narrower option
                seen.add(tuple(change))
                # a broader option's examples lead with the points it adds, so whoever picks sees the difference
                before_ = set(options[-1].would_change) if options else set()
                shown = [p for p in change if p not in before_] + [p for p in change if p in before_]
                options.append(Option(oid, pattern, says, change, [graph[p]["name"] for p in shown[:EXAMPLES]],
                                      len([p for p in change if p not in before_]) if options else None))
            if not options:
                continue
            # The narrowest option that teaches something beyond the fixes themselves; else the narrowest.
            chosen = next((o.id for o in options if o.would_change), options[0].id)
            out.append(Candidate(f"C{len(out) + 1}", project, kind, before, after, template, comp, options, chosen,
                                 dropped))
    return out


# 3. propose --------------------------------------------------------------------------------------------------------

def scope_of(project: str) -> str:
    return f"site/{project.split('/')[0]}"


def skill_name(scope: str) -> str:
    return "learned-conventions-global" if scope == "global" else f"learned-conventions-{scope.split('/', 1)[1]}"


def entry_of(c: Candidate, oid: str) -> dict:
    o = c.option(oid)
    if c.kind == "terms":
        return {"phrase": o.pattern, "class": c.after}
    return {"pattern": o.pattern, "class": c.after, **({"template": c.template} if c.template else {}),
            "instead_of": c.before}


def proposal_id(scope: str, kind: str, entry: dict) -> str:
    key = json.dumps([scope, kind, entry], sort_keys=True)
    return "lc-" + hashlib.sha1(key.encode()).hexdigest()[:6]


def default_text(c: Candidate, oid: str) -> tuple[str, str]:
    """Title and reason the rules write when no model phrases them."""
    o = c.option(oid)
    names = sorted({x.name for x in c.fixes})
    title = f"{o.says[0].upper()}{o.says[1:]} are {c.after}, not {c.before}"
    who = sorted({x.by for x in c.fixes if x.by})
    why = (f"{len(c.fixes)} fixes ({', '.join(f'“{n}”' for n in names[:3])}{'…' if len(names) > 3 else ''}"
           f"{' by ' + ', '.join(who) if who else ''}) changed {c.before} to {c.after}. "
           f"Now it would change {len(o.would_change)} other point{'s' if len(o.would_change) != 1 else ''}"
           f" the rules call {c.before}.")
    return title, why


def _prompt_values(cands: list[Candidate]) -> dict:
    lines = []
    for c in cands:
        lines.append(f"## {c.id}: {c.before} -> {c.after}" + (f" on {c.template} equipment" if c.template else ""))
        for x in c.fixes:
            lines.append(f"- fix: “{x.name}”" + (f" in folder {x.f.get('folder')}" if x.f.get("folder") else "")
                         + (f", description “{x.f['description']}”" if x.f.get("description") else ""))
        for o in c.options:
            adds = f" ({o.adds} more than the option above, shown first)" if o.adds else ""
            lines.append(f"- option {c.id}.{o.id}: {o.says}; would change {len(o.would_change)} other points now"
                         + adds + (f", e.g. {', '.join(f'“{e}”' for e in o.examples)}" if o.examples else ""))
        lines.append("")
    return {"candidates": "\n".join(lines).strip(), "candidate_ids": [c.id for c in cands],
            "option_ids": {c.id: [o.id for o in c.options] for c in cands}}


def _ask_model(cands: list[Candidate], router, store: Store, project: str) -> tuple[dict, dict]:
    """{candidate id: {option, title, why}} from the memory_curator job, and what the call cost. Empty when models
    are off or every model failed: the rules' own choice and wording stand."""
    from .ai.calls import default_router
    from .ai.jobs import run_job
    from .ai.providers import ModelError, ModelUnavailable

    router = router or default_router()
    if not cands or not router.ready:
        return {}, {"off": router.why_not_ready() if not router.ready else ""}
    try:
        res = run_job(JOB, _prompt_values(cands), router=router, store=store, project=project)
    except (ModelError, ModelUnavailable) as e:
        return {}, {"error": str(e)[:300]}
    picks = {p["candidate"]: p for p in res.output["choices"]}
    call = next((a["call"] for a in reversed(res.attempts) if a.get("call")), None)
    return picks, {"model": res.model, "cost_usd": round(res.cost_usd, 5), "seconds": round(res.latency_s, 2),
                   "call": call}


def propose(store: Store, km: KnowledgeModel, project: str, *, router=None, min_fixes: int = MIN_FIXES,
            use_model: bool = True) -> list[dict]:
    """Find the patterns in `project`'s fixes and record each as a pending proposal (spec-memory-skills §5.2).
    A proposal already decided (approved or rejected) is not made again; a pending one is refreshed with the latest
    evidence and dry run. Returns the pending proposals touched."""
    ensure_schema(store)
    cands = find(store, km, project, min_fixes)
    picks, call = _ask_model(cands, router, store, project) if use_model else ({}, {"off": "not asked"})
    out = []
    with store.conn:
        for c in cands:
            pick = picks.get(c.id) or {}
            oid = pick.get("option", "").split(".")[-1] if pick.get("option") else c.chosen
            if oid not in {o.id for o in c.options}:
                oid = c.chosen
            title, why = default_text(c, oid)
            if pick.get("title") and pick.get("why"):
                title, why = pick["title"].strip(), pick["why"].strip()
            o = c.option(oid)
            extra = {"chosen": oid, "rules_chose": c.chosen, "before": c.before, "after": c.after,
                     "template": c.template,
                     "options": [{"id": x.id, "pattern": x.pattern, "says": x.says, "would_change": len(x.would_change),
                                  "examples": x.examples} for x in c.options]}
            evidence = [{"node": x.node, "name": x.name, "before": x.before, "after": x.after, "by": x.by, "at": x.at,
                         "folder": x.f.get("folder", ""), "equipment": x.f.get("equipment"),
                         "template": x.f.get("template"), "role": x.f.get("role"),
                         "description": x.f.get("description", ""), "source": x.f.get("source")} for x in c.fixes]
            checks = {"knowledge_model": "ok", "would_change": len(o.would_change), "examples": o.examples,
                      "would_change_ids": o.would_change, "dropped": c.dropped,
                      "phrased_by": call.get("model") if pick else "rules", "model_call": call}
            pid = record(store, project, c.kind, entry_of(c, oid), title, why, evidence, checks, extra=extra,
                         model=call.get("model") if pick else None, llm_call=call.get("call") if pick else None)
            if pid:
                out.append(pid)
    return [proposal(store, p) for p in out]


FILES = {"class_hints": "rules/conventions.yaml", "abbreviations": "rules/conventions.yaml", "terms": "rules/terms.yaml",
         "edits": "rules/edits.yaml"}


def record(store: Store, project: str, kind: str, entry: dict, title: str, why: str, evidence: list[dict],
           checks: dict, *, extra: dict | None = None, model: str | None = None, llm_call: int | None = None
           ) -> str | None:
    """Write one pending proposal (from the pattern finder, or an interview answer). Its id is a hash of what it
    says, so the same proposal is refreshed, never duplicated; one already approved or rejected is left alone (None).
    Call it inside `with store.conn:` (the caller commits)."""
    ensure_schema(store)
    scope = scope_of(project)
    pid = proposal_id(scope, kind, entry)
    row = store.conn.execute("SELECT status FROM proposals WHERE id = ?", (pid,)).fetchone()
    if row and row["status"] != "pending":
        return None
    payload = {"kind": kind, "entry": entry, "skill": skill_name(scope), "file": FILES[kind], "title": title,
               **(extra or {})}
    store.conn.execute(
        "INSERT INTO proposals (id, project, scope, op, target, payload, why, evidence, lane, checks, status,"
        " model, llm_call) VALUES (?, ?, ?, 'rules.patch', ?, ?, ?, ?, 'approve', ?, 'pending', ?, ?)"
        " ON CONFLICT (id) DO UPDATE SET payload = excluded.payload, why = excluded.why,"
        " evidence = excluded.evidence, checks = excluded.checks, model = excluded.model,"
        " llm_call = excluded.llm_call",
        (pid, project, scope, skill_name(scope), json.dumps(payload), why, json.dumps(evidence), json.dumps(checks),
         model, llm_call))
    return pid


def _row(r) -> dict:
    d = dict(r)
    for k in ("payload", "evidence", "checks"):
        d[k] = json.loads(d[k] or "{}")
    return d


def proposal(store: Store, pid: str) -> dict | None:
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM proposals WHERE id = ?", (pid,)).fetchone()
    return _row(r) if r else None


def pending(store: Store, project: str | None = None, status: str = "pending") -> list[dict]:
    ensure_schema(store)
    q, args = "SELECT * FROM proposals WHERE status = ?", [status]
    if project:
        q, args = q + " AND project = ?", args + [project]
    return [_row(r) for r in store.conn.execute(q + " ORDER BY created_at, id", args)]


# 4. approve / reject -------------------------------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _skill_md(name: str, scope: str, version: int, rules: list[str], approved_by: str, evidence: list[str],
              entries: list[dict]) -> str:
    front = {"name": name,
             "description": f"Rules people taught by their fixes and edits, for {scope}, approved one by one.",
             "version": version,
             "metadata": {"projectmodel": {"scope": scope, "applies_to": {"step": "mapper and setup"}, "rules": rules,
                                           "status": "active", "locked": False, "method": "curator",
                                           "approved_by": approved_by, "evidence": evidence}}}
    lines = [f"- `{e['id']}` {e['kind']}: `{e['pattern']}` → {e['says']} (approved by {e['approved_by']}, "
             f"{e['approved_at']}){' (paused)' if e.get('status') == 'paused' else ''}" for e in entries]
    body = f"""# Learned conventions: {scope}

## When to use
Every mapper run and guided-setup reading of a project in scope {scope}. The rules in `rules/` are loaded without a
model (conventions.load_layers, conventions.learned_terms); nothing here needs reading by hand.

## Procedure
1. A person fixes the same kind of point at least {MIN_FIXES} times in review.
2. The curator (curator.py) proposes a convention from those fixes; a person approves it in Tribal knowledge.
3. The entry is added here with its id; points it decides carry that id in their provenance (method rule).

## Pitfalls
- A convention never overrides a person's decision: review rows are never replaced by a run.
- A class hint with `instead_of` applies only where the rules would otherwise say that class.

## Verification
`scripts/learning_loop.py` re-runs the mapper and scores the points each convention touched, never the points the
fixes came from.

## Conventions
""" + "\n".join(lines) + "\n"
    return "---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True) + "---\n" + body


def approve(store: Store, km: KnowledgeModel, pid: str, by: str, *, knowledge: Path | None = None,
            entry: dict | None = None, scope: str | None = None) -> Path:
    """A person approves proposal `pid` (optionally with an edited entry) for `scope` (default: the project's site;
    one of scope_choices). It is written to that scope's learned-conventions skill and checked against the knowledge
    model before anything is saved. For scope global, the dev-set score must not drop (dev_check), else ValueError
    and the proposal stays pending. Returns the rules file."""
    from .conventions import ConventionError, Layer, _knowledge_root, apply_conventions

    if not by.strip():
        raise ValueError("an approval needs the approver's name")
    p = proposal(store, pid)
    if p is None:
        raise KeyError(f"no proposal {pid}")
    if p["status"] != "pending":
        raise ValueError(f"proposal {pid} is already {p['status']}")
    pay = p["payload"]
    kind = pay["kind"]
    scope = scope or p["scope"]
    allowed = [c["scope"] for c in scope_choices(p["project"], kind, (pay.get("entry") or {}).get("area"))]
    if scope not in allowed:
        raise ValueError(f"a {kind} rule from {p['project']} can be saved for {', '.join(allowed)}, not {scope!r}")
    name = skill_name(scope)
    folder = _knowledge_root(knowledge) / "skills" / scope / name
    rules_path = folder / pay["file"]
    data = (yaml.safe_load(rules_path.read_text()) or {}) if rules_path.exists() else {}
    when = date.today().isoformat()
    e = dict(entry or pay["entry"])
    stamp = {"id": pid, "approved_by": by, "approved_at": when, "why": p["why"], "evidence": len(p["evidence"])}
    checks = dict(p["checks"])
    if scope == "global":
        dc = dev_check(kind, e, pid)
        checks["dev_score"] = dc
        with store.conn:
            store.conn.execute("UPDATE proposals SET checks = ? WHERE id = ?", (json.dumps(checks), pid))
        if not dc["ok"]:
            raise ValueError(f"not saved for everywhere: {dc['why']}")
        stamp["dev_score"] = {"set": [r["project"] for r in dc["sets"]], "ok": True}
    if kind == "terms":
        if e.get("class") not in km.classes or km.classes[e["class"]].kind != "point":
            raise ValueError(f"{e.get('class')} is not a point class of the knowledge model")
        data.setdefault("terms", {})[e["phrase"]] = e["class"]
        data.setdefault("provenance", {})[e["phrase"]] = stamp
    elif kind == "edits":
        if not e.get("area") or not isinstance(e.get("when"), dict) or not isinstance(e.get("then"), dict):
            raise ValueError("an edit rule needs an area, and `when` and `then` mappings")
        data = {"description": f"Edits people made twice and saved as rules for {scope}; read by the step named in "
                               "each rule's area.", **data}
        data["edits"] = [x for x in data.get("edits") or [] if x.get("id") != pid] + [e | stamp]
    else:
        data = {"description": f"Learned from review fixes and interviews for {scope}; each entry approved by a "
                               "person.", **data}
        if kind == "abbreviations":
            data.setdefault("abbreviations", {})[e["token"]] = e["words"]
            data.setdefault("provenance", {})[f"abbreviations.{e['token']}"] = stamp
        else:
            data["class_hints"] = [h for h in data.get("class_hints") or [] if h.get("id") != pid] + [e | stamp]
        try:
            apply_conventions(km, [Layer(scope, rules_path, {"scope": scope, **data}, name)])
        except ConventionError as err:
            raise ValueError(f"the convention does not check against the knowledge model: {err}") from err
    md = folder / "SKILL.md"
    old = {}
    if md.exists():
        from .conventions import _skill_front
        old = _skill_front(md)
    pm = ((old.get("metadata") or {}).get("projectmodel")) or {}
    rules_path.parent.mkdir(parents=True, exist_ok=True)
    rules_path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))
    md.write_text(_skill_md(name, scope, int(old.get("version") or 0) + 1,
                            sorted(set(pm.get("rules") or []) | {pay["file"]}), by,
                            sorted(set(pm.get("evidence") or []) | {pid}),
                            [x for x in learned(knowledge) if x["scope"] == scope]))
    pay = (pay if entry is None else pay | {"entry": entry}) | {"skill": name, "saved_for": scope}
    with store.conn:
        store.conn.execute("UPDATE proposals SET status = 'approved', decided_by = ?, decided_at = ?, payload = ?,"
                           " scope = ?, target = ?, checks = ? WHERE id = ?",
                           (by, _now(), json.dumps(pay), scope, name, json.dumps(checks), pid))
    journal.record(store, "rule", by, f"Saved rule {pid} for {scope}: {pay.get('title', '')}",
                   {"proposal": pid, "kind": kind, "entry": e, "scope": scope, "file": str(rules_path)},
                   project=p["project"], action="saved", scopes=[scope])
    return rules_path


def reject(store: Store, pid: str, by: str, why: str = "") -> None:
    """A person rejects proposal `pid`; the reason is kept (the curator does not propose it again)."""
    p = proposal(store, pid)
    if p is None:
        raise KeyError(f"no proposal {pid}")
    with store.conn:
        store.conn.execute("UPDATE proposals SET status = 'rejected', decided_by = ?, decided_at = ?, reason = ?"
                           " WHERE id = ?", (by, _now(), why, pid))
    journal.record(store, "rule", by, f"Refused rule {pid}: {p['payload'].get('title', '')}",
                   {"proposal": pid, "kind": p["payload"]["kind"], "entry": p["payload"]["entry"], "why": why},
                   project=p["project"], action="refused", scopes=[p["scope"]])


def learned(knowledge: Path | None = None) -> list[dict]:
    """Every approved learned convention and edit rule on disk: scope, id, kind, what it says, who approved it, and
    whether it is active or paused (memory.pause)."""
    from .conventions import _knowledge_root
    from .memory import _rules_in, _rule_text, rule_files

    names = {"class_hints": "class hint", "abbreviations": "abbreviation", "terms": "setup term", "edits": "edit rule"}
    out = []
    for scope, f in rule_files(_knowledge_root(knowledge)):
        data = yaml.safe_load(f.read_text()) or {}
        for status, section in (("active", None), ("paused", data.get("paused") or {})):
            for kind, e in _rules_in(data, section):
                pattern = {"class_hints": e.get("pattern"), "abbreviations": e.get("token"),
                           "terms": e.get("phrase"), "edits": e.get("area")}[kind]
                says = _rule_text(kind, e) if kind == "edits" else (
                    " ".join([e["class"], *([f"on {e['template']}"] if e.get("template") else []),
                              *([f"instead of {e['instead_of']}"] if e.get("instead_of") else [])])
                    if kind == "class_hints" else entry_text_of(kind, e))
                out.append({"scope": scope, "id": e.get("id", ""), "kind": names[kind], "pattern": str(pattern),
                            "says": says, "approved_by": e.get("approved_by", ""),
                            "approved_at": str(e.get("approved_at", "")), "status": status})
    return out


def entry_text_of(kind: str, e: dict) -> str:
    from .conventions import entry_text
    return entry_text(e["words"] if kind == "abbreviations" else e["class"])


# 5. the memory layer: triggers from the journal, scopes, the dev-set gate (plan-delivery §6.4) ------------------------

QUESTION = "Save this as a rule?"
# The dev sets a rule for everywhere is checked on (CLAUDE.md §5). Never a held-out set.
DEV_MAPPER_SETS = (("alpha/names_paths", "data/blind/alpha/names_paths.csv"),
                   ("alpha/names_only", "data/blind/alpha/names_only.csv"))
HELD_OUT = ("liberty_boe",)
DEV_MEASURES = ("H1_grouped_right_pct", "H2_exact_pct", "H2_auto_accepted_exact_pct")


# Edit-rule areas that may be saved beyond the project (D3, the I/O plan): area -> {"choices": fn(project) -> extra
# choices such as the plan's contractor, "dev_check": fn(entry, pid) -> dev_check result}. A module registers its
# area when imported; `_edit_area` imports the known ones on first use.
EDIT_AREAS: dict[str, dict] = {}
_EDIT_AREA_MODULES = {"io_plan": "projectmodel.iolist.rules"}


def _edit_area(area: str | None) -> dict | None:
    if area and area not in EDIT_AREAS and area in _EDIT_AREA_MODULES:
        import importlib
        importlib.import_module(_EDIT_AREA_MODULES[area])
    return EDIT_AREAS.get(area or "")


def scope_choices(project: str, kind: str = "class_hints", area: str | None = None) -> list[dict]:
    """Where a rule from `project` can be saved: this project (its site), the project's designer, contractor and
    customer (conventions/projects.yaml), and everywhere when the kind has a dev-set score. An edit rule whose area
    is registered in EDIT_AREAS also gets that area's own choices (the I/O plan's contractor) and everywhere."""
    from .conventions import CONV_DIR, _listed

    site = scope_of(project)
    out = [{"key": "project", "scope": site, "label": f"This project ({site.split('/', 1)[1]})"}]
    names = {"designer": "Designer", "contractor": "Contractor", "customer": "Customer"}
    for sc in _listed(project, CONV_DIR):
        k = sc.split("/", 1)[0]
        if k in names and sc not in {c["scope"] for c in out}:
            out.append({"key": k, "scope": sc, "label": f"{names[k]}: {sc.split('/', 1)[1]}"})
    ea = _edit_area(area) if kind == "edits" else None
    for c in (ea["choices"](project) if ea else []):
        if c["scope"] not in {x["scope"] for x in out}:
            out.append(c)
    if kind in DEV_CHECKS or ea:
        out.append({"key": "everywhere", "scope": "global", "label": "Everywhere (checked on the dev sets first)"})
    return out


def _records(csv: str):
    from .adapters.haystack import read_blind_export
    return read_blind_export(Path(__file__).resolve().parents[2] / csv)


def _mapper_dev_check(kind: str, entry: dict, pid: str) -> dict:
    """Map each dev export with its own conventions, then again with the rule added for everywhere; score both."""
    from .conventions import LAYER_ORDER, Layer, apply_conventions, load_layers, scopes_for
    from .knowledge_model import load_knowledge_model
    from .mapper.pipeline import Mapper
    from .scoring.learning import truth
    from .scoring.score import load_ground_truth, score_project

    bare = load_knowledge_model()
    sets = []
    for project, csv in DEV_MAPPER_SETS:
        assert not any(h in project for h in HELD_OUT)
        layers = load_layers(scopes_for(project))
        rule = {"scope": "global"}
        if kind == "abbreviations":
            rule["abbreviations"] = {entry["token"]: entry["words"]}
        else:
            rule["class_hints"] = [{**{k: v for k, v in entry.items() if k in ("pattern", "class", "template",
                                                                              "instead_of")}, "id": pid}]
        extra = Layer("global", Path(f"proposal-{pid}.yaml"), rule, skill_name("global"))
        row = {"project": project}
        gt = load_ground_truth(project.split("/")[0])
        classes = {}
        for label, km in (("before", apply_conventions(bare, layers)),
                          ("after", apply_conventions(bare, sorted(
                              [*layers, extra], key=lambda la: LAYER_ORDER.index(la.scope.split("/")[0]))))):
            st = Store(":memory:")
            Mapper(km).run(_records(csv), st, project)
            sc = score_project(st, project, gt, km, 0.8)
            row[label] = {m: sc[m] for m in DEV_MEASURES}
            classes[label] = {n["id"]: n["class"] for n in st.nodes(project, "point")}
            key = truth(st, project, gt)
        # Point by point: what the rule itself changed, against the answer key.
        changed = [p for p in key if classes["before"].get(p) != classes["after"].get(p)]
        row["rule"] = {"changed": len(changed),
                       "fixed": sum(classes["after"][p] == key[p] for p in changed),
                       "broke": sum(classes["before"][p] == key[p] for p in changed)}
        row["rule"]["still_wrong"] = row["rule"]["changed"] - row["rule"]["fixed"] - row["rule"]["broke"]
        row["dropped"] = [m for m in DEV_MEASURES if (row["after"][m] or 0) < (row["before"][m] or 0)]
        sets.append(row)
    why = [f"{r['project']} {m} {r['before'][m]} → {r['after'][m]}" for r in sets for m in r["dropped"]]
    for r in sets:
        x = r["rule"]
        if x["broke"]:
            why.append(f"{r['project']}: it makes {x['broke']} right points wrong")
        if x["changed"] and x["fixed"] <= x["still_wrong"]:
            why.append(f"{r['project']}: of {x['changed']} points it changes, only {x['fixed']} become right")
    return {"measured": True, "ok": not why, "sets": sets,
            "why": ("it lowers the dev-set score: " + "; ".join(why)) if why else "no dev-set score drops"}


# kind -> check. A package that adds a rule kind with a dev-set score registers it here (D3: the I/O plan's edits).
DEV_CHECKS = {"class_hints": _mapper_dev_check, "abbreviations": _mapper_dev_check}


def dev_check(kind: str, entry: dict, pid: str = "dev-check") -> dict:
    """{measured, ok, sets: [{project, before, after, dropped}], why}. Kinds with no dev-set score: not ok."""
    ea = _edit_area(entry.get("area")) if kind == "edits" else None
    if ea:
        return ea["dev_check"](entry, pid)
    fn = DEV_CHECKS.get(kind)
    if fn is None:
        return {"measured": False, "ok": False, "sets": [],
                "why": f"no dev-set score exists yet for {kind} rules, so they are saved per scope, not everywhere"}
    return fn(kind, entry, pid)


def _evidence_people(p: dict) -> set[str]:
    return {journal.person_key(x.get("by") or x.get("person")) for x in p["evidence"]}


def _ask(p: dict) -> dict:
    return p | {"question": QUESTION, "choices": [*scope_choices(p["project"], p["payload"]["kind"],
                                                                (p["payload"].get("entry") or {}).get("area")),
                                                  {"key": "no", "scope": None, "label": "No"}]}


def asks(store: Store, project: str | None = None, person: str | None = None) -> list[dict]:
    """Pending proposals to ask about inline, each with `question` and `choices`. With `person`: only the ones that
    person's own edits taught."""
    return [_ask(p) for p in pending(store, project)
            if person is None or journal.person_key(person) in _evidence_people(p)]


def answer(store: Store, km: KnowledgeModel, pid: str, by: str, choice: str, *, knowledge: Path | None = None,
           entry: dict | None = None) -> dict:
    """The person's click on "Save this as a rule?": a choice key (project, designer, contractor, customer,
    everywhere) or a scope saves it there; "no" refuses it. Returns the proposal as it now is."""
    p = proposal(store, pid)
    if p is None:
        raise KeyError(f"no proposal {pid}")
    if choice == "no":
        reject(store, pid, by, "answered no to “save this as a rule?”")
        return proposal(store, pid)
    by_key = {c["key"]: c["scope"] for c in scope_choices(p["project"], p["payload"]["kind"],
                                                           (p["payload"].get("entry") or {}).get("area"))}
    approve(store, km, pid, by, knowledge=knowledge, entry=entry, scope=by_key.get(choice, choice))
    return proposal(store, pid)


def _edit_text(entry: dict) -> str:
    from .memory import _rule_text
    return _rule_text("edits", entry)


def _propose_edit(store: Store, rep: dict) -> str | None:
    """A repeated signed edit (journal.repeated) as a pending edit rule. The hook put the candidate rule in the
    episode's detail["rule"]: {area, when, then}."""
    rule = rep["detail"].get("rule")
    if not rule:
        return None
    evidence = [{"episode": eid, "person": person} for eid, person in
                zip(rep["episodes"], [journal.episode(store, e)["person"] for e in rep["episodes"]])]
    why = (f"The same edit was made {rep['n']} times (by {', '.join(rep['people'])}). Saved as a rule, the step "
           f"applies it on its next run and names the rule in the fact's provenance.")
    with store.conn:
        return record(store, rep["project"], "edits", rule, _edit_text(rule), why, evidence,
                      {"knowledge_model": "not needed", "would_change": None, "phrased_by": "rules",
                       "signature": rep["signature"]})


def after_episode(store: Store, km: KnowledgeModel | None, eid: str | None) -> list[dict]:
    """The curator's trigger: run right after a hook writes episode `eid` (None: nothing was recorded, so nothing to
    learn from). A class fix made twice (find) or a signed edit made twice (journal.repeated) becomes a pending
    proposal. Returns the asks this episode touched, ready for the inline "Save this as a rule?"."""
    ep = journal.episode(store, eid) if eid else None
    if ep is None:
        return []
    touched: list[str] = []
    if ep["kind"] == "review" and ep["action"] == "fix" and km is not None and ep["project"]:
        nodes = set(ep["detail"].get("ids") or [])
        for p in propose(store, km, ep["project"], use_model=False):
            if nodes & {x["node"] for x in p["evidence"]}:
                touched.append(p["id"])
    if ep["signature"]:
        for rep in journal.repeated(store, project=ep["project"]):
            if rep["signature"] == ep["signature"] and (pid := _propose_edit(store, rep)):
                touched.append(pid)
    journal.mark_curated(store, [eid])
    return [_ask(p) for pid in touched if (p := proposal(store, pid)) and p["status"] == "pending"]


# 6. memory learns from tribal knowledge ------------------------------------------------------------------------------

def learn_from_notes(store: Store, km: KnowledgeModel, project: str, *, knowledge: Path | None = None) -> dict:
    """Active naming notes of `project`: a sentence “X means …” becomes a proposed abbreviation (a rule: it waits for a
    click); any other naming note becomes a remembered fact for the project's site (it changes no output). A note
    already remembered is skipped; a fact that would go over the site's cap is skipped with the reason."""
    from . import interview, memory, notes

    root = Path(knowledge) if knowledge is not None else memory.knowledge_dir()
    scope = scope_of(project)
    have = {str((i["source"] or {}).get("note")) for i in memory.items(knowledge=root) if i["scope"] == scope}
    out = {"remembered": [], "proposals": [], "skipped": []}
    graph = _graph(store, project)
    for n in notes.notes_by_project(store, project, topic="naming"):
        pids = []
        with store.conn:
            for sent in interview._sentences(n["body"]):
                pid, _ = interview.propose_abbreviation(store, km, project, sent, n["author"], "note", str(n["id"]),
                                                        graph)
                if pid:
                    pids.append(pid)
        if pids:
            out["proposals"] += pids
            continue
        if str(n["id"]) in have:
            continue
        text = " ".join(n["body"].split())
        text = text if len(text) <= 300 else text[:297] + "…"
        where = f" ({n['target_label']})" if n["target_label"] else ""
        try:
            out["remembered"].append(memory.remember(
                scope, f"Note{where}: {text}", n["author"], "fact", actor="curator", knowledge=root,
                source={"note": n["id"], "project": project}))
        except memory.MemoryWriteError as e:
            out["skipped"].append({"note": n["id"], "why": str(e)})
    return out


def learn_from_conventions(store: Store, km: KnowledgeModel, project: str, *, knowledge: Path | None = None) -> dict:
    """The hand-written convention files of `project`'s scopes (conventions/<scope>.yaml): each file's description is
    a remembered fact of its scope (once); each abbreviation with a meaning is proposed as a rule, so a person can
    save it for the project's designer, contractor, customer or everywhere."""
    from . import memory
    from .conventions import CONV_DIR, scopes_for

    root = Path(knowledge) if knowledge is not None else memory.knowledge_dir()
    out = {"remembered": [], "proposals": [], "skipped": []}
    have = {(i["scope"], str((i["source"] or {}).get("conventions"))) for i in memory.items(knowledge=root)}
    wider = len(scope_choices(project, "abbreviations")) > 1
    for scope in scopes_for(project):
        path = CONV_DIR / f"{scope}.yaml"
        if not path.exists():
            continue
        data = yaml.safe_load(path.read_text()) or {}
        desc = " ".join(str(data.get("description") or "").split())
        if desc and (scope, scope) not in have:
            try:
                out["remembered"].append(memory.remember(
                    scope, desc[:400], str(data.get("author") or "conventions file"), "fact", actor="curator",
                    knowledge=root, source={"conventions": scope}))
            except memory.MemoryWriteError as e:
                out["skipped"].append({"conventions": scope, "why": str(e)})
        if not wider:
            continue
        with store.conn:
            for token, words in (data.get("abbreviations") or {}).items():
                if not words:
                    continue  # a token with no meaning teaches nothing beyond its site
                pid = record(store, project, "abbreviations", {"token": str(token), "words": words},
                             f"“{str(token).upper()}” means {entry_text_of('abbreviations', {'words': words})}",
                             f"The conventions file of {scope} says so. Save it for a wider scope to use it on "
                             "other projects too.", [{"node": "", "name": str(token), "by": "", "source": str(path)}],
                             {"knowledge_model": "ok", "would_change": None, "phrased_by": "rules"})
                if pid:
                    out["proposals"].append(pid)
    return out
