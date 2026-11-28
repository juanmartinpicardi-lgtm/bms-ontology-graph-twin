"""Memory and skills (spec-memory-skills.md, phase M1): files under `knowledge/`, loaded by scope and checked.

    kb = load_knowledge(km=km)                        # every file, validated; KnowledgeError lists every problem
    kb.scopes_for("alpha/names_paths")               # ["global", "site/alpha"]
    kb.memory_text(scopes, person="ana")             # memory for a prompt, general first, within the caps
    kb.skills_index(scopes)                          # name, description, scope of the active skills
    kb.skill_view("troubleshoot-warm-zone")          # SKILL.md body; skill_view(name, "references/x.md")

Layout:
    knowledge/memory/global.yaml                     principles and methods for every project
    knowledge/memory/<designer|contractor|customer|site>/<name>.yaml
    knowledge/people/<name>.yaml                     one person's profile (never changes outputs)
    knowledge/skills/<scope path>/<skill-name>/SKILL.md, rules/*.yaml, references/*.md

Scopes layer from general to specific: global, designer, contractor, customer, site. Memory is capped per scope (the
sum of the active entries' text); a file over its cap fails to load, so memory is merged rather than appended. Skill
rules name knowledge-model classes, which are checked against the model the same way conventions are.

The write API (plan-delivery §6.4, D5): what the Memory page and the agent call. Two lanes:

    remembered   preferences and facts that do not change outputs: saved as people work, one click to forget
                     remember(scope, text, author, kind="fact")          -> the new entry (dict)
    rule         anything that changes how documents are read or outputs are built: never saved here directly. It is
                 a proposal (curator.py) saved only on a person's click, with a scope; once saved it lives in a
                 skill's rules/ file (knowledge/skills/<scope>/learned-conventions-<name>/rules/*.yaml)

    items(project=None)                      every entry and rule, both lanes, as rows the page shows
    get(item_id)                             one of them
    edit(item_id, by, text=... | changes)    a memory entry's text or kind; a rule's pattern, class, words or value
    pause(item_id, by) · resume(item_id, by) a paused item stays on the page but is not used
    forget(item_id, by)                      gone from the files (git keeps the history)
    edit_rules(project, area)                the saved edit rules for a project's scopes (read path for D3 and setup)

Every write is checked before it is kept (scope, kind, cap, knowledge-model classes) and the file is left as it was
when a check fails. With `store`, each write also lands in the person's journal (journal.py), when they agreed.
An entry marked `locked` can be changed by a person, never by the curator or the agent (`actor`).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from .knowledge_model import ROOT, KnowledgeModel, KnowledgeModelError

KNOWLEDGE_DIR = ROOT / "knowledge"


def knowledge_dir() -> Path:
    """The knowledge/ folder in use: `PM_KNOWLEDGE_DIR` when set (a copy, e.g. for the learning-loop simulation, so
    approving a convention there never changes the repo's files), else the repo's own."""
    return Path(os.environ.get("PM_KNOWLEDGE_DIR") or KNOWLEDGE_DIR)


LAYERS = ("global", "designer", "contractor", "customer", "site")
CAPS = {"global": 4000, "designer": 2500, "contractor": 2500, "customer": 2500, "site": 2500, "person": 1200}
ENTRY_KINDS = ("principle", "fact", "preference", "warning")
ENTRY_METHODS = ("human", "curator", "import")
ENTRY_STATUS = ("active", "paused", "retired")
SKILL_STATUS = ("active", "draft", "retired")
RULE_FILES = ("conventions.yaml", "tags.yaml", "layouts.yaml", "terms.yaml", "variants.yaml", "edits.yaml")
SECTIONS = ("When to use", "Procedure", "Pitfalls", "Verification")
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SCOPE = re.compile(r"^(global|(designer|contractor|customer|site|person)/[a-z0-9]+(-[a-z0-9]+)*)$")
ENTRY_KEYS = {"id", "kind", "text", "source", "method", "author", "status", "locked", "created", "used"}


class KnowledgeError(KnowledgeModelError):
    def __init__(self, problems: list[str]):
        ValueError.__init__(self, "knowledge files are invalid:\n  - " + "\n  - ".join(problems))
        self.problems = problems


def scope_kind(scope: str) -> str:
    return scope.split("/", 1)[0]


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root.parent))
    except ValueError:
        return str(path)


# memory ----------------------------------------------------------------------------------------------------------

@dataclass
class Entry:
    id: str
    kind: str
    text: str
    method: str
    author: str
    created: str
    source: dict = field(default_factory=dict)
    status: str = "active"
    locked: bool = False
    used: int = 0


@dataclass
class MemoryFile:
    scope: str
    path: Path
    cap: int
    entries: list[Entry]
    description: str = ""

    @property
    def active(self) -> list[Entry]:
        return [e for e in self.entries if e.status == "active"]

    @property
    def chars(self) -> int:
        return sum(len(e.text) for e in self.active)


def _load_memory(path: Path, root: Path, expected_scope: str, problems: list[str]) -> MemoryFile | None:
    where = _rel(path, root)
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as e:
        problems.append(f"{where}: not valid YAML: {e}")
        return None
    scope = data.get("scope")
    if scope != expected_scope:
        problems.append(f"{where}: scope is {scope!r}, the file's place says {expected_scope!r}")
        return None
    limit = CAPS[scope_kind(scope)]
    cap = data.get("cap", limit)
    if not isinstance(cap, int) or cap > limit:
        problems.append(f"{where}: cap {cap!r} is above the {scope_kind(scope)} limit of {limit} characters")
        cap = limit
    entries = []
    for i, raw in enumerate(data.get("entries") or []):
        at = f"{where}: entries[{i}]"
        if not isinstance(raw, dict):
            problems.append(f"{at}: must be a mapping")
            continue
        if extra := set(raw) - ENTRY_KEYS:
            problems.append(f"{at}: unknown keys {sorted(extra)}")
        missing = [k for k in ("id", "kind", "text", "method", "author", "created") if not raw.get(k)]
        if missing:
            problems.append(f"{at}: missing {missing}")
            continue
        e = Entry(id=str(raw["id"]), kind=raw["kind"], text=" ".join(str(raw["text"]).split()), method=raw["method"],
                  author=str(raw["author"]), created=str(raw["created"]), source=raw.get("source") or {},
                  status=raw.get("status", "active"), locked=bool(raw.get("locked", False)),
                  used=int(raw.get("used", 0)))
        at = f"{where}: {e.id}"
        if e.kind not in ENTRY_KINDS:
            problems.append(f"{at}: kind {e.kind!r} is not one of {ENTRY_KINDS}")
        if e.method not in ENTRY_METHODS:
            problems.append(f"{at}: method {e.method!r} is not one of {ENTRY_METHODS}")
        if e.status not in ENTRY_STATUS:
            problems.append(f"{at}: status {e.status!r} is not one of {ENTRY_STATUS}")
        if scope_kind(scope) == "person" and e.kind in ("principle", "warning"):
            problems.append(f"{at}: a person's profile holds preferences and facts, not {e.kind}s")
        try:
            date.fromisoformat(e.created)
        except ValueError:
            problems.append(f"{at}: created {e.created!r} is not a date (YYYY-MM-DD)")
        entries.append(e)
    mf = MemoryFile(scope, path, cap, entries, str(data.get("description", "")))
    if mf.chars > cap:
        problems.append(f"{where}: {mf.chars} characters of active memory, over the cap of {cap}: merge or retire "
                        "entries")
    return mf


# skills ----------------------------------------------------------------------------------------------------------

@dataclass
class Skill:
    name: str
    description: str
    version: int
    scope: str
    path: Path            # the skill's folder
    body: str             # SKILL.md without the frontmatter
    status: str = "active"
    locked: bool = False
    method: str = "human"
    approved_by: str = ""
    applies_to: dict = field(default_factory=dict)
    rules: list[str] = field(default_factory=list)
    evidence: list = field(default_factory=list)
    dev_score: dict | None = None

    def rule_data(self, filename: str) -> dict | None:
        p = self.path / "rules" / filename
        return yaml.safe_load(p.read_text()) if f"rules/{filename}" in self.rules and p.exists() else None

    def references(self) -> list[str]:
        d = self.path / "references"
        return sorted(f"references/{p.name}" for p in d.glob("*.md")) if d.is_dir() else []


def _frontmatter(text: str) -> tuple[dict, str] | None:
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        return None
    front, body = text[4:].split("\n---\n", 1)
    return yaml.safe_load(front) or {}, body.strip()


def _check_rules(skill: Skill, km: KnowledgeModel | None, where: str, problems: list[str]) -> None:
    for rel in skill.rules:
        p = skill.path / rel
        if not rel.startswith("rules/") or p.name not in RULE_FILES:
            problems.append(f"{where}: rules entry {rel!r} must be rules/<one of {', '.join(RULE_FILES)}>")
            continue
        if not p.exists():
            problems.append(f"{where}: {rel} is listed but missing")
            continue
        try:
            data = yaml.safe_load(p.read_text()) or {}
        except yaml.YAMLError as e:
            problems.append(f"{where}/{rel}: not valid YAML: {e}")
            continue
        at = f"{where}/{rel}"
        if p.name == "edits.yaml":
            for i, er in enumerate(data.get("edits") or []):
                if not isinstance(er, dict) or not er.get("id") or not er.get("area") \
                        or not isinstance(er.get("when"), dict) or not isinstance(er.get("then"), dict):
                    problems.append(f"{at}: edits[{i}] needs an id, an area, and `when` and `then` mappings")
            continue
        if p.name == "layouts.yaml":
            for i, lay in enumerate(data.get("layouts") or []):
                if not lay.get("title") or not isinstance(lay.get("columns"), list) or not lay["columns"]:
                    problems.append(f"{at}: layouts[{i}] needs a title and a non-empty list of columns")
                elif len(set(lay["columns"])) != len(lay["columns"]):
                    problems.append(f"{at}: layouts[{i}] ({lay['title']}) repeats a column")
            continue
        if km is None:
            continue
        if p.name == "conventions.yaml":
            from .conventions import ConventionError, Layer, apply_conventions

            try:
                apply_conventions(km, [Layer(skill.scope, p, data | {"scope": skill.scope})])
            except ConventionError as e:
                problems += [f"{at}: {x}" for x in e.problems]
            continue
        classes = []
        if p.name == "tags.yaml":
            classes = [(f"tags.{k}", (v or {}).get("class")) for k, v in (data.get("tags") or {}).items()]
        elif p.name == "terms.yaml":
            classes = [(f"terms.{k}", v) for k, v in (data.get("terms") or {}).items()]
        elif p.name == "variants.yaml":
            classes = [(f"variants[{i}]", v.get("class")) for i, v in enumerate(data.get("variants") or [])]
        for key, cls in classes:
            if cls not in km.classes:
                problems.append(f"{at}: {key}: class {cls!r} is not in the knowledge model")


def _load_skill(md: Path, root: Path, km: KnowledgeModel | None, problems: list[str]) -> Skill | None:
    folder = md.parent
    where = _rel(folder, root)
    parsed = _frontmatter(md.read_text())
    if parsed is None:
        problems.append(f"{where}/SKILL.md: needs YAML frontmatter between --- lines")
        return None
    front, body = parsed
    pm = ((front.get("metadata") or {}).get("projectmodel")) or {}
    name, scope = front.get("name"), pm.get("scope")
    expected_scope = "/".join(folder.relative_to(root / "skills").parts[:-1]) or None
    s = Skill(name=str(name), description=str(front.get("description", "")).strip(), version=front.get("version", 1),
              scope=str(scope), path=folder, body=body, status=pm.get("status", "active"),
              locked=bool(pm.get("locked", False)), method=pm.get("method", "human"),
              approved_by=str(pm.get("approved_by", "")), applies_to=pm.get("applies_to") or {},
              rules=list(pm.get("rules") or []), evidence=list(pm.get("evidence") or []), dev_score=pm.get("dev_score"))
    if not name or not NAME.match(str(name)) or len(str(name)) > 64:
        problems.append(f"{where}: name {name!r} must be lowercase words joined by hyphens, at most 64 characters")
    elif name != folder.name:
        problems.append(f"{where}: name {name!r} must match its folder {folder.name!r}")
    if not s.description or len(s.description) > 1024:
        problems.append(f"{where}: description must be 1 to 1024 characters")
    if not isinstance(s.version, int) or s.version < 1:
        problems.append(f"{where}: version must be a positive integer")
    if scope != expected_scope:
        problems.append(f"{where}: metadata.projectmodel.scope is {scope!r}, the folder says {expected_scope!r}")
    elif not SCOPE.match(scope) or scope_kind(scope) == "person":
        problems.append(f"{where}: scope {scope!r} is not a skill scope ({', '.join(LAYERS)})")
    if s.status not in SKILL_STATUS:
        problems.append(f"{where}: status {s.status!r} is not one of {SKILL_STATUS}")
    if s.method not in ENTRY_METHODS:
        problems.append(f"{where}: method {s.method!r} is not one of {ENTRY_METHODS}")
    for section in SECTIONS[:2]:
        if f"## {section}" not in body:
            problems.append(f"{where}/SKILL.md: needs a '## {section}' section")
    _check_rules(s, km, where, problems)
    return s


# the whole layer -------------------------------------------------------------------------------------------------

@dataclass
class Knowledge:
    root: Path
    memory: dict[str, MemoryFile]   # scope -> file (people included, as person/<name>)
    skills: dict[str, Skill]        # name -> skill
    projects: dict[str, list[str]]  # project -> scopes, from conventions/projects.yaml

    def scopes_for(self, project: str | None) -> list[str]:
        """global first, then the project's scopes in layer order (designer, contractor, customer, site)."""
        extra = self.projects.get(project or "", []) if project else []
        site = (project or "").split("/")[0]
        if site and f"site/{site}" not in extra and f"site/{site}" in self.memory:
            extra = [*extra, f"site/{site}"]
        return ["global", *sorted(dict.fromkeys(extra), key=lambda s: LAYERS.index(scope_kind(s)))]

    def memory_for(self, scopes: list[str], person: str | None = None) -> list[MemoryFile]:
        out = [self.memory[s] for s in scopes if s in self.memory]
        if person and (p := self.memory.get(f"person/{_slug(person)}")):
            out.append(p)
        return out

    def memory_text(self, scopes: list[str], person: str | None = None) -> str:
        """Memory for a prompt, general first, each entry with its id so an answer can cite it. Bounded by the caps
        (at most ~4,000 + 2,500 per scope + 1,200 characters)."""
        blocks = []
        for mf in self.memory_for(scopes, person):
            lines = [f"- [{e.id}] ({e.kind}) {e.text}" for e in mf.active]
            if lines:
                blocks.append(f"## {mf.scope}\n" + "\n".join(lines))
        return "\n\n".join(blocks)

    def skills_index(self, scopes: list[str] | None = None) -> list[dict]:
        return [{"name": s.name, "description": s.description, "scope": s.scope, "version": s.version}
                for s in sorted(self.skills.values(), key=lambda s: (LAYERS.index(scope_kind(s.scope)), s.name))
                if s.status == "active" and (scopes is None or s.scope in scopes)]

    def skill_view(self, name: str, path: str | None = None) -> str:
        if name not in self.skills:
            raise KeyError(f"no skill {name!r}; known: {sorted(self.skills)}")
        s = self.skills[name]
        if not path:
            return s.body
        target = (s.path / path).resolve()
        if not target.is_relative_to(s.path.resolve()) or not target.is_file():
            raise KeyError(f"skill {name!r} has no file {path!r}; it has {s.rules + s.references()}")
        return target.read_text()

    def entry(self, entry_id: str) -> tuple[MemoryFile, Entry] | None:
        for mf in self.memory.values():
            for e in mf.entries:
                if e.id == entry_id:
                    return mf, e
        return None


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _projects(conv_dir: Path) -> dict[str, list[str]]:
    p = conv_dir / "projects.yaml"
    data = yaml.safe_load(p.read_text()) if p.exists() else {}
    return {k: list(v or []) for k, v in (data or {}).items()}


def load_knowledge(root: Path | None = None, km: KnowledgeModel | None = None,
                   conv_dir: Path = ROOT / "conventions") -> Knowledge:
    """Load and check every memory file, profile and skill under `root` (default: knowledge_dir()). With `km`, skill
    rules are checked against the knowledge model too. Raises KnowledgeError listing every problem found."""
    root = Path(root) if root is not None else knowledge_dir()
    problems: list[str] = []
    memory: dict[str, MemoryFile] = {}
    mem_dir = root / "memory"
    if (g := mem_dir / "global.yaml").exists():
        if mf := _load_memory(g, root, "global", problems):
            memory["global"] = mf
    for kind in LAYERS[1:]:
        for p in sorted((mem_dir / kind).glob("*.yaml")):
            if mf := _load_memory(p, root, f"{kind}/{p.stem}", problems):
                memory[mf.scope] = mf
    for p in sorted((root / "people").glob("*.yaml")):
        if mf := _load_memory(p, root, f"person/{p.stem}", problems):
            memory[mf.scope] = mf
    for p in sorted(mem_dir.glob("*.yaml")):
        if p.name != "global.yaml":
            problems.append(f"{_rel(p, root)}: only global.yaml sits in memory/; others go in memory/<kind>/")
    for p in sorted(mem_dir.glob("*/")):
        if p.name not in LAYERS[1:]:
            problems.append(f"{_rel(p, root)}: unknown scope kind; use one of {LAYERS[1:]}")

    seen: dict[str, str] = {}
    for mf in memory.values():
        for e in mf.entries:
            if e.id in seen:
                problems.append(f"{_rel(mf.path, root)}: id {e.id} is also used in {seen[e.id]}")
            seen[e.id] = _rel(mf.path, root)

    skills: dict[str, Skill] = {}
    for md in sorted((root / "skills").rglob("SKILL.md")):
        if s := _load_skill(md, root, km, problems):
            if s.name in skills:
                problems.append(f"{_rel(s.path, root)}: skill name {s.name!r} is also used by "
                                f"{_rel(skills[s.name].path, root)}")
            skills[s.name] = s

    projects = _projects(conv_dir)
    skill_scopes = {s.scope for s in skills.values()}
    for project, scopes in projects.items():
        for sc in scopes:
            if not SCOPE.match(sc) or scope_kind(sc) not in LAYERS[1:]:
                problems.append(f"conventions/projects.yaml: {project}: {sc!r} is not a project scope")
            elif sc not in memory and sc not in skill_scopes and not (conv_dir / f"{sc}.yaml").exists():
                problems.append(f"conventions/projects.yaml: {project}: scope {sc!r} has no memory, skill or "
                                "conventions file")
    if problems:
        raise KnowledgeError(problems)
    return Knowledge(root, memory, skills, projects)


# the write API (plan-delivery §6.4, D5) ------------------------------------------------------------------------------

LANES = ("remembered", "rule")
AUTO_KINDS = ("fact", "preference")   # what the remembered lane may save without asking
ACTORS = ("person", "curator", "agent")
RULE_KINDS = {"class_hints": "conventions.yaml", "abbreviations": "conventions.yaml", "terms": "terms.yaml",
              "edits": "edits.yaml"}


class MemoryWriteError(ValueError):
    """A write that fails a check; the files are left as they were."""


def _memory_path(scope: str, root: Path) -> Path:
    kind = scope_kind(scope)
    if scope == "global":
        return root / "memory" / "global.yaml"
    name = scope.split("/", 1)[1]
    return root / ("people" if kind == "person" else f"memory/{kind}") / f"{name}.yaml"


def _all_ids(root: Path) -> set[str]:
    ids = set()
    for p in [*(root / "memory").rglob("*.yaml"), *(root / "people").glob("*.yaml")]:
        data = yaml.safe_load(p.read_text()) or {}
        ids |= {str(e.get("id")) for e in data.get("entries") or [] if isinstance(e, dict)}
    return ids


def _next_id(root: Path) -> str:
    nums = [int(i[2:]) for i in _all_ids(root) if re.fullmatch(r"m-\d+", i)]
    return f"m-{max([0, *nums]) + 1:04d}"


def _dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=116))


