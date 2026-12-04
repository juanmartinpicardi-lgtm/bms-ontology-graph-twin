// Feedback mode's frame: slow green ribbons along the four edges of the window, so the person always knows the mode
// is on, without anything in the way. It never takes a click. The ribbons rise a little while the person speaks
// (`level`), and swell once as the mode comes on. With reduced motion it is one still line.
import { useEffect, useRef } from "react";
import { useFeedback } from "./state";

export function FeedbackFrame() {
  const { on, level } = useFeedback();
  const ref = useRef<HTMLCanvasElement>(null);
  const want = useRef(0);
  want.current = level;
  useEffect(() => {
    const cv = ref.current;
    const g = cv?.getContext("2d");
    if (!on || !cv || !g) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0, h = 0, t = 0, cur = still ? 0 : 1, last = performance.now(), raf = 0;
    let cols: string[] = [];
    const read = () => {
      const s = getComputedStyle(document.documentElement);
      cols = ["--fb-1", "--fb-2", "--fb-3"].map((n) => {
        const x = s.getPropertyValue(n).trim().replace("#", "");
        return [0, 2, 4].map((i) => parseInt(x.slice(i, i + 2), 16)).join(",");
      });
    };
    const size = () => {
      const d = Math.min(2, devicePixelRatio || 1);
      w = innerWidth; h = innerHeight;
      cv.width = w * d; cv.height = h * d;
      g.setTransform(d, 0, 0, d, 0, 0);
    };
    // one edge: ribbons that rise from the edge inward. L is the edge's length; drawn along x, growing in +y.
    const edge = (L: number, k: number) => cols.forEach((c, i) => {
      const base = 6 + i * 4 + cur * 10, amp = 5 + cur * 10, f = (2.2 + i * 0.9) * Math.PI / 500, sp = 0.5 + i * 0.17;
      g.beginPath(); g.moveTo(0, 0);
      for (let x = 0; x <= L + 10; x += 10) g.lineTo(x, base + Math.sin(x * f + t * sp + i * 2 + k) * amp + Math.sin(x * 0.011 - t * sp * 0.7 + k * 3) * amp * 0.5);
      g.lineTo(L, 0); g.closePath();
      const gr = g.createLinearGradient(0, 0, 0, base + amp * 1.5);
      gr.addColorStop(0, `rgba(${c},${0.2 + cur * 0.14})`); gr.addColorStop(1, `rgba(${c},0)`);
      g.fillStyle = gr; g.fill();
    });
    const draw = (now: number) => {
      const dt = Math.min(50, now - last) / 1000;
      last = now;
      cur += (want.current - cur) * 0.05;
      t += dt * (0.4 + cur * 0.5);
      g.clearRect(0, 0, w, h);
      g.save(); edge(w, 0); g.restore();
      g.save(); g.translate(w, 0); g.rotate(Math.PI / 2); edge(h, 1); g.restore();
      g.save(); g.translate(w, h); g.rotate(Math.PI); edge(w, 2); g.restore();
      g.save(); g.translate(0, h); g.rotate(-Math.PI / 2); edge(h, 3); g.restore();
      if (!still) raf = requestAnimationFrame(draw);
    };
    const resize = () => { size(); if (still) draw(performance.now()); };
    read(); size();
    raf = requestAnimationFrame(draw);
    window.addEventListener("resize", resize);
    const theme = new MutationObserver(() => { read(); if (still) draw(performance.now()); });
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); theme.disconnect(); };
  }, [on]);
  if (!on) return null;
  return <div className="fb-frame" aria-hidden="true"><canvas ref={ref} /></div>;
}
