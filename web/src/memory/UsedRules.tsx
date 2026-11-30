// "Used rule X" where a fact appears: its provenance names the rules that decided it (attrs.convention on a graph
// node, `rules` on a setup fact, the same on a D3 row). Each links to the rule on the Memory page.
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { BookMarked } from "lucide-react";
import { get } from "../api/client";
import type { Used } from "./api";

export function UsedRules({ refs, compact }: { refs?: string[] | string | null; compact?: boolean }) {
  const list = (Array.isArray(refs) ? refs : refs ? [refs] : []).filter(Boolean);
  const key = list.join("|");
  const { data } = useQuery({
    queryKey: ["memory", "used", key],
    queryFn: () => get<{ used: Used[] }>(`/api/memory/rules/used?${list.map((r) => `refs=${encodeURIComponent(r)}`).join("&")}`),
    enabled: list.length > 0,
    staleTime: 60_000,
  });
  if (!list.length || !data?.used.length) return null;
  return (
    <div className="col" style={{ gap: 4 }}>
      {data.used.map((u) => (
        <div key={u.ref} className="row xs" style={{ gap: 6, alignItems: "flex-start" }} title={u.ref}>
          <BookMarked size={13} style={{ flex: "none", marginTop: 1, color: "var(--violet)" }} />
          <span>
            {u.id ? (
              <>Used rule <Link className="link mono" to={`/memory?item=${encodeURIComponent(u.id)}`}>{u.id}</Link></>
            ) : (
              <>Used a convention</>
            )}
            {!compact && <span className="mute">: {u.text}</span>}
            {u.status === "paused" && <span className="badge warn" style={{ marginLeft: 6 }}>paused now</span>}
          </span>
        </div>
      ))}
    </div>
  );
}
