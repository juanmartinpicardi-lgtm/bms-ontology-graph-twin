"""Files a person attaches to a conversation with the agent: kept with the chat, read in full, used for the chat only.

    meta = accept(chat_id, "M-103.pdf", data)        check type and size, store it, say what it is
    blocks(chat_id, meta)                            what the model gets for it
    expand(messages, chat_id)                        a conversation's history with every attachment put back in
    read_attachment(chat_id, file, pages="41-60")    more of a large file, for the agent's tool

What the model gets, by kind:
    pdf     the PDF itself (a native document block): the model reads the drawing, the tables and the text of every
            page, scans included. The first PDF_PAGES pages; the rest by `read_attachment` (text layer).
    image   the image itself (PNG, JPEG, WebP, GIF; others are converted), made smaller when very large.
    table   CSV, TSV, XLSX: each sheet's size and header, and its first rows; the rest by `read_attachment`.
    text    plain text, Markdown, JSON, Word, PowerPoint, email…: the text (fileread.py); the rest by the tool.

An attachment is not a project document: nothing is added to the building's documents or its graph. The files live
under data/agent_files/<chat>/<id>/ (the bucket when one is set, db/blobs.py) and go when the chat is deleted.

In the stored conversation an attachment is a small placeholder block {"type": "attachment", "id", "name", ...};
`expand` swaps it for the real content just before a model call, so the chat row stays small and a follow-up
question still sees the file.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re
import time
import uuid
from typing import Any

from .. import fileread
from ..db.blobs import get_blobs

MAX_BYTES = 20 * 1024 * 1024      # one file: what one model request can carry (and under Cloud Run's 32 MB a request)
MAX_FILES = 8                     # in one message
PDF_PAGES = 40                    # pages of one PDF sent as the document itself
SEND_BYTES = 20 * 1024 * 1024     # all attachments of one request (base64 adds a third; the limit is about 30 MB)
SEND_PDF_PAGES = 90               # PDF pages in one request (the model's limit is 100)
TEXT_CHARS = 60_000               # text sent with the message; more by the tool
TABLE_ROWS = 200                  # rows of each sheet sent with the message
TABLE_CHARS = 40_000
IMAGE_PX = 3000                   # longer side of an image sent to the model
IMAGE_BYTES = 4 * 1024 * 1024
NATIVE_IMAGES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
                 "gif": "image/gif"}
TABLE_EXT = {"csv", "tsv", "xlsx"}
TEXT_KINDS = fileread.TEXT_EXT | fileread.OFFICE | {"eml"}
SUPPORTED = sorted({"pdf"} | fileread.IMAGE_EXT | TABLE_EXT | TEXT_KINDS)
PREFIX = "agent_files"


class AttachmentError(Exception):
    """A file the chat cannot take; `status` is the HTTP status (413 too big, 415 not a type we read, 422)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _safe(name: str) -> str:
    name = re.sub(r"[^\w.\- ()]+", "_", (name or "file").replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")
    return name[:120] or "file"


def _mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def _key(chat_id: str, file_id: str, name: str) -> str:
    return f"{PREFIX}/{chat_id}/{file_id}/{name}"


def kind_of(name: str) -> str | None:
    ext = fileread.ext_of(name)
    if ext == "pdf":
        return "pdf"
    if ext in fileread.IMAGE_EXT:
        return "image"
    if ext in TABLE_EXT:
        return "table"
    if ext in TEXT_KINDS:
        return "text"
    return None


def check(name: str, size: int) -> str:
    """The file's kind, or AttachmentError saying in plain words why the chat cannot take it."""
    ext = fileread.ext_of(name)
    kind = kind_of(name)
    if kind is None:
        what = fileread.UNREADABLE.get(ext)
        raise AttachmentError(415, f"{name}: " + (f"this is {what}, which the agent cannot read. " if what else
                                                  f"a .{ext or '?'} file is not a type the agent reads. ")
                              + "Attach a PDF, an image (PNG, JPG, WebP), a CSV or XLSX table, or a text file.")
    if size == 0:
        raise AttachmentError(422, f"{name} is empty.")
    if size > MAX_BYTES:
        raise AttachmentError(413, f"{name} is {_mb(size)}: the limit for one attached file is {_mb(MAX_BYTES)}. "
                                   "Attach the sheets or pages you are asking about as a smaller file.")
    return kind


# tables -------------------------------------------------------------------------------------------------------------

def table_sheets(name: str, data: bytes) -> dict[str, list[list[str]]]:
    """Every sheet's rows (a CSV is one sheet), as text cells."""
    ext = fileread.ext_of(name)
    if ext == "xlsx":
        return fileread._xlsx_rows(data)
    text = fileread._decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t|") if ext != "tsv" else csv.excel_tab
    except csv.Error:
        dialect = csv.excel
    return {"rows": [r for r in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in r)]}


