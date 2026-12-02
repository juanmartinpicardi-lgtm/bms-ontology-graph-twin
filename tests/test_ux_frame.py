"""UX review batch 2 (docs/ux-review.md): the project's tabs in groups (K2), pages that can't work on a building say
why instead of failing (F3), the knowledge model loaded once per process (S5), and the twin's ground painted without
freezing the page (S4)."""
import re
from pathlib import Path

from projectmodel.api.changes import CHANGES_WHY
from projectmodel.api.graph import page_limits
from projectmodel.knowledge_model import shared_knowledge_model

ROOT = Path(__file__).resolve().parents[1]


def test_a_building_mapped_from_names_says_why_it_has_no_point_schedule_or_changes():
    limits = page_limits("alpha/names_paths")
    assert set(limits) == {"points", "changes"}
    assert "documents" in limits["points"] and limits["changes"] == CHANGES_WHY
    assert not any(w in " ".join(limits.values()) for w in ("intake", "test package", "Error"))  # plain words


def test_every_project_page_sits_in_exactly_one_group():
    nav = (ROOT / "web/src/nav.ts").read_text()
    pages_block = nav[nav.index("export const PROJECT_PAGES"):nav.index("export type PageGroup")]
    pages = re.findall(r'\{ key: "([\w-]+)"', pages_block)
    groups_block = nav[nav.index("export const PROJECT_GROUPS"):nav.index("export const groupOf")]
    grouped = [k for g in re.findall(r"pages: \[([^\]]+)\]", groups_block) for k in re.findall(r'"([\w-]+)"', g)]
    assert sorted(grouped) == sorted(pages) and len(grouped) == len(set(grouped))
    assert len(re.findall(r'\{ id: "', groups_block)) == 5
    # the groups list the pages in the order of PROJECT_PAGES, so the palette and the tabs agree
    assert grouped == pages


def test_the_knowledge_model_is_loaded_once_per_process():
    assert shared_knowledge_model() is shared_knowledge_model()


def test_the_twins_ground_is_painted_from_one_tile_not_speck_by_speck():
    site = (ROOT / "src/projectmodel/app/digital_twin/site.js").read_text()
    assert "createPattern(noiseTile()" in site and "260000" not in site
    viewer = (ROOT / "src/projectmodel/app/digital_twin/viewer.js").read_text()
    assert "compileAsync(scene, camera)" in viewer
    assert "controls.enableZoom = false" in viewer  # the wheel scrolls the page until the view is clicked (F16)
