// The Python API (src/projectmodel/api/). Same origin in production; Vite forwards /api in development.

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function parse(res: Response) {
  if (res.ok) return res.status === 204 ? null : res.json();
  // HTTP/2 (Cloud Run) has no status text, and a crash answers in plain text: never show an empty message.
  let msg = "";
  const text = await res.text().catch(() => "");
  try {
    const body = JSON.parse(text);
    msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
  } catch {
    msg = text.trim().slice(0, 300);
  }
  if (!msg || msg === "Internal Server Error") {
    msg = res.status >= 500
      ? `The server hit an error (${res.status}). Try again; if it keeps happening, the app's logs say why.`
      : `The request was refused (${res.status}${res.statusText ? ` ${res.statusText}` : ""}).`;
  }
  throw new ApiError(res.status, msg);
}

/**
 * The voice layer's gate on writes (dock/screen.ts): while a control pressed by voice (or typed into by voice) has not
 * been confirmed, a write it starts waits here until the person says or clicks yes, or is cancelled. Reads never wait.
 * `null` when no voice action is running: every request goes straight out, as before.
 */
export type WriteGate = (method: string, path: string, body: unknown) => Promise<void>;
let gate: WriteGate | null = null;
export const setWriteGate = (g: WriteGate | null) => { gate = g; };
// the dock's own calls, and the journal entry a confirmed action writes after it, never wait
const UNGATED = /^\/api\/(agent\/|memory\/episodes)/;
const gated = (method: string, path: string, body: unknown) => (gate && !UNGATED.test(path) ? gate(method, path, body) : Promise.resolve());

export async function get<T = any>(path: string): Promise<T> {
  return parse(await fetch(path, { headers: { Accept: "application/json" } }));
}

export async function send<T = any>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  await gated(method, path, body);
  return parse(
    await fetch(path, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

export async function upload<T = any>(path: string, files: File[], extra: Record<string, string> = {},
                                      { method = "POST", field = "files" }: { method?: string; field?: string } = {}): Promise<T> {
  await gated(method, path, { files: files.map((f) => f.name), ...extra });
  const fd = new FormData();
  files.forEach((f) => fd.append(field, f, f.name));
  Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
  return parse(await fetch(path, { method, body: fd }));
}

/** POST, then read server-sent events (api/stream.py) as they come. Resolves with the `done` event's data. */
export async function stream<T = any>(
  path: string,
  body: unknown,
  on: (event: string, data: any) => void,
  signal?: AbortSignal,
): Promise<T> {
  await gated("POST", path, body);
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body ?? {}),
    signal,
  });
  if (!res.ok || !res.body) await parse(res);
  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let result: T | undefined;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let cut: number;
    while ((cut = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, cut);
      buf = buf.slice(cut + 2);
      let name = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) name = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (!data) continue; // a heartbeat comment
      const parsed = JSON.parse(data);
      if (name === "error") throw new ApiError(500, parsed.message);
      if (name === "done") result = parsed;
      else on(name, parsed);
    }
  }
  return result as T;
}

/** A project id ("alpha/names_paths") as the API's /{site}/{input} path. */
export const pp = (project: string) => `/api/projects/${project.split("/").map(encodeURIComponent).join("/")}`;
export const enc = encodeURIComponent;
