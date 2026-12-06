// Feedback: what a tester tells the product team (src/projectmodel/feedback.py, api/feedback.py).
// This holds what the whole app shares about it: whether feedback mode is on and its draft, the thing the person
// pointed at, whether the interview or the report is open. The shell wraps the app in <Feedback>, so the top bar's
// button, the frame around the screen, the agent dock and the Feedback page all read the same state.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, send, upload } from "../api/client";
import type { Project } from "../api/types";
import { useApp, type Ref, type Screen } from "../state";
import { snapshot } from "../dock/screen";
import { feedbackSound } from "./sound";

export const KINDS = ["Idea", "Problem", "Question", "Praise", "Note"] as const;
export const STATUSES = ["New", "Seen", "Planned", "Shipped", "Won't do"] as const;
export type Kind = (typeof KINDS)[number];
export type Stand = (typeof STATUSES)[number];
export const STAND_BADGE: Record<string, string> = { New: "accent", Seen: "", Planned: "warn", Shipped: "good", "Won't do": "" };

export type Pin = { label: string; role: string; x: number; y: number };
export type FbScreen = {
  path: string; page: string; title: string; project: string; project_name: string; focus: Ref | null; floor: Ref | null;
  document: Ref | null; setup_step: Ref | null; selection: Ref[]; seen: string; size: [number, number] | null; theme: string;
};
export type FbNote = {
  id: string; kind: Kind; text: string; why: string; follow_up: string; place: string; area: string; screen: FbScreen | null;
  pin: Pin | null; via: "text" | "voice" | "interview" | "added"; status: Stand; at: string;
};
export type FbFile = { id: string; name: string; size: number; type: string; at: string };
export type FbDoc = {
  id: string; person: string; name: string; how: "mode" | "interview" | "files"; how_words: string; status: "draft" | "sent";
  title: string; summary: string; items: FbNote[]; quotes: string[]; files: FbFile[]; files_status: Stand;
  reply: { text: string; by: string; at: string } | null; comments: { text: string; at: string }[];
  created_at: string; updated_at: string; sent_at: string | null; mine: boolean; seconds: number; written_by?: string | null;
};
export type FbSummary = {
  id: string; person: string; name: string; how: FbDoc["how"]; status: FbDoc["status"]; title: string; created_at: string;
  updated_at: string; sent_at: string | null; points: number; files: number; states: Record<string, number>; replied: boolean;
};
export type Mine = { mine: FbSummary[]; admin: boolean; new: number };
export const HOW_WORDS: Record<FbDoc["how"], string> = { mode: "Feedback mode", interview: "Interview", files: "Files" };

export const useMyFeedback = () => useQuery({ queryKey: ["feedback", "mine"], queryFn: () => get<Mine>("/api/feedback"), staleTime: 30_000, refetchInterval: 120_000 });

/** "1 planned · 2 seen": where a feedback's points stand, in words. */
export const standWords = (s: FbSummary) => s.status === "draft" ? "Draft"
  : STATUSES.filter((k) => s.states[k]).map((k) => `${s.states[k]} ${k.toLowerCase()}`).join(" · ");
export const whatWords = (s: { points: number; files: number }) =>
  [s.points && `${s.points} ${s.points === 1 ? "point" : "points"}`, s.files && `${s.files} ${s.files === 1 ? "file" : "files"}`].filter(Boolean).join(" · ");

type Ctx = {
  /** feedback mode */
  on: boolean; doc: FbDoc | null; since: number;
  enter: () => Promise<void>;
  /** the mode was just turned on by the person (not brought back by a reload): the dock starts the call and the agent
   *  welcomes them aloud, once */
  hello: boolean; helloDone: () => void;
  finish: () => void;                    // leave the mode and open the report
  leave: () => void;                     // leave the mode; the notes stay as a draft in My feedback
  addNote: (text: string, o?: { via?: "text" | "voice"; kind?: string; why?: string }) => Promise<{ note: FbNote; n: number }>;
  setWhy: (id: string, why: string) => Promise<void>;
  setKind: (id: string, kind: Kind) => Promise<void>;
  dropNote: (id: string) => Promise<void>;
  addFiles: (files: File[]) => Promise<void>;
  pin: Pin | null; setPin: (p: Pin | null) => void;
  level: number; setLevel: (n: number) => void;   // how loud the frame is: 0 at rest, 1 while the person speaks
  /** the interview */
  interview: boolean; startInterview: () => void; endInterview: () => void;
  /** the report (a draft, to edit and send) */
  report: FbDoc | null; openReport: (d: FbDoc | string) => Promise<void>; closeReport: () => void;
  sendFiles: (files: File[]) => Promise<void>;     // files only: a draft with them, opened as a report
  capture: () => FbScreen;
};
const C = createContext<Ctx | null>(null);
export function useFeedback() {
  const c = useContext(C);
  if (!c) throw new Error("useFeedback outside <Feedback>");
  return c;
}