def _write_checked(path: Path, data: dict, check) -> None:
    """Write `data`, run `check()` (raises a list of problems), put the old text back when it fails."""
    old = path.read_text() if path.exists() else None
    _dump(path, data)
    try:
        problems = check()
    except Exception:
        problems = None
        _restore(path, old)
        raise
    if problems:
        _restore(path, old)
        raise MemoryWriteError("; ".join(problems))


def _restore(path: Path, old: str | None) -> None:
    if old is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(old)


def _check_memory_file(path: Path, root: Path, scope: str) -> list[str]:
    problems: list[str] = []
    _load_memory(path, root, scope, problems)
    return problems


def _journal(store, person: str, action: str, item: dict, detail: dict | None = None, project: str = "") -> None:
    if store is None:
        return
    from . import journal
    journal.record(store, "memory", person, f"{action.capitalize()} {item['lane']} {item['id']}: {item['text'][:120]}",
                   {"item": item["id"], "lane": item["lane"], "scope": item["scope"], **(detail or {})},
                   project=project, action=action, scopes=[item["scope"]])


def remember(scope: str, text: str, author: str, kind: str = "fact", *, source: dict | None = None,
             actor: str = "person", knowledge: Path | None = None, store=None, project: str = "",
             person: str | None = None) -> dict:
    """The remembered lane: a preference or a fact that does not change outputs, saved now. A person may also write a
    principle or a warning (their click is the approval); the curator and the agent may write facts and preferences
    only. The same text in the same scope is not saved twice. Over the scope's cap: refused (merge or forget first).
    Returns the entry as `get` shows it."""
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    text = " ".join((text or "").split())
    if not SCOPE.match(scope or ""):
        raise MemoryWriteError(f"scope {scope!r} is not global or <designer|contractor|customer|site|person>/<name>")
    if not text:
        raise MemoryWriteError("a memory entry needs text")
    if not author.strip():
        raise MemoryWriteError("a memory entry needs who taught it")
    if actor not in ACTORS:
        raise MemoryWriteError(f"actor must be one of {ACTORS}")
    if kind not in ENTRY_KINDS:
        raise MemoryWriteError(f"kind must be one of {ENTRY_KINDS}")
    if actor != "person" and kind not in AUTO_KINDS:
        raise MemoryWriteError(f"a {kind} changes how we work: only a person writes one (the {actor} may propose it)")
    path = _memory_path(scope, root)
    data = (yaml.safe_load(path.read_text()) or {}) if path.exists() else {"scope": scope, "entries": []}
    entries = data.setdefault("entries", []) or []
    data["entries"] = entries
    for e in entries:
        if " ".join(str(e.get("text", "")).split()).lower() == text.lower():
            return _entry_item(scope, e, path, root)
    raw = {"id": _next_id(root), "kind": kind, "text": text, "source": source or {},
           "method": "human" if actor == "person" else "curator", "author": author.strip(), "status": "active",
           "locked": False, "created": date.today().isoformat(), "used": 0}
    entries.append(raw)
    _write_checked(path, data, lambda: _check_memory_file(path, root, scope))
    item = _entry_item(scope, raw, path, root)
    _journal(store, person or author, "remember", item, project=project)
    return item


