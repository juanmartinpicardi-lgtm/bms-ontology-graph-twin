"""Capturing tribal knowledge for one project: what people know about the building that no drawing or export says.

Three ways in, one way out:

    a dropped document     an email, an O&M note, a naming convention, a photo of a label. Kept with the project's
                           documents (category Tribal knowledge), read once by a model (job knowledge_extract) that
                           proposes notes and naming rules, each with the words it comes from.
    a voice interview      a live call with an interviewer that listens, asks one short question at a time and digs
                           deeper (prompt tribal_interview, Gemini Live in the browser). The transcript is kept as a
                           Markdown document and read the same way.
    a written interview    the scripted questions (interview.py), answered in writing.

Nothing a model proposed is filed until a person ticks it (file_items): a note goes on the equipment it names (or on
the whole building), so it travels with the graph and the agent reads it; a naming rule becomes a proposed convention
that changes nothing until a person approves it (curator.py).

The way out is the tribal knowledge document: one Markdown file per project, written from the active notes, the rules
in force and where each came from, and written again whenever they change (sync_document). It sits with the
project's documents, so it is part of the set, with the drawings and the schedules.

    read(store, km, project, name, data)                   -> {"file", "notes", "terms", "tags", "model", "cost_usd"}
    transcript_md(label, person, turns, interview_id)      -> the transcript as Markdown
    file_items(store, km, project, items, person, ...)     -> {"notes": n, "proposals": [...], "unread": [...]}
    document_md(store, project, rules=[...])               -> the document's text, or None when there is nothing yet
    sync_document(store, project, rules=[...])             -> the library Doc, or None
"""
from __future__ import annotations

import re
import time

from . import curator, interview, library, notes
from .db.store import Store
from .knowledge_model import KnowledgeModel
from .projects import site_of

CATEGORY = "Tribal knowledge"


def building(project: str) -> str:
    """The building's name, as people say it (not the input the graph was mapped from)."""
    return site_of(project).name
DOC_KEY = "tribal"
TOPIC_TITLES = {"naming": "Naming", "history": "History", "operations": "Operations", "maintenance": "Maintenance",
                "other": "Other"}
SOURCE_WORDS = {"manual": "written in the app", "review": "written during review", "interview": "said in an interview",
                "document": "from a document"}


# ---------------------------------------------------------------- reading what was given

def read(store: Store, km: KnowledgeModel, project: str, name: str, data: bytes) -> dict:
    """What a file (or a transcript) teaches, unconfirmed: notes, point terms and equipment tags, each with its
    quote. Raises ValueError when nothing in the file can be read; the model's own errors pass through."""
    from . import file_ai, fileread
    content = fileread.read(name, data)
    if not content.readable:
        raise ValueError(content.note or f"Nothing readable in {name}.")
    out = file_ai.propose_knowledge(content, name, building(project), sorted(km.by_kind("equipment")),
                                    sorted(km.by_kind("point")), store=store, project=project)
    return {"file": name, "notes": out.get("notes") or [], "terms": out.get("terms") or [],
            "tags": out.get("tags") or [], "model": out.get("model"), "cost_usd": out.get("cost_usd", 0.0)}


def transcript_md(project_label: str, person: str, turns: list[dict], interview_id: str, by: str = "") -> str:
    """A voice interview as a document: who, when, then the exchange in order. Audio is never kept."""
    day = time.strftime("%d %b %Y", time.gmtime())
    lines = [f"# Interview: {person}", "",
             f"Building: {project_label}  ", f"Date: {day}  ", f"Interview: {interview_id}  ",
             f"Recorded by: {by or 'the app'} (voice, transcribed; the audio is not kept)", "",
             "## Transcript", ""]
    for t in turns:
        said, heard = (t.get("said") or "").strip(), (t.get("heard") or "").strip()
        # a turn is what the person said, then what the interviewer answered or asked next
        if heard:
            lines += [f"**{person}:** {heard}", ""]
        if said:
            lines += [f"**Interviewer:** {said}", ""]
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------- filing what a person ticked

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def targets(store: Store, project: str) -> list[tuple[str, str, str]]:
    """(normalised label, node id, label) of the project's equipment, for putting a note on the unit it names."""
    rows = store.conn.execute(
        "SELECT id, label FROM nodes WHERE project = ? AND kind = 'equipment' AND status != 'rejected'", (project,))
    return [(_norm(r["label"]), r["id"], r["label"]) for r in rows]


def resolve(units: list[tuple[str, str, str]], target_label: str) -> tuple[str, str, str]:
    """(target_kind, target_id, target_label) for a note: the one unit the label names, else the whole building."""
    want = _norm(target_label)
    if not want or want in ("thebuilding", "building", "thewholebuilding", "site"):
        return "project", "", ""
    exact = [u for u in units if u[0] == want]
    hits = exact or [u for u in units if u[0].endswith(want)]
    if len(hits) == 1:
        return "node", hits[0][1], hits[0][2]
    return "project", "", ""