def _rows_text(rows: list[list[str]], start: int = 0) -> str:
    """Rows as CSV, each led by its row number in the file (1 is the first row), so an answer can cite a row."""
    buf = io.StringIO()
    w = csv.writer(buf)
    for i, r in enumerate(rows):
        w.writerow([f"r{start + i + 1}", *r])
    return buf.getvalue()


def _table_summary(sheets: dict[str, list[list[str]]]) -> list[dict]:
    return [{"sheet": s, "rows": len(rows), "columns": max((len(r) for r in rows), default=0),
             "header": [c[:40] for c in (rows[0] if rows else [])][:40]} for s, rows in sheets.items()]


# accept and store ---------------------------------------------------------------------------------------------------

def accept(chat_id: str, name: str, data: bytes) -> dict:
    """Check and keep one file for this chat. Returns its description (what the dock shows on the chip)."""
    name = _safe(name)
    kind = check(name, len(data))
    meta: dict[str, Any] = {"id": uuid.uuid4().hex[:10], "name": name, "kind": kind, "size": len(data),
                            "added": time.time()}
    if kind == "pdf":
        try:
            import pypdfium2 as pdfium
            from ..intake.pdfdoc import PDFIUM
            with PDFIUM:
                meta["pages"] = len(pdfium.PdfDocument(data))
        except Exception as e:  # noqa: BLE001 - not a PDF the reader opens
            raise AttachmentError(422, f"{name} could not be opened as a PDF ({str(e)[:80]}).") from e
        if meta["pages"] > PDF_PAGES:
            meta["note"] = (f"{meta['pages']} pages: the first {PDF_PAGES} are read as drawn; ask about a later "
                            "page and the agent reads its text.")
    elif kind == "image":
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                meta["width"], meta["height"] = im.size
        except Exception as e:  # noqa: BLE001
            raise AttachmentError(422, f"{name} could not be opened as an image ({str(e)[:80]}).") from e
    elif kind == "table":
        try:
            sheets = table_sheets(name, data)
        except Exception as e:  # noqa: BLE001
            raise AttachmentError(422, f"{name} could not be read as a table ({str(e)[:80]}).") from e
        meta["sheets"] = _table_summary(sheets)
        meta["rows"] = sum(s["rows"] for s in meta["sheets"])
        if any(s["rows"] > TABLE_ROWS for s in meta["sheets"]):
            meta["note"] = f"The first {TABLE_ROWS} rows of each sheet go with the message; the agent reads the rest when asked."
    else:
        content = fileread.read(name, data)
        if not content.text.strip():
            raise AttachmentError(422, f"{name}: no text could be read from this file. {content.note}".strip())
        meta["chars"] = len(content.text)
        if content.pages:
            meta["pages"] = content.pages
    blobs = get_blobs()
    blobs.put(_key(chat_id, meta["id"], name), data)
    blobs.put(_key(chat_id, meta["id"], "meta.json"), json.dumps(meta).encode(), "application/json")
    return meta


def listed(chat_id: str) -> list[dict]:
    """The chat's attachments, oldest first."""
    blobs, out = get_blobs(), []
    for key in blobs.list(f"{PREFIX}/{chat_id}/"):
        if key.endswith("/meta.json") and (raw := blobs.get(key)):
            out.append(json.loads(raw))
    return sorted(out, key=lambda m: m.get("added", 0))


def get_meta(chat_id: str, file_id: str) -> dict | None:
    if not re.fullmatch(r"[0-9a-f]{6,32}", file_id or "") or not re.fullmatch(r"[0-9a-zA-Z_-]{4,64}", chat_id or ""):
        return None
    raw = get_blobs().get(_key(chat_id, file_id, "meta.json"))
    return json.loads(raw) if raw else None


