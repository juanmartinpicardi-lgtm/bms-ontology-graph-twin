"""What a builder gets: the store, the project, the knowledge model, the contractor profile and the build time, plus
`tables()`, which writes CSV, Excel and PDF in the profile's format with every unconfirmed row marked."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..db.store import Store
from ..knowledge_model import KnowledgeModel
from .profile import OutputProfile
from .registry import OutFile
from .writers import Sheet, csv_bytes, pdf_bytes, xlsx_bytes

MEDIA = {"csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pdf": "application/pdf", "json": "application/json", "ttl": "text/turtle", "html": "text/html",
         "svg": "image/svg+xml", "zip": "application/zip", "bog": "application/octet-stream"}
FORMAT = {"csv": "CSV", "xlsx": "Excel", "pdf": "PDF", "json": "JSON", "ttl": "Turtle", "html": "HTML", "svg": "SVG"}


@dataclass
class BuildContext:
    store: Store
    project: str
    km: KnowledgeModel
    profile: OutputProfile
    revision: int = 0
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    title: str = ""  # the output's title, for PDF headers

    @property
    def site(self) -> str:
        return self.project.split("/")[0]

    def file(self, name: str, data: bytes | str, label: str = "") -> OutFile:
        ext = name.rsplit(".", 1)[-1]
        if isinstance(data, str):
            data = data.encode("utf-8")
        return OutFile(name, data, MEDIA.get(ext, "application/octet-stream"), label or FORMAT.get(ext, ext))

    def sheet(self, key: str, title: str, default_columns: list[tuple[str, str]], rows: list[dict]) -> Sheet:
        """A table in the profile's columns. Rows are raw facts; rejected ones are left out here."""
        return Sheet(key, title, self.profile.columns(key, default_columns),
                     [r for r in rows if r.get("status") != "rejected"])

    def tables(self, stem: str, sheets: list[Sheet], formats=("csv", "xlsx", "pdf"),
               about: list[tuple[str, str]] | None = None) -> list[OutFile]:
        """CSV per sheet, one workbook, one PDF, as the formats ask."""
        out = []
        if "csv" in formats:
            for s in sheets:
                name = s.key if len(sheets) > 1 else stem
                out.append(self.file(f"{name}.csv", csv_bytes(s, self.profile), f"{s.title} (CSV)"))
        meta = [("Output", self.title or stem), ("Project", self.project), ("Built", self.profile.date(self.now)),
                ("Graph revision", str(self.revision)), ("Profile", self.profile.name),
                ("Units", {"source": "as the source wrote them", "IP": "IP (inch-pound)",
                           "SI": "SI (metric)"}[self.profile.units])]
        if "xlsx" in formats:
            out.append(self.file(f"{stem}.xlsx", xlsx_bytes(sheets, self.profile, meta + list(about or [])),
                                 "Excel workbook"))
        if "pdf" in formats:
            out.append(self.file(f"{stem}.pdf", pdf_bytes(sheets, self.profile, title=self.title or stem,
                                                          project=self.project, built=self.profile.date(self.now),
                                                          revision=self.revision), "PDF"))
        return out