def _entry_item(scope: str, e: dict, path: Path, root: Path) -> dict:
    return {"id": str(e["id"]), "lane": "remembered", "scope": scope, "kind": e.get("kind"),
            "text": " ".join(str(e.get("text", "")).split()), "status": e.get("status", "active"),
            "author": str(e.get("author", "")), "method": e.get("method"), "created": str(e.get("created", "")),
            "source": e.get("source") or {}, "locked": bool(e.get("locked", False)), "used": int(e.get("used", 0)),
            "file": _rel(path, root)}


# rules: entries of the learned-conventions skills ------------------------------------------------------------------

def rule_files(root: Path) -> list[tuple[str, Path]]:
    """(scope, path) of every rules file of a learned-conventions skill, global included."""
    out = []
    for f in sorted((root / "skills").rglob("learned-conventions-*/rules/*.yaml")):
        rel = f.relative_to(root / "skills").parts
        out.append(("/".join(rel[:-3]), f))
    return out


def _rule_text(kind: str, e: dict) -> str:
    if kind == "class_hints":
        return " ".join([f"Names matching `{e['pattern']}` are {e['class']}",
                         *([f"on {e['template']} equipment"] if e.get("template") else []),
                         *([f"instead of {e['instead_of']}"] if e.get("instead_of") else [])])
    if kind == "abbreviations":
        words = e["words"]
        shown = " ".join(map(str, words)) if words and not isinstance(words[0], list) else str(words or "no meaning")
        return f"“{e['token']}” in a name means {shown}"
    if kind == "terms":
        return f"Points described as “{e['phrase']}” are {e['class']}"
    when = ", ".join(f"{k} {v!r}" for k, v in (e.get("when") or {}).items())
    then = ", ".join(f"{k} {v!r}" for k, v in (e.get("then") or {}).items())
    return f"In {e.get('area')}: when {when}, set {then}"