def data_of(chat_id: str, meta: dict) -> bytes | None:
    return get_blobs().get(_key(chat_id, meta["id"], meta["name"]))


def remove(chat_id: str, file_id: str | None = None) -> int:
    """Delete one attachment, or all of a chat's (when the chat is deleted)."""
    if not re.fullmatch(r"[0-9a-zA-Z_-]{4,64}", chat_id or ""):
        return 0
    blobs = get_blobs()
    keys = blobs.list(f"{PREFIX}/{chat_id}/{file_id + '/' if file_id else ''}")
    for k in keys:
        blobs.delete(k)
    return len(keys)


def find(chat_id: str, ref: str) -> dict | None:
    """An attachment by id or by name (as the model may name it)."""
    ref = str(ref or "").removeprefix("file:").split("#")[0].strip()
    metas = listed(chat_id)
    return next((m for m in metas if m["id"] == ref), None) or next(
        (m for m in reversed(metas) if m["name"].lower() == ref.lower()), None)


# what the model gets ------------------------------------------------------------------------------------------------

def placeholder(meta: dict) -> dict:
    """The block kept in the stored conversation for an attachment."""
    return {"type": "attachment", **{k: meta[k] for k in ("id", "name", "kind", "size", "pages", "rows") if k in meta}}


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _head(meta: dict, more: str = "") -> dict:
    size = {"pdf": f"PDF, {meta.get('pages', '?')} pages", "image": "image", "table": f"table, {meta.get('rows', '?')} rows",
            "text": "text"}.get(meta["kind"], meta["kind"])
    return {"type": "text", "text": f"Attached file “{meta['name']}” ({size}). Cite it as [[file:{meta['id']}]], "
                                    f"a page as [[file:{meta['id']}#p3]], a table row as [[file:{meta['id']}#r12]]."
                                    + (f" {more}" if more else "")}


def _pdf_first_pages(data: bytes, n: int) -> bytes:
    import pypdfium2 as pdfium
    from ..intake.pdfdoc import PDFIUM
    with PDFIUM:
        src = pdfium.PdfDocument(data)
        out = pdfium.PdfDocument.new()
        out.import_pages(src, list(range(n)))
        buf = io.BytesIO()
        out.save(buf)
    return buf.getvalue()


def _image_block(name: str, data: bytes) -> dict:
    ext = fileread.ext_of(name)
    media = NATIVE_IMAGES.get(ext)
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        big = max(im.size) > IMAGE_PX or len(data) > IMAGE_BYTES
        if media is None or big:
            im = im.convert("RGB")
            if max(im.size) > IMAGE_PX:
                im.thumbnail((IMAGE_PX, IMAGE_PX))
            buf = io.BytesIO()
            if len(data) > IMAGE_BYTES or ext in ("jpg", "jpeg"):
                im.save(buf, "JPEG", quality=88)
                media = "image/jpeg"
            else:
                im.save(buf, "PNG", optimize=True)
                media = "image/png"
            data = buf.getvalue()
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": _b64(data)}}


