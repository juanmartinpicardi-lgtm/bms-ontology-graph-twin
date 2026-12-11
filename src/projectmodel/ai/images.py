"""Image model calls: Nano Banana 3 (`gemini-nano-banana-3`) on Vertex AI, for pictures, never for facts.

A prototype (11 Dec 2026, `reports/nano-banana-3/`). What it is for in this app: practice data with known answers
(scanned-looking plans made from CAD sheets), masks read off a picture, illustrations for the equipment library and
the documentation. A picture it makes is never evidence for a fact in the knowledge graph.

Where it runs: the `global` endpoint only (us-central1 answers 404, checked 11 Dec 2026). Two API surfaces:
  generate()      generate_content, the path the app already uses for Gemini (about 20 s an image)
  interaction()   the Interactions API, needed for a transparent background and layered SVG (about 100 s)

Every call is one `llm_calls` row (CLAUDE.md §8), images logged as size and hash. Prices are third-party list prices
from Dec 2026 (USD): image output $30 per million tokens (1,120 tokens at 1K = $0.0336), text and thinking output
$7.50, input $1.50 (an input image is about 1,120 tokens). Check the Vertex pricing page before trusting a total.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass, field

from .config import load_config

MODEL_ID = os.environ.get("PM_MODEL_NANO_BANANA", "gemini-nano-banana-3")
LOCATION = "global"
PRICE_IN, PRICE_TEXT_OUT, PRICE_IMAGE_OUT = 1.50, 7.50, 30.00   # USD per million tokens, unconfirmed
IMAGE_TOKENS = {"1K": 1120, "2K": 1680, "4K": 3780, "8K": 11340}


@dataclass
class ImageResult:
    images: list[bytes]                     # PNG (or SVG text as bytes for the layered SVG task)
    mime: str = "image/png"
    text: str = ""
    input_tokens: int = 0
    image_tokens: int = 0
    thinking_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    call_id: int | None = None
    extra: dict = field(default_factory=dict)


def cost(input_tokens: int, image_tokens: int, thinking_tokens: int) -> float:
    return round((input_tokens * PRICE_IN + image_tokens * PRICE_IMAGE_OUT + thinking_tokens * PRICE_TEXT_OUT) / 1e6, 6)


def _project() -> str:
    cfg = load_config()
    if not cfg.project:
        raise RuntimeError("no GCP project set (PM_GCP_PROJECT or GOOGLE_CLOUD_PROJECT)")
    return cfg.project


def _log(store, project: str, job: str, prompt: str, refs: list[bytes], res: ImageResult | None, error: str = "",
         latency: float = 0.0, api: str = "generate_content") -> int | None:
    if store is None:
        return None
    inp = json.dumps({"api": api, "prompt": prompt,
                      "images": [{"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()[:16]} for b in refs]})
    out = None if res is None else json.dumps({
        "images": [{"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()[:16]} for b in res.images],
        "mime": res.mime, "text": res.text[:2000], "image_tokens": res.image_tokens,
        "thinking_tokens": res.thinking_tokens})
    return store.log_llm_call(project, 0, "vertex-gemini", MODEL_ID, inp, out, res.cost_usd if res else 0.0,
                              round(latency, 3), job=job, prompt="nano_banana_prototype",
                              input_tokens=res.input_tokens if res else 0,
                              output_tokens=(res.image_tokens + res.thinking_tokens) if res else 0,
                              ok=res is not None and not error, error=error or None)


def generate(prompt: str, refs: list[bytes] | None = None, *, aspect: str | None = None, size: str = "1K",
             job: str = "nano_banana", store=None, project: str = "", timeout_s: int = 300) -> ImageResult:
    """One picture from text and optional reference images (PNG bytes), through generate_content."""
    from google import genai
    from google.genai import types

    refs = refs or []
    client = genai.Client(vertexai=True, project=_project(), location=LOCATION,
                          http_options=types.HttpOptions(timeout=timeout_s * 1000))
    parts = [types.Part.from_bytes(data=b, mime_type="image/png") for b in refs] + [types.Part.from_text(text=prompt)]
    cfg = types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"],
                                      image_config=types.ImageConfig(aspect_ratio=aspect, image_size=size))
    t0 = time.perf_counter()
    try:
        r = client.models.generate_content(model=MODEL_ID, contents=parts, config=cfg)
    except Exception as e:  # noqa: BLE001 - logged, then raised
        _log(store, project, job, prompt, refs, None, f"{type(e).__name__}: {e}"[:2000], time.perf_counter() - t0)
        raise
    latency = time.perf_counter() - t0
    out = r.candidates[0].content.parts if r.candidates and r.candidates[0].content else []
    u = r.usage_metadata
    image_tokens = sum(d.token_count or 0 for d in (u.candidates_tokens_details or [])
                       if "IMAGE" in str(d.modality)) if u else 0
    res = ImageResult(images=[p.inline_data.data for p in out if p.inline_data],
                      text="".join(p.text or "" for p in out if p.text and not getattr(p, "thought", False)),
                      input_tokens=(u.prompt_token_count or 0) if u else 0, image_tokens=image_tokens,
                      thinking_tokens=(u.thoughts_token_count or 0) if u else 0, latency_s=round(latency, 2))
    res.cost_usd = cost(res.input_tokens, res.image_tokens or IMAGE_TOKENS.get(size, 1120) * len(res.images),
                        res.thinking_tokens)
    error = "" if res.images else "no image in the answer"
    res.call_id = _log(store, project, job, prompt, refs, res, error, latency)
    if error:
        raise RuntimeError(f"{MODEL_ID}: {error} ({res.text[:200]!r})")
    return res


def interaction(prompt: str, refs: list[bytes] | None = None, *, aspect: str | None = None, size: str | None = None,
                background: str | None = None, task: str | None = None, mime: str = "image/png",
                search: bool = False, job: str = "nano_banana", store=None, project: str = "") -> ImageResult:
    """One picture through the Interactions API: `background="transparent"` for a cut-out PNG; `search=True` lets the
    model look the subject up on the web and in image search first (a named make and model drawn as it really looks).
    `task="svg_layering"` with `mime="image/svg+xml"` is the layered SVG, not offered on Vertex AI yet (11 Dec 2026)."""
    from google import genai
    from google.genai import interactions

    refs = refs or []
    client = genai.Client(enterprise=True, project=_project(), location=LOCATION)
    fmt = {k: v for k, v in dict(mime_type=mime, aspect_ratio=aspect, image_size=size, background=background).items() if v}
    kw: dict = {"response_format": interactions.ImageResponseFormat(**fmt)}
    if search:
        kw["tools"] = [{"type": "google_search", "search_types": ["web_search", "image_search"]}]
    if task:
        kw["extra_body"] = {"image_config": {"task": task}}   # not a typed argument in google-genai 3.6.1
    if refs:
        content = [{"type": "image", "data": base64.b64encode(b).decode(), "mime_type": "image/png"} for b in refs]
        kw["input"] = content + [{"type": "text", "text": prompt}]
    else:
        kw["input"] = prompt
    t0 = time.perf_counter()
    try:
        it = client.interactions.create(model=MODEL_ID, **kw)
    except Exception as e:  # noqa: BLE001 - logged, then raised
        _log(store, project, job, prompt, refs, None, f"{type(e).__name__}: {e}"[:2000], time.perf_counter() - t0,
             api="interactions")
        raise
    latency = time.perf_counter() - t0
    img = getattr(it, "output_image", None)
    data = base64.b64decode(img.data) if img is not None and getattr(img, "data", None) else b""
    u = getattr(it, "usage", None)
    get = lambda *names: next((int(getattr(u, n)) for n in names if u is not None and getattr(u, n, None)), 0)  # noqa: E731
    res = ImageResult(images=[data] if data else [], mime=mime,
                      input_tokens=get("total_input_tokens", "input_tokens", "prompt_token_count"),
                      thinking_tokens=get("total_thought_tokens", "thought_tokens", "thoughts_token_count"),
                      latency_s=round(latency, 2))
    res.image_tokens = IMAGE_TOKENS.get(size or "1K", 1120) * len(res.images)
    res.cost_usd = cost(res.input_tokens, res.image_tokens, res.thinking_tokens)
    error = "" if res.images else "no image in the answer"
    res.extra = {"search": search}
    res.call_id = _log(store, project, job, prompt, refs, res, error, latency, api="interactions")
    if error:
        raise RuntimeError(f"{MODEL_ID}: {error}")
    return res
