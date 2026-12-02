// Settings (ux-review F13): the few things a person sets for themselves, in one place, reached from the account menu
// and the search. The theme and the recording consent are set here; the contractor format belongs to each building,
// so this page says where it lives. The agent's one picker (F17) is here too, the same as under the dock's message box.
import { useState } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import { AgentPick, type Status } from "../dock/Dock";
import { Brain, FileOutput, Monitor, Moon, Sun } from "lucide-react";
import { prefs, useApp, usePublishScreen, type ThemePref } from "../state";
import { useConsent } from "../memory/api";
import { useSetRecording } from "../memory/Consent";
import { ErrorNote } from "../ui";
import { Page } from "../shell/PageLayout";

const THEMES: [ThemePref, string, typeof Sun][] = [["system", "Same as this computer", Monitor], ["light", "Light", Sun], ["dark", "Dark", Moon]];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card" style={{ maxWidth: 720 }}>
      <div className="card-head"><h3 className="grow" style={{ textTransform: "none", letterSpacing: 0 }}>{title}</h3></div>
      <div style={{ padding: "14px 16px", display: "grid", gap: 10 }}>{children}</div>
    </section>
  );
}

export function Settings() {
  const { themePref, setThemePref, theme } = useApp();
  const consent = useConsent();
  const setRec = useSetRecording();
  const recording = !!consent.data?.recording;
  usePublishScreen({ page: "settings", title: "Settings", view: { theme: themePref, recording } });

  return (
    <Page intro="What you set here is yours: it follows you on this computer, and your journal choice follows you everywhere." style={{ display: "grid", gap: 16, alignContent: "start" }}>
      <Section title="Theme">
        <div className="seg" role="radiogroup" aria-label="Theme">
          {THEMES.map(([k, label, Icon]) => (
            <button key={k} role="radio" aria-checked={themePref === k} className={themePref === k ? "on" : ""} onClick={() => setThemePref(k)}>
              <Icon size={15} /> {label}
            </button>
          ))}
        </div>
        <div className="xs mute">Showing {theme === "dark" ? "dark" : "light"} now. The theme button in the top bar does the same.</div>
      </Section>

      <Section title="The agent">
        <AgentSetting />
      </Section>

      <Section title="Your journal">
        {consent.error ? <ErrorNote error={consent.error} /> : (
          <>
            <div className="row" style={{ gap: 10, alignItems: "center" }}>
              <Brain size={16} />
              <span className="grow small">
                {consent.isLoading ? "…" : recording
                  ? <>Your work is recorded, so the app can learn how you like things done. {consent.data!.journal.total.toLocaleString()} entries so far.</>
                  : consent.data?.asked ? "Your work is not recorded." : "You haven't said yet. Nothing is recorded until you do."}
              </span>
              <button className={`btn${recording ? "" : " primary"}`} disabled={consent.isLoading || setRec.isPending} onClick={() => setRec.mutate(!recording)}>
                {recording ? "Stop recording" : "Record my work"}
              </button>
            </div>
            {consent.data?.why && <div className="xs mute">{consent.data.why}</div>}
            <div className="xs"><Link to="/memory">See your journal on the Memory page</Link></div>
          </>
        )}
      </Section>

      <Section title="Contractor format">
        <div className="row small" style={{ gap: 10, alignItems: "center" }}>
          <FileOutput size={16} />
          <span className="grow">Each building has its own contractor format. Pick it on that building's Deliverables page, above the files.</span>
          <Link className="btn" to="/projects">Open a building</Link>
        </div>
      </Section>

      <Section title="Help">
        <div className="row small" style={{ gap: 16, flexWrap: "wrap" }}>
          <Link to="/docs">User guide</Link>
          <Link to="/how">How it works</Link>
          <Link to="/tour">Agent tour</Link>
          <span className="mute">Press <kbd>⌘K</kbd> to find a page or an action, <kbd>⌘J</kbd> to open the agent.</span>
        </div>
      </Section>
    </Page>
  );
}

function AgentSetting() {
  const { data: status } = useQuery({ queryKey: ["agent-status"], queryFn: () => get<Status>("/api/agent/status"), staleTime: 5 * 60_000 });
  const [pick, setPick] = useState(() => ({ model: prefs.get("pm.model", "auto"), route: prefs.get("pm.route", "auto") }));
  return (
    <>
      <div className="row small" style={{ gap: 10, alignItems: "center" }}>
        <span className="grow">Who answers, and how long it thinks. Auto picks the model each job does best with.</span>
        <AgentPick className="input" style={{ width: 280, flex: "none" }} status={status} model={pick.model} route={pick.route} onPick={(model, route) => {
          prefs.set("pm.model", model); prefs.set("pm.route", route); setPick({ model, route });
        }} />
      </div>
      {status && <div className="xs mute">{status.ready ? `Now answering: ${status.line}.` : status.why}</div>}
    </>
  );
}
