// A project's documents by category: what the guided setup read, what people added, and the raw sources.
// Drop files anywhere on the page to add them. Raw sources are read-only.
import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, Eye, FileText, Lock, Search, Trash2, Upload } from "lucide-react";
import { enc, get, pp, send, upload } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtBytes, fmtWhen } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { useSource } from "../../viewers/Source";

type Doc = { id: string; name: string; category: string; size: number; added: number; origin: "setup" | "library" | "source"; step: string | null; note: string; ext: string; kind: string; editable: boolean };
type Docs = { documents: Doc[]; categories: string[]; summary: { count: number; bytes: number; by_category: Record<string, number> } };
const ORIGIN: Record<string, string> = { setup: "Guided setup", library: "Added here", source: "Source" };

export function Documents() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const [q, setQ] = useState("");
  const [drag, setDrag] = useState(false);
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

  const groups = useMemo(() => {
    const s = q.trim().toLowerCase();
    const m = new Map<string, Doc[]>();
    (data?.documents ?? []).filter((d) => !s || d.name.toLowerCase().includes(s) || d.category.toLowerCase().includes(s))
      .forEach((d) => m.set(d.category, [...(m.get(d.category) ?? []), d]));
    return [...m];
  }, [data, q]);

  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Listing the documents" />;
  const drop = (files: FileList | null) => files && files.length && add.mutate([...files]);

  return (
    <div
      className={`page${drag ? " dropping" : ""}`}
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
        <button className="btn primary sm" onClick={() => input.current?.click()} disabled={add.isPending}>
          {add.isPending ? <Spinner size={14} /> : <Upload size={14} />} Add files
        </button>
      </div>
      {drag && <div className="note accent" style={{ marginBottom: 12 }}>Drop to add the files to this project.</div>}
      {!groups.length && <Empty icon={<FileText size={28} />} title={q ? `Nothing matches “${q}”` : "No documents yet"}>Drop drawings, schedules, sequences or submittals here.</Empty>}
      <div className="col" style={{ gap: 14 }}>
        {groups.map(([cat, docs]) => (
          <section key={cat} className="card">
            <div className="card-head"><b>{cat}</b><span className="mute small">{docs.length}</span></div>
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
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      {d.origin === "library" && (
                        <select className="input" style={{ height: 26, width: 150, marginRight: 4 }} value={d.category} onChange={(e) => recat.mutate({ d, category: e.target.value })} title="Category">
                          {data.categories.map((c) => <option key={c}>{c}</option>)}
                        </select>
                      )}
                      {(d.ext === "pdf" || d.ext === "csv") && (
                        <button className="btn icon ghost sm" title="Look through it beside the list: pages, zoom, scroll"
                          onClick={() => src.open(`src:${d.name}#${d.ext === "pdf" ? "p1" : "r1"}`)}><Eye size={14} /></button>
                      )}
                      <a className="btn icon ghost sm" href={`${base}/file?id=${enc(d.id)}`} target="_blank" rel="noreferrer" title="Open"><ExternalLink size={14} /></a>
                      <a className="btn icon ghost sm" href={`${base}/file?id=${enc(d.id)}&download=true`} title="Download"><Download size={14} /></a>
                      {d.origin === "source" ? (
                        <span className="btn icon ghost sm" title="A raw source: read-only"><Lock size={14} className="faint" /></span>
                      ) : (
                        <button className="btn icon ghost sm" title={d.origin === "setup" ? "Remove: its setup step is read again without it" : "Remove"} disabled={remove.isPending}
                          onClick={() => confirm(`Remove ${d.name}?${d.origin === "setup" ? " The setup step that read it is read again without it." : ""}`) && remove.mutate(d)}>
                          <Trash2 size={14} />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        ))}
      </div>
    </div>
  );
}
