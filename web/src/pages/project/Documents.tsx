// A project's documents by category: what the guided setup read, the rest of the example set a building was started
// from, what people added, the tribal knowledge (interviews, dropped notes, the document the app writes from them),
// and the raw sources. Drop files anywhere on the page to add them. Raw sources, example documents not read yet and
// documents the app writes are read-only. As in Streamlit (views/documentation.py):
// tiles with a preview of each document or a list, category chips, look through a document beside the list, replace
// it with a new version (a setup file's step is read again), and "What is this document?" (a model reads it once).
import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, Eye, FileText, LayoutGrid, List, Lock, RefreshCw, Search, Sparkles, Trash2, Upload } from "lucide-react";
import { enc, get, pp, send, upload } from "../../api/client";
import { prefs, useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtBytes, fmtWhen } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { useSource } from "../../viewers/Source";
import { Page } from "../../shell/PageLayout";

type Doc = { id: string; name: string; category: string; size: number; added: number; origin: "setup" | "library" | "source" | "example" | "generated"; step: string | null; note: string; ext: string; kind: string; editable: boolean };
type Docs = { documents: Doc[]; categories: string[]; summary: { count: number; bytes: number; by_category: Record<string, number> } };
const ORIGIN: Record<string, string> = { setup: "Guided setup", library: "Added here", source: "Source", example: "Example set, not read yet", generated: "Written by the app" };
const LOCKED: Record<string, string> = { source: "A raw source: read-only", example: "An example project's document: add it in the guided setup to have it read",
  generated: "Written by the app and rebuilt when the notes change: edit the notes" };
type Digest = { title: string; summary: string; equipment: string[]; useful_for: string[]; category: string; model: string; cost_usd: number };

