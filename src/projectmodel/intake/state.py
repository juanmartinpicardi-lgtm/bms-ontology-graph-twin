"""One building being set up from its documents: the uploaded files, what was read from them, and what a person
decided.

Kept as files under data/intake/<slug>/ (not in git):
    uploads/<step>/<file>   the uploaded files, untouched
    state.json              files (name, sha256, pages), facts per step, decisions, the reading log

A fact is one thing read from a document, always with where it came from and how:
    {"id", "kind", "label", "data", "src": {"file", "page", "bbox", "sheet"}, "method", "conf", "step", "ask"}
`ask` is set when the reader wants a person to decide: {"q", "field", "options": [{"value", "label"}]}.

Reading a step again replaces that step's facts and keeps every decision, so a person's answer survives a re-read.
A fact's status: the decision if there is one (method becomes `human`); else confirmed when its confidence is at
least AUTO_ACCEPT and nothing is asked; else proposed.

Spot checks (`spotcheck.py`): a small, fixed share of the facts that would confirm on their own is asked again,
blind, so the review also measures the readers. Until answered, such a fact is proposed and carries the spot ask.

Memory (plan-delivery §6.4): `attach(store, person)` names who is answering. Each answer, spot answer and undo is then
an episode in that person's journal (journal.py, kind setup_answer), only once they agreed to be recorded. A fix of a
field from one value to another carries a signature, so the same fix given twice asks "Save this as a rule?"
(curator.after_episode). Saved edit rules for setup answers (memory.edit_rules, area setup_answer) are applied when a
step is read: the fact's value changes, its method becomes `rule`, and `rules` names the rule ("<scope>:<id>").
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from pathlib import Path

from . import spotcheck

ROOT = Path(__file__).resolve().parents[3]
INTAKE_DIR = ROOT / "data/intake"
AUTO_ACCEPT = 0.9


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "building"


def list_intakes() -> list[dict]:
    out = []
    for f in sorted(INTAKE_DIR.glob("*/state.json")):
        s = json.loads(f.read_text())
        out.append({"slug": f.parent.name, "name": s["name"], "updated": s.get("updated", 0),
                    "created": s.get("created", 0), "example": s.get("example"),
                    "read": sorted(s.get("facts", {})), "located": bool(s.get("location")),
                    "published": (s.get("published") or {}).get("project"),
                    "files": {k: len(v) for k, v in s.get("files", {}).items() if v}})
    return sorted(out, key=lambda s: -s["updated"])


def clear_test_intakes(root: Path = INTAKE_DIR) -> list[str]:
    """Remove the buildings started from the test package (marked test=True at creation). Run when the server
    starts, so the list of buildings in progress keeps only real ones. Returns the slugs removed."""
    gone = []
    for f in sorted(root.glob("*/state.json")):
        try:
            test = json.loads(f.read_text()).get("test", False)
        except (OSError, ValueError):
            continue
        if test:
            shutil.rmtree(f.parent, ignore_errors=True)
            gone.append(f.parent.name)
    return gone


def _scalar(v) -> bool:
    return isinstance(v, (str, int, float)) and not isinstance(v, bool)


class Intake:
    def __init__(self, slug: str, root: Path = INTAKE_DIR):
        self.slug = slug
        self.dir = root / slug
        path = self.dir / "state.json"
        self.s = json.loads(path.read_text()) if path.exists() else None

    @classmethod
    def create(cls, name: str, address: str = "", root: Path = INTAKE_DIR, test: bool = False,
               example: str | None = None) -> "Intake":
        """A new, empty building. `test`: started from the test package; cleared when the server restarts.
        `example`: the example project (intake/examples.py) whose documents its steps offer; None for a building
        set up from the person's own documents. A building only ever offers one project's documents."""
        slug, n = slugify(name), 2
        while (root / slug).exists():
            slug = f"{slugify(name)}-{n}"
            n += 1
        it = cls(slug, root)
        it.s = {"name": name, "address": address, "test": test, "example": example, "created": time.time(),
                "updated": time.time(), "files": {}, "facts": {}, "decisions": {}, "log": {}}
        it.save()
        return it

    @property
    def name(self) -> str:
        return self.s["name"]

    @property
    def project(self) -> str:
        """The building's project id once published, also the key its memory and rules use."""
        return f"{self.slug}/documents"

    def attach(self, store, person: str | None) -> "Intake":
        """Record this person's answers in their journal (when they agreed; see the module docstring)."""
        self._journal = (store, person)
        return self

    def _record(self, fact_id: str, action: str, detail: dict, signature: str = "") -> None:
        store, person = getattr(self, "_journal", (None, None))
        if store is None or not person:
            return
        from .. import curator, journal
        f = self.fact(fact_id) or {"label": fact_id, "kind": "", "step": ""}
        summary = f"{action.capitalize()} “{f['label']}”" + (f" → {detail.get('value')!r}" if "value" in detail
                                                              and action == "fixed" else "")
        eid = journal.record(store, "setup_answer", person, summary,
                             {"fact": fact_id, "kind": f.get("kind"), "step": f.get("step"), **detail},
                             project=self.project, action=action, signature=signature)
        if eid and signature:
            curator.after_episode(store, None, eid)

    @property
    def example(self) -> str | None:
        """The example project this building was started from, if any."""
        return self.s.get("example")

    @property
    def location(self) -> dict | None:
        """Where the building is, as a person confirmed it (step 0): address, its parts, coordinates, provider."""
        return self.s.get("location")

    def set_location(self, loc: dict, confirmed_by: str) -> None:
        self.s["location"] = dict(loc, confirmed_by=confirmed_by, confirmed_at=time.strftime("%Y-%m-%d"),
                                  method="human")
        self.s["address"] = loc.get("address", self.s.get("address", ""))
        self.save()

    def reset(self) -> None:
        """Start the building over: every upload, fact, answer and piece of knowledge goes; its name, address and
        location stay."""
        shutil.rmtree(self.dir / "uploads", ignore_errors=True)
        keep = {k: self.s[k] for k in ("name", "address", "location", "test", "example", "created") if k in self.s}
        self.s = {**keep, "files": {}, "facts": {}, "decisions": {}, "log": {}}
        self.save()

    def delete(self) -> None:
        """Remove the building and everything uploaded for it."""
        shutil.rmtree(self.dir, ignore_errors=True)
        self.s = None

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.s["updated"] = time.time()
        tmp = self.dir / "state.json.tmp"
        tmp.write_text(json.dumps(self.s, indent=1, ensure_ascii=False))
        tmp.replace(self.dir / "state.json")

    # ---------------------------------------------------------------- files

    def add_file(self, step: str, filename: str, data: bytes) -> Path:
        """Store an upload untouched. The same content uploaded again is not stored twice."""
        digest = hashlib.sha256(data).hexdigest()
        files = self.s["files"].setdefault(step, [])
        if any(f["sha256"] == digest for f in files):
            return self.dir / next(f["path"] for f in files if f["sha256"] == digest)
        name = Path(filename).name
        path = self.dir / "uploads" / step / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        files.append({"name": name, "path": str(path.relative_to(self.dir)), "sha256": digest, "size": len(data),
                      "added": time.time()})
        self.save()
        return path

    def share_file(self, step: str, name: str) -> dict:
        """A file already in another step, added to this one too (one package, many steps: page_pick.py). The upload
        is not copied: both steps point at the same stored file."""
        src = next((f for fs in self.s["files"].values() for f in fs if f["name"] == name), None)
        if src is None:
            raise KeyError(name)
        files = self.s["files"].setdefault(step, [])
        if not any(f["sha256"] == src["sha256"] for f in files):
            files.append({**src, "added": time.time(), "shared_from": next(
                k for k, fs in self.s["files"].items() if src in fs)})
            self.save()
        return src

    def remove_file(self, step: str, name: str) -> None:
        files = self.s["files"].get(step, [])
        for f in [f for f in files if f["name"] == name]:
            files.remove(f)
            if not any(g["path"] == f["path"] for fs in self.s["files"].values() for g in fs):
                (self.dir / f["path"]).unlink(missing_ok=True)  # the last step that used it
        self.s.get("picks", {}).get(step, {}).pop(name, None)
        self.save()

    # ---------------------------------------------------------------- the pages each step reads (page_pick.py)

    def keep_sort(self, name: str, rows: list[dict]) -> None:
        """Keep a file's sorted pages (page_pick.sort_file), by content hash: the same bytes are never sorted twice."""
        f = next(f for fs in self.s["files"].values() for f in fs if f["name"] == name)
        self.s.setdefault("page_sort", {})[f["sha256"]] = rows
        self.save()

    def sorted_already(self, name: str) -> list[dict] | None:
        f = next((f for fs in self.s["files"].values() for f in fs if f["name"] == name), None)
        return self.s.get("page_sort", {}).get(f["sha256"]) if f else None

    def pick(self, step: str, name: str) -> dict | None:
        """The pages a person confirmed for this step from this file: {pages, suggested, by, at, method}."""
        return self.s.get("picks", {}).get(step, {}).get(name)

    def set_pick(self, step: str, name: str, pages: list[int], suggested: list[int], by: str) -> dict:
        p = {"pages": sorted(set(int(x) for x in pages)), "suggested": sorted(set(suggested)), "by": by,
             "at": time.time(), "method": "human"}
        self.s.setdefault("picks", {}).setdefault(step, {})[name] = p
        self.save()
        return p

    def files(self, step: str) -> list[dict]:
        return self.s["files"].get(step, [])

    def path(self, f: dict) -> Path:
        return self.dir / f["path"]

    def file_by_name(self, name: str) -> Path | None:
        for files in self.s["files"].values():
            for f in files:
                if f["name"] == name:
                    return self.dir / f["path"]
        return None

    # ---------------------------------------------------------------- facts and decisions

    def set_step(self, step: str, facts: list[dict], log: list[str]) -> None:
        facts = self._apply_edit_rules(facts)
        self.s["facts"][step] = {f["id"]: f for f in facts}
        self.s["log"][step] = log
        self.s.setdefault("read_at", {})[step] = time.time()
        self.save()

    def changed_since(self, step: str, t: float) -> bool:
        """A re-read or an answer in `step` after time t."""
        if self.s.get("read_at", {}).get(step, 0) > t:
            return True
        ids = self.s["facts"].get(step, {})
        return any(d["at"] > t for fid, d in self.s["decisions"].items() if fid in ids)

    def read_at(self, step: str) -> float:
        return self.s.get("read_at", {}).get(step, 0)

    def clear_step(self, step: str) -> None:
        self.s["facts"].pop(step, None)
        self.s["log"].pop(step, None)
        self.save()

    def log(self, step: str) -> list[str]:
        return self.s["log"].get(step, [])

    def done(self, step: str) -> bool:
        return step in self.s["facts"]

    def decide(self, fact_id: str, status: str, value=None, field: str | None = None, spot: dict | None = None) -> None:
        """A person's answer: confirmed, rejected or fixed (a new value for `field`). `spot`: the answer to a spot
        check, {"expected", "same"} or {"skipped": True}."""
        raw = self._raw(fact_id)
        self.s["decisions"][fact_id] = {"status": status, "value": value, "field": field, "at": time.time()}
        if spot is not None:
            self.s["decisions"][fact_id]["spot"] = spot
        self.save()
        detail, sig = {"status": status}, ""
        if field:
            old = (raw or {}).get("data", {}).get(field)
            detail |= {"field": field, "before": old, "value": value}
            if status == "fixed" and raw and _scalar(old) and _scalar(value) and value not in ("", "__new__") \
                    and old != value:
                rule = {"area": "setup_answer", "when": {"kind": raw["kind"], "field": field, "value": old},
                        "then": {"value": value}}
                detail["rule"] = rule
                sig = "setup_answer|" + json.dumps([raw["kind"], field, old, value], ensure_ascii=False)
        if spot is not None:
            detail["spot"] = spot
        self._record(fact_id, "spot" if spot is not None else status, detail, sig)

    def _raw(self, fact_id: str) -> dict | None:
        for facts in self.s["facts"].values():
            if fact_id in facts:
                return facts[fact_id]
        return None

    def _apply_edit_rules(self, facts: list[dict]) -> list[dict]:
        """Saved setup-answer rules (memory.edit_rules) on freshly read facts. A fact a person already answered is
        left to the person's answer (decisions are applied on top, as always)."""
        from ..memory import edit_rules
        try:
            rules = edit_rules(self.project, "setup_answer")
        except Exception:  # a broken rules file never stops a step from being read; memory's checks report it
            return facts
        if not rules:
            return facts
        out = []
        for f in facts:
            for r in rules:
                w, field = r["when"], r["when"].get("field")
                if field and f.get("kind") == w.get("kind") and f.get("data", {}).get(field) == w.get("value") \
                        and "value" in r["then"]:
                    f = dict(f, data=dict(f["data"]))
                    f["data"][field] = r["then"]["value"]
                    f["method"] = "rule"
                    f["rules"] = [*f.get("rules", []), f"{r['scope']}:{r['id']}"]
                    f["label"] = f"{f['label']} → {r['then']['value']} (rule {r['id']})"
                    break
            out.append(f)
        return out

    def spot_asks(self) -> dict[str, dict]:
        """The spot-check questions, by fact id; picked again only when a step is read again."""
        if spotcheck.rate() <= 0:
            return {}
        facts = self.s.get("facts", {})
        key = (tuple(sorted(self.s.get("read_at", {}).items())), tuple(len(v) for v in facts.values()),
               spotcheck.rate(), spotcheck.cap())
        if getattr(self, "_spot", (None,))[0] != key:
            raw = [f for step in facts.values() for f in step.values()]
            self._spot = (key, spotcheck.pick(self.slug, raw, AUTO_ACCEPT))
        return self._spot[1]

    def answer_spot(self, fact_id: str, given, status: str = "fixed") -> bool | None:
        """Record an answer to a spot check. Returns whether the reader had it right (None when rejected)."""
        ask = self.spot_asks()[fact_id]
        if status == "rejected":
            self.decide(fact_id, "rejected", spot={"expected": ask["expected"], "same": False})
            return None
        ok = spotcheck.same(ask["expected"], given)
        self.decide(fact_id, "confirmed" if ok else "fixed", None if ok else given, None if ok else ask["field"],
                    spot={"expected": ask["expected"], "same": ok, "given": given})
        return ok

    def undo(self, fact_id: str) -> None:
        gone = self.s["decisions"].pop(fact_id, None)
        self.save()
        if gone:
            self._record(fact_id, "undo", {"undone": gone})

    def facts(self, step: str | None = None, kind: str | None = None, live: bool = False) -> list[dict]:
        """Facts with their decisions applied. live=True leaves rejected facts out."""
        steps = [step] if step else list(self.s["facts"])
        out = []
        for st in steps:
            for f in self.s["facts"].get(st, {}).values():
                if kind and f["kind"] != kind:
                    continue
                f = self._effective(f)
                if live and f["status"] == "rejected":
                    continue
                out.append(f)
        return out

    def fact(self, fact_id: str) -> dict | None:
        for facts in self.s["facts"].values():
            if fact_id in facts:
                return self._effective(facts[fact_id])
        return None

    def _effective(self, f: dict) -> dict:
        f = dict(f, data=dict(f["data"]))
        d = self.s["decisions"].get(f["id"])
        spot = self.spot_asks().get(f["id"])
        if spot:
            f["ask"] = {k: v for k, v in spot.items() if k != "label"}
            if not d:  # the reader's answer stays out of the label until the person has answered
                f["label"] = spot["label"]
        if d and (d.get("spot") or {}).get("skipped"):  # "can't tell": stays the reader's, as if never asked
            f["status"], f["decided"] = "confirmed", "skipped"
        elif d:
            f["status"] = "rejected" if d["status"] == "rejected" else "confirmed"
            f["method"] = "human"
            f["decided"] = d["status"]
            if d["status"] == "fixed" and d.get("field"):
                f["data"][d["field"]] = d["value"]
                shown = d["value"] if d["value"] not in (None, "", "__new__") else (
                    "a unit of its own" if d["value"] == "__new__" else "none / outside" if d["value"] is None else "kept")
                if isinstance(shown, list):
                    shown = f"{len(shown)} units"
                f["label"] = f"{f['label']} → {shown} (you)"
            elif d["status"] == "rejected":
                f["label"] = f"{f['label']} (rejected by you)"
        else:
            f["status"] = "confirmed" if f["conf"] >= AUTO_ACCEPT and not f.get("ask") else "proposed"
        return f

    def open_questions(self, step: str | None = None, spot: bool = True) -> list[dict]:
        """Facts waiting for a person: proposed, with a question. Proposed facts without one wait for a later
        document (a tag seen on a plan waits for its schedule row). spot=False leaves spot checks out (what the
        readers themselves asked)."""
        return [f for f in self.facts(step) if f["status"] == "proposed" and f.get("ask")
                and (spot or not f["ask"].get("spot"))]
