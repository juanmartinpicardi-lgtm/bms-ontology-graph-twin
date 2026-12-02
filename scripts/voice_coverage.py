"""The voice coverage table: every control a person can click or type into in the React app, and how voice reaches it.

    uv run python scripts/voice_coverage.py          # rewrites the table at the end of docs/voice-and-actions.md
    uv run python scripts/voice_coverage.py --check  # exit 1 when the table misses a control (tests do the same)

The rows come from the source (projectmodel.agent.controls.scan). "Voice before" is kept from the table already in
the doc, so it stays what voice could do before the generic layer (Dec 2026); a control added later says "new". The
"Voice after" column says the call that drives it: the domain tool when one fits the page, else the generic one
(press, fill_form, grid), or why it is an exception.
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from projectmodel.agent.controls import Control, scan  # noqa: E402

DOC = ROOT / "docs/voice-and-actions.md"
START = "<!-- voice-coverage:start (scripts/voice_coverage.py writes this part) -->"
END = "<!-- voice-coverage:end -->"

# the page a source file is on, as a person names it
PAGES = {
    "costs/Cost.tsx": "Top bar: cost", "dock/": "Agent dock", "docs/": "Documentation (user guide)", "library/": "Equipment library", "main.tsx": "App",
    "memory/": "Memory and skills", "pages/Accuracy.tsx": "Accuracy", "pages/Later.tsx": "Later",
    "pages/Projects.tsx": "Projects", "pages/overview/": "Overview tour", "pages/setup/SetupHome.tsx": "Add a building",
    "pages/setup/SetupBuilding.tsx": "Add a building: steps", "pages/setup/SetupKnowledge.tsx": "Add a building: knowledge",
    "pages/setup/FinishShow.tsx": "Add a building: finish", "pages/shared/EquipmentLibrary.tsx": "Equipment library",
    "pages/shared/KnowledgeModel.tsx": "Knowledge model", "pages/shared/Table.tsx": "Tables (every table page)",
    "pages/shared/Tribal.tsx": "Tribal knowledge", "shell/Palette.tsx": "Search palette", "shell/": "Top bar and rail",
    "viewer3d/": "3D viewer", "viewers/": "Document and source viewers",
}
# the domain tool that drives a page's controls, when there is one (the generic layer covers the rest)
DOMAIN = {
    "pages/project/Review.tsx": "review (accept, reject, fix class) / set_class",
    "pages/project/Outputs.tsx": "export_output",
    "pages/setup/SetupHome.tsx": "example_project",
    "pages/setup/SetupBuilding.tsx": "setup_step / use_document",
    "pages/project/Sequences.tsx": "simulate",
    "viewer3d/Viewer3D.tsx": "set_view / simulate",
    "pages/project/Twin.tsx": "set_view / show_floor",
    "pages/project/Graph3D.tsx": "set_view / focus",
    "pages/project/Documents.tsx": "open_document",
    "viewers/PdfViewer.tsx": "open_document",
    "viewers/Source.tsx": "open_source",
    "pages/project/PointSchedule.tsx": "grid",
    "pages/project/DataTables.tsx": "grid",
    "pages/shared/Table.tsx": "grid",
    "shell/Shell.tsx": "navigate",
    "dock/Cards.tsx": "confirm_action / undo",
    "dock/ProposalsPanel.tsx": "decide_proposal",
}
UPLOAD = ("exception: choosing a file on the computer needs the person's own click (a browser opens its file picker "
          "only from a real click); say “use the example's …” (use_document) for a file the app already has")


def page_of(file: str) -> str:
    for k, v in PAGES.items():
        if file == k or (k.endswith("/") and file.startswith(k)):
            return v
    stem = Path(file).stem
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)


def said(c: Control) -> str:
    """The control's name as words: computed parts dropped, shortened."""
    n, prev = c.name, None
    while prev != n:  # computed parts, innermost first
        prev, n = n, re.sub(r"\{[^{}]*\}", " ", n)
    n = re.sub(r"[{}|`]", " ", n)
    n = re.sub(r"\s+", " ", n).strip(" ·:?")
    return (n[:60] + "…") if len(n) > 61 else (n or "(computed label)")


def before(c: Control) -> str:
    """What voice could do with it before the generic layer: navigate (links), set_view (viewers), fill_form (text
    fields and drop-downs on a page), or a button only as fill_form's last press after typing."""
    if c.file.startswith(("viewer3d/", "pages/project/Twin", "pages/project/Graph3D")):
        return "yes: set_view"
    if c.role == "field" and not c.file.startswith("dock/"):
        return "yes: fill_form"
    if c.role == "link" and c.file.startswith("shell/"):
        return "yes: navigate"
    if c.file == "pages/project/Sequences.tsx":
        return "partly: simulate"
    if c.file == "dock/ProposalsPanel.tsx" or (c.file == "dock/Cards.tsx" and "Undo" in c.name):
        return "yes"
    if c.role == "button" and c.how == "text" and not c.file.startswith("dock/"):
        return "partly: only after fill_form typed a field"
    return "no"