export function Documents() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const [q, setQ] = useState("");
  const [drag, setDrag] = useState(false);
  const [view, setView] = useState<"tiles" | "list">(() => prefs.get("pm.docs-view", "list") as "tiles" | "list");
  const [cats, setCats] = useState<string[]>([]);
  const [info, setInfo] = useState<Doc | null>(null);
  const swapFor = useRef<Doc | null>(null);
  const swapInput = useRef<HTMLInputElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const key = ["documents", project];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Docs>(`${pp(project)}/documents`) });
  usePublishScreen({ page: "documents", title: "Documents", project });
  const base = `${pp(project)}/documents`;
  const src = useSource(); // a document opens beside the list, as Streamlit's preview did
  const refresh = () => { qc.invalidateQueries({ queryKey: key }); qc.invalidateQueries({ queryKey: ["project", project] }); };

  const add = useMutation({
    mutationFn: (files: File[]) => upload<{ added: Doc[] }>(base, files),
    onSuccess: (r) => { toast(`Added ${r.added.length} ${r.added.length === 1 ? "file" : "files"}.`); refresh(); },
    onError: (e) => toast(`Could not add: ${(e as Error).message}`),
  });
  const remove = useMutation({
    mutationFn: (d: Doc) => send("DELETE", `${base}?id=${enc(d.id)}`),
    onSuccess: (_, d) => { toast(d.origin === "setup" ? `Removed ${d.name}. Its setup step was read again without it.` : `Removed ${d.name}.`); refresh(); },
    onError: (e) => toast(`Could not remove: ${(e as Error).message}`),
  });
  const recat = useMutation({
    mutationFn: ({ d, category }: { d: Doc; category: string }) => send("PATCH", `${base}?id=${enc(d.id)}`, { category }),
    onSuccess: refresh,
  });

  const replace = useMutation({
    mutationFn: ({ d, file }: { d: Doc; file: File }) => upload<{ reread: boolean }>(`${base}?id=${enc(d.id)}`, [file], {}, { method: "PUT", field: "file" }),
    onSuccess: (r, { d, file }) => { toast(`Replaced ${d.name} with ${file.name}.${r.reread ? " Its setup step was read again." : ""}`); refresh(); },
    onError: (e) => toast(`Could not replace: ${(e as Error).message}`),
  });

  const groups = useMemo(() => {
    const s = q.trim().toLowerCase();
    const m = new Map<string, Doc[]>();
    (data?.documents ?? []).filter((d) => (!cats.length || cats.includes(d.category)) && (!s || d.name.toLowerCase().includes(s) || d.category.toLowerCase().includes(s)))
      .forEach((d) => m.set(d.category, [...(m.get(d.category) ?? []), d]));
    return [...m];
  }, [data, q, cats]);

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Listing the documents" shape="table" />;
  const Actions = ({ d }: { d: Doc }) => (
    <>
                      {d.origin === "library" && (
                        <select className="input" style={{ height: 26, width: 150, marginRight: 4 }} value={d.category} onChange={(e) => recat.mutate({ d, category: e.target.value })} title="Category">
                          {data.categories.map((c) => <option key={c}>{c}</option>)}
                        </select>
                      )}
                      <button className="btn icon ghost sm" title="What is this document? A model reads it once: what it is, the equipment it names, what it can feed" aria-label="What is this document? A model reads it once: what it is, the equipment it names, what it can feed" onClick={() => setInfo(d)}><Sparkles size={14} /></button>
                      {(d.ext === "pdf" || d.ext === "csv") && (
                        <button className="btn icon ghost sm" title="Look through it beside the list: pages, zoom, scroll" aria-label="Look through it beside the list: pages, zoom, scroll"
                          onClick={() => src.open(`src:${d.name}#${d.ext === "pdf" ? "p1" : "r1"}`)}><Eye size={14} /></button>
                      )}
                      <a className="btn icon ghost sm" href={`${base}/file?id=${enc(d.id)}`} target="_blank" rel="noreferrer" title="Open" aria-label={`Open ${d.name}`}><ExternalLink size={14} /></a>
                      <a className="btn icon ghost sm" href={`${base}/file?id=${enc(d.id)}&download=true`} title="Download" aria-label={`Download ${d.name}`}><Download size={14} /></a>
                      {d.editable && (
                        <button className="btn icon ghost sm" aria-label={`Replace ${d.name} with a new version`} title={d.origin === "setup" ? "Replace with a new version: its setup step is read again" : "Replace with a new version"} disabled={replace.isPending}
                          onClick={() => { swapFor.current = d; swapInput.current?.click(); }}><RefreshCw size={14} /></button>
                      )}
                      {!d.editable ? (
                        <span className="btn icon ghost sm" title={LOCKED[d.origin] ?? "Read-only"} aria-label={LOCKED[d.origin] ?? "Read-only"}><Lock size={14} className="faint" /></span>
                      ) : (
                        <button className="btn icon ghost sm" aria-label={`Remove ${d.name}`} title={d.origin === "setup" ? "Remove: its setup step is read again without it" : "Remove"} disabled={remove.isPending}
                          onClick={() => confirm(`Remove ${d.name}?${d.origin === "setup" ? " The setup step that read it is read again without it." : ""}`) && remove.mutate(d)}>
                          <Trash2 size={14} />
                        </button>
                      )}
                        </>
  );
  const drop = (files: FileList | null) => files && files.length && add.mutate([...files]);

  return (
    <Page
      className={drag ? "dropping" : undefined}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={(e) => e.currentTarget === e.target && setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); drop(e.dataTransfer.files); }}
    >
      <div className="row wrap" style={{ marginBottom: 14, gap: 8 }}>
        <div className="input-icon" style={{ width: 280 }}>
          <Search size={14} />
          <input className="input" placeholder="Find a document" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <span className="mute small grow">{data.summary.count} documents · {fmtBytes(data.summary.bytes)}</span>
        <input ref={input} type="file" multiple hidden onChange={(e) => { drop(e.target.files); e.target.value = ""; }} />
        <div className="seg" role="group" aria-label="View">
          <button className={view === "tiles" ? "on" : ""} onClick={() => { setView("tiles"); prefs.set("pm.docs-view", "tiles"); }}><LayoutGrid size={14} /> Tiles</button>
          <button className={view === "list" ? "on" : ""} onClick={() => { setView("list"); prefs.set("pm.docs-view", "list"); }}><List size={14} /> List</button>
        </div>
        <button className="btn primary sm" onClick={() => input.current?.click()} disabled={add.isPending}>
          {add.isPending ? <Spinner size={14} /> : <Upload size={14} />} Add files
        </button>
        <input ref={swapInput} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f && swapFor.current) replace.mutate({ d: swapFor.current, file: f }); e.target.value = ""; }} />
      </div>
      <div className="row wrap" style={{ gap: 6, marginBottom: 12 }}>
        {Object.entries(data.summary.by_category).map(([c, n]) => (
          <button key={c} className={`chip${cats.includes(c) ? " on" : ""}`} onClick={() => setCats(cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c])}>{c} <span className="n">{n}</span></button>
        ))}
        {cats.length > 0 && <button className="chip" onClick={() => setCats([])}>All</button>}
      </div>
      {info && <DocInfo base={base} d={info} categories={data.categories} onClose={() => setInfo(null)} onMove={(c) => recat.mutate({ d: info, category: c })} />}
      {drag && <div className="note accent" style={{ marginBottom: 12 }}>Drop to add the files to this project.</div>}
      {!groups.length && <Empty icon={<FileText size={28} />} title={q ? `Nothing matches “${q}”` : "No documents yet"}>Drop drawings, schedules, sequences or submittals here.</Empty>}
      <div className="col" style={{ gap: 14 }}>
        {groups.map(([cat, docs]) => (
          <section key={cat} className="card">
            <div className="card-head"><b>{cat}</b><span className="mute small">{docs.length}</span></div>
            {view === "tiles" ? (
              <div className="doc-tiles">
                {docs.map((d) => (
                  <div key={d.id} className="doc-tile">
                    <button className="doc-thumb" title="Look through it beside the list" onClick={() => (d.ext === "pdf" || d.ext === "csv") ? src.open(`src:${d.name}#${d.ext === "pdf" ? "p1" : "r1"}`) : window.open(`${base}/file?id=${enc(d.id)}`, "_blank")}>
                      {d.ext === "pdf" ? <img loading="lazy" alt="" src={`${base}/page.png?id=${enc(d.id)}&page=1&width=360`} />
                        : /^(png|jpe?g|gif|webp|svg)$/.test(d.ext) ? <img loading="lazy" alt="" src={`${base}/file?id=${enc(d.id)}`} />
                        : <FileText size={36} className="faint" />}
                    </button>
                    <div className="ellipsis small" title={d.name}>{d.name}</div>
                    <div className="xs mute ellipsis">{ORIGIN[d.origin]}{d.step ? ` · ${d.step}` : ""} · {fmtBytes(d.size)}</div>
                    <div className="row" style={{ gap: 0, flexWrap: "wrap" }}><Actions d={d} /></div>
                  </div>
                ))}
              </div>
            ) : (
            <table className="plain">
              <tbody>
                {docs.map((d) => (
                  <tr key={d.id}>
                    <td style={{ width: "46%" }}>
                      <a className="row" style={{ gap: 8 }} href={`${base}/file?id=${enc(d.id)}`} target="_blank" rel="noreferrer" title="Open in a new tab">
                        <FileText size={15} className="mute" />
                        <span className="ellipsis">{d.name}</span>
                      </a>
                      {d.note && <div className="xs mute" style={{ marginLeft: 23 }}>{d.note}</div>}
                    </td>
                    <td className="small mute">{ORIGIN[d.origin]}{d.step ? ` · ${d.step}` : ""}</td>
                    <td className="small mute num">{fmtBytes(d.size)}</td>
                    <td className="small mute">{fmtWhen(d.added)}</td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}><Actions d={d} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            )}
          </section>
        ))}
      </div>
    </Page>
  );
}

