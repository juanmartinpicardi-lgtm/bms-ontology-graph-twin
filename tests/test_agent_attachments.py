"""Files attached to a conversation with the agent (agent/attachments.py, api/agent.py), with scripted models.

What matters to a person: a PDF sheet and a photo go to the model as they are (the drawing is read, not only its
text), a table's rows are available, a file that is too big or of an unreadable type is refused in plain words, a
follow-up question still sees the files, the answer can cite a file and a page, and nothing lands in the project."""
import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from projectmodel import library
from projectmodel.agent import attachments as att
from projectmodel.agent.chat import Agent, check_citations
from projectmodel.ai import Router, Scripted
from projectmodel.ai.calls import request_log
from projectmodel.ai.config import AIConfig
from projectmodel.api.main import create_app
from projectmodel.db.blobs import LocalBlobs
from projectmodel.db.store import Store
from projectmodel.intake import state

READY = AIConfig(project="test-project")
CHAT = "chat0001"


def pdf(pages: int = 1) -> bytes:
    """A PDF with no text layer (a scan): one image per page."""
    ims = [Image.new("RGB", (200, 140), (255 - 20 * i, 250, 250)) for i in range(pages)]
    buf = io.BytesIO()
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:])
    return buf.getvalue()


def png(size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (10, 120, 200)).save(buf, "PNG")
    return buf.getvalue()


def csv_bytes(rows: int) -> bytes:
    return ("tag,room,cfm\n" + "".join(f"VAV-{i},1C{i:02d},{400 + i}\n" for i in range(1, rows))).encode()


def xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   '<sheet name="Fans" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
                   '2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
                   '2006/main"><sheetData><row><c r="A1" t="inlineStr"><is><t>tag</t></is></c><c r="B1" t="inlineStr">'
                   '<is><t>cfm</t></is></c></row><row><c r="A2" t="inlineStr"><is><t>EF-6</t></is></c><c r="B2">'
                   '<v>1200</v></c></row></sheetData></worksheet>')
    return buf.getvalue()


@pytest.fixture(autouse=True)
def files_dir(tmp_path, monkeypatch):
    """Attached files go to a temporary folder, not data/."""
    blobs = LocalBlobs(tmp_path / "data")
    monkeypatch.setattr(att, "get_blobs", lambda: blobs)
    return tmp_path / "data"


# accept: types, sizes, what is kept ---------------------------------------------------------------------------------

def test_each_kind_is_described_and_kept(files_dir):
    p = att.accept(CHAT, "M-103 roof.pdf", pdf(3))
    assert p["kind"] == "pdf" and p["pages"] == 3 and p["name"] == "M-103 roof.pdf"
    i = att.accept(CHAT, "photo.PNG", png())
    assert i["kind"] == "image" and (i["width"], i["height"]) == (64, 48)
    t = att.accept(CHAT, "points.csv", csv_bytes(500))
    assert t["kind"] == "table" and t["rows"] == 500 and t["sheets"][0]["header"] == ["tag", "room", "cfm"]
    assert "first 200 rows" in t["note"]
    x = att.accept(CHAT, "fans.xlsx", xlsx())
    assert x["kind"] == "table" and x["sheets"] == [{"sheet": "Fans", "rows": 2, "columns": 2, "header": ["tag", "cfm"]}]
    m = att.accept(CHAT, "notes.md", b"# Site walk\nEF-6 is on the roof, north side.\n")
    assert m["kind"] == "text" and m["chars"] > 20
    assert [f["name"] for f in att.listed(CHAT)] == ["M-103 roof.pdf", "photo.PNG", "points.csv", "fans.xlsx", "notes.md"]
    assert att.data_of(CHAT, p) == att.get_blobs().get(f"agent_files/{CHAT}/{p['id']}/M-103 roof.pdf")
    assert att.find(CHAT, "points.csv")["id"] == t["id"] and att.find(CHAT, f"file:{p['id']}#p2")["id"] == p["id"]
    assert (files_dir / "agent_files" / CHAT).is_dir()  # with the chat, not in a project's documents or an intake


