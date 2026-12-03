"""The Documentation area (web/src/docs/): every section listed in sections.ts has its Markdown file with the same
title, every link from one section to another lands on a section and a heading that exist, the Commands section names
every slash command, and the API reference lives at /api/docs so /docs stays the user guide.

A static check, so it runs without a browser. The heading ids follow md.ts (`slugify`, `inlineText`, `headings`)."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

from projectmodel.api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "web" / "src" / "docs"
SECTIONS = re.findall(r'\{ slug: "([^"]+)", title: "([^"]+)"', (DOCS / "sections.ts").read_text())


def _inline(md: str) -> str:
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"`kbd:([^`]+)`", r"\1", md)
    return re.sub(r"[`*_]", "", md).strip()


def _slugify(text: str) -> str:
    text = re.sub(r"[`*_~]", "", text.lower())
    text = re.sub(r"[^\w\s-]", " ", text).replace("_", " ").strip()
    return re.sub(r"-+", "-", re.sub(r"\s+", "-", text))


def _anchors(md: str) -> set[str]:
    """The ids of the h2 and h3 headings outside code fences, numbered like md.ts when one repeats."""
    seen: dict[str, int] = {}
    out, fence = set(), False
    for line in md.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(#{2,3})\s+(.+?)\s*#*\s*$", line)
        if m:
            base = _slugify(_inline(m.group(2))) or "section"
            n = seen.get(base, 0)
            seen[base] = n + 1
            out.add(f"{base}-{n + 1}" if n else base)
    return out


def test_every_section_has_its_file_and_title():
    assert len(SECTIONS) == 15, SECTIONS
    files = {p.stem for p in DOCS.glob("*.md")}
    assert files == {slug for slug, _ in SECTIONS}, files ^ {slug for slug, _ in SECTIONS}
    for slug, title in SECTIONS:
        first = (DOCS / f"{slug}.md").read_text().splitlines()[0]
        assert first == f"# {title}", (slug, first)


def test_links_between_sections_resolve():
    text = {slug: (DOCS / f"{slug}.md").read_text() for slug, _ in SECTIONS}
    anchors = {slug: _anchors(md) for slug, md in text.items()}
    broken = []
    for slug, md in text.items():
        for target, anchor in re.findall(r"\]\(/docs/([\w-]+)(?:#([\w-]+))?\)", md):
            if target not in text or (anchor and anchor not in anchors[target]):
                broken.append(f"{slug}.md → /docs/{target}#{anchor}")
        for anchor in re.findall(r"\]\(#([\w-]+)\)", md):
            if anchor not in anchors[slug]:
                broken.append(f"{slug}.md → #{anchor}")
    assert not broken, broken


def test_commands_section_names_every_command():
    md = (DOCS / "commands.md").read_text()
    names = ["help"] + [p.stem for p in (ROOT / "knowledge" / "commands").glob("*.md") if p.stem != "README"]
    missing = [n for n in names if f"/{n}" not in md]
    assert not missing, missing
    assert "```live-commands" in md, "the Commands section lists the commands live from /api/agent/commands"


def test_api_reference_moved_off_the_user_guide(tmp_path):
    client = TestClient(create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False))
    assert client.get("/api/openapi.json").status_code == 200
    assert "swagger" in client.get("/api/docs").text.lower()
    assert "swagger" not in client.get("/docs").text.lower()
