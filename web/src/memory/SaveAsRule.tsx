// The quiet line after an edit made twice: "Save this as a rule? This project / contractor X / everywhere / No".
// Usage (any screen, D3 and D4 included):
//   const rule = useSaveAsRule();
//   useMutation({ ..., onSuccess: (r) => rule.take(r.asks) });
//   <SaveAsRule asks={rule.asks} onDone={rule.done} />
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookmarkPlus } from "lucide-react";
import { send } from "../api/client";
import { useApp } from "../state";
import { Spinner } from "../ui";
import { memoryKeys, type Ask } from "./api";

export function SaveAsRule({ asks, onDone }: { asks: Ask[]; onDone?: (id: string) => void }) {
  if (!asks.length) return null;
  return (
    <div className="col" style={{ gap: 6 }}>
      {asks.map((a) => <AskLine key={a.id} ask={a} onDone={onDone} />)}
    </div>
  );
}

export function AskLine({ ask, onDone, detail }: { ask: Ask; onDone?: (id: string) => void; detail?: boolean }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [err, setErr] = useState<string | null>(null);
  const answer = useMutation({
    mutationFn: (choice: string) => send<{ saved: boolean; message: string }>("POST", `/api/memory/asks/${encodeURIComponent(ask.id)}`, { choice }),
    onSuccess: (r) => {
      toast(r.message);
      setErr(null);
      onDone?.(ask.id);
      memoryKeys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
    onError: (e) => setErr((e as Error).message),
  });
  const title = ask.payload.title ?? ask.id;
  return (
    <div className="ask-line fade-in" role="group" aria-label={ask.question}>
      <BookmarkPlus size={15} className="mute" style={{ flex: "none", marginTop: 3 }} />
      <div className="grow" style={{ minWidth: 0 }}>
        <div className="small">
          <b>{ask.question}</b> <span className="text2">{title}</span>
        </div>
        {detail && <div className="xs mute" style={{ marginTop: 2 }}>{ask.why}</div>}
        {err && <div className="xs" style={{ color: "var(--bad)", marginTop: 2 }}>{err}</div>}
      </div>
      <div className="row wrap" style={{ gap: 4, justifyContent: "flex-end" }}>
        {answer.isPending && <Spinner size={14} />}
        {ask.choices.map((c) => (
          <button key={c.key} className={`btn sm ${c.key === "no" ? "ghost" : ""}`} disabled={answer.isPending} aria-label={c.label}
            onClick={() => answer.mutate(c.key)} title={c.scope ? `Save it for ${c.scope}` : "Don't save it; it will not be asked again"}>
            {c.label}
          </button>
        ))}
      </div>
    </div>
  );
}
