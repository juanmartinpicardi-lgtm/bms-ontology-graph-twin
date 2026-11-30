"""Output profiles: a contractor's own conventions for the files we generate.

A profile says, for every table an output writes (points, equipment, links, equipment_list, cost, systest, and any a
later package adds): which columns, in which order, under which names. And: how files are named, IP or SI units, the
date format, the logo and title block of a PDF, and the currency of a cost line.

Profiles live with the contractor's other conventions (conventions/README.md), one file per scope:

    conventions/outputs/neutral.yaml                        the default: every column, source units, ISO dates
    conventions/outputs/contractor/<name>.yaml              a contractor's conventions
    conventions/outputs/logos/<file>.png                    logos a profile names

A project uses the profile of the first contractor scope listed for it in conventions/projects.yaml that has a
profile file, else the neutral one. A person can pick another one on the Outputs page (state.settings).

    p = profile_for("troop-d/documents")
    p.columns("points", DEFAULT_COLUMNS)        # [(key, label)], the status column always kept
    p.unit("°F")                                # "°C" in an SI profile, unchanged in a source-units one
    p.name_for("alpha/names_paths", "points", "csv", now)
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

from ..conventions import CONV_DIR, _listed
from ..units import qudt

PROFILE_DIR = CONV_DIR / "outputs"
NEUTRAL = "neutral"
KEYS = {"scope", "name", "description", "units", "date_format", "file_name", "currency", "usd_rate", "rate_note",
        "title_block", "logo", "columns", "status_labels"}
UNIT_SYSTEMS = ("source", "IP", "SI")
STATUS_KEY = "status"
DEFAULT_STATUS_LABELS = {"proposed": "PROPOSED (not confirmed)", "confirmed": "Confirmed"}

# The label each system writes for a QUDT unit, and the unit of the other system it becomes.
LABEL = {"DEG_F": "°F", "DEG_C": "°C", "FT3-PER-MIN": "cfm", "L-PER-SEC": "L/s", "GAL_US-PER-MIN": "gpm",
         "IN_H2O": "in. w.c.", "PA": "Pa", "PSI": "psi", "KiloPA": "kPa", "FT-PER-MIN": "fpm", "M-PER-SEC": "m/s",
         "M3-PER-HR": "m³/h"}
TO_SI = {"DEG_F": "DEG_C", "FT3-PER-MIN": "L-PER-SEC", "GAL_US-PER-MIN": "L-PER-SEC", "IN_H2O": "PA",
         "PSI": "KiloPA", "FT-PER-MIN": "M-PER-SEC"}
TO_IP = {"DEG_C": "DEG_F", "L-PER-SEC": "FT3-PER-MIN", "PA": "IN_H2O", "KiloPA": "PSI", "M3-PER-HR": "FT3-PER-MIN",
         "M-PER-SEC": "FT-PER-MIN"}
# value conversions (a * x + b), for the numbers an output writes next to a unit
FACTOR = {("DEG_F", "DEG_C"): (5 / 9, -32 * 5 / 9), ("DEG_C", "DEG_F"): (9 / 5, 32),
          ("FT3-PER-MIN", "L-PER-SEC"): (0.471947, 0), ("L-PER-SEC", "FT3-PER-MIN"): (2.118880, 0),
          ("GAL_US-PER-MIN", "L-PER-SEC"): (0.0630902, 0), ("IN_H2O", "PA"): (249.0889, 0),
          ("PA", "IN_H2O"): (1 / 249.0889, 0), ("PSI", "KiloPA"): (6.894757, 0), ("KiloPA", "PSI"): (1 / 6.894757, 0),
          ("FT-PER-MIN", "M-PER-SEC"): (0.00508, 0), ("M-PER-SEC", "FT-PER-MIN"): (196.8504, 0),
          ("M3-PER-HR", "FT3-PER-MIN"): (0.588578, 0)}


class ProfileError(ValueError):
    pass


@dataclass
class OutputProfile:
    scope: str                          # "neutral", "contractor/ozark-valley-controls"
    name: str
    description: str = ""
    units: str = "source"               # source | IP | SI
    date_format: str = "%Y-%m-%d"
    file_name: str = "{site}_{output}_{date}"
    currency: str = "USD"
    usd_rate: float = 1.0               # 1 USD in the profile's currency, as the contractor states it
    rate_note: str = ""
    title_block: dict = field(default_factory=dict)
    logo: str = ""                      # a path under conventions/outputs/
    tables: dict = field(default_factory=dict)  # table -> [{key, label}]
    status_labels: dict = field(default_factory=lambda: dict(DEFAULT_STATUS_LABELS))
    path: str = ""

    # -- columns ------------------------------------------------------------------------------------------------
    def columns(self, table: str, default: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """(key, label) in the profile's order. A table the profile does not list keeps the default columns. The
        status column is always there: a profile can rename it, never drop it (nothing unconfirmed ships
        unmarked)."""
        spec = self.tables.get(table)
        if not spec:
            cols = list(default)
        else:
            known = dict(default)
            cols = [(c["key"], c.get("label") or known.get(c["key"], c["key"])) for c in spec]
        if STATUS_KEY in dict(default) and STATUS_KEY not in dict(cols):
            cols.append((STATUS_KEY, dict(default)[STATUS_KEY]))
        return cols

    def status(self, value: str | None) -> str:
        return self.status_labels.get(value or "", value or "")

    # -- units --------------------------------------------------------------------------------------------------
    def unit_id(self, text: str | None) -> tuple[str | None, str | None]:
        """(source QUDT id, the profile's QUDT id) for a unit text; None where the text names no known unit."""
        src = qudt(text)
        sid = src.removeprefix("unit:") if src else None
        if not sid or self.units == "source":
            return sid, sid
        return sid, (TO_SI if self.units == "SI" else TO_IP).get(sid, sid)

    def unit(self, text: str | None) -> str:
        """The unit text an output writes: the source's in a source-units profile, else the profile system's."""
        sid, tid = self.unit_id(text)
        if not sid or sid == tid:
            return (text or "").strip()
        return LABEL.get(tid, tid)

    def value(self, number: float | None, unit_text: str | None) -> float | None:
        """A number in the source's unit, in the profile's unit."""
        if number is None:
            return None
        sid, tid = self.unit_id(unit_text)
        if not sid or sid == tid or (sid, tid) not in FACTOR:
            return number
        a, b = FACTOR[(sid, tid)]
        return round(a * float(number) + b, 3)

    # -- dates, names, money ------------------------------------------------------------------------------------
    def date(self, when: datetime) -> str:
        return when.strftime(self.date_format)

    def name_for(self, project: str, output: str, ext: str, when: datetime, revision: int = 0) -> str:
        site, _, variant = project.partition("/")
        stem = self.file_name_template().format(project=project.replace("/", "_"), site=site, variant=variant,
                                                output=output, date=when.strftime(self._safe_date()),
                                                revision=revision)
        stem = re.sub(r"[^A-Za-z0-9._ -]+", "-", stem).strip(" -")
        return f"{stem}.{ext}"

    def file_name_template(self) -> str:
        return self.file_name or "{site}_{output}_{date}"

    def _safe_date(self) -> str:
        return self.date_format.replace("/", "-").replace(":", "-").replace(" ", "_")

    def money(self, usd: float) -> float:
        return round(usd * (self.usd_rate or 1.0), 4)

    def logo_path(self) -> Path | None:
        if not self.logo:
            return None
        p = (PROFILE_DIR / self.logo).resolve()
        return p if p.is_file() and PROFILE_DIR.resolve() in p.parents else None

    def digest(self) -> str:
        """Changes when anything that shapes a file changes: outputs built under another digest are stale."""
        d = {k: v for k, v in self.as_dict().items() if k not in ("path", "description")}
        return hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()[:12]

    def as_dict(self) -> dict:
        return {"scope": self.scope, "name": self.name, "description": self.description, "units": self.units,
                "date_format": self.date_format, "file_name": self.file_name_template(), "currency": self.currency,
                "usd_rate": self.usd_rate, "rate_note": self.rate_note, "title_block": self.title_block,
                "logo": self.logo, "has_logo": self.logo_path() is not None, "tables": self.tables,
                "status_labels": self.status_labels, "path": self.path}


def _path(scope: str, root: Path) -> Path:
    if scope != NEUTRAL and not re.fullmatch(r"(contractor|customer|designer|site)/[a-z0-9][a-z0-9-]*", scope):
        raise ProfileError(f"{scope!r}: a profile scope is 'neutral' or <contractor|customer|designer|site>/<name>")
    return Path(root) / f"{scope}.yaml"


def load_profile(scope: str = NEUTRAL, root: Path = PROFILE_DIR) -> OutputProfile:
    """One profile, checked. A problem raises ProfileError naming the file and the key."""
    path = _path(scope, root)
    if not path.exists():
        raise ProfileError(f"no output profile {scope!r} ({path.name} in conventions/outputs/)")
    d = yaml.safe_load(path.read_text()) or {}
    where = f"conventions/outputs/{scope}.yaml"
    problems = [f"{where}: unknown key {k!r}" for k in sorted(set(d) - KEYS)]
    if d.get("scope") != scope:
        problems.append(f"{where}: scope: must be {scope!r}, found {d.get('scope')!r}")
    if d.get("units", "source") not in UNIT_SYSTEMS:
        problems.append(f"{where}: units: must be one of {', '.join(UNIT_SYSTEMS)}")
    try:
        datetime(2026, 11, 30).strftime(str(d.get("date_format", "%Y-%m-%d")))
    except ValueError as e:
        problems.append(f"{where}: date_format: {e}")
    tables = d.get("columns") or {}
    if not isinstance(tables, dict):
        problems.append(f"{where}: columns: must map a table to a list of columns")
        tables = {}
    for t, cols in tables.items():
        if not isinstance(cols, list) or not all(isinstance(c, dict) and c.get("key") for c in cols):
            problems.append(f"{where}: columns.{t}: must be a list of {{key, label}}")
    try:
        str(d.get("file_name") or "{site}").format(project="p", site="s", variant="v", output="o", date="d",
                                                   revision=1)
    except (KeyError, IndexError, ValueError) as e:
        problems.append(f"{where}: file_name: unknown placeholder {e} (project, site, variant, output, date, "
                        f"revision)")
    if problems:
        raise ProfileError("; ".join(problems))
    labels = dict(DEFAULT_STATUS_LABELS) | {str(k): str(v) for k, v in (d.get("status_labels") or {}).items()}
    return OutputProfile(scope=scope, name=str(d.get("name") or scope), description=str(d.get("description") or ""),
                         units=str(d.get("units") or "source"), date_format=str(d.get("date_format") or "%Y-%m-%d"),
                         file_name=str(d.get("file_name") or ""), currency=str(d.get("currency") or "USD"),
                         usd_rate=float(d.get("usd_rate") or 1.0), rate_note=str(d.get("rate_note") or ""),
                         title_block=dict(d.get("title_block") or {}), logo=str(d.get("logo") or ""),
                         tables={str(k): list(v) for k, v in tables.items()}, status_labels=labels,
                         path=where)


def list_profiles(root: Path = PROFILE_DIR) -> list[OutputProfile]:
    """Every profile on disk: the neutral one first."""
    out = []
    for p in sorted(Path(root).rglob("*.yaml")):
        scope = str(p.relative_to(root).with_suffix(""))
        try:
            out.append(load_profile(scope, root))
        except ProfileError:
            continue
    return sorted(out, key=lambda x: (x.scope != NEUTRAL, x.name.lower()))


def default_scope(project: str, root: Path = PROFILE_DIR) -> str:
    """The project's own profile: its first contractor (then customer) scope with a profile file, else neutral."""
    scopes = _listed(project, CONV_DIR)
    for kind in ("contractor", "customer"):
        for s in scopes:
            if s.startswith(kind + "/") and (Path(root) / f"{s}.yaml").exists():
                return s
    return NEUTRAL


def profile_for(project: str, chosen: str | None = None, root: Path = PROFILE_DIR) -> OutputProfile:
    return load_profile(chosen or default_scope(project, root), root)
