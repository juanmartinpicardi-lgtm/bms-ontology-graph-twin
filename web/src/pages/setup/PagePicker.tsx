// The pages a step reads (option A of the "one submittal, many steps" prototypes): every page of the file as a
// thumbnail, the ones that look like this step's ticked, the unsure ones marked Check and listed first. The person
// unticks or ticks pages and confirms; only the ticked pages are read, and the facts keep the file's page numbers
// (intake/page_pick.py). The file is sorted once, the first time any step opens it.
import { useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronLeft, ChevronRight, Maximize2, Play, X } from "lucide-react";
import { enc, get, send, stream } from "../../api/client";
import type { Building } from "../../api/types";
import { ErrorNote, Loading, Spinner } from "../../ui";
import { SHORT } from "./SetupBuilding";

type PageRow = {
  page: number; sheet: string; title: string; kind: string; by: string; conf: number; note: string;
  suggested: boolean; check: boolean; also: string[]; picked_in: string[]; offered_in: string[];
};
type PageView = {
  sorted?: false; file: string; step: string; own: boolean; n: number; noun: string; pages: PageRow[]; suggested: number[];
  pick: { pages: number[]; by: string; at: number } | null; dedicated: boolean;
};
type Filter = "ticked" | "check" | "all";

const FOUND_BY: Record<string, string> = {
  rule: "titles on the page", bookmark: "the PDF's bookmarks", index: "the sheet index",
  section: "the bookmark of the section", neighbours: "the pages on both sides", none: "the file it came in",
};

export function PagePicker({ slug, base, step, file, files, onFile, onSaved, busy }: {
  slug: string; base: string; step: string; file: string; files: string[]; onFile: (f: string) => void;
  /** after the pick is saved: `next` is the step's next PDF without a pick, else null (then the step is read) */
  onSaved: (b: Building, next: string | null) => void; busy: boolean;
}) {
  const qc = useQueryClient();
  const key = ["page-view", slug, step, file];
  const [sorting, setSorting] = useState<{ done: number; of: number } | null>(null);
  const [sortError, setSortError] = useState<string | null>(null);
  const { data, error, refetch } = useQuery({
    queryKey: key, retry: false,
    queryFn: () => get<PageView>(`${base}/steps/${step}/pages?file=${enc(file)}`),
  });
  // not sorted yet: sort it once, page by page, then ask again
  const unsorted = data?.sorted === false;
  useEffect(() => {
    if (!unsorted || sorting) return;
    setSorting({ done: 0, of: 0 });
    stream(`${base}/files/sort?file=${enc(file)}`, {}, (ev, d) => { if (ev === "progress") setSorting(d); })
      .then(() => { setSorting(null); refetch(); qc.invalidateQueries({ queryKey: ["setup", slug] }); })
      .catch((e) => { setSorting(null); setSortError((e as Error).message); });
  }, [unsorted, file]); // eslint-disable-line react-hooks/exhaustive-deps

  if (sortError) return <ErrorNote error={new Error(`Could not sort the pages of ${file}: ${sortError}`)} />;
  if (sorting || unsorted) {
    return (
      <div className="pp-sorting">
        <Spinner size={18} />
        <div><b>Sorting the pages of {file}</b>
          <div className="small mute">{sorting?.of ? `Page ${sorting.done} of ${sorting.of}. ` : ""}Each page is sorted once, by its sheet number, its titles and the PDF's bookmarks; every step then picks from it.</div>
          {sorting?.of ? <div className="setup-prog" style={{ marginTop: 8 }}><div className="bar"><i style={{ width: `${Math.round(100 * sorting.done / sorting.of)}%` }} /></div></div> : null}
        </div>
      </div>
    );
  }
  if (error) return <ErrorNote error={error} />;
  if (!data || data.sorted === false) return <Loading what={`Opening the pages of ${file}`} />;
  return <Grid key={`${file}:${data.pick?.at ?? "new"}`} v={data} slug={slug} base={base} step={step} files={files} onFile={onFile} onSaved={onSaved} busy={busy} />;
}

