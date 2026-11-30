"""A revised document read in a copy of the building's guided setup, so nothing the project uses changes until a person
accepts the revision.

    data/intake/<slug>/changes/r<N>/<slug>/            the staged setup: the live one copied, the revised file in place
                                                       of the old one, its step and every step that depends on it read
                                                       again
    data/intake/<slug>/changes/r<N>/baseline/<slug>/   the same steps read again from the old file, the same way
    data/intake/<slug>/changes/r<N>/before/            the live setup as it was at upload (state.json and its uploads),
                                                       so the old revision stays readable after the swap

Why a baseline. A step read again after later steps exist does not always give what it gave the first time (the
sequences reader, read after the submittal, also sees the units the submittal's riser adds). Comparing the revised
reading with the old document read the same way leaves only what the document itself changed: the same sheet uploaded
again gives an empty diff whatever order the building was set up in.

The re-read is in setup order, each dependent step cleared first, so each sees only what the steps before it
established. People's answers in the setup travel with the copy, so a re-read keeps them. `promote` makes the staged
setup the live one once a revision closes with something accepted.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from ..intake import steps as setup_steps
from ..intake.state import Intake

CHANGES = "changes"


def changes_dir(it: Intake) -> Path:
    return it.dir / CHANGES


def revision_dir(it: Intake, revision: int) -> Path:
    return changes_dir(it) / f"r{revision}"


def dependents(step: str) -> list[str]:
    """The steps that read what `step` established, directly or not, in setup order."""
    out: list[str] = []
    for s in setup_steps.STEPS:
        if s.id != step and any(n == step or n in out for n in s.needs):
            out.append(s.id)
    return out


def _copy_setup(src: Path, dst: Path) -> None:
    """A full copy (state and uploads): the before/ snapshot."""
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "state.json", dst / "state.json")
    if (src / "uploads").is_dir():
        shutil.copytree(src / "uploads", dst / "uploads", dirs_exist_ok=True)


def _share_setup(it: Intake, dst: Path) -> None:
    """A working copy: its own state, the live uploads read where they are (absolute paths), so the PDF reader's cache
    serves the files that did not change and nothing is copied."""
    dst.mkdir(parents=True, exist_ok=True)
    state = json.loads((it.dir / "state.json").read_text())
    for files in state.get("files", {}).values():
        for f in files:
            f["path"] = str((it.dir / f["path"]).resolve())
    (dst / "state.json").write_text(json.dumps(state, indent=1, ensure_ascii=False))


def replaced(it: Intake, step: str, filename: str) -> list[dict]:
    """The step's files the upload replaces: the one with the same name, else the step's only file."""
    files = it.files(step)
    same = [f for f in files if f["name"] == Path(filename).name]
    return same or (files[:1] if len(files) == 1 else [])


def _reread(st: Intake, todo: list[str], log) -> None:
    for s in todo[1:]:  # each dependent step sees only what the steps before it established
        st.clear_step(s)
    for s in todo:
        log(f"Reading {setup_steps.BY_ID[s].title.lower()} again…")
        setup_steps.run(st, s, log)


def stage(it: Intake, step: str, filename: str, data: bytes, revision: int,
          log=lambda m: None) -> tuple[Intake, Intake]:
    """Read `data` as the new version of the step's document in a copy of the setup, and the old document the same way.
    Returns (baseline, staged)."""
    if step not in setup_steps.BY_ID or not setup_steps.BY_ID[step].types:
        raise ValueError(f"{step!r} is not a step that reads a document")
    suffix = Path(filename).suffix.lower().lstrip(".")
    if suffix not in setup_steps.BY_ID[step].types:
        raise ValueError(f"{setup_steps.BY_ID[step].title} reads {', '.join(setup_steps.BY_ID[step].types)} files, "
                         f"not .{suffix}")
    if not it.done(step):
        raise ValueError(f"{setup_steps.BY_ID[step].title} has not been read for this building yet: upload it in the "
                         "guided setup first")
    root = revision_dir(it, revision)
    if root.exists():
        shutil.rmtree(root)
    _copy_setup(it.dir, root / "before")
    _share_setup(it, root / "baseline" / it.slug)
    _share_setup(it, root / it.slug)
    todo = [step] + [s for s in dependents(step) if it.done(s)]
    base = Intake(it.slug, root=root / "baseline")
    log("The current document, read again as a baseline:")
    _reread(base, todo, log)
    st = Intake(it.slug, root=root)
    gone = {f["name"] for f in replaced(st, step, filename)}
    st.s["files"][step] = [f for f in st.files(step) if f["name"] not in gone]  # the live file itself stays
    st.add_file(step, filename, data)
    log(f"The revised {Path(filename).name}:")
    _reread(st, todo, log)
    (root / "staged.json").write_text(json.dumps({"step": step, "file": Path(filename).name, "read": todo,
                                                  "replaced": [f["name"] for f in replaced(it, step, filename)]}))
    return base, st


def staged(it: Intake, revision: int) -> tuple[Intake | None, Intake | None]:
    """(baseline, staged) of a revision, or None where its folder is gone."""
    root = revision_dir(it, revision)
    b = Intake(it.slug, root=root / "baseline") if (root / "baseline" / it.slug / "state.json").is_file() else None
    s = Intake(it.slug, root=root) if (root / it.slug / "state.json").is_file() else None
    return b, s


def promote(it: Intake, st: Intake, restore: dict[str, dict] | None = None) -> None:
    """The staged setup becomes the live one. `restore`: fact id -> the old fact, put back in place of the staged one
    (a sequence change a person rejected). The live uploads are replaced by the staged ones; the old files stay under
    the revision's before/ folder."""
    if restore:
        for step, facts in st.s.get("facts", {}).items():
            st.s["facts"][step] = {fid: restore.get(fid, f) for fid, f in facts.items()}
        st.save()
    state = json.loads((st.dir / "state.json").read_text())
    live_uploads = (it.dir / "uploads").resolve()
    keep: set[Path] = set()
    for step, files in state.get("files", {}).items():
        for f in files:
            p = Path(f["path"]) if Path(f["path"]).is_absolute() else (st.dir / f["path"]).resolve()
            if live_uploads not in p.parents:  # the revised file: into the building's uploads, in a folder of
                # its own (never over the old file: readers cache a file's words by its path)
                dest = it.dir / "uploads" / step / st.dir.parent.name / f["name"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest)
                p = dest.resolve()
            keep.add(p)
            f["path"] = str(p.relative_to(it.dir.resolve()))
    for p in (it.dir / "uploads").rglob("*") if (it.dir / "uploads").is_dir() else []:
        if p.is_file() and p.resolve() not in keep:  # a replaced file (its copy stays under before/)
            p.unlink()
    for k in ("name", "address", "location", "test", "example", "created", "published"):  # the live building's own
        if it.s and k in it.s:
            state[k] = it.s[k]
    it.s = state
    it.save()
