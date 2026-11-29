"""Run the system test (simulated) on a building and write its reports.

    uv run python scripts/systest.py                          Troop D, everything, from its test package
    uv run python scripts/systest.py --intake troop-d         a guided setup already in data/intake/
    uv run python scripts/systest.py --system chw_plant
    uv run python scripts/systest.py --scenario ahu.freeze --unit AHU01
    uv run python scripts/systest.py --edit chw_plant "above 140 gpm" "above 190 gpm"     a sequence written differently
    uv run python scripts/systest.py --override freeze_stops_supply_fan=false             a programmed-logic error

Reports go to reports/systest/<name>.json, .csv and .pdf. Results are always simulated: nothing reads or writes a real
controller. The held-out set (liberty_boe) is refused: it is for headline counts only (scripts/run_real_sets.py).
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel import systest  # noqa: E402
from projectmodel.intake import steps  # noqa: E402
from projectmodel.intake.state import Intake  # noqa: E402

HELD_OUT = ("liberty_boe", "liberty-boe")


def troop_d(root: Path) -> Intake:
    """Troop D built from its test package into a scratch folder (about 15 s, no model calls needed)."""
    log = []
    it = Intake.create("Troop D", root=root, test=True)
    for s in steps.STEPS[:-1]:
        f = steps.TEST_PACKAGE / s.test_file
        it.add_file(s.id, f.name, f.read_bytes())
        steps.run(it, s.id, log.append)
    return it


def value(s: str):
    low = s.lower()
    if low in ("true", "on", "yes"):
        return True
    if low in ("false", "off", "no"):
        return False
    return float(s)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--intake", help="slug of a guided setup in data/intake/ (default: Troop D from its test package)")
    ap.add_argument("--system")
    ap.add_argument("--scenario")
    ap.add_argument("--unit")
    ap.add_argument("--override", action="append", default=[], metavar="NAME=VALUE",
                    help="a programmed-logic error to test (changes the simulation, not the expected values)")
    ap.add_argument("--edit", nargs=3, metavar=("SYSTEM", "OLD", "NEW"), help="replace a phrase in a sequence")
    ap.add_argument("--project-scenarios", action="store_true", help="add the project's own scenarios")
    ap.add_argument("--out", default=str(ROOT / "reports/systest"))
    ap.add_argument("--name", help="report file name (default: the building's)")
    a = ap.parse_args(argv)

    if a.intake and any(h in a.intake.lower() for h in HELD_OUT):
        print("liberty_boe is held out: run scripts/run_real_sets.py for its headline counts.", file=sys.stderr)
        return 2
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        it = Intake(a.intake) if a.intake else troop_d(Path(tmp))
        site = systest.site_of(it)
        name = a.name or (a.intake or "troop_d").replace("-", "_")
    if a.edit:
        site = systest.edit_sequence(site, *a.edit)
    overrides = {k: value(v) for k, v in (o.split("=", 1) for o in a.override)} or None
    lib = systest.library.with_project(site.project) if a.project_scenarios else None
    res = systest.run(site, system=a.system, scenario=a.scenario, unit=a.unit, overrides=overrides,
                      library_systems=lib)
    paths = systest.report.write_all(res, a.out, name)
    s = res["summary"]
    print(f"{res['label']}\n{site.name}: {s['scenarios']} runs, {s['pass']} pass, {s['fail']} fail, "
          f"{s['not_applicable']} not for their unit; {s['steps_pass']}/{s['steps']} steps pass, "
          f"{s['cited_steps']}/{s['steps']} cited ({time.time() - t0:.1f} s)")
    for sysname, b in s["by_system"].items():
        print(f"  {sysname:10} {b['scenarios']:2} scenarios, {b['runs']:3} runs: {b['pass']} pass, {b['fail']} fail, "
              f"{b['not_applicable']} n/a")
    for r in res["runs"]:
        for st in r["steps"]:
            if st["status"] == "fail":
                print(f"  FAIL {r['unit']} {r['scenario']}/{st['step']}: {st['expected']} -> {st['observed']}")
    for k, p in paths.items():
        print(f"  {k}: {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return 0 if s["fail"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