def after(c: Control) -> str:
    if c.how == "upload":
        return UPLOAD
    if c.how == "via":
        v = re.sub(r"\{[^}]*\"([^\"]+)\"[^}]*\}", r"\1", c.name).strip()
        if v.startswith("not a control"):
            return f"not a control ({v.split(':', 1)[-1].strip()})"
        if v.startswith("none:"):
            return "exception: " + v[5:].strip()
        return v
    words = said(c)
    generic = {"field": f"fill_form “{words}”", "choice": f"fill_form “{words}” (pick)",
               "toggle": f"press “{words}” (toggle)", "row": "grid open / select rows",
               "option": f"fill_form (pick “{words}”)"}.get(c.role, f"press “{words}”")
    dom = DOMAIN.get(c.file)
    return f"{dom}; or {generic}" if dom else generic


def key(file: str, words: str, role: str) -> str:
    return f"{file}|{role}|{words}"


def old_before() -> dict[str, str]:
    """The "Voice before" column of the table already in the doc (kept as the record of before)."""
    out = {}
    if not DOC.exists():
        return out
    text = DOC.read_text()
    if START not in text:
        return out
    for line in text.split(START, 1)[1].split(END, 1)[0].splitlines():
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[2].startswith("`"):
            role_words, src = cells[1], cells[2].strip("`").rsplit(":", 1)[0]
            m = re.match(r"(\w+) “(.*)”$", role_words)
            if m:
                out[key(src, m.group(2), m.group(1))] = cells[3]
    return out


def rows() -> list[tuple[str, str, str, str, str, Control]]:
    kept = old_before()
    first = not kept
    out = []
    for c in scan():
        w = said(c)
        b = before(c) if first else kept.get(key(c.file, w, c.role), "new")
        out.append((page_of(c.file), f"{c.role} “{w}”", f"`{c.file}:{c.line}`", b, after(c), c))
    out.sort(key=lambda r: (r[0], r[5].file, r[5].line))
    return out


def table() -> str:
    rs = rows()
    by_page: dict[str, Counter] = defaultdict(Counter)
    for page, _, _, b, a, _c in rs:
        by_page[page]["controls"] += 1
        by_page[page]["before"] += b.startswith("yes")
        by_page[page]["partly"] += b.startswith("partly")
        by_page[page]["exceptions"] += a.startswith("exception")
        by_page[page]["not a control"] += a.startswith("not a control")
    total = Counter()
    for v in by_page.values():
        total.update(v)
    lines = [START, "", f"{total['controls']} controls in `web/src`, read from the source. By voice before this table "
             f"(Dec 2026): {total['before']}, and {total['partly']} more only partly (a button only as the last step "
             f"of typing a form). By voice now: "
             f"{total['controls'] - total['exceptions'] - total['not a control']}; "
             f"{total['exceptions']} exceptions, each with its reason; {total['not a control']} are not controls "
             f"(a wrapper that only stops a click). `tests/test_voice_controls.py` fails when a new control has no "
             f"name a person could say, or when this table misses one: run `uv run python scripts/voice_coverage.py`.",
             "", "| Page | Controls | By voice before | Partly before | Exceptions |", "|---|---:|---:|---:|---:|"]
    for page in sorted(by_page):
        v = by_page[page]
        lines.append(f"| {page} | {v['controls']} | {v['before']} | {v['partly']} | {v['exceptions']} |")
    lines += ["", "| Page | Action (role “name”) | Click path (source) | Voice before | Voice after |",
              "|---|---|---|---|---|"]
    for page, action, src, b, a, _c in rs:
        lines.append(f"| {page} | {action.replace('|', '/')} | {src} | {b} | {a.replace('|', '/')} |")
    lines += ["", END]
    return "\n".join(lines)


def missing() -> list[str]:
    """Controls in the source that the doc's table does not list."""
    kept = old_before()
    return [f"{c.file}:{c.line} {c.role} “{said(c)}”" for c in scan() if key(c.file, said(c), c.role) not in kept]


def main() -> int:
    if "--check" in sys.argv:
        miss = missing()
        for m in miss:
            print("not in the table:", m)
        return 1 if miss else 0
    text = DOC.read_text()
    new = table()
    if START in text:
        head, rest = text.split(START, 1)
        text = head + new + rest.split(END, 1)[1]
    else:
        text = text.rstrip() + "\n\n## Coverage: every control and its voice command\n\n" + new + "\n"
    DOC.write_text(text)
    print(f"wrote {DOC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
