// Use cases (the agent tours). First, Voice commands (VoiceTour.tsx): what you can say to the agent today, played as worked examples
// on the real viewers. Then an agent answering a real question by walking Alpha's knowledge graph: the chips switch the
// use case (root cause, functional test, impact, tribal knowledge); each of those is its own page (agent_tour.html,
// use_cases.html), served by api/overview.py in the app's theme. The tours always run on Alpha (names + folders).
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { Bot } from "lucide-react";
import { get } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, ViewerFrame } from "../../ui";
import { Chips } from "../shared/Table";
import { Page } from "../../shell/PageLayout";
import { VoiceTour } from "./VoiceTour";

const VOICE = { key: "voice", label: "Voice commands", caption: "" };

type TourData = { project: string; project_label: string; mapped: boolean; map_command: string;
  cases: { key: string; label: string; caption: string }[] };

export function Tour() {
  const { theme } = useApp();
  const [sp, setSp] = useSearchParams();
  const { data, error, isLoading } = useQuery({ queryKey: ["overview-tour"], queryFn: () => get<TourData>("/api/overview/tour") });
  const key = sp.get("case") ?? "voice";
  const cases = data ? [VOICE, ...data.cases] : [];
  const c = cases.find((x) => x.key === key) ?? cases[0];
  usePublishScreen({ page: "tour", title: `Use cases${c ? ` · ${c.label}` : ""}` });
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data || !c) return <Loading what="Reading the tours" />;
  if (!data.mapped)
    return (
      <Page>
        <Empty icon={<Bot size={22} />} title={`The tours run on ${data.project_label}`}>
          It is not mapped yet. Run <code>{data.map_command}</code>.
        </Empty>
      </Page>
    );
  return (
    <Page full className="fade-in">
      <div className="row wrap" style={{ gap: 12, marginBottom: 10 }}>
        <Chips value={c.key} onChange={(k) => setSp({ case: k }, { replace: true })}
          options={cases.map((x) => [x.key, x.label] as [string, string])} />
      </div>
      {c.key === "voice" ? <VoiceTour key={theme} /> : <>
      <ViewerFrame ai key={`${c.key}-${theme}`} src={`/api/overview/tour/page?case=${c.key}&theme=${theme}`} title={`${c.label} tour`} />
      <p className="xs mute" style={{ marginTop: 8 }}>
        {c.key === "root" ? c.caption : `Scripted agent over the knowledge graph of Project Haystack site Alpha (names and folders only). ${c.caption}`}
      </p>
      </>}
    </Page>
  );
}
