"""Library pictures (equipment_library/pictures.py): what is drawn, when it is looked up, and which picture is kept.
The image model and the check are stood in: no model is called."""
import io
from types import SimpleNamespace

import pytest
from PIL import Image

from projectmodel.equipment_library import pictures
from projectmodel.equipment_library.catalog import load_library
from projectmodel.equipment_library.controllers import load_controllers


def _png() -> bytes:
    im = Image.new("RGBA", (400, 300), (0, 0, 0, 0))
    im.paste((90, 120, 150, 255), (100, 80, 300, 220))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _draw(prompts):
    def draw(prompt, search):
        prompts.append((prompt, search))
        return SimpleNamespace(images=[_png()], cost_usd=0.04)
    return draw


def _check(answers):
    it = iter(answers)

    def check(png, values):
        return next(it), "argon", 0.001
    return check


OK = {"logo_or_text": False, "shows_expected": True, "single_object": True, "why": "a pump"}
TEXT = {"logo_or_text": True, "text_seen": "TACO", "shows_expected": True, "single_object": True, "why": "a pump"}
WRONG = {"logo_or_text": False, "shows_expected": False, "single_object": True, "why": "a fan"}


def _item(**kw):
    return {"key": "acme-p1", "kind": "model", "family": "pump", "manufacturer": "Acme", "model": "Acme P1",
            "codes": ["P1"], "variant": {}, "confirmed": True, **kw}


def test_a_named_model_is_looked_up_and_a_stand_in_is_not():
    assert pictures.searched(_item())
    assert not pictures.searched(_item(kind="representative", manufacturer=""))
    assert not pictures.searched(_item(confirmed=False))
    p = pictures.prompt_for(_item())
    assert "Acme P1" in p and "Look up" in p and "No logos" in p
    assert "typical pump" in pictures.prompt_for(_item(kind="representative", manufacturer=""))


def test_every_library_item_has_a_look_for_its_kind():
    lib = load_library()
    for e in lib.entries.values():
        assert e.family in pictures.LOOK, e.family
    for p in load_controllers().values():
        assert p.role in pictures.ROLE_LOOK, p.role


def test_the_first_picture_that_passes_is_kept(tmp_path):
    prompts = []
    row = pictures.make(_item(), root=tmp_path, draw=_draw(prompts), check=_check([OK]))
    assert row["checked"] and row["tries"] == 1 and row["method"] == "llm" and row["illustration"]
    assert pictures.picture_path("acme-p1", tmp_path) is not None
    assert pictures.index(tmp_path)["acme-p1"]["checked_by"] == "argon"
    im = Image.open(pictures.picture_path("acme-p1", tmp_path))
    assert im.mode == "RGBA" and max(im.size) <= pictures.SIZE


def test_a_refused_picture_is_drawn_again_with_the_reason(tmp_path):
    prompts = []
    row = pictures.make(_item(), root=tmp_path, draw=_draw(prompts), check=_check([TEXT, OK]))
    assert row["checked"] and row["tries"] == 2
    assert "TACO" in prompts[1][0] and "refused" in prompts[1][0]


def test_a_picture_with_text_is_never_kept(tmp_path):
    with pytest.raises(RuntimeError):
        pictures.make(_item(), root=tmp_path, draw=_draw([]), check=_check([TEXT] * pictures.TRIES))
    assert pictures.picture_path("acme-p1", tmp_path) is None


def test_a_clean_picture_that_never_passes_is_kept_as_not_checked(tmp_path):
    row = pictures.make(_item(), root=tmp_path, draw=_draw([]), check=_check([WRONG, TEXT, WRONG]))
    assert not row["checked"] and row["tries"] == 3


def test_keys_cannot_leave_the_pictures_folder(tmp_path):
    assert pictures.picture_path("../entries/x", tmp_path) is None
    assert pictures.key_of("controller", "jci-fac4911") == "c--jci-fac4911"


def test_the_kept_pictures_are_all_listed_and_clean():
    rows = pictures.index()
    for key, row in rows.items():
        assert pictures.picture_path(key) is not None, key
        assert row["illustration"] and row["method"] in ("llm", "human")
        assert not row["check"]["logo_or_text"], key