/** "What is this document?": what a model read in it, asked once per file and kept (api/documents.py digest). */
function DocInfo({ base, d, categories, onClose, onMove }: { base: string; d: Doc; categories: string[]; onClose: () => void; onMove: (c: string) => void }) {
  const qc = useQueryClient();
  const key = ["doc-digest", base, d.id, d.size];
  const { data } = useQuery({ queryKey: key, queryFn: () => get<{ digest: Digest | null }>(`${base}/digest?id=${enc(d.id)}`) });
  const ask = useMutation({
    mutationFn: () => send<{ digest: Digest }>("POST", `${base}/digest?id=${enc(d.id)}`),
    onSuccess: (r) => qc.setQueryData(key, r),
  });
  const g = data?.digest;
  return (
    <section className={`card pad ai-edge${ask.isPending ? " live" : ""}`} style={{ marginBottom: 14 }}>
      <div className="row" style={{ gap: 8, marginBottom: 6 }}>
        <Sparkles size={15} className="mute" /><b className="grow ellipsis">{d.name}</b>
        <button className="btn ghost sm" onClick={onClose}>Close</button>
      </div>
      {!data ? <Loading what="Looking for what was read" /> : !g ? (
        <div className="row" style={{ gap: 10 }}>
          <span className="small mute grow">Have the file read by a model: what it is, its category, the equipment it names and what it can feed. Asked once, then kept.</span>
          <button className="btn primary sm" onClick={() => ask.mutate()} disabled={ask.isPending}>{ask.isPending ? <Spinner size={14} /> : <Sparkles size={14} />} What is this document?</button>
        </div>
      ) : (
        <div className="col" style={{ gap: 6 }}>
          <b style={{ fontWeight: 500 }}>{g.title}</b>
          <div className="small">{g.summary}</div>
          {g.equipment.length > 0 && <div className="xs mute">Equipment named: {g.equipment.join(", ")}</div>}
          <div className="xs mute">Can feed: {g.useful_for.join(", ")} · read by {g.model} · ${g.cost_usd.toFixed(3)}</div>
          {g.category !== d.category && (d.origin === "library" && categories.includes(g.category)
            ? <div><button className="btn sm" onClick={() => onMove(g.category)}>Move to {g.category}</button></div>
            : <div className="xs mute">Looks like {g.category}.</div>)}
        </div>
      )}
      {ask.error && <ErrorNote error={ask.error} />}
    </section>
  );
}