def file_items(store: Store, km: KnowledgeModel, project: str, items: list[dict], person: str, *,
               source: str = "document", ref: str = "") -> dict:
    """File the proposals a person ticked. Notes are filed as they are (they are context, not graph facts); a point
    term becomes a proposed convention; an equipment tag is kept as a naming note (tags are taught in the guided
    setup, where the documents are read again). Returns what was filed and what was not, with why."""
    if not person.strip():
        raise ValueError("say who this knowledge comes from")
    units = targets(store, project)
    out: dict = {"notes": [], "proposals": [], "unread": []}

    def note(target_label: str, topic: str, body: str, quote: str = "") -> None:
        kind, tid, lab = resolve(units, target_label)
        text = body.strip()
        if kind == "project" and target_label and _norm(target_label) not in ("thebuilding", "building", ""):
            text = f"{target_label}: {text}"  # the unit is not in the graph (yet): keep its name in the words
        if quote and _norm(quote) not in _norm(text):
            text += f"\n\n“{quote.strip()}”"
        out["notes"].append(notes.add_note(store, project, kind, tid, lab, topic if topic in notes.TOPICS else "other",
                                           text, person, source=source, source_ref=ref, record=False))

    graph = None
    for x in items:
        kind, row = x.get("kind"), x.get("row") or {}
        try:
            if kind == "note":
                note(row.get("target_label", ""), row.get("topic", "other"), row["body"], row.get("quote", ""))
            elif kind == "tag":
                note("", "naming", f"{row['prefix'].upper()} is a {row['class']}"
                     + (f" ({row['family']})" if row.get("family") else ""), row.get("quote", ""))
            elif kind == "term":
                graph = curator._graph(store, project) if graph is None else graph
                with store.conn:
                    pid, why = interview.propose_class(store, km, project, row["phrase"], row["class"], person,
                                                       source, ref, graph, row.get("quote", ""))
                if pid:
                    out["proposals"].append(pid)
                else:  # not a rule the mapper can use here: it is still worth keeping, as a note
                    note("", "naming", f"{row['phrase']} is a {row['class']}", row.get("quote", ""))
                    if why:
                        out["unread"].append({"answer": f"{row['phrase']} is a {row['class']}", "why": why})
        except (KeyError, ValueError) as e:
            out["unread"].append({"answer": str(row.get("body") or row.get("phrase") or row.get("prefix") or kind),
                                  "why": str(e)})
    return out


# ---------------------------------------------------------------- the document

def _when(ts: str) -> str:
    try:
        return time.strftime("%d %b %Y", time.strptime(ts[:10], "%Y-%m-%d"))
    except (ValueError, TypeError):
        return ""


def _note_lines(rows: list[dict]) -> list[str]:
    out = []
    for n in sorted(rows, key=lambda n: (list(notes.TOPICS).index(n["topic"]), n["id"])):
        body = " ".join(n["body"].split())
        ref = f" {n['source_ref'].split(':')[0]}" if n["source"] == "interview" and n.get("source_ref") else (
            f" ({n['source_ref']})" if n["source"] == "document" and n.get("source_ref") else "")
        out.append(f"- **{TOPIC_TITLES[n['topic']]}.** {body}  \n"
                   f"  _{n['author']}, {SOURCE_WORDS.get(n['source'], n['source'])}{ref}, {_when(n['updated_at'])}_")
    return out


def document_md(store: Store, project: str, rules: list[str] | None = None, waiting: list[str] | None = None,
                sources: list[str] | None = None) -> str | None:
    """The tribal knowledge document: the active notes on the whole building and per unit, the naming rules in force,
    the rules waiting for approval and the documents and interviews it comes from. None when there is nothing yet.
    The text depends only on those, so it changes exactly when they do."""
    active = notes.notes_by_project(store, project)
    rules, waiting, sources = rules or [], waiting or [], sources or []
    if not active and not rules and not waiting:
        return None
    whole = [n for n in active if n["target_kind"] == "project"]
    by_unit: dict[str, list[dict]] = {}
    for n in active:
        if n["target_kind"] != "project":
            by_unit.setdefault(n["target_label"] or n["target_id"], []).append(n)
    people = sorted({n["author"] for n in active})
    out = [f"# Tribal knowledge: {building(project)}", "",
           "What engineers, operators and contractors know about this building that no drawing or export says. "
           "Graph Builder writes this document from the notes, interviews and documents people gave, and writes it "
           "again when they change: edit the notes in the app, not this file.", "",
           f"{len(active)} note{'' if len(active) == 1 else 's'}"
           + (f" from {len(people)} {'person' if len(people) == 1 else 'people'}" if people else "")
           + f" · {len(by_unit)} unit{'' if len(by_unit) == 1 else 's'} with notes"
           + f" · {len(rules)} naming rule{'' if len(rules) == 1 else 's'} in force", "",
           "Notes are context for people and for the agent: they sit on the building or on the unit they are about "
           "in the knowledge graph, and never change a class on their own. Naming rules change how names are read, "
           "once a person approved them.", ""]
    if whole:
        out += ["## The whole building", "", *_note_lines(whole), ""]
    if by_unit:
        out += ["## By unit", ""]
        for unit in sorted(by_unit, key=str.lower):
            out += [f"### {unit}", "", *_note_lines(by_unit[unit]), ""]
    if rules:
        out += ["## Naming rules in force", "", *[f"- {r}" for r in rules], ""]
    if waiting:
        out += ["## Rules proposed, waiting for a person", "", *[f"- {r}" for r in waiting], ""]
    if sources:
        out += ["## Where it comes from", "", *[f"- {s}" for s in sources], ""]
    return "\n".join(out).rstrip() + "\n"


def document_name(project: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9 ()_-]+", " ", building(project)).strip() or "building"
    return f"Tribal knowledge - {safe}.md"


def sync_document(store: Store, project: str, rules: list[str] | None = None, waiting: list[str] | None = None
                  ) -> library.Doc | None:
    """Write the document again when its text changed; remove it when there is nothing left to say."""
    captured = [d.name for d in library.documents(project) if d.category == CATEGORY and d.origin != "generated"]
    text = document_md(store, project, rules, waiting, captured)
    if text is None:
        library.drop_generated(project, DOC_KEY)
        return None
    return library.put_generated(
        project, DOC_KEY, document_name(project), text, CATEGORY,
        "Written by the app from this building's notes, interviews and dropped documents; rebuilt when they change.")
