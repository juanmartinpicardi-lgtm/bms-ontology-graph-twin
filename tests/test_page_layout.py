"""Every page of the React app uses the one page layout (web/src/shell/PageLayout.tsx, round 2 item 2): the section
title with its subtitle on one line, the area's tabs, the section's sub-tabs, then the boxes at the full width.

A static check, so it runs without a browser: every page a route renders (web/src/main.tsx) goes through `Page`, no
file draws its own `.page` wrapper or old page title block, the shell and a project's header draw the title row with
`PageFrame`, and the page body is never capped in width nor centred."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"


def _route_modules() -> list[Path]:
    """The files of the components main.tsx gives a route (static and lazy imports), pages and memory pages."""
    main = (WEB / "main.tsx").read_text()
    used = set(re.findall(r"element:\s*<(\w+)", main)) | set(re.findall(r"><([A-Z]\w+) /></Suspense>", main))
    files = set()
    for names, path in re.findall(r'import \{([^}]+)\} from "\./([^"]+)"', main):
        if any(n.strip() in used for n in names.split(",")) and path.startswith(("pages/", "memory/")):
            files.add(WEB / f"{path}.tsx")
    for name, path in re.findall(r'const (\w+) = (?:lazy|page)\(\(\) => import\("\./([^"]+)"\)', main):
        if name in used:
            files.add(WEB / f"{path}.tsx")
    return sorted(files)


def test_every_route_page_renders_through_the_layout():
    pages = _route_modules()
    names = {p.stem for p in pages}
    # every section the user named: a project's pages, the Projects area and every Shared knowledge page
    assert {"Graphics", "Sequences", "Documents", "CostTab", "Changes", "Outputs", "Niagara", "Notes",
            "ProjectTribal", "ProjectMemory", "Projects", "SetupHome", "SetupBuilding", "KnowledgeModel", "Tribal",
            "EquipmentLibrary", "MemoryPage", "Accuracy", "Tour", "Overview"} <= names, names
    missing = [p.relative_to(WEB).as_posix() for p in pages
               if "shell/PageLayout" not in p.read_text() or not re.search(r"<Page[\s>]", p.read_text())]
    assert not missing, f"pages not on the shared layout: {missing}"


def test_no_page_draws_its_own_wrapper_or_title_block():
    own = []
    for p in WEB.rglob("*.tsx"):
        if p.name == "PageLayout.tsx":
            continue
        t = p.read_text()
        if re.search(r'className=["{`]+page[ "`$]', t) or 'className="page-head"' in t:
            own.append(p.relative_to(WEB).as_posix())
    assert not own, f"use Page from shell/PageLayout instead of a .page div or a page-head: {own}"


def test_frame_draws_the_title_row_for_areas_and_projects():
    assert "<PageFrame" in (WEB / "shell/Shell.tsx").read_text()
    # a project's header is one row (its name, its pages, its scores), not the title row: the page gets the height
    layout = (WEB / "pages/project/ProjectLayout.tsx").read_text()
    assert 'className="proj-bar"' in layout and "<SubTabs" in layout and "<PageFrame" not in layout
    assert "<SubTabs" in (WEB / "pages/setup/SetupBuilding.tsx").read_text()  # the setup's steps, as in the reference


def test_a_building_in_the_setup_has_its_own_header():
    """Backlog item 26: inside the guided setup the header is the building's (its name with the switcher, the steps,
    how far it got), as an opened project's, not the Projects one. Add a building (step 0, 9 Dec) has it too, with the
    steps left to right from the start."""
    setup = (WEB / "pages/setup/SetupBuilding.tsx").read_text()
    layout = (WEB / "pages/project/ProjectLayout.tsx").read_text()
    shell = (WEB / "shell/Shell.tsx").read_text()
    assert 'className="proj-bar"' in setup and "<BuildingSwitcher" in setup and "here={{ setup: slug }}" in setup
    assert "<BuildingSwitcher" in layout  # the same switcher in both headers
    assert "subtabs=" not in setup  # the steps moved up into the header row
    assert "!inSetupBuilding && <AreaHeader" in shell and r"/^\/setup(\/|$)/" in shell
    home = (WEB / "pages/setup/SetupHome.tsx").read_text()
    assert "<SetupBar" in home and 'className="setup-split side"' in home  # step 0 is in the frame of every step


def test_the_page_body_is_full_width_and_never_centred():
    css = (WEB / "styles/components.css").read_text()
    rule = re.search(r"\n\.page \{([^}]*)\}", css).group(1)
    assert "max-width: none" in rule and "margin: 0;" in rule and "auto" not in rule
