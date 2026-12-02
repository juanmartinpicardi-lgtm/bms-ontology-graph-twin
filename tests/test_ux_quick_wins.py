"""UX review batch 1 (docs/ux-review.md): compression and caching on the wire (S1, S2), the theme of an embedded view
set before its first paint (K8), names read off drawings in normal case and counts with the right plural (C7)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from projectmodel.api.main import IMMUTABLE, CachedFiles, create_app
from projectmodel.fonts import THEME_JS, with_fonts
from projectmodel.wording import plural, proper


def test_answers_over_a_kilobyte_are_gzipped_and_small_ones_are_not(tmp_path):
    app = create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False)

    @app.get("/api/big")
    def big() -> dict:
        return {"rows": [{"id": i, "label": f"point {i}"} for i in range(2000)]}

    with TestClient(app) as c:
        r = c.get("/api/big", headers={"Accept-Encoding": "gzip"})
        assert r.headers.get("content-encoding") == "gzip" and len(r.json()["rows"]) == 2000
        small = c.get("/api/health", headers={"Accept-Encoding": "gzip"})
        assert "content-encoding" not in small.headers


def test_hashed_assets_are_kept_a_year_by_the_browser(tmp_path):
    (tmp_path / "index-abc123.js").write_text("console.log(1)")
    app = FastAPI()
    app.mount("/assets", CachedFiles(directory=tmp_path, cache=IMMUTABLE), name="assets")
    r = TestClient(app).get("/assets/index-abc123.js")
    assert r.status_code == 200 and r.headers["cache-control"] == IMMUTABLE
    assert "immutable" in IMMUTABLE and "max-age=31536000" in IMMUTABLE
    assert TestClient(app).get("/assets/nope.js").status_code == 404


def test_every_view_reads_its_theme_from_the_address_before_it_paints():
    html = with_fonts("<html><head><!--__FONTS__--></head><body></body></html>", inline=False)
    assert THEME_JS in html and html.index(THEME_JS) < html.index("</head>")


def test_names_in_capitals_get_normal_case_and_keep_their_acronyms():
    assert proper("DNA EXTRACTION ROOM") == "DNA Extraction Room"
    assert proper("HVAC/IT CLOSET") == "HVAC/IT Closet"
    assert proper("STORAGE OF FILES") == "Storage of Files"
    assert proper("MECH ROOM 2B") == "Mech Room 2B"
    assert proper("Lab office") == "Lab office"  # written with care: left alone
    assert plural(1, "room") == "1 room" and plural(3, "device") == "3 devices" and plural(0, "entry", "entries") == "0 entries"