function Grid({ v, slug, base, step, files, onFile, onSaved, busy }: {
  v: PageView; slug: string; base: string; step: string; files: string[]; onFile: (f: string) => void;
  onSaved: (b: Building, next: string | null) => void; busy: boolean;
}) {
  const qc = useQueryClient();
  const start = v.pick ? v.pick.pages : v.suggested;
  const [on, setOn] = useState<Set<number>>(() => new Set(start));
  const [settled, setSettled] = useState<Set<number>>(() => new Set(v.pick ? v.pages.map((p) => p.page) : []));
  const checks = v.pages.filter((p) => p.check && !settled.has(p.page));
  const [filter, setFilter] = useState<Filter>(() => (v.n > 16 && v.suggested.length && !v.dedicated ? "ticked" : "all"));
  const [open, setOpen] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const rows = useMemo(() => v.pages.filter((p) => filter === "all" ? true : filter === "check" ? p.check : on.has(p.page) || p.suggested), [v, filter, on]);
  const nCheck = v.pages.filter((p) => p.check).length;
  const sug = v.pages.filter((p) => p.suggested);
  const how = Object.entries(sug.reduce<Record<string, number>>((a, p) => ({ ...a, [p.by]: (a[p.by] ?? 0) + 1 }), {}));
  const same = v.pick != null && v.pick.pages.length === on.size && v.pick.pages.every((p) => on.has(p));
  const others = files.filter((f) => f !== v.file);

  const toggle = (n: number, to?: boolean) => setOn((s) => {
    const x = new Set(s);
    if (to ?? !x.has(n)) x.add(n); else x.delete(n);
    return x;
  });
  const settle = (n: number, keep: boolean) => { toggle(n, keep); setSettled((s) => new Set(s).add(n)); };
  const thumb = (n: number, w: number) => `${base}/doc/page.jpg?file=${enc(v.file)}&page=${n}&width=${w}`;

  const save = async () => {
    setSaving(true);
    setErr(null);
    try {
      const b = await send<Building>("POST", `${base}/steps/${step}/pages`, { file: v.file, pages: [...on].sort((a, c) => a - c) });
      qc.invalidateQueries({ queryKey: ["page-view", slug] });
      const s = b.steps.find((x) => x.id === step);
      const next = s?.files.find((f) => f.pdf && f.picked == null && f.name !== v.file)?.name ?? null;
      onSaved(b, next);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="pp"><div className="pp-in">
      <aside className="pp-side">
        {others.length > 0 && (
          <select className="input" value={v.file} onChange={(e) => onFile(e.target.value)} aria-label="File">
            {files.map((f) => <option key={f}>{f}</option>)}
          </select>
        )}
        <p className="small" style={{ margin: 0 }}>
          {v.dedicated
            ? <>This is the {v.noun} document added to this step: its <b>{sug.length} pages</b> are ticked. Untick a page to leave it out.</>
            : sug.length
              ? <>We found <b>{sug.length} of {v.n} pages</b> that look like {v.noun} and ticked them. Untick a page to leave it out, or tick any other page. Only ticked pages are read.</>
              : <>No page of this file looks like {v.noun}. Tick the pages this step should read.</>}
        </p>
        {how.length > 0 && !v.dedicated && (
          <div className="xs mute">Found by {how.map(([by, n]) => `${FOUND_BY[by] ?? by}: ${n} page${n === 1 ? "" : "s"}`).join("; ")}.</div>
        )}
        {checks.length > 0 && (
          <div className="pp-check">
            <div className="row" style={{ gap: 6 }}><span className="badge warn">Check</span><b className="small grow">{checks.length} unsure</b>
              <button className="link xs" onClick={() => setFilter("check")}>Show {checks.length === 1 ? "it" : "them"}</button></div>
            {checks.slice(0, 4).map((p) => (
              <div key={p.page} className="col pp-check-item" style={{ gap: 4 }}>
                <button className="link small" style={{ textAlign: "left" }} onClick={() => setOpen(p.page)}>p. {p.page + 1}{p.sheet ? ` · ${p.sheet}` : ""} {p.title}</button>
                <div className="xs mute">{p.note}</div>
                <div className="row" style={{ gap: 6 }}>
                  <button className={`btn sm${on.has(p.page) ? " primary" : ""}`} onClick={() => settle(p.page, true)}>Read it here</button>
                  <button className="btn ghost sm" onClick={() => settle(p.page, false)}>Leave out</button>
                </div>
              </div>
            ))}
            {checks.length > 4 && <button className="link xs pp-check-item" style={{ alignSelf: "flex-start" }} onClick={() => setFilter("check")}>{checks.length - 4} more: show them all</button>}
          </div>
        )}
        {v.pick && <div className="xs mute">Picked by {v.pick.by}, {new Date(v.pick.at * 1000).toLocaleString()}.</div>}
      </aside>
      <div className="pp-main">
        <div className="row wrap" style={{ gap: 8 }}>
          <nav className="seg" aria-label="Which pages">
            <button className={filter === "ticked" ? "on" : ""} onClick={() => setFilter("ticked")}>Ticked<span className="count">{on.size}</span></button>
            {nCheck > 0 && <button className={filter === "check" ? "on" : ""} onClick={() => setFilter("check")}>Check<span className="count">{nCheck}</span></button>}
            <button className={filter === "all" ? "on" : ""} onClick={() => setFilter("all")}>All pages<span className="count">{v.n}</span></button>
          </nav>
          <span className="grow" />
          <button className="btn ghost sm" onClick={() => setOn(new Set(v.suggested))} title="Tick the suggested pages again">Suggested</button>
          <button className="btn ghost sm" onClick={() => setOn(new Set())}>None</button>
        </div>
        <div className="pp-grid" role="list" aria-label={`Pages of ${v.file}`}>
          {rows.map((p) => {
            const t = on.has(p.page);
            return (
              <div key={p.page} role="listitem" className={`pp-card${t ? " on" : ""}`}>
                <button className="pp-hit" onClick={() => toggle(p.page)} aria-pressed={t}
                  aria-label={`Page ${p.page + 1}${p.sheet ? `, ${p.sheet}` : ""}: ${t ? "ticked, read here" : "not read here"}`} title={p.note}>
                  <span className="pp-img"><img src={thumb(p.page, 240)} alt="" loading="lazy" /></span>
                  <span className="pp-line">
                    <span className={`pp-box${t ? " on" : ""}`}>{t && <Check size={12} strokeWidth={3} />}</span>
                    <b>p. {p.page + 1}</b><span className="mute ellipsis">{p.sheet}</span>
                  </span>
                  <span className="pp-title ellipsis">{p.title || <span className="faint">No title</span>}</span>
                </button>
                <span className="pp-tags">
                  {p.picked_in.map((s) => <span key={s} className="badge" title={`Read in ${SHORT[s]} too`}>{SHORT[s]}</span>)}
                  {p.offered_in.filter((s) => !p.picked_in.includes(s)).map((s) => <span key={s} className="badge pp-offer" title={`Looks like ${SHORT[s]}: offered there`}>{SHORT[s]}?</span>)}
                </span>
                {p.check && !settled.has(p.page) && <span className="badge warn pp-flag">Check</span>}
                <button className="btn ghost icon sm pp-zoom" onClick={() => setOpen(p.page)} title="Look at the page" aria-label={`Look at page ${p.page + 1}`}><Maximize2 size={13} /></button>
              </div>
            );
          })}
          {!rows.length && <div className="small mute">No page here. Show <button className="link" onClick={() => setFilter("all")}>all pages</button>.</div>}
        </div>
        <div className="pp-foot">
          <span className="xs mute grow">{on.size} of {v.n} pages ticked · the facts keep the file's page numbers{err ? <span className="bad"> · {err}</span> : null}</span>
          {same && <span className="xs" style={{ color: "var(--good)" }}><Check size={12} /> Saved</span>}
          <button className="btn primary" disabled={busy || saving || (!on.size && !v.pick)} onClick={save}>
            {saving ? <Spinner size={14} /> : <Play size={14} />}
            {files.some((f) => f !== v.file) ? `Save ${on.size} pages` : same ? `Read ${on.size} pages again` : `Read ${on.size} page${on.size === 1 ? "" : "s"}`}
          </button>
        </div>
      </div>
      </div>
      {open != null && <Preview v={v} n={open} on={on.has(open)} thumb={thumb} onToggle={() => settle(open, !on.has(open))} onGo={setOpen} />}
    </div>
  );
}

function Preview({ v, n, on, thumb, onToggle, onGo }: {
  v: PageView; n: number; on: boolean; thumb: (n: number, w: number) => string; onToggle: () => void; onGo: (n: number | null) => void;
}) {
  const p = v.pages[n];
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.key === "Escape") onGo(null);
      else if (e.key === "ArrowLeft" && n > 0) onGo(n - 1);
      else if (e.key === "ArrowRight" && n < v.n - 1) onGo(n + 1);
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [n, v.n, onGo]);
  return (
    <div className="pp-preview" role="dialog" aria-label={`Page ${n + 1}`}>
      <div className="row" style={{ gap: 8 }}>
        <button className="btn ghost icon sm" disabled={n === 0} onClick={() => onGo(n - 1)} aria-label="Previous page"><ChevronLeft size={16} /></button>
        <b>p. {n + 1}</b><span className="mute">{p.sheet}</span><span className="ellipsis grow">{p.title}</span>
        {p.check && <span className="badge warn">Check</span>}
        <button className="btn ghost icon sm" disabled={n >= v.n - 1} onClick={() => onGo(n + 1)} aria-label="Next page"><ChevronRight size={16} /></button>
        <button className={`btn sm${on ? " primary" : ""}`} onClick={onToggle}>{on ? <><Check size={14} /> Read here</> : "Read it here"}</button>
        <button className="btn ghost icon sm" onClick={() => onGo(null)} aria-label="Close"><X size={16} /></button>
      </div>
      <div className="xs mute">{p.note}</div>
      <div className="pp-big"><img src={thumb(n, 1400)} alt={`Page ${n + 1}`} /></div>
    </div>
  );
}
