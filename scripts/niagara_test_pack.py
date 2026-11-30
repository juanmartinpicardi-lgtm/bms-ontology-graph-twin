"""Build the colleague's Niagara test pack (D8, plan-delivery §6.7) into reports/niagara/test-pack/.

    uv run python scripts/niagara_test_pack.py

Troop D's point schedule and I/O plan are built offline (rules and the saved model answers, no new model call). Its
sequences for step 3 are read from the test package with the setup's rules (no model).
"""
import tempfile
from pathlib import Path

from projectmodel.db import blobs
from projectmodel.iolist import project
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.niagara import testpack
from projectmodel.niagara.wiresheet import site_from_package


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        old = blobs.get_blobs
        blobs.get_blobs = lambda: blobs.LocalBlobs(Path(tmp))
        try:
            doc = project.build("troop_d/documents", use_ai=False)
        finally:
            blobs.get_blobs = old
    site = site_from_package(testpack.ROOT / "test_packages/troop_d")
    s = testpack.build(doc, load_knowledge_model(), logic_site=site)
    print(f"station: {s['points']} points, {s['equipment']} folders, {s['devices']} devices, {s['tags']} tags, "
          f"checks ok: {s['checks_ok']}; {s['left_out']} proposed points left out")
    for name, w in s["writeback"].items():
        print(f"write-back {name}: {w['tags']} tags on {w['points']} points, {w['skipped']} skipped")
    for x in s["searches"]:
        print(f"search {x['neql']}: {x['expected']}")
    for name, t in s["steps34"].items():
        lg, gx = t["logic"], t["graphics"]
        print(f"steps 3-4 {name}: {lg['blocks']} blocks, {lg['links']} links, {lg['units']} units "
              f"(checks ok: {lg['checks_ok']}); {gx['units']} graphics, {gx['points']} ords "
              f"(checks ok: {gx['checks_ok']})")
    print(f"pack: {testpack.OUT}")


if __name__ == "__main__":
    main()
