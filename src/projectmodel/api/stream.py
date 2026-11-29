"""Server-sent events from work that runs in a thread: the agent's answer, a setup step being read.

    return sse(lambda emit: work(emit))      # emit("log", {"line": ...}) as it goes; the return value ends it

Each event is `event: <name>` and `data: <json>`. The last one is `done` with what the work returned, or `error`.
The browser reads them with fetch (web/src/api/sse.ts), since EventSource cannot POST.
"""
from __future__ import annotations

import json
import queue
import threading
from collections.abc import Callable, Iterator

from fastapi.responses import StreamingResponse

_END = object()
HEARTBEAT_S = 15  # a comment line keeps proxies (IAP, Cloud Run) from closing a quiet stream


def _event(name: str, data) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def events(work: Callable[[Callable[[str, object], None]], object]) -> Iterator[str]:
    q: queue.Queue = queue.Queue()

    def emit(name: str, data=None) -> None:
        q.put((name, data))

    def run() -> None:
        try:
            q.put(("done", work(emit)))
        except Exception as e:  # noqa: BLE001 - the browser is told, the stream ends cleanly
            q.put(("error", {"message": str(e) or type(e).__name__}))
        q.put(_END)

    threading.Thread(target=run, daemon=True).start()
    while True:
        try:
            item = q.get(timeout=HEARTBEAT_S)
        except queue.Empty:
            yield ": still working\n\n"
            continue
        if item is _END:
            return
        yield _event(*item)


def sse(work) -> StreamingResponse:
    return StreamingResponse(events(work), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
