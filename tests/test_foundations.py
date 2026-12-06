"""What the agent knows about the app and every project (agent/foundations.py)."""

import re
from pathlib import Path

from projectmodel.agent.chat import Agent
from projectmodel.agent.foundations import PAGES, SCREENS, foundations_text, page_about, projects_text
from projectmodel.db.store import Store

MAIN = Path(__file__).resolve().parents[1] / "src/projectmodel/app/main.py"


def test_every_page_in_the_app_is_described():
    titles = set(re.findall(r'st\.Page\([^)]*?title="([^"]+)"', MAIN.read_text(), re.S))
    assert titles <= {p for _, p, _ in PAGES}, titles - {p for _, p, _ in PAGES}


WEB = Path(__file__).resolve().parents[1] / "web/src"
PUBLISH = re.compile(r'usePublishScreen\(\{\s*page:\s*"([^"]+)"')
SKIP = {"Navigate", "Suspense", "Loading", "Shell", "ProjectLayout", "AuthGate", "ConsentAsk", "Page"}


def _route_files() -> dict[str, Path]:
    """Each component a route of the React app shows (web/src/main.tsx) -> the file it is defined in."""
    main = (WEB / "main.tsx").read_text()
    where = {n: p for p, n in re.findall(r'page\(\(\) => import\("\./([^"]+)"\), "(\w+)"\)', main)}
    where |= {n.strip(): p for ns, p in re.findall(r'import \{([^}]+)\} from "\./([^"]+)"', main) for n in ns.split(",")}
    alias = dict(re.findall(r'const (\w+) = page\(\(\) => import\("[^"]+"\), "(\w+)"\)', main))
    out = {}
    for name in set(re.findall(r'element: [^\n]*?<([A-Z]\w*)', main)) - SKIP:
        rel = where.get(name) or where.get(alias.get(name, ""))
        assert rel, f"route component {name}: no import found in main.tsx"
        out[name] = next(WEB.glob(rel + ".tsx"))
    return out


def test_every_react_page_tells_the_agent_what_it_is():
    """The "what is this" bug on /join (6 Dec 2026): the page published an id the agent had no description for. Every
    page a route shows publishes its screen, and every id it publishes is described in SCREENS -> PAGES."""
    files = _route_files()
    assert len(files) > 30
    silent = sorted(n for n, f in files.items() if "usePublishScreen(" not in f.read_text())
    assert not silent, f"route pages that never tell the agent where the person is: {silent}"
    ids = {i for f in WEB.rglob("*.tsx") for i in PUBLISH.findall(f.read_text())}
    assert {"join", "feedback", "settings", "admin", "docs", "review"} <= ids
    assert ids <= set(SCREENS), f"pages with no description for the agent: {sorted(ids - set(SCREENS))}"
    assert set(SCREENS.values()) <= {(a, p) for a, p, _ in PAGES}
    assert page_about("join").startswith("App › Come build with us:") and page_about("nope") is None


def test_the_packet_leads_with_the_page_and_keeps_a_stale_project_in_the_background():
    from projectmodel.agent.context import READS_MAX, ScreenState, chips_for, context_packet
    st = ScreenState(page="join", title="Come build with us", project="clinic/docs", project_label="Clinic",
                     reads="Come build with us\nTell us how you'd like to help" + "x" * 5000, project_on_screen=False)
    p = context_packet(chips_for(st), st, summary={"points": 0})
    assert "Come build with us" in p["page_about"] and p["page_reads"].startswith("Come build with us")
    assert len(p["page_reads"]) == READS_MAX
    assert "project" not in p and p["last_opened_project"]["name"] == "Clinic"
    st.project_on_screen = True
    p = context_packet(chips_for(st), st)
    assert p["project"]["name"] == "Clinic" and "last_opened_project" not in p


def test_the_agent_is_told_the_page_comes_first():
    from projectmodel.ai.prompts import load_prompt
    text = load_prompt("agent_chat").render()[0]
    assert "page_reads" in text and "last_opened_project" in text and "Never say you have no description" in text


def test_foundations_name_the_architecture_examples_and_status():
    t = foundations_text()
    for word in ("Knowledge graph", "Mapper", "Add a building", "MSU", "W11", "Vertex AI"):
        assert word in t
    assert "liberty" not in t.lower()  # held out: never shown


def test_projects_text_lists_the_store(tmp_path):
    store = Store(tmp_path / "kg.sqlite")
    assert "none mapped yet" in projects_text(store)


def test_the_agent_reads_the_app_context():
    class R:
        ready = True
    sys_prompt, _ = Agent(R(), app_context="APP-CONTEXT-MARK").system()
    assert "APP-CONTEXT-MARK" in sys_prompt and "need no citation" in sys_prompt
    assert "APP-CONTEXT-MARK" not in Agent(R()).system()[0]