def blocks(chat_id: str, meta: dict, budget: dict | None = None) -> list[dict]:
    """The content blocks for one attachment. `budget` ({"bytes", "pages"}) is what one request may still carry;
    a file that no longer fits goes as a note, and the agent reads it with `read_attachment`."""
    data = data_of(chat_id, meta)
    if data is None:
        return [{"type": "text", "text": f"(The attached file “{meta['name']}” is no longer stored.)"}]
    kind = meta["kind"]
    budget = budget if budget is not None else {"bytes": SEND_BYTES, "pages": SEND_PDF_PAGES}
    try:
        if kind == "pdf":
            pages = int(meta.get("pages") or 0)
            n = min(pages, PDF_PAGES, max(budget["pages"], 0))
            if n and n < pages:
                data = _pdf_first_pages(data, n)
            if not n or len(data) > budget["bytes"]:
                return [_head(meta, "It is not sent in full with this message (the request is full): read it with "
                                    "read_attachment (pages=\"1-5\").")]
            budget["pages"] -= n
            budget["bytes"] -= len(data)
            more = (f"Only pages 1-{n} of {pages} are attached here; read later pages with read_attachment "
                    f"(pages=\"{n + 1}-{min(pages, n + 20)}\"), which returns their text.") if n < pages else ""
            return [_head(meta, more), {"type": "document", "title": meta["name"], "source": {
                "type": "base64", "media_type": "application/pdf", "data": _b64(data)}}]
        if kind == "image":
            block = _image_block(meta["name"], data)
            size = len(block["source"]["data"]) * 3 // 4
            if size > budget["bytes"]:
                return [_head(meta, "It is not sent with this message (the request is full).")]
            budget["bytes"] -= size
            return [_head(meta), block]
        if kind == "table":
            sheets = table_sheets(meta["name"], data)
            parts, left = [], TABLE_CHARS
            for sheet, rows in sheets.items():
                text = _rows_text(rows[:TABLE_ROWS])[:max(left, 0)]
                left -= len(text)
                cut = len(rows) > TABLE_ROWS or left <= 0
                parts.append(f"--- sheet {sheet}: {len(rows)} rows, {max((len(r) for r in rows), default=0)} columns"
                             f"{' (first rows shown)' if cut else ''} ---\n{text}")
            more = ("Each row starts with its row number (r1 is the first row of the sheet). Rows not shown: "
                    "read_attachment (rows=\"201-400\", or search=\"VAV-12\").")
            return [_head(meta, more), {"type": "text", "text": "\n".join(parts)}]
        text = fileread.read(meta["name"], data).text
        more = (f"Only the first {TEXT_CHARS:,} of {len(text):,} characters are here; read on with read_attachment "
                f"(search=\"…\" or chars=\"{TEXT_CHARS}-{TEXT_CHARS * 2}\").") if len(text) > TEXT_CHARS else ""
        return [_head(meta, more), {"type": "text", "text": text[:TEXT_CHARS]}]
    except Exception as e:  # noqa: BLE001 - one unreadable file must not lose the question
        return [{"type": "text", "text": f"(The attached file “{meta['name']}” could not be read: {str(e)[:120]})"}]


def expand(messages: list[dict], chat_id: str | None) -> list[dict]:
    """The conversation for a model call: every attachment placeholder replaced by the file's content. The newest
    files get the request's room first; older ones that no longer fit become a note."""
    if not chat_id or not any(isinstance(m.get("content"), list) and any(
            isinstance(b, dict) and b.get("type") == "attachment" for b in m["content"]) for m in messages):
        return messages
    budget = {"bytes": SEND_BYTES, "pages": SEND_PDF_PAGES}
    built: dict[tuple[int, int], list[dict]] = {}
    for i in range(len(messages) - 1, -1, -1):
        c = messages[i].get("content")
        if not isinstance(c, list):
            continue
        for j in range(len(c) - 1, -1, -1):
            b = c[j]
            if isinstance(b, dict) and b.get("type") == "attachment":
                meta = get_meta(chat_id, b.get("id", "")) or None
                built[(i, j)] = blocks(chat_id, meta, budget) if meta else [
                    {"type": "text", "text": f"(The attached file “{b.get('name', '?')}” is no longer stored.)"}]
    out = []
    for i, m in enumerate(messages):
        c = m.get("content")
        if isinstance(c, list) and any((i, j) in built for j in range(len(c))):
            new: list[dict] = []
            for j, b in enumerate(c):
                new += built.get((i, j), [b])
            m = {**m, "content": new}
        out.append(m)
    return out


def attached_ids(messages: list[dict]) -> set[str]:
    """Ids of every attachment in the conversation: what a [[file:…]] citation may name."""
    return {b["id"] for m in messages if isinstance(m.get("content"), list) for b in m["content"]
            if isinstance(b, dict) and b.get("type") == "attachment" and b.get("id")}


def cite_label(chat_id: str, cite: str) -> str | None:
    """A [[file:id#p3]] citation in words: "M-103.pdf, page 3"."""
    m = re.fullmatch(r"file:([0-9a-f]+)(?:#([pr])(\d+))?", cite or "")
    meta = get_meta(chat_id, m.group(1)) if m else None
    if not meta:
        return None
    where = {"p": "page", "r": "row"}.get(m.group(2) or "")
    return f"{meta['name']}{f', {where} {m.group(3)}' if where else ''}"


# the agent's tool ---------------------------------------------------------------------------------------------------

