// The viewer's side of the React shell (and of voice and the agent, which drive it through the shell):
//   - events to the embedding page: { pm: "viewer_event", viewer, event, ... } for a point or unit picked in the
//     view ("select") and for every change of the view state made inside the view ("state");
//   - ?shell=1: the page hides its own tool bars, mode bar and details panel; the shell draws those instead;
//   - scenario playback: a system test run (api/viewer3d.py, viewer_playback.py) played on the pins, with the current
//     step's points flagged. The viewers' `scenario` and `seek` commands load and move it; play, pause and speed
//     drive it like the simulated day. Documented in docs/viewer-commands.md.
const Shell3D = (() => {
  const params = new URLSearchParams(location.search);
  const inShell = params.has("shell");
  if (inShell) document.body.classList.add("shell");
  const embedded = parent !== window;

  function emit(viewer, event, data = {}) {
    if (embedded) parent.postMessage({ pm: "viewer_event", viewer, event, ...data }, "*");
  }

  // Post the state when it changes (camera moves excluded: they would flood the channel while orbiting).
  function watch(viewer, state) {
    let last = "";
    setInterval(() => {
      let s;
      try { s = state(); } catch { return; }
      const { camera, ...rest } = s;
      const k = JSON.stringify(rest);
      if (k !== last) { last = k; emit(viewer, "state", { state: s }); }
    }, 250);
  }

  // Scenario playback. `RATE` simulated seconds per real second at speed 1: a one-hour test plays in a minute.
  const RATE = 60;
  function playback({ onChange } = {}) {
    let pb = null, t = 0, idx = -1;
    const at = x => {  // index of the last sample at or before x
      const ts = pb.t;
      let lo = 0, hi = ts.length - 1;
      while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (ts[mid] <= x) lo = mid; else hi = mid - 1; }
      return lo;
    };
    // the step being watched at x: of the steps whose window has opened, the first not yet met (several open at the
    // same event), else the last one that opened
    const stepAt = x => {
      let last = -1;
      for (let i = 0; i < pb.steps.length; i++) {
        const w = pb.steps[i].window;
        if (!w || w[0] > x) continue;
        last = i;
        if (w[0] + (pb.steps[i].at_s ?? 0) > x) return i;
      }
      return last;
    };
    function update(force = false) {
      if (!pb) return;
      const i = at(t);
      if (i !== idx || force) { idx = i; onChange?.(); }
    }
    const api = {
      load(p) {
        if (!p || !Array.isArray(p.t) || !p.t.length || typeof p.points !== "object" || !Array.isArray(p.steps))
          throw new Error("playback must be a system test run: {t: [...], points: {...}, steps: [...]} (GET .../systest/playback)");
        pb = p; t = 0; idx = -1; update(true);
        return api.state();
      },
      clear() { pb = null; idx = -1; onChange?.(); },
      loaded: () => !!pb,
      advance(dt, speed = 1) {
        if (!pb) return;
        t += dt * RATE * speed;
        if (t > pb.duration) t = 0;  // loop: the run starts over, as the simulated day does
        update();
      },
      seek({ t: x, step } = {}) {
        if (!pb) throw new Error("no scenario loaded; send scenario with a playback first");
        if (step !== undefined) {
          const k = typeof step === "number" ? step : pb.steps.findIndex(s => s.id === step);
          const s = pb.steps[k];
          if (!s) throw new Error(`no step ${step}; steps: ${pb.steps.map(s => s.id).join(", ")}`);
          t = s.window ? s.window[0] : 0;
        } else if (x !== undefined) {
          const v = Number(x);
          if (!Number.isFinite(v)) throw new Error("t must be seconds into the run");
          t = Math.min(pb.duration, Math.max(0, v));
        }
        update(true);
        return api.state();
      },
      // the value the run gives a point now: {text, state} or null when the run does not read it
      value(id) {
        if (!pb || idx < 0) return null;
        const d = pb.points[id];
        if (!d) return null;
        return { text: d.v[idx], state: d.s[idx] || "" };
      },
      run(tag) {  // whether a unit (by tag or label) runs now, or null when the run does not say
        if (!pb || idx < 0 || !pb.runs) return null;
        const norm = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
        const k = Object.keys(pb.runs).find(x => norm(x) === norm(tag));
        return k ? pb.runs[k][idx] : null;
      },
      flagged() { const s = pb && pb.steps[stepAt(t)]; return s ? s.points : []; },
      current() { return pb ? pb.steps[stepAt(t)] || null : null; },
      state() {
        if (!pb) return null;
        const k = stepAt(t);
        return { id: pb.id, scenario: pb.scenario, title: pb.title, unit: pb.unit, t: Math.round(t), duration: pb.duration,
                 step: k, step_id: pb.steps[k]?.id ?? null, steps: pb.steps.length, status: pb.status };
      },
    };
    return api;
  }

  const clock = s => { s = Math.max(0, Math.round(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

  // A caption in the view while a run plays (outside the shell; the shell draws its own timeline).
  function caption(pbk) {
    const el = document.createElement("div");
    el.id = "pbCaption";
    el.className = "card";
    el.style.cssText = "left:50%;transform:translateX(-50%);bottom:64px;padding:7px 12px;max-width:min(680px,calc(100% - 24px));display:none;font-size:12px;z-index:3";
    document.body.appendChild(el);
    return () => {
      const s = pbk.state(), st = pbk.current();
      el.style.display = s && !inShell ? "block" : "none";
      if (!s) return;
      el.innerHTML = `<b>${Labels.esc(s.title)}</b> · ${Labels.esc(s.unit)} · ${clock(s.t)} / ${clock(s.duration)}`
        + (st ? `<div style="margin-top:3px">${s.step + 1}/${s.steps} ${Labels.esc(st.text)} · <b style="color:${st.status === "pass" ? "var(--s-confirmed)" : "var(--s-rejected)"}">${st.status.toUpperCase()}</b></div>` : "")
        + `<div class="muted" style="font-size:10.5px">Simulated system test</div>`;
    };
  }

  // Commands both viewers add (merged into their handlers).
  function commands(pbk, { onLoad, play }) {
    return {
      scenario: a => {
        if (a.clear) { pbk.clear(); onLoad?.(null); return { cleared: true }; }
        const s = pbk.load(a.playback);
        if (a.step !== undefined || a.t !== undefined) pbk.seek(a);
        onLoad?.(s);
        play(a.play !== false);  // play: false loads it paused
        return pbk.state();
      },
      seek: a => pbk.seek(a),
    };
  }

  return { inShell, emit, watch, playback, caption, commands, clock };
})();
