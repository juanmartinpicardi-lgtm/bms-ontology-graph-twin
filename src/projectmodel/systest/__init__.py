"""System test: turn a building's sequences of operation into a pre-commissioning test, run it on a simulation of
each system, and report every step as expected (the cited sequence text, or the default that fills its silence)
against observed (the simulation), pass or fail. Results are always simulated.

    from projectmodel import systest
    site = systest.site_of(intake)                     # or building.from_building(b)
    result = systest.run(site, system="ahu")           # one scenario, one system or everything
    systest.report.write_all(result, "reports/systest", "troop_d")

The scenarios are data in knowledge_model/tests/ (one file per system type: see its README). A project can add its
own from a sentence with systest.author.add_scenario (the model proposes the steps; the schema check rejects what is
malformed).
"""
from . import building, engine, library, logic, models, report  # noqa: F401
from .building import Site, edit_sequence, from_building, from_intake
from .engine import LABEL, run, run_scenario
from .library import check_scenario, load_system, systems

site_of = from_intake

__all__ = ["LABEL", "Site", "building", "check_scenario", "edit_sequence", "engine", "from_building", "from_intake",
           "library", "load_system", "logic", "models", "report", "run", "run_scenario", "site_of", "systems"]
