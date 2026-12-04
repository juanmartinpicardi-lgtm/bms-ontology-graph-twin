// What feedback puts over the app, mounted once by the shell: the wave frame, pointing at a thing (hold Alt and
// click) and dropping a file anywhere while feedback mode is on, the interview, and the report.
import { useEffect, useState } from "react";
import { useApp } from "../state";
import { FeedbackFrame } from "./Frame";
import { Interview } from "./Interview";
import { Report } from "./Report";
import { useFeedback, type Pin } from "./state";

/** A short name for what was clicked: its spoken name, else its text, else what it is. */
function nameOf(el: Element): Pin["label"] {
  const hit = el.closest("button, a, [role], input, select, textarea, th, td, tr, h1, h2, h3, label, .card, [data-voice]") ?? el;
  const say = hit.getAttribute("aria-label") || hit.getAttribute("title") || (hit as HTMLInputElement).placeholder || (hit.textContent ?? "").trim();
  return (say || hit.tagName.toLowerCase()).replace(/\s+/g, " ").slice(0, 60);
}

export function FeedbackLayers() {
  const fb = useFeedback();
  const { setDockOpen } = useApp();
  const [alt, setAlt] = useState(false);
  const [over, setOver] = useState(false);
  const [mark, setMark] = useState<{ x: number; y: number } | null>(null);

  // Alt + click pins the next note to what was clicked; the click does not reach the app
  useEffect(() => {
    if (!fb.on) { setAlt(false); setMark(null); return; }
    const key = (e: KeyboardEvent) => setAlt(e.altKey);
    const blur = () => setAlt(false);
    const click = (e: MouseEvent) => {
      if (!e.altKey) return;
      const el = e.target as Element;
      if (el.closest(".dock, .fb-layer, .fb-pill")) return;
      e.preventDefault();
      e.stopPropagation();
      const hit = el.closest("button, a, [role], input, select, textarea, th, td, tr, h1, h2, h3, label, .card, [data-voice]") ?? el;
      fb.setPin({ label: nameOf(el), role: hit.getAttribute("role") || hit.tagName.toLowerCase(), x: e.clientX / window.innerWidth, y: e.clientY / window.innerHeight });
      setMark({ x: e.clientX, y: e.clientY });
      setDockOpen(true);
    };
    window.addEventListener("keydown", key);
    window.addEventListener("keyup", key);
    window.addEventListener("blur", blur);
    window.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("keyup", key);
      window.removeEventListener("blur", blur);
      window.removeEventListener("click", click, true);
    };
  }, [fb.on, fb.setPin, setDockOpen]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!fb.pin) setMark(null); }, [fb.pin]);
  useEffect(() => {
    document.body.classList.toggle("fb-pick", fb.on && alt);
    return () => document.body.classList.remove("fb-pick");
  }, [fb.on, alt]);

  // a file dropped anywhere goes with the feedback (only in feedback mode: Documents has its own drop zone)
  useEffect(() => {
    if (!fb.on) { setOver(false); return; }
    let depth = 0;
    const files = (e: DragEvent) => [...(e.dataTransfer?.types ?? [])].includes("Files");
    const enter = (e: DragEvent) => { if (files(e)) { depth++; setOver(true); } };
    const overEv = (e: DragEvent) => { if (files(e)) e.preventDefault(); };
    const leave = () => { if (--depth <= 0) { depth = 0; setOver(false); } };
    const drop = (e: DragEvent) => {
      if (!files(e)) return;
      e.preventDefault();
      e.stopPropagation();
      depth = 0;
      setOver(false);
      setDockOpen(true);
      void fb.addFiles([...(e.dataTransfer?.files ?? [])]);
    };
    window.addEventListener("dragenter", enter, true);
    window.addEventListener("dragover", overEv, true);
    window.addEventListener("dragleave", leave, true);
    window.addEventListener("drop", drop, true);
    return () => {
      window.removeEventListener("dragenter", enter, true);
      window.removeEventListener("dragover", overEv, true);
      window.removeEventListener("dragleave", leave, true);
      window.removeEventListener("drop", drop, true);
    };
  }, [fb.on, fb.addFiles, setDockOpen]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <FeedbackFrame />
      {fb.on && mark && fb.pin && <i className="fb-mark" style={{ left: mark.x, top: mark.y }} aria-hidden="true" />}
      {over && <div className="fb-drop" aria-hidden="true">Drop to attach it to your feedback</div>}
      {fb.interview && <Interview />}
      {fb.report && <Report key={fb.report.id} />}
    </>
  );
}
