"""The Outputs hub (D12): every file a contractor ships or a tool imports, rebuilt from the graph, in the
contractor's own format, with what is still unconfirmed marked inside each file.

    registry.py   the outputs and how a package adds one (D3, D8: one `register(Output(...))` each)
    state.py      build, staleness (what changed since the last build), readiness (what is still proposed)
    profile.py    the contractor's output profile: columns, file names, IP or SI, dates, title block, currency
    writers.py    CSV, Excel and PDF tables with unconfirmed rows marked
    builtin.py    the outputs on main: data tables, equipment list (D2), Brick + SHACL, system test (D6),
                  graphics and plant view (D7), model cost (D1)

Generated files are outputs, not write-back (CLAUDE.md §8): nothing here writes to a source tool.
"""
from .context import BuildContext
from .profile import OutputProfile, ProfileError, list_profiles, load_profile, profile_for
from .registry import Built, OutFile, Output, Planned, get, outputs, planned, register, unregister
from .state import OutputUnavailable, build, cards, download, rebuild_stale, save_settings, settings

__all__ = ["BuildContext", "Built", "OutFile", "Output", "OutputProfile", "OutputUnavailable", "Planned",
           "ProfileError", "build", "cards", "download", "get", "list_profiles", "load_profile", "outputs",
           "planned", "profile_for", "rebuild_stale", "register", "save_settings", "settings", "unregister"]