def test_a_path_in_the_name_stays_inside_the_chat_folder(files_dir):
    m = att.accept(CHAT, "../../etc/passwd.txt", b"hello there")
    assert m["name"] == "passwd.txt" and att.data_of(CHAT, m) == b"hello there"
    assert att.get_meta(CHAT, "../x") is None and att.get_meta("../../x", m["id"]) is None


@pytest.mark.parametrize("name, data, status, words", [
    ("plan.dwg", b"AC1027", 415, "a CAD drawing"),
    ("station.bog", b"PK", 415, "a Niagara station"),
    ("tool.exe", b"MZ", 415, "not a type the agent reads"),
    ("empty.pdf", b"", 422, "is empty"),
    ("broken.pdf", b"not a pdf at all", 422, "could not be opened as a PDF"),
    ("broken.png", b"not an image", 422, "could not be opened as an image"),
])
def test_a_file_the_chat_cannot_take_says_why(name, data, status, words):
    with pytest.raises(att.AttachmentError) as e:
        att.accept(CHAT, name, data)
    assert e.value.status == status and words in str(e.value) and name in str(e.value)
    assert att.listed(CHAT) == []


def test_a_file_over_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(att, "MAX_BYTES", 1000)
    with pytest.raises(att.AttachmentError) as e:
        att.accept(CHAT, "big.pdf", pdf(1) + b"0" * 2000)
    assert e.value.status == 413 and "limit" in str(e.value) and "smaller file" in str(e.value)


# what the model gets ------------------------------------------------------------------------------------------------

def test_a_pdf_and_an_image_go_as_they_are():
    data = pdf(2)
    p, i = att.accept(CHAT, "M-103.pdf", data), att.accept(CHAT, "photo.png", png())
    head, doc = att.blocks(CHAT, p)
    assert head["type"] == "text" and "“M-103.pdf” (PDF, 2 pages)" in head["text"]
    assert f"[[file:{p['id']}#p3]]" in head["text"]  # how to cite a page
    assert doc["type"] == "document" and doc["source"]["media_type"] == "application/pdf"
    assert base64.b64decode(doc["source"]["data"]) == data  # the file itself: drawings and scans are read, not only text
    head, img = att.blocks(CHAT, i)
    assert img["type"] == "image" and img["source"]["media_type"] == "image/png" and "photo.png" in head["text"]


def test_a_long_pdf_sends_its_first_pages_and_reads_the_rest_by_tool(monkeypatch):
    monkeypatch.setattr(att, "PDF_PAGES", 3)
    p = att.accept(CHAT, "set.pdf", pdf(5))
    assert "first 3" in p["note"]
    head, doc = att.blocks(CHAT, p)
    import pypdfium2 as pdfium
    assert len(pdfium.PdfDocument(base64.b64decode(doc["source"]["data"]))) == 3
    assert "Only pages 1-3 of 5" in head["text"] and 'read_attachment (pages="4-5")' in head["text"]
    more = att.read_attachment(CHAT, "set.pdf", pages="4-5")
    assert more["of"] == 5 and more["cite_as"] == f"file:{p['id']}"  # a scan: no text layer on those pages
    assert "no text" in more["note"]


def test_a_large_image_is_made_smaller_and_other_formats_converted(monkeypatch):
    monkeypatch.setattr(att, "IMAGE_PX", 100)
    big = att.accept(CHAT, "big.png", png((400, 300)))
    block = att.blocks(CHAT, big)[1]
    with Image.open(io.BytesIO(base64.b64decode(block["source"]["data"]))) as im:
        assert max(im.size) == 100
    buf = io.BytesIO()
    Image.new("RGB", (40, 30)).save(buf, "BMP")
    bmp = att.accept(CHAT, "scan.bmp", buf.getvalue())
    assert att.blocks(CHAT, bmp)[1]["source"]["media_type"] == "image/png"