def _rules_in(data: dict, section: dict | None = None) -> list[tuple[str, dict]]:
    """(kind, entry) for each rule in a rules file (or its paused section). Entries carry their id and stamp."""
    d = data if section is None else section
    prov = data.get("provenance") or {}
    out = []
    for h in d.get("class_hints") or []:
        if h.get("id"):
            out.append(("class_hints", dict(h)))
    for tok, words in (d.get("abbreviations") or {}).items():
        pv = prov.get(f"abbreviations.{tok}") or {}
        if pv.get("id"):
            out.append(("abbreviations", {"token": str(tok), "words": words, **pv}))
    for phrase, cls in (d.get("terms") or {}).items():
        pv = prov.get(phrase) or {}
        if pv.get("id"):
            out.append(("terms", {"phrase": str(phrase), "class": cls, **pv}))
    for er in d.get("edits") or []:
        if er.get("id"):
            out.append(("edits", dict(er)))
    return out


def _rule_item(scope: str, kind: str, e: dict, status: str, path: Path, root: Path) -> dict:
    return {"id": str(e["id"]), "lane": "rule", "scope": scope, "kind": kind, "text": _rule_text(kind, e),
            "status": status, "author": str(e.get("approved_by", "")), "method": "curator",
            "created": str(e.get("approved_at", "")), "source": {"proposal": e["id"], "why": e.get("why", ""),
                                                                 "evidence": e.get("evidence")},
            "locked": False, "used": 0, "file": _rel(path, root), "entry": e}


