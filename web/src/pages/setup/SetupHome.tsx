// Add a building: start from one of the example projects, or from your own documents. Buildings in progress below.
import { useState } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Building2, FileStack, MapPin, Plus, Trash2 } from "lucide-react";
import { get, send } from "../../api/client";
import type { Building, Example, SetupStep } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { Page } from "../../shell/PageLayout";
import { progress, type InProgress } from "./progress";

type Index = { buildings: InProgress[]; examples: Example[]; steps: SetupStep[] };

export function SetupHome() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["setup"], queryFn: () => get<Index>("/api/setup") });
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  usePublishScreen({ page: "Add_building", title: "Add a building" });

  const create = useMutation({
    mutationFn: (b: { name: string; address?: string; example?: string }) => send<Building>("POST", "/api/setup", b),
    onSuccess: (b) => { qc.invalidateQueries({ queryKey: ["setup"] }); nav(`/setup/${b.slug}`); },
    onError: (e) => toast(`Could not start: ${(e as Error).message}`),
  });
  const remove = useMutation({
    mutationFn: (slug: string) => send("DELETE", `/api/setup/${encodeURIComponent(slug)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["setup"] }),
  });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading />;
  return (
    <Page intro={<>Give it the documents you have, one kind at a time. Each step reads them, builds part of the graph, and asks you only what it cannot tell.</>}>

      <ol className="steps-line">
        {data.steps.map((s) => <li key={s.id}><span className="n">{s.n}</span>{s.title}</li>)}
      </ol>

      <h3 style={{ margin: "22px 0 10px" }}>Try it with an example project</h3>
      <div className="grid-cards">
        {data.examples.map((ex) => (
          <div key={ex.slug} className="card pcard" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 8 }}>
            <div className="row"><Building2 size={18} className="mute" /><b className="grow">{ex.name}</b></div>
            {ex.plans_only && <div><span className="badge warn" title="This example only has documents for the floor plans step">Floor plans only · not a complete package</span></div>}
            <div className="small mute row" style={{ gap: 4 }}><MapPin size={13} /> {ex.place} · {ex.kind}</div>
            <div className="small">{ex.blurb}</div>
            <div className="xs mute">{ex.plans_only ? "Floor plans" : `${Object.keys(ex.docs).length} documents`} ready · {ex.owner}</div>
            {ex.notes.map((n) => <div key={n} className="xs mute">{n}</div>)}
            <span className="grow" />
            {(() => {
              // started before: continue it (the list is newest first); a new copy only when asked (ux-review F4)
              const last = data.buildings.find((b) => b.example === ex.slug);
              const start = (
                <button className={`btn ${last ? "ghost" : "primary"} sm`} disabled={create.isPending}
                  onClick={() => (!last || confirm(`Start another copy of ${ex.name}? The one you started ${fmtWhen(last.created)} stays as it is.`))
                    && create.mutate({ name: ex.name, address: ex.address, example: ex.slug })}>
                  {create.isPending && create.variables?.example === ex.slug ? <Spinner size={14} /> : last ? <Plus size={14} /> : <ArrowRight size={14} />}
                  {last ? " Start a new copy" : " Start with this one"}
                </button>
              );
              if (!last) return <div className="row">{start}</div>;
              return (
                <div className="col" style={{ gap: 6, alignItems: "flex-start" }}>
                  <span className="xs mute">You started it {fmtWhen(last.created)}: {progress(last)}</span>
                  <div className="row wrap" style={{ gap: 6 }}>
                    <button className="btn primary sm" onClick={() => nav(`/setup/${last.slug}`)}><ArrowRight size={14} /> Continue where you left off</button>
                    {start}
                  </div>
                </div>
              );
            })()}
          </div>
        ))}
      </div>

      <h3 style={{ margin: "26px 0 10px" }}>Or your own building</h3>
      <form className="card row wrap" style={{ padding: 14, gap: 8 }} onSubmit={(e) => { e.preventDefault(); name.trim() && create.mutate({ name, address }); }}>
        <input className="input" style={{ width: 260 }} placeholder="Building name" value={name} onChange={(e) => setName(e.target.value)} />
        <input className="input grow" style={{ minWidth: 240 }} placeholder="Address (you can find it on a map next)" value={address} onChange={(e) => setAddress(e.target.value)} />
        <button className="btn primary" disabled={!name.trim() || create.isPending}><Plus size={15} /> Start</button>
      </form>

      {data.buildings.length > 0 && (
        <>
          <h3 style={{ margin: "26px 0 10px" }}>In progress</h3>
          <div className="card">
            <table className="plain">
              <tbody>
                {data.buildings.map((b) => (
                  <tr key={b.slug} data-voice-row style={{ cursor: "pointer" }} onClick={() => nav(`/setup/${b.slug}`)}>
                    <td><div className="row"><FileStack size={15} className="mute" /><b>{b.name}</b>
                      {data.buildings.filter((x) => x.name === b.name).length > 1 && <span className="xs mute">started {fmtWhen(b.created)}</span>}
                    </div></td>
                    <td className="small mute">{progress(b)}</td>
                    <td className="small mute">changed {fmtWhen(b.updated)}</td>
                    <td style={{ textAlign: "right" }}>
                      <button className="btn icon ghost sm" title="Remove this building (a published project stays)" aria-label="Remove this building (a published project stays)"
                        onClick={(e) => { e.stopPropagation(); confirm(`Remove ${b.name} from the setup? Its uploads and answers go; a published project stays.`) && remove.mutate(b.slug); }}>
                        <Trash2 size={14} />
                      </button>
                      <button className="btn ghost sm">Continue <ArrowRight size={14} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Page>
  );
}