def test_a_table_gives_its_first_rows_and_the_rest_by_tool():
    t = att.accept(CHAT, "points.csv", csv_bytes(500))
    head, body = att.blocks(CHAT, t)
    assert "(table, 500 rows)" in head["text"] and "read_attachment" in head["text"]
    lines = body["text"].splitlines()
    assert lines[0].startswith("--- sheet rows: 500 rows, 3 columns (first rows shown)")
    assert lines[1] == "r1,tag,room,cfm" and lines[2] == "r2,VAV-1,1C01,401" and len(lines) == 201
    later = att.read_attachment(CHAT, t["id"], rows="201-203")
    assert later["rows"].splitlines() == ["r201,VAV-200,1C200,600", "r202,VAV-201,1C201,601", "r203,VAV-202,1C202,602"]
    assert later["header"] == ["tag", "room", "cfm"] and later["of"] == 500
    found = att.read_attachment(CHAT, "points.csv", search="VAV-321")
    assert found["rows"].strip() == "r322,VAV-321,1C321,721"
    x = att.accept(CHAT, "fans.xlsx", xlsx())
    assert "r2,EF-6,1200" in att.blocks(CHAT, x)[1]["text"]
    assert "no attached file" in att.read_attachment(CHAT, "nope.csv")["error"]


def test_text_is_sent_and_long_text_read_on(monkeypatch):
    monkeypatch.setattr(att, "TEXT_CHARS", 50)
    m = att.accept(CHAT, "notes.md", ("EF-6 is on the roof.\n" * 10).encode())
    head, body = att.blocks(CHAT, m)
    assert len(body["text"]) == 50 and "Only the first 50 of 210 characters" in head["text"]
    assert att.read_attachment(CHAT, "notes.md", chars="50-99")["text"].startswith("on the roof.")
    assert len(att.read_attachment(CHAT, "notes.md", search="roof")["lines"]) == 10


def test_expand_puts_files_back_and_the_newest_get_the_room(monkeypatch):
    old, new = att.accept(CHAT, "old.pdf", pdf(1)), att.accept(CHAT, "new.pdf", pdf(1))
    history = [{"role": "user", "content": [att.placeholder(old), {"type": "text", "text": "what is this"}]},
               {"role": "assistant", "content": [{"type": "text", "text": "a roof plan"}]},
               {"role": "user", "content": [att.placeholder(new), {"type": "text", "text": "and this"}]}]
    out = att.expand(history, CHAT)
    assert [b["type"] for b in out[0]["content"]] == ["text", "document", "text"]
    assert [b["type"] for b in out[2]["content"]] == ["text", "document", "text"]
    assert history[0]["content"][0]["type"] == "attachment"  # the stored conversation keeps the small placeholder
    assert "base64" not in json.dumps(history)
    assert att.attached_ids(history) == {old["id"], new["id"]}
    # room for one file only: the newest goes in full, the older one becomes a note pointing at the tool
    monkeypatch.setattr(att, "SEND_BYTES", old["size"] + 10)
    out = att.expand(history, CHAT)
    assert [b["type"] for b in out[2]["content"]] == ["text", "document", "text"]
    assert [b["type"] for b in out[0]["content"]] == ["text", "text"] and "read_attachment" in out[0]["content"][0]["text"]
    # a file that is gone says so, and the question still goes
    att.remove(CHAT, new["id"])
    assert "no longer stored" in att.expand(history, CHAT)[2]["content"][0]["text"]
    assert att.expand([{"role": "user", "content": "plain"}], CHAT) == [{"role": "user", "content": "plain"}]


# the agent loop: assembly, follow-ups, citations, the log -----------------------------------------------------------

