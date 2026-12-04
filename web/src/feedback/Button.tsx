// The top bar's Feedback button, on every page: one button, with the AI edge in the feedback greens. It opens the
// two modes (feedback mode, about what is on screen; interview mode, about the person's work), files, and the
// person's own feedback. While feedback mode is on, the pill in the middle of the top bar says so.
import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router";
import { Inbox, Paperclip, Users } from "lucide-react";
import { Popover } from "../ui";
import { VoiceBars } from "../shell/AiMark";
import { FocusIcon, PickFiles, mmss } from "./parts";
import { useFeedback, useMyFeedback } from "./state";

export function FeedbackButton() {
  const fb = useFeedback();
  const mine = useMyFeedback();
  const nav = useNavigate();
  const n = mine.data?.mine.length ?? 0;
  return (
    <Popover align="right" width={360} trigger={(open, toggle) => (
      <button className={`btn ghost sm fb-btn fb-edge${fb.on || open ? " live" : ""}`} onClick={toggle} aria-haspopup="menu" aria-expanded={open}
        title="Tell the product team what works and what doesn’t" aria-label="Feedback mode">
        <FocusIcon size={16} /> Feedback mode
      </button>
    )}>
      {(close) => (
        <div className="fb-menu" role="menu">
          <button className="pop-item" role="menuitem" onClick={() => { close(); void fb.enter(); }}>
            <FocusIcon size={18} />
            <span><b>{fb.on ? "Feedback mode is on" : "Enter feedback mode"}</b><small>About what’s on screen. Use the app as usual; say or type what you see. Each note keeps its screen.</small></span>
          </button>
          <button className="pop-item" role="menuitem" onClick={() => { close(); fb.startInterview(); }}>
            <span className="fb-ic"><VoiceBars size={18} live /></span>
            <span><b>Interview mode</b><small>About your work, not one screen. The agent asks, you talk, you get a report to change before it’s sent.</small></span>
          </button>
          <PickFiles className="pop-item q" label="Send a file" onFiles={(f) => { close(); void (fb.on ? fb.addFiles(f) : fb.sendFiles(f)); }}>
            <Paperclip size={18} />
            <span><b>Send a file</b><small>Any file: a marked-up PDF, a screenshot, a spreadsheet, a station export.</small></span>
          </PickFiles>
          <div className="pop-sep" />
          <button className="pop-item q" role="menuitem" onClick={() => { close(); nav("/feedback?tab=mine"); }}>
            <Inbox size={18} />
            <span><b>My feedback</b><small>{n ? `${n} sent or in draft. See where each one stands.` : "What you sent, and where each point stands."}</small></span>
          </button>
          {mine.data?.admin && (
            <button className="pop-item q" role="menuitem" onClick={() => { close(); nav("/feedback?tab=inbox"); }}>
              <Users size={18} />
              <span><b>Feedback inbox</b><small>{mine.data.new ? `${mine.data.new} new from testers` : "Nothing new from testers"}</small></span>
            </button>
          )}
        </div>
      )}
    </Popover>
  );
}

/** In the middle of the top bar while feedback mode is on: where you are, how many notes, how long, and Finish. */
export function FeedbackPill({ place }: { place: string }) {
  const fb = useFeedback();
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const n = fb.doc?.items.length ?? 0;
  return (
    <div className="fb-pill" role="status" aria-label="Feedback mode is on">
      <i className="fb-dot" aria-hidden="true" />
      <b>Feedback mode</b>
      {place && <span className="fb-pill-q ellipsis">{place}</span>}
      <span className="fb-pill-q">{n} {n === 1 ? "note" : "notes"}</span>
      <span className="fb-pill-q mono">{mmss(Math.max(0, (now - fb.since) / 1000))}</span>
      <button className="btn sm" onClick={fb.finish} title="Leave feedback mode and see your report">Finish</button>
    </div>
  );
}

/** The rail's entry, for everyone; the admin gets a dot when something new came in. */
export function FeedbackLink({ on }: { on: boolean }) {
  const mine = useMyFeedback();
  return (
    <NavLink to="/feedback" className={`menu-item${on ? " active" : ""}`} aria-label="Feedback" aria-current={on ? "page" : undefined} style={{ ["--i" as string]: 4 }}>
      <FocusIcon size={24} />
      <span>Feedback</span>
      {!!mine.data?.admin && !!mine.data.new && <i className="menu-dot" aria-hidden="true" />}
    </NavLink>
  );
}