const KEY = "pm.fb.mode"; // the draft feedback mode is filling, so a reload doesn't lose the mode

export function Feedback({ children }: { children: ReactNode }) {
  const { screen, setDockOpen, toast, theme } = useApp();
  const qc = useQueryClient();
  const nav = useNavigate();
  const screenRef = useRef<Screen>(screen);
  screenRef.current = screen;
  const { data: projects } = useQuery({ queryKey: ["projects"], queryFn: () => get<{ projects: Project[] }>("/api/projects"), staleTime: 60_000 });
  const projectsRef = useRef(projects);
  projectsRef.current = projects;

  const [doc, setDoc] = useState<FbDoc | null>(null);
  const [on, setOn] = useState(false);
  const [since, setSince] = useState(0);
  const [hello, setHello] = useState(false);
  const helloDone = useCallback(() => setHello(false), []);
  const [pin, setPin] = useState<Pin | null>(null);
  const [level, setLevel] = useState(0);
  const [interview, setInterview] = useState(false);
  const [report, setReport] = useState<FbDoc | null>(null);
  const docRef = useRef<FbDoc | null>(null);
  docRef.current = doc;
  const pinRef = useRef<Pin | null>(null);
  pinRef.current = pin;
  const again = useCallback(() => qc.invalidateQueries({ queryKey: ["feedback"] }), [qc]);

  const capture = useCallback((): FbScreen => {
    const s = screenRef.current;
    const m = location.pathname.match(/^\/p\/([^/]+)\/([^/]+)/);
    const project = s.project ?? (m ? `${decodeURIComponent(m[1])}/${decodeURIComponent(m[2])}` : "");
    let seen = "";
    try { seen = JSON.stringify(snapshot(s, 30)).slice(0, 1500); } catch { /* the picture is a help, not a need */ }
    return {
      path: location.pathname + location.search, page: s.page, title: s.title || document.title.replace(/ · Graph Builder$/, ""),
      project: project || "", project_name: (project && projectsRef.current?.projects.find((p) => p.id === project)?.name) || (project ? project.split("/")[0] : ""),
      focus: s.focus ?? null, floor: s.floor ?? null, document: s.document ?? null, setup_step: s.setup_step ?? null,
      selection: (s.selection ?? []).slice(0, 8), seen, size: [window.innerWidth, window.innerHeight], theme,
    };
  }, [theme]);

  // the mode comes back after a reload, with its notes
  useEffect(() => {
    let id = "";
    try { id = sessionStorage.getItem(KEY) ?? ""; } catch { /* private mode */ }
    if (!id) return;
    get<FbDoc>(`/api/feedback/${id}`).then((d) => {
      if (d.status !== "draft") throw new Error("sent");
      setDoc(d); setOn(true); setSince(Date.now());
    }).catch(() => { try { sessionStorage.removeItem(KEY); } catch { /* */ } });
  }, []);
  useEffect(() => {
    document.body.classList.toggle("fb-on", on);
    return () => document.body.classList.remove("fb-on");
  }, [on]);

  const stop = () => { setOn(false); setHello(false); setPin(null); setLevel(0); try { sessionStorage.removeItem(KEY); } catch { /* */ } };
  const enter = useCallback(async () => {
    if (on) { setDockOpen(true); return; }
    setInterview(false);
    try {
      const d = await send<FbDoc>("POST", "/api/feedback", { how: "mode" });
      setDoc(d); setOn(true); setSince(Date.now()); setDockOpen(true);
      feedbackSound();
      setHello(true);
      try { sessionStorage.setItem(KEY, d.id); } catch { /* */ }
    } catch (e) {
      toast(`Feedback mode could not start: ${(e as Error).message}`);
    }
  }, [on, setDockOpen, toast]);

  const openReport = useCallback(async (d: FbDoc | string) => {
    try {
      setReport(typeof d === "string" ? await get<FbDoc>(`/api/feedback/${d}`) : d);
    } catch (e) {
      toast(`The report could not open: ${(e as Error).message}`);
    }
  }, [toast]);

  const finish = useCallback(() => {
    const d = docRef.current;
    stop();
    setDoc(null);
    if (!d) return;
    if (!d.items.length && !d.files.length) {
      void send("DELETE", `/api/feedback/${d.id}`).catch(() => {}).then(again);
      toast("Feedback mode is off. Nothing was noted, so nothing was kept.");
      return;
    }
    void openReport(d.id);
    void again();
  }, [again, openReport, toast]);

  const leave = useCallback(() => {
    const d = docRef.current;
    stop();
    setDoc(null);
    if (!d) return;
    if (!d.items.length && !d.files.length) { void send("DELETE", `/api/feedback/${d.id}`).catch(() => {}).then(again); return; }
    void again();
    toast("Feedback mode is off. Your notes are a draft in My feedback.", { label: "Open", run: () => nav("/feedback?tab=mine") });
  }, [again, nav, toast]);

  const patchNote = (n: FbNote) => setDoc((d) => d && { ...d, items: d.items.map((x) => (x.id === n.id ? n : x)) });
  const addNote: Ctx["addNote"] = useCallback(async (text, o = {}) => {
    const d = docRef.current;
    if (!d) throw new Error("Feedback mode is off.");
    const p = pinRef.current;
    setPin(null);
    const r = await send<{ note: FbNote; n: number }>("POST", `/api/feedback/${d.id}/notes`,
      { text, screen: capture(), pin: p, via: o.via ?? "text", kind: o.kind, why: o.why ?? "", ask: !o.kind });
    setDoc((x) => x && { ...x, items: [...x.items, r.note] });
    return r;
  }, [capture]);
  const editNote = async (id: string, body: Record<string, string>) => {
    const d = docRef.current;
    if (!d) return;
    patchNote((await send<{ note: FbNote }>("PATCH", `/api/feedback/${d.id}/notes/${id}`, body)).note);
  };
  const setWhy = useCallback((id: string, why: string) => editNote(id, { why }), []);
  const setKind = useCallback((id: string, kind: Kind) => editNote(id, { kind }), []);
  const dropNote = useCallback(async (id: string) => {
    const d = docRef.current;
    if (!d) return;
    await send("DELETE", `/api/feedback/${d.id}/notes/${id}`);
    setDoc((x) => x && { ...x, items: x.items.filter((i) => i.id !== id) });
  }, []);
  const addFiles = useCallback(async (files: File[]) => {
    const d = docRef.current;
    if (!d || !files.length) return;
    try {
      const out = await upload<FbDoc>(`/api/feedback/${d.id}/files`, files);
      setDoc((x) => x && { ...x, files: out.files });
      toast(`${files.length === 1 ? files[0].name : `${files.length} files`} attached to your feedback.`);
    } catch (e) {
      toast(`Not attached: ${(e as Error).message}`);
    }
  }, [toast]);
  const sendFiles = useCallback(async (files: File[]) => {
    if (!files.length) return;
    try {
      const d = await send<FbDoc>("POST", "/api/feedback", { how: "files" });
      try {
        setReport(await upload<FbDoc>(`/api/feedback/${d.id}/files`, files));
      } catch (e) {
        await send("DELETE", `/api/feedback/${d.id}`).catch(() => {});
        throw e;
      }
      void again();
    } catch (e) {
      toast(`The files were not taken: ${(e as Error).message}`);
    }
  }, [again, toast]);

  const value = useMemo<Ctx>(() => ({
    on, doc, since, enter, hello, helloDone, finish, leave, addNote, setWhy, setKind, dropNote, addFiles, pin, setPin, level, setLevel,
    interview, startInterview: () => { if (docRef.current) leave(); setInterview(true); }, endInterview: () => setInterview(false),
    report, openReport, closeReport: () => { setReport(null); void again(); }, sendFiles, capture,
  }), [on, doc, since, enter, hello, helloDone, finish, leave, addNote, setWhy, setKind, dropNote, addFiles, pin, level, interview, report, openReport, sendFiles, capture, again]);
  return <C.Provider value={value}>{children}</C.Provider>;
}