def test_the_message_carries_the_files_and_a_follow_up_still_sees_them(tmp_path):
    store = Store(tmp_path / "kg.sqlite")
    p, i = att.accept(CHAT, "M-103.pdf", pdf(1)), att.accept(CHAT, "photo.png", png())
    scripted = Scripted([f"The sheet shows the roof with EF-6 [[file:{p['id']}#p1]]; the photo shows the fan "
                         f"[[file:{i['id']}]].", f"Still the roof plan [[file:{p['id']}#p1]]."])
    a = Agent(Router(READY, providers={"claude": scripted}), store=store)
    a.chat_id = CHAT
    history: list[dict] = []
    res = a.run(history, "what do these show?", {"page": "Home"}, files=[p, i])
    sent = scripted.requests[0][1]
    kinds = [b["type"] for b in sent.messages[0]["content"]]
    assert kinds == ["text", "document", "text", "image", "text"]
    assert sent.messages[0]["content"][-1]["text"].endswith("what do these show?")
    assert "read_attachment" in {t["name"] for t in sent.tools}
    assert res.cited == [f"file:{p['id']}#p1", f"file:{i['id']}"] and res.bad_cites == [] and not res.repaired
    # what is stored is small: placeholders, no file content
    assert [b["type"] for b in history[0]["content"]] == ["attachment", "attachment", "text"]
    # the call is logged with the attachment names, and without the file's bytes
    logged = store.conn.execute("SELECT input, cost_usd, latency_s FROM llm_calls").fetchone()
    assert "M-103.pdf" in logged["input"] and "photo.png" in logged["input"] and "b64 chars" in logged["input"]
    assert len(logged["input"]) < 20000
    # a follow-up with no new file: the same files go again
    res = a.run(history, "which floor is it?", {"page": "Home"})
    again = scripted.requests[1][1].messages
    assert [b["type"] for b in again[0]["content"]] == ["text", "document", "text", "image", "text"]
    assert isinstance(again[2]["content"], str) and res.bad_cites == []
    # a citation of a file that was never attached is caught
    assert check_citations("See [[file:deadbeef00#p2]].", history) == ["file:deadbeef00#p2"]
    assert att.cite_label(CHAT, f"file:{p['id']}#p1") == "M-103.pdf, page 1"
    assert att.cite_label(CHAT, f"file:{i['id']}") == "photo.png" and att.cite_label(CHAT, "file:deadbeef00") is None
    assert "b64 chars" in request_log(sent) and len(request_log(sent)) < 20000


def test_the_agent_reads_more_of_a_file_with_its_tool():
    from projectmodel.ai import ModelResponse
    from projectmodel.ai.providers import ToolCall
    t = att.accept(CHAT, "points.csv", csv_bytes(500))
    call = ModelResponse(text="", stop_reason="tool_use", input_tokens=10, output_tokens=5,
                         content=[{"type": "tool_use", "id": "tu_0", "name": "read_attachment",
                                   "input": {"file": "points.csv", "search": "VAV-321"}}],
                         tool_calls=[ToolCall("tu_0", "read_attachment", {"file": "points.csv", "search": "VAV-321"})])
    scripted = Scripted([call, f"VAV-321 is in room 1C321 [[file:{t['id']}#r322]]."])
    a = Agent(Router(READY, providers={"claude": scripted}))
    a.chat_id = CHAT
    history: list[dict] = []
    res = a.run(history, "where is VAV-321?", {"page": "Home"}, files=[t])
    assert res.steps[0]["name"] == "read_attachment" and res.steps[0]["summary"] == "points.csv"
    assert "r322,VAV-321,1C321,721" in history[2]["content"][0]["content"] and res.bad_cites == []


# the API ------------------------------------------------------------------------------------------------------------

def events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        name, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            out.append((name, json.loads(data)))
    return out


@pytest.fixture
def client(tmp_path, monkeypatch):
    root = tmp_path / "intake"
    monkeypatch.setattr(state, "INTAKE_DIR", root)
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (root,))
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.delenv("PM_BUCKET", raising=False)
    monkeypatch.delenv("PM_DATABASE_URL", raising=False)
    app = create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_upload_describes_the_files_and_starts_a_conversation(client):
    r = client.post("/api/agent/files", files=[("files", ("M-103.pdf", pdf(2), "application/pdf")),
                                               ("files", ("photo.jpg", _jpg(), "image/jpeg"))])
    assert r.status_code == 200
    body = r.json()
    chat = body["chat_id"]
    assert [(f["name"], f["kind"]) for f in body["files"]] == [("M-103.pdf", "pdf"), ("photo.jpg", "image")]
    assert body["files"][0]["pages"] == 2 and body["refused"] == [] and body["limits"]["max_mb"] == 20
    # the same conversation takes more; the file can be looked at again, and taken off
    more = client.post("/api/agent/files", data={"chat_id": chat}, files=[("files", ("p.csv", csv_bytes(5), "text/csv"))])
    assert more.json()["chat_id"] == chat and more.json()["files"][0]["rows"] == 5
    got = client.get(f"/api/agent/files/{chat}/{body['files'][0]['id']}")
    assert got.status_code == 200 and got.headers["content-type"] == "application/pdf" and got.content == pdf(2)
    assert got.headers["x-content-type-options"] == "nosniff"
    fid = more.json()["files"][0]["id"]
    assert client.delete(f"/api/agent/files/{chat}/{fid}").json() == {"removed": fid}
    assert client.get(f"/api/agent/files/{chat}/{fid}").status_code == 404
    assert client.get(f"/api/agent/files/{chat}/nope").status_code == 404
    assert client.delete(f"/api/agent/files/{chat}/nope").status_code == 404


