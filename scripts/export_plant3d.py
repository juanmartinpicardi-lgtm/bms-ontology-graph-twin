"""Write the plant view page: reports/equipment3d/<project>_plant[_<system>].html (docs/spec-plant-view.md).

Usage:
  .venv/bin/python scripts/export_plant3d.py troop-d/documents            Troop D, built from its test package
  .venv/bin/python scripts/export_plant3d.py alpha/names_paths --db data/kg.sqlite [--system "eq:…"]
The page embeds the data; it loads three.js from jsdelivr, so it needs a network connection.
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.db.store import Store  # noqa: E402
from projectmodel.knowledge_model import load_knowledge_model  # noqa: E402
from projectmodel.plant_view import pin_coverage, plant_payload, write_html  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--db", help="store to read; troop-d/documents is built in memory when this is not given")
    ap.add_argument("--system", help="plant system node id (default: the chilled water plant, else the first)")
    ap.add_argument("--theme", choices=["light", "dark"])
    args = ap.parse_args()
    if args.db:
        store, project = Store(args.db), args.project
    elif args.project == "troop-d/documents":
        from projectmodel.export.run import troop_d_store
        store, project = troop_d_store()
    else:
        sys.exit("give --db for projects other than troop-d/documents")
    payload = plant_payload(store, project, load_knowledge_model(), system=args.system)
    suffix = f"_{re.sub(r'[^A-Za-z0-9]+', '-', args.system.removeprefix('eq:')).strip('-')}" if args.system else ""
    out = write_html(payload, ROOT / f"reports/equipment3d/{project.replace('/', '_')}_plant{suffix}.html", args.theme)
    cov = pin_coverage(payload)
    pinned, total = sum(a for a, _ in cov.values()), sum(b for _, b in cov.values())
    print(f"{payload['system']['label']}: {len(payload['units'])} units, "
          f"{sum(a['count'] for a in payload['air'])} terminals, {pinned}/{total} points pinned")
    print(out)


if __name__ == "__main__":
    main()