def _find_rule(item_id: str, root: Path) -> tuple[str, Path, dict, str, dict, str] | None:
    """(scope, path, file data, kind, entry, status) of the rule `item_id`."""
    for scope, path in rule_files(root):
        data = yaml.safe_load(path.read_text()) or {}
        for status, section in (("active", None), ("paused", data.get("paused") or {})):
            for kind, e in _rules_in(data, section):
                if e["id"] == item_id:
                    return scope, path, data, kind, e, status
    return None


def _remove_rule(data: dict, kind: str, e: dict, section: dict) -> None:
    if kind == "class_hints":
        section["class_hints"] = [h for h in section.get("class_hints") or [] if h.get("id") != e["id"]]
    elif kind == "edits":
        section["edits"] = [h for h in section.get("edits") or [] if h.get("id") != e["id"]]
    elif kind == "abbreviations":
        (section.get("abbreviations") or {}).pop(e["token"], None)
    elif kind == "terms":
        (section.get("terms") or {}).pop(e["phrase"], None)


def _put_rule(data: dict, kind: str, e: dict, section: dict) -> None:
    stamp = {k: v for k, v in e.items() if k not in ("token", "words", "phrase", "class")}
    if kind in ("class_hints", "edits"):
        section.setdefault(kind, []).append(e)
    elif kind == "abbreviations":
        section.setdefault("abbreviations", {})[e["token"]] = e["words"]
        data.setdefault("provenance", {})[f"abbreviations.{e['token']}"] = stamp
    elif kind == "terms":
        section.setdefault("terms", {})[e["phrase"]] = e["class"]
        data.setdefault("provenance", {})[e["phrase"]] = stamp