def _jpg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (30, 20)).save(buf, "JPEG")
    return buf.getvalue()


def test_upload_limits_and_types(client, monkeypatch):
    r = client.post("/api/agent/files", files=[("files", ("model.rvt", b"x" * 10, "application/octet-stream"))])
    assert r.status_code == 415 and "a Revit model" in r.json()["detail"] and "Attach a PDF" in r.json()["detail"]
    monkeypatch.setattr(att, "MAX_BYTES", 500)
    r = client.post("/api/agent/files", files=[("files", ("big.pdf", pdf(1) + b"0" * 1000, "application/pdf"))])
    assert r.status_code == 413 and "limit" in r.json()["detail"]
    # one good and one refused: the good one is attached, the other says why
    r = client.post("/api/agent/files", files=[("files", ("ok.txt", b"EF-6 on the roof", "text/plain")),
                                               ("files", ("plan.dwg", b"AC", "application/octet-stream"))])
    assert r.status_code == 200 and [f["name"] for f in r.json()["files"]] == ["ok.txt"]
    assert r.json()["refused"][0]["name"] == "plan.dwg" and r.json()["refused"][0]["status"] == 415
    many = [("files", (f"n{i}.txt", b"hello", "text/plain")) for i in range(att.MAX_FILES + 1)]
    assert client.post("/api/agent/files", files=many).status_code == 422
    assert client.post("/api/agent/files", data={"chat_id": "../x"}, files=many[:1]).status_code == 422


def test_ask_with_files_then_a_follow_up(client):
    up = client.post("/api/agent/files", files=[("files", ("M-103.pdf", pdf(1), "application/pdf")),
                                                ("files", ("photo.png", png(), "image/png"))]).json()
    chat, (p, i) = up["chat_id"], up["files"]
    sc = Scripted([f"The sheet M-103.pdf, page 1, shows the roof [[file:{p['id']}#p1]].",
                   f"The photo shows a fan [[file:{i['id']}]]."])
    client.app.state.agent_router = Router(READY, providers={"claude": sc})
    try:
        r = client.post("/api/agent/ask", json={"question": "what is on this sheet?", "chat_id": chat,
                                                "files": [p["id"], i["id"], "unknownid"], "screen": {"page": "home"}})
        done = events(r.text)[-1][1]
        assert done["chat_id"] == chat and not done["turn"]["error"] and done["turn"]["bad_cites"] == []
        assert done["turn"]["cite_labels"] == {f"file:{p['id']}#p1": "M-103.pdf, page 1"}
        first = sc.requests[0][1].messages[0]["content"]
        assert [b["type"] for b in first] == ["text", "document", "text", "image", "text"]
        # the follow-up names no file and still gets both
        r = client.post("/api/agent/ask", json={"question": "and the photo?", "chat_id": chat,
                                                "screen": {"page": "home"}})
        done = events(r.text)[-1][1]
        assert done["turn"]["cite_labels"] == {f"file:{i['id']}": "photo.png"}
        assert [b["type"] for b in sc.requests[1][1].messages[0]["content"]] == ["text", "document", "text", "image",
                                                                                 "text"]
        saved = client.get(f"/api/agent/chats/{chat}").json()
        assert [f["name"] for f in saved["log"][0]["files"]] == ["M-103.pdf", "photo.png"]  # shown on the message
        assert "files" not in saved["log"][2]
        # for the conversation only: no building and no project gained a document
        assert client.get("/api/setup").json()["buildings"] == []
        assert client.get("/api/projects").json()["projects"] == []
        # deleting the conversation deletes its files
        client.delete(f"/api/agent/chats/{chat}")
        assert client.get(f"/api/agent/files/{chat}/{p['id']}").status_code == 404
    finally:
        client.app.state.agent_router = None
