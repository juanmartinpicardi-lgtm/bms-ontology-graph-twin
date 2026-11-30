// Memory (plan-delivery §6.4, D5): the shapes /api/memory returns and the hooks the pages share.
// For D3 (I/O plan) and D4 (agent proposals): call `recordAction` for an action your own route does not record,
// and show the asks any response carries with `useSaveAsRule` + <SaveAsRule /> (SaveAsRule.tsx).
import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get, send } from "../api/client";

export type Choice = { key: string; scope: string | null; label: string };

/** A pending "Save this as a rule?" (curator.asks): what it says, why, and where it can be saved. */
export interface Ask {
  id: string;
  project: string;
  scope: string;
  question: string;
  why: string;
  choices: Choice[];
  payload: { kind: string; title?: string; entry: Record<string, unknown> };
  evidence: Record<string, any>[];
  checks: Record<string, any>;
}

export interface MemItem {
  id: string;
  lane: "remembered" | "rule";
  scope: string;
  kind: string;
  text: string;
  status: "active" | "paused" | "retired";
  author: string;
  method: string;
  created: string;
  source: Record<string, any>;
  locked: boolean;
  used: number;
  file: string;
  editable: string[];
  fields: Record<string, any>;
  taught_here: boolean;
  taught_by: string;
}

export interface Evidence {
  kind: string;
  id: string;
  person: string;
  text: string;
  link: string | null;
}

export interface ItemDetail extends MemItem {
  evidence: Evidence[];
  history: { id: string; kind: string; action: string; person: string; summary: string; created_at: string }[];
  proposal: null | { id: string; project: string; why: string; decided_by: string; decided_at: string; title: string; dev_score?: any };
}

export interface Episode {
  id: string;
  kind: string;
  action: string;
  project: string;
  person: string;
  summary: string;
  detail?: Record<string, any>;
  created_at: string;
  own?: boolean;
}

export interface Consent {
  person: string;
  name: string;
  asked: boolean;
  recording: boolean;
  journal: { total: number; by_kind: Record<string, number> };
  why: string;
  how: string;
}

export type Used = { ref: string; id: string | null; scope: string; text: string; status: string; lane: "rule" | "convention" };

export const memoryKeys = ["memory", "memory-items", "memory-item", "memory-pending", "memory-asks", "memory-activity", "memory-journal", "consent"];

export function useConsent() {
  return useQuery({ queryKey: ["consent"], queryFn: () => get<Consent>("/api/memory/consent"), staleTime: 60_000 });
}

/** Record one action in the signed-in person's journal (only once they agreed) and get the asks it touched.
 *  `rule` ({area, when, then}) makes it a signed edit: the same edit twice comes back as an ask. */
export function recordAction(body: {
  kind: "io_plan" | "edit" | "agent" | "teach" | "review" | "setup_answer";
  summary: string;
  project?: string;
  action?: string;
  detail?: Record<string, unknown>;
  rule?: { area: string; when: Record<string, unknown>; then: Record<string, unknown> };
}) {
  return send<{ episode: string | null; asks: Ask[] }>("POST", "/api/memory/episodes", body);
}

/** The asks a screen collects from its responses (`take(r.asks)`), shown with <SaveAsRule {...rule} />. */
export function useSaveAsRule() {
  const [asks, setAsks] = useState<Ask[]>([]);
  const take = useCallback((more?: Ask[] | null) => {
    if (!more?.length) return;
    setAsks((old) => [...old.filter((a) => !more.some((m) => m.id === a.id)), ...more]);
  }, []);
  const done = useCallback((id: string) => setAsks((old) => old.filter((a) => a.id !== id)), []);
  return { asks, take, done };
}
