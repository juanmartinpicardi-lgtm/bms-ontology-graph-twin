// People asking for access: the data the Admin page's Requests tab and the top bar's bell share
// (src/projectmodel/api/admin.py). The list is read again every 30 s, so a new request shows without a reload.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, send } from "../../api/client";
import type { Sent } from "./LinkNote";

export type AccessRequest = {
  id: string; ref: string; email: string; name: string; note: string; status: "waiting" | "approved" | "declined";
  createdAt: string | null; decidedAt: string | null; decidedBy: string | null; question: string | null;
  answer: string | null; answeredAt: string | null; account: "active" | "invited" | "disabled" | null;
  sameDomain: number; domain: string;
};
export type RequestBox = { requests: AccessRequest[]; waiting: number; approvedThisWeek: number; usualWaitS: number | null };

export const useRequests = (on: boolean) => useQuery({
  queryKey: ["admin", "requests"], queryFn: () => get<RequestBox>("/api/admin/requests"), enabled: on, refetchInterval: 30_000,
});

/** The links made in this visit, by request: shown again when the admin comes back to the request. They live about
 * an hour on the server; here only until the page is reloaded. */
export const sentLinks = new Map<string, Sent>();

export function useRequestActions() {
  const qc = useQueryClient();
  const again = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const path = (id: string, what: string) => `/api/admin/requests/${encodeURIComponent(id)}/${what}`;
  return {
    approve: async (r: AccessRequest) => {
      const out = await send<Sent & { request: AccessRequest }>("POST", path(r.id, "approve"));
      sentLinks.set(r.id, { link: out.link, code: out.code, expiresAt: out.expiresAt });
      await again();
      return out;
    },
    decline: async (r: AccessRequest) => { await send("POST", path(r.id, "decline")); await again(); },
    reopen: async (r: AccessRequest) => { await send("POST", path(r.id, "reopen")); sentLinks.delete(r.id); await again(); },
    ask: async (r: AccessRequest, text: string) => { await send("POST", path(r.id, "question"), { text }); await again(); },
  };
}

export const initials = (name: string) => name.split(/[\s,]+/).filter(Boolean).map((w) => w[0]).join("").slice(0, 2).toUpperCase();

/** "4 h", "2 days": how long people usually wait, in words. */
export function waitWords(s: number | null): string {
  if (s == null) return "–";
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min`;
  if (s < 48 * 3600) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} days`;
}
