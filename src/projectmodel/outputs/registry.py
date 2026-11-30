"""The outputs registry: every file a contractor ships or a tool imports, as one entry with a builder.

An output is regenerated from the graph, never edited by hand. Each entry says which parts of the graph it reads
(`depends`), so a change to those parts marks it stale (state.py), and its builder returns the files plus how many of
the facts in them are still unconfirmed.

How a package adds its output (D3, D8 and later ones): write a builder in your own package, register it, and add your
module to MODULES below so the hub imports it.

    from projectmodel.outputs import Built, Output, register

    def build(ctx):                     # ctx: BuildContext (store, project, km, profile, now)
        rows = [...]                    # dicts, each with a "status" (proposed | confirmed)
        files = ctx.tables("point_schedule", [("point_schedule", "Point schedule", COLUMNS, rows)],
                           formats=("csv", "xlsx", "pdf"))   # the contractor profile names, orders and converts
        return Built(files, unconfirmed=sum(r["status"] == "proposed" for r in rows), total=len(rows))

    register(Output(id="point_schedule", title="Point schedule", package="D3", group="Estimate and I/O",
                    description="Every point each unit needs, with its I/O type.", formats=("csv", "xlsx", "pdf"),
                    depends=("nodes:point", "nodes:equipment", "edges", "table:point_schedule"), build=build))

Rules every builder keeps (plan-delivery §2.3: nothing unconfirmed ships unmarked):
    - a row or fact that is not confirmed is marked inside the file itself: a status column (ctx.tables keeps one even
      when a profile leaves it out), a shaded row, a note in a drawing, pm:status in Turtle;
    - `unconfirmed` counts those facts; the page shows it and links to Review;
    - rejected facts never appear.

A planned output (D3, D8 until they register) shows as a "not built yet" card from PLANNED.
"""
from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .context import BuildContext

# The modules that register outputs, imported once by `outputs()`. A new package adds its module here.
MODULES = ["projectmodel.outputs.builtin", "projectmodel.iolist.d12",   # D3: point schedule, I/O plan, order
           "projectmodel.changes.d12",                                  # D9: the change list
           "projectmodel.niagara.d12"]                                  # D8: Niagara package

# Facets a builder can depend on (state.fingerprint computes each one):
#   nodes:<kind>   the project's nodes of a kind (point, equipment, location, controller, network)
#   edges          every edge of the project;  edges:<rel> one relation
#   table:<name>   any table with a project column (library_choices, a package's own table)
#   llm_calls      the model calls logged for the building (cost)
#   intake         the guided setup's saved state for the building (sequences, schedules)
FACET_LABELS = {"nodes:point": "points", "nodes:equipment": "equipment", "nodes:location": "locations",
                "nodes:controller": "controllers", "nodes:network": "networks", "edges": "links",
                "llm_calls": "model calls", "intake": "the guided setup", "table:library_choices": "make and model",
                "table:change_revisions": "revisions", "table:change_items": "revision decisions"}


@dataclass
class OutFile:
    name: str            # file name without the profile's naming: "points.csv"; the hub names it for download
    data: bytes
    media: str = "application/octet-stream"
    label: str = ""      # what a person sees on the card: "Points (CSV)"


@dataclass
class Built:
    files: list[OutFile]
    unconfirmed: int = 0  # facts in the files that are still proposed
    total: int = 0        # facts in the files
    notes: list[str] = field(default_factory=list)
    # optional: the node ids the files rest on, when only a build can tell (the system test); the card then counts
    # how many of them are still proposed, live
    fact_ids: list[str] = field(default_factory=list)


@dataclass
class Output:
    id: str
    title: str
    package: str                       # the work package that owns it: D1, D2, D3...
    group: str                         # a heading on the page
    description: str
    formats: tuple[str, ...]
    depends: tuple[str, ...]
    build: Callable[["BuildContext"], Built]
    # None when the project can have this output, else why not ("no sequences of operation in this building")
    available: Callable[["BuildContext"], str | None] = lambda ctx: None
    profile_aware: bool = True         # the contractor profile changes it (column names, units, dates...)
    # (unconfirmed, total) of the facts it would ship, live and cheap, counted as the builder counts them; None
    # from it: "known once built". Left out: the facts of its `depends` (nodes and edges not rejected).
    readiness: Callable[["BuildContext"], tuple[int, int] | None] | None = None
    order: int = 100


@dataclass
class Planned:
    package: str
    title: str
    group: str
    description: str
    formats: tuple[str, ...]
    wave: str


PLANNED = [
    Planned("D3", "Point schedule, I/O plan and controllers to order", "Estimate and I/O",
            "Every point each unit needs, packed into controllers, with the controllers and modules to order.",
            ("csv", "xlsx", "pdf"), "being built now (wave 5)"),
    Planned("D8", "Niagara package", "Tool imports",
            "Tags and hierarchy for an existing station, then a new station skeleton (.bog).",
            ("csv", "bog"), "wave 6"),
]

_REGISTRY: dict[str, Output] = {}
_loaded = False


def register(output: Output) -> Output:
    """Add an output (or replace the one with the same id). Returns it."""
    if not output.id or "/" in output.id:
        raise ValueError(f"bad output id {output.id!r}")
    _REGISTRY[output.id] = output
    return output


def unregister(output_id: str) -> None:
    _REGISTRY.pop(output_id, None)


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    for m in MODULES:
        importlib.import_module(m)


def outputs() -> list[Output]:
    """Every registered output, in page order."""
    _load()
    return sorted(_REGISTRY.values(), key=lambda o: (o.order, o.title))


def get(output_id: str) -> Output:
    _load()
    try:
        return _REGISTRY[output_id]
    except KeyError:
        raise KeyError(f"no output {output_id!r}") from None


def planned() -> list[Planned]:
    """The planned outputs whose package has registered nothing yet."""
    have = {o.package for o in outputs()}
    return [p for p in PLANNED if p.package not in have]