def _tidy(data: dict) -> dict:
    paused = {k: v for k, v in (data.get("paused") or {}).items() if v}
    data.pop("paused", None)
    if paused:
        data["paused"] = paused
    return data


def check_rules_file(scope: str, path: Path, data: dict, km: KnowledgeModel | None = None) -> list[str]:
    """Problems with a learned rules file, checked against the knowledge model as any convention or term."""
    from .knowledge_model import load_knowledge_model
    km = km or load_knowledge_model()
    problems = []
    if path.name == "conventions.yaml":
        from .conventions import ConventionError, Layer, apply_conventions
        try:
            apply_conventions(km, [Layer(scope, path, {"scope": scope, **data}, path.parent.parent.name)])
        except ConventionError as err:
            problems += err.problems
    for phrase, cls in {**(data.get("terms") or {}), **((data.get("paused") or {}).get("terms") or {})}.items():
        if cls not in km.classes or km.classes[cls].kind != "point":
            problems.append(f"terms.{phrase}: {cls!r} is not a point class of the knowledge model")
    for er in [*(data.get("edits") or []), *((data.get("paused") or {}).get("edits") or [])]:
        if not er.get("area") or not isinstance(er.get("when"), dict) or not isinstance(er.get("then"), dict):
            problems.append(f"edits.{er.get('id')}: needs an area, and `when` and `then` mappings")
    return problems


