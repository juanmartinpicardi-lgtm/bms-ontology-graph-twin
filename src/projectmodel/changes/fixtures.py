"""Revised Troop D documents, made by copying a test package file and changing one thing in it, the way an engineer's
revision does. The tests and the page's "Try a test revision" menu use them; nothing here is read by the pipeline.

    unit_added        2_equipment_schedules.pdf with one more VAV row (VAVE20, a copy of VAVE19) under the VAV schedule
    unit_removed      2_equipment_schedules.pdf without the VAVE19 row
    setpoint_changed  3_sequences.pdf with the chilled water leaving temperature 42 → 44 °F in section B's first sentence
    point_renamed     5_bms_export.csv with one VAV discharge air sensor renamed (DA-T → DISCH-T), same BACnet object
    unchanged         2_equipment_schedules.pdf, byte for byte

PDFs are edited with pdfium's page objects: a row's text objects are removed, or new text objects are written at the
row's baseline (Helvetica, the same size); the rest of the page is untouched. The output is deterministic.
"""
from __future__ import annotations

import csv
import ctypes
import io
from dataclasses import dataclass
from pathlib import Path

from ..intake.steps import TEST_PACKAGE


@dataclass(frozen=True)
class Fixture:
    id: str
    step: str
    file: str            # the test package file it revises (and the name it is uploaded under)
    title: str
    what: str


FIXTURES = {f.id: f for f in [
    Fixture("unit_added", "schedules", "2_equipment_schedules.pdf", "One unit added",
            "M-401 with a new VAV box VAVE20 (a copy of VAVE19) at the end of the VAV schedule."),
    Fixture("unit_removed", "schedules", "2_equipment_schedules.pdf", "One unit removed",
            "M-401 without the VAVE19 row."),
    Fixture("setpoint_changed", "sequences", "3_sequences.pdf", "A setpoint changed",
            "M-304: the chilled water leaving temperature in section B goes from 42 °F to 44 °F (first sentence)."),
    Fixture("point_renamed", "bms", "5_bms_export.csv", "A point renamed",
            "The BMS export with one VAV discharge air sensor renamed DA-T → DISCH-T (same BACnet object)."),
    Fixture("unchanged", "schedules", "2_equipment_schedules.pdf", "No change",
            "M-401 exactly as it was."),
]}
ADDED_TAG, REMOVED_TAG, COPY_OF = "VAVE20", "VAVE19", "VAVE19"
SETPOINT_OLD = "leaving water temperature of 42 degrees (adj)."
SETPOINT_NEW = "leaving water temperature of 44 degrees (adj)."
RENAME_FROM, RENAME_TO = "DA-T", "DISCH-T"
ROW_PITCH = 11.0  # points between two rows of the VAV schedule


def make(fixture_id: str, package: Path = TEST_PACKAGE) -> tuple[str, bytes]:
    """(file name, bytes) of a revised document."""
    fx = FIXTURES[fixture_id]
    src = package / fx.file
    if fixture_id == "unchanged":
        return fx.file, src.read_bytes()
    if fixture_id == "unit_added":
        return fx.file, _add_row(src, COPY_OF, ADDED_TAG)
    if fixture_id == "unit_removed":
        return fx.file, _remove_row(src, REMOVED_TAG)
    if fixture_id == "setpoint_changed":
        return fx.file, _replace_line(src, SETPOINT_OLD, SETPOINT_NEW)
    if fixture_id == "point_renamed":
        return fx.file, _rename_bms(src)
    raise KeyError(fixture_id)


def matches_package(step: str, sha256: str, package: Path = TEST_PACKAGE) -> bool:
    """The step's file is the test package's own: the test revisions fit it."""
    import hashlib
    f = next((x for x in FIXTURES.values() if x.step == step), None)
    return bool(f) and (package / f.file).is_file() and \
        hashlib.sha256((package / f.file).read_bytes()).hexdigest() == sha256


# ---------------------------------------------------------------------------------------------------- PDF editing