ATTACHMENT_TOOL = {
    "name": "read_attachment",
    "description": "Read more of a file the person attached to this conversation than came with the message: later "
                   "pages of a long PDF (their text), more rows of a table, or the lines that match a search. "
                   "`file` is the attachment's id or name.",
    "input_schema": {"type": "object", "properties": {
        "file": {"type": "string"},
        "pages": {"type": "string", "description": "PDF pages, e.g. \"41-60\" or \"7\""},
        "rows": {"type": "string", "description": "table rows, e.g. \"201-400\""},
        "sheet": {"type": "string", "description": "sheet name, for a workbook"},
        "chars": {"type": "string", "description": "a character range of a text file, e.g. \"60000-120000\""},
        "search": {"type": "string", "description": "return only the lines, rows or pages containing these words"}},
        "required": ["file"]}}


def _span(text: str, lo: int, hi: int, most: int) -> tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", text or "")
    if not m:
        return lo, min(hi, lo + most - 1)
    a = max(lo, int(m.group(1)))
    b = min(hi, int(m.group(2) or m.group(1)))
    return a, min(b, a + most - 1)


def read_attachment(chat_id: str | None, file: str, pages: str = "", rows: str = "", sheet: str = "",
                    chars: str = "", search: str = "") -> dict:
    meta = find(chat_id, file) if chat_id else None
    if meta is None:
        names = [m["name"] for m in listed(chat_id)] if chat_id else []
        return {"error": f"no attached file {file!r} in this conversation" + (f"; attached: {', '.join(names)}"
                                                                              if names else "")}
    data = data_of(chat_id, meta)
    if data is None:
        return {"error": f"{meta['name']} is no longer stored"}
    words = [w for w in re.findall(r"\S+", search.lower())]
    hit = lambda s: all(w in s.lower() for w in words)  # noqa: E731
    out: dict[str, Any] = {"file": meta["name"], "id": meta["id"], "cite_as": f"file:{meta['id']}"}
    if meta["kind"] == "pdf":
        import pdfplumber
        n = int(meta.get("pages") or 0)
        a, b = _span(pages, 1, n, 20) if not words or pages else (1, n)
        found = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for p in range(a, b + 1):
                t = pdf.pages[p - 1].extract_text() or ""
                if words and not hit(t):
                    continue
                if words:
                    t = "\n".join(line for line in t.splitlines() if hit(line)) or t[:400]
                found.append({"page": p, "cite_as": f"file:{meta['id']}#p{p}", "text": t[:6000]})
                if sum(len(x["text"]) for x in found) > 24000:
                    break
        blank = [x["page"] for x in found if not x["text"].strip()]
        found = [x for x in found if x["text"].strip()]
        out.update(pages=found, of=n)
        if blank:
            out["note"] = (f"no text on page{'s' if len(blank) > 1 else ''} {', '.join(map(str, blank))} (a scan or a "
                           "drawing without a text layer): ask the person to attach those pages as their own file, "
                           "so they are read as drawn")
        elif not found:
            out["note"] = "nothing matched"
        return out
    if meta["kind"] == "table":
        sheets = table_sheets(meta["name"], data)
        name = next((s for s in sheets if s.lower() == sheet.lower()), None) or next(iter(sheets))
        all_rows = sheets[name]
        if words:
            picked = [(i, r) for i, r in enumerate(all_rows) if hit(" ".join(r))][:120]
        else:
            a, b = _span(rows, 1, len(all_rows), 300)
            picked = list(enumerate(all_rows))[a - 1:b]
        buf = io.StringIO()
        w = csv.writer(buf)
        for i, r in picked:
            w.writerow([f"r{i + 1}", *r])
        out.update(sheet=name, sheets=list(sheets), of=len(all_rows), header=all_rows[0] if all_rows else [],
                   rows=buf.getvalue()[:TABLE_CHARS], cite_rows_as=f"file:{meta['id']}#r12")
        return out
    if meta["kind"] == "image":
        return {**out, "note": "an image: it came with the message; there is no more to read"}
    text = fileread.read(meta["name"], data).text
    if words:
        lines = [line for line in text.splitlines() if hit(line)][:200]
        out.update(lines=lines, of_chars=len(text))
    else:
        a, b = _span(chars, 0, len(text), TEXT_CHARS)
        out.update(text=text[a:b + 1], chars=f"{a}-{min(b, len(text))}", of_chars=len(text))
    return out