# both lanes --------------------------------------------------------------------------------------------------------

def items(project: str | None = None, *, knowledge: Path | None = None, store=None,
          status: str | None = None) -> list[dict]:
    """Every memory entry and rule as the Memory page lists them: global first, then each scope; for `project`, only
    the scopes that apply to it (global, its designer, contractor, customer, site). With `store`, a rule's `used` is
    the number of graph nodes whose provenance names it now."""
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    kb = load_knowledge(root)
    scopes = None
    if project:
        scopes = set(kb.scopes_for(project)) | {f"site/{project.split('/')[0]}"}
    out = []
    for scope, mf in kb.memory.items():
        if scopes is None or scope in scopes:
            out += [_entry_item(scope, e.__dict__, mf.path, root) for e in mf.entries]
    for scope, path in rule_files(root):
        if scopes is not None and scope not in scopes:
            continue
        data = yaml.safe_load(path.read_text()) or {}
        for st, section in (("active", None), ("paused", data.get("paused") or {})):
            out += [_rule_item(scope, k, e, st, path, root) for k, e in _rules_in(data, section)]
    if store is not None:
        uses = rule_uses(store)
        for it in out:
            if it["lane"] == "rule":
                it["used"] = uses.get(f"{it['scope']}:{it['id']}", 0)
    if status:
        out = [i for i in out if i["status"] == status]
    order = {k: i for i, k in enumerate(("global", "designer", "contractor", "customer", "site", "person"))}
    return sorted(out, key=lambda i: (order[scope_kind(i["scope"])], i["scope"], i["lane"], i["id"]))


def rule_uses(store, project: str | None = None) -> dict[str, int]:
    """"<scope>:<id>" -> how many nodes name that rule in their provenance now (attrs.convention)."""
    import json
    from collections import Counter
    q, args = "SELECT attrs FROM nodes WHERE attrs LIKE '%\"convention\"%'", []
    if project:
        q, args = q + " AND project = ?", [project]
    n: Counter = Counter()
    for (attrs,) in store.conn.execute(q, args):
        conv = json.loads(attrs or "{}").get("convention") or []
        n.update([conv] if isinstance(conv, str) else conv)
    return dict(n)


def get(item_id: str, *, knowledge: Path | None = None) -> dict | None:
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    if hit := _find_entry(item_id, root):
        scope, path, _, e = hit
        return _entry_item(scope, e, path, root)
    if hit := _find_rule(item_id, root):
        scope, path, _, kind, e, status = hit
        return _rule_item(scope, kind, e, status, path, root)
    return None


def _find_entry(item_id: str, root: Path) -> tuple[str, Path, dict, dict] | None:
    for p in [*(root / "memory").rglob("*.yaml"), *(root / "people").glob("*.yaml")]:
        data = yaml.safe_load(p.read_text()) or {}
        for e in data.get("entries") or []:
            if isinstance(e, dict) and str(e.get("id")) == item_id:
                return str(data.get("scope")), p, data, e
    return None