def _text(obj, textpage) -> str:
    import pypdfium2.raw as raw
    n = raw.FPDFTextObj_GetText(obj.raw, textpage.raw, None, 0)
    buf = (ctypes.c_ushort * (n // 2 + 1))()
    raw.FPDFTextObj_GetText(obj.raw, textpage.raw, buf, n)
    return bytes(buf)[:n].decode("utf-16-le").rstrip("\x00")


def _objects(page) -> list[tuple[object, str]]:
    import pypdfium2.raw as raw
    tp = page.get_textpage()
    return [(o, _text(o, tp)) for o in page.get_objects(max_depth=1) if o.type == raw.FPDF_PAGEOBJ_TEXT]


def _row_objects(page, tag: str) -> list:
    """The text objects of the schedule row that starts with `tag` (a row is one or two objects on one baseline)."""
    objs = _objects(page)
    head = next((o for o, t in objs if t.split(" ", 1)[0] == tag), None)
    if head is None:
        raise ValueError(f"no row {tag} on the page")
    y = head.get_matrix().f
    return [o for o, _ in objs if abs(o.get_matrix().f - y) < 0.5 and o.get_matrix().e >= head.get_matrix().e - 1]


def _put_text(pdf, page, text: str, x: float, y: float, size: float) -> None:
    """A new text object in Helvetica at baseline (x, y), PDF coordinates."""
    import pypdfium2.raw as raw
    obj = raw.FPDFPageObj_NewTextObj(pdf.raw, b"Helvetica", ctypes.c_float(size))
    wide = (text + "\x00").encode("utf-16-le")
    buf = (ctypes.c_ushort * (len(wide) // 2)).from_buffer_copy(wide)
    raw.FPDFText_SetText(obj, buf)
    raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, y)
    raw.FPDFPage_InsertObject(page.raw, obj)


def _remove(page, objs) -> None:
    import pypdfium2.raw as raw
    for o in objs:
        page.remove_obj(o) if hasattr(page, "remove_obj") else raw.FPDFPage_RemoveObject(page.raw, o.raw)


def _save(pdf) -> bytes:
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()


def _words_of(path: Path, page: int, tag: str):
    from ..intake import pdfdoc
    ws = pdfdoc.words(path, page)
    head = next(w for w in ws if w.text == tag)
    return [w for w in ws if abs(w.top - head.top) < 1 and w.x0 >= head.x0 - 1]


def _page_of(pdf, tag: str) -> int:
    for i in range(len(pdf)):
        if any(t.split(" ", 1)[0] == tag for _, t in _objects(pdf[i])):
            return i
    raise ValueError(f"no row {tag} in the document")


def _add_row(src: Path, copy_of: str, tag: str) -> bytes:
    """A copy of row `copy_of` one row below it, with the tag `tag`: each word at the column the old row has it."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(src)
    i = _page_of(pdf, copy_of)
    page = pdf[i]
    head = _row_objects(page, copy_of)[0]
    size = head.get_font_size() * head.get_matrix().d
    base = head.get_matrix().f - ROW_PITCH
    for w in _words_of(src, i, copy_of):
        _put_text(pdf, page, tag if w.text == copy_of else w.text, w.x0, base, size)
    page.gen_content()
    return _save(pdf)


def _remove_row(src: Path, tag: str) -> bytes:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(src)
    page = pdf[_page_of(pdf, tag)]
    _remove(page, _row_objects(page, tag))
    page.gen_content()
    return _save(pdf)


def _replace_line(src: Path, old: str, new: str) -> bytes:
    """The one text object whose text is `old` becomes `new`, at the same place and size."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(src)
    for i in range(len(pdf)):
        page = pdf[i]
        hits = [o for o, t in _objects(page) if t.strip() == old.strip()]
        if hits:
            o = hits[0]
            m = o.get_matrix()
            size = o.get_font_size() * m.d
            _remove(page, [o])
            _put_text(pdf, page, new, m.e, m.f, size)
            page.gen_content()
            return _save(pdf)
    raise ValueError(f"no line {old!r} in {src.name}")


# ---------------------------------------------------------------------------------------------------- BMS export

def _rename_bms(src: Path) -> bytes:
    """The first VAV box's discharge air sensor gets another name and reference; its BACnet object stays."""
    text = src.read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    head = rows[0]
    ref, name, dev = head.index("Item Reference"), head.index("Name"), head.index("Device")
    for r in rows[1:]:
        if r[name] == RENAME_FROM and r[dev].upper().startswith("VAV"):
            r[ref] = r[ref][: -len(RENAME_FROM)] + RENAME_TO
            r[name] = RENAME_TO
            break
    else:
        raise ValueError(f"no VAV object named {RENAME_FROM}")
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode("utf-8")


def renamed_object(package: Path = TEST_PACKAGE) -> tuple[str, str]:
    """(old reference, new reference) of the object point_renamed renames."""
    rows = list(csv.DictReader(io.StringIO((package / FIXTURES["point_renamed"].file).read_text(encoding="utf-8-sig"))))
    r = next(r for r in rows if r["Name"] == RENAME_FROM and r["Device"].upper().startswith("VAV"))
    return r["Item Reference"], r["Item Reference"][: -len(RENAME_FROM)] + RENAME_TO
