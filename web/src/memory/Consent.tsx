// Asked once, the first time a person uses the app: may their work be recorded? (journal.py). Until they answer,
// nothing is recorded. They can switch it off later on the Memory page (Your journal). Mounted outside the router
// (main.tsx), so its one link is a plain one.
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Brain } from "lucide-react";
import { send } from "../api/client";
import { useConsent, type Consent } from "./api";
import "./memory.css";

export function useSetRecording() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (recording: boolean) => send<Consent>("POST", "/api/memory/consent", { recording }),
    onSuccess: (c) => {
      qc.setQueryData(["consent"], c);
      qc.invalidateQueries({ queryKey: ["memory-journal"] });
    },
  });
}

export function ConsentAsk() {
  const { data } = useConsent();
  const set = useSetRecording();
  const [later, setLater] = useState(false);
  if (!data || data.asked || later) return null;
  return (
    <div className="consent card fade-in" role="dialog" aria-labelledby="consent-title">
      <div className="row" style={{ gap: 10, alignItems: "flex-start" }}>
        <Brain size={20} style={{ color: "var(--violet)", flex: "none", marginTop: 2 }} />
        <div className="col" style={{ gap: 6 }}>
          <b id="consent-title">May we record your work?</b>
          <div className="small text2">
            {data.why} {data.how}
          </div>
          <div className="small text2">
            With your yes, each review decision, setup answer and question to the agent goes into your own journal. Only
            you see it in full; you can delete entries or switch recording off at any time on the <a className="link" href="/memory?tab=journal">Memory page</a>.
          </div>
          <div className="row" style={{ gap: 6, marginTop: 4 }}>
            <button className="btn primary sm" disabled={set.isPending} onClick={() => set.mutate(true)}>Yes, record my work</button>
            <button className="btn sm" disabled={set.isPending} onClick={() => set.mutate(false)}>No</button>
            <button className="btn ghost sm" onClick={() => setLater(true)}>Ask me later</button>
          </div>
        </div>
      </div>
    </div>
  );
}
