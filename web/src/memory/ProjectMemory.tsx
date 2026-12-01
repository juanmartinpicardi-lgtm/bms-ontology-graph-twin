// A project's Memory section: what applies here, from global down to this site, and what this project taught.
// Memory learns from the project's tribal knowledge too (its naming notes and conventions files), on one click.
import { Link } from "react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookOpenCheck } from "lucide-react";
import { send } from "../api/client";
import { useProjectId } from "../pages/project/ProjectLayout";
import { useApp, usePublishScreen } from "../state";
import { ErrorNote, Loading } from "../ui";
import { memoryKeys } from "./api";
import { ScopeGroups, WhyBox } from "./Entry";
import { Activity, Pending, Teach, useItems } from "./MemoryPage";
import "./memory.css";
import { Page } from "../shell/PageLayout";

export function ProjectMemory() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, error, isLoading } = useItems(project);
  usePublishScreen({ page: "project-memory", title: "Memory", project });
  const learn = useMutation({
    mutationFn: () => send<{ remembered: number; proposals: string[]; skipped: { why: string }[] }>("POST", "/api/memory/learn", { project }),
    onSuccess: (r) => {
      toast(`Read the tribal knowledge: ${r.remembered} new ${r.remembered === 1 ? "fact" : "facts"} remembered, ${r.proposals.length} ${r.proposals.length === 1 ? "rule" : "rules"} to decide.`);
      memoryKeys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
    onError: (e) => toast(`Could not read it: ${(e as Error).message}`),
  });
  const here = data?.items.filter((i) => i.taught_here) ?? [];
  const scopes = data?.items ? [...new Set(data.items.map((i) => i.scope))] : [];
  const site = `site/${project.split("/")[0]}`;
  return (
    <Page>
      <WhyBox why={data?.why} how={data?.how} />
      {error && <ErrorNote error={error} />}
      {isLoading && <Loading what="Reading what applies here" />}
      {data && (
        <>
          <section style={{ marginBottom: 22 }}>
            <div className="row" style={{ marginBottom: 8 }}>
              <h2 className="grow" style={{ fontSize: "var(--fs-md)" }}>Waiting for you</h2>
            </div>
            <Pending project={project} />
          </section>

          <section style={{ marginBottom: 22 }}>
            <div className="row wrap" style={{ marginBottom: 8, gap: 8 }}>
              <h2 className="grow" style={{ fontSize: "var(--fs-md)" }}>What this project taught</h2>
              <button className="btn sm" disabled={learn.isPending} onClick={() => learn.mutate()}
                title="Naming notes become remembered facts, or proposed abbreviations; conventions files become facts">
                <BookOpenCheck size={14} /> Read this project's tribal knowledge
              </button>
            </div>
            <ScopeGroups items={here} project={project} empty="Nothing yet. Fixes made twice here, rules saved from them, and notes read into memory show here." />
          </section>

          <section style={{ marginBottom: 22 }}>
            <h2 style={{ fontSize: "var(--fs-md)", marginBottom: 4 }}>What applies here</h2>
            <p className="small mute" style={{ marginTop: 0 }}>From everywhere down to this site. A paused entry stays listed but is not used. The tribal knowledge pages keep the notes as they were said; this is what the app acts on.</p>
            <Teach project={project} scopes={[...new Set(["global", ...scopes.filter((s) => !s.startsWith("person/")), site])]} />
            <ScopeGroups items={data.items.filter((i) => !i.scope.startsWith("person/"))} project={project} />
          </section>

          <section>
            <div className="row" style={{ marginBottom: 8 }}>
              <h2 className="grow" style={{ fontSize: "var(--fs-md)" }}>Activity here</h2>
              <Link className="link small" to="/memory?tab=activity">Every project</Link>
            </div>
            <Activity project={project} />
          </section>
        </>
      )}
    </Page>
  );
}