def _change(item_id: str, by: str, action: str, apply, *, actor: str = "person", knowledge: Path | None = None,
            store=None, km: KnowledgeModel | None = None, project: str = "") -> dict | None:
    """Run `apply(kind, entry, status) -> new status | None (gone)` on an entry or a rule, check, write."""
    if not (by or "").strip():
        raise MemoryWriteError(f"{action} needs the person's name")
    if actor not in ACTORS:
        raise MemoryWriteError(f"actor must be one of {ACTORS}")
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    if hit := _find_entry(item_id, root):
        scope, path, data, e = hit
        if e.get("locked") and actor != "person":
            raise MemoryWriteError(f"{item_id} is locked: only a person changes it")
        before = _entry_item(scope, e, path, root)
        new_status = apply("entry", e, e.get("status", "active"))
        if new_status is None:
            data["entries"] = [x for x in data["entries"] if x is not e]
        else:
            e["status"] = new_status
            e["text"] = " ".join(str(e["text"]).split())
        _write_checked(path, data, lambda: _check_memory_file(path, root, scope))
        after = None if new_status is None else _entry_item(scope, e, path, root)
    elif hit := _find_rule(item_id, root):
        if actor != "person":
            raise MemoryWriteError("a rule changes outputs: only a person edits, pauses or forgets it")
        scope, path, data, kind, e, status = hit
        before = _rule_item(scope, kind, e, status, path, root)
        section = data if status == "active" else data.setdefault("paused", {})
        _remove_rule(data, kind, e, section)
        new_e = dict(e)
        new_status = apply(kind, new_e, status)
        if new_status is None:
            if kind in ("abbreviations", "terms"):
                (data.get("provenance") or {}).pop(f"abbreviations.{e['token']}" if kind == "abbreviations"
                                                   else e["phrase"], None)
        else:
            new_e[f"{action}_by"] = by.strip()
            new_e[f"{action}_at"] = date.today().isoformat()
            _put_rule(data, kind, new_e, data if new_status == "active" else data.setdefault("paused", {}))
        _write_checked(path, _tidy(data), lambda: check_rules_file(scope, path, data, km))
        after = None if new_status is None else _rule_item(scope, kind, new_e, new_status, path, root)
    else:
        raise KeyError(f"no memory entry or rule {item_id!r}")
    _journal(store, by, action, after or before, {"before": before["text"], "after": (after or {}).get("text")},
             project=project)
    return after


def edit(item_id: str, by: str, *, text: str | None = None, kind: str | None = None, changes: dict | None = None,
         **kw) -> dict:
    """Change an entry's text or kind, or a rule's fields (`changes`: pattern, class, template, instead_of for a class
    hint; words for an abbreviation; class for a term; when or then for an edit rule). Checked before it is kept."""
    allowed = {"class_hints": {"pattern", "class", "template", "instead_of"}, "abbreviations": {"words"},
               "terms": {"class"}, "edits": {"when", "then"}}

    def apply(k, e, status):
        if k == "entry":
            if text is not None:
                if not " ".join(text.split()):
                    raise MemoryWriteError("a memory entry needs text")
                e["text"] = " ".join(text.split())
            if kind is not None:
                if kind not in ENTRY_KINDS:
                    raise MemoryWriteError(f"kind must be one of {ENTRY_KINDS}")
                e["kind"] = kind
            return status
        bad = set(changes or {}) - allowed[k]
        if bad or not changes:
            raise MemoryWriteError(f"a {k} rule can change {sorted(allowed[k])}, not {sorted(bad) or 'nothing'}")
        e.update(changes)
        return status
    return _change(item_id, by, "edited", apply, **kw)


def pause(item_id: str, by: str, **kw) -> dict:
    """Keep the item on the page but stop using it (not in prompts; a paused rule is not applied)."""
    return _change(item_id, by, "paused", lambda k, e, s: "paused", **kw)


def resume(item_id: str, by: str, **kw) -> dict:
    return _change(item_id, by, "resumed", lambda k, e, s: "active", **kw)


def forget(item_id: str, by: str, **kw) -> None:
    """Remove the item from the files."""
    _change(item_id, by, "forgot", lambda k, e, s: None, **kw)


def edit_rules(project: str, area: str | None = None, *, knowledge: Path | None = None) -> list[dict]:
    """The active edit rules (rules/edits.yaml of the learned-conventions skills) for `project`'s scopes: global, its
    listed scopes (designer, contractor, customer) and its site. Each: {id, scope, area, when, then, ...}. The reader
    that applies one names its id in the fact's provenance (intake/state.py for setup answers; D3 for the I/O plan)."""
    from .conventions import CONV_DIR, _listed
    root = Path(knowledge) if knowledge is not None else knowledge_dir()
    scopes = ["global", *_listed(project, CONV_DIR), f"site/{project.split('/')[0]}"]
    out = []
    for scope, path in rule_files(root):
        if path.name != "edits.yaml" or scope not in scopes:
            continue
        for er in (yaml.safe_load(path.read_text()) or {}).get("edits") or []:
            if area is None or er.get("area") == area:
                out.append({"scope": scope, **er})
    rank = {s: i for i, s in enumerate(scopes)}
    return sorted(out, key=lambda r: -rank[r["scope"]])   # the most specific scope first
