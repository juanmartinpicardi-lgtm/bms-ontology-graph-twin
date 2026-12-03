// Command API: the page that embeds a viewer (the React shell, the agent, voice) drives it with postMessage, and
// every command answers with a receipt. Documented in docs/viewer-commands.md.
//
//   frame.contentWindow.postMessage({ pm: "cmd", id: "42", cmd: "explode", args: { amount: 0.6 } }, "*")
//   -> parent receives { pm: "receipt", id: "42", cmd: "explode", ok: true, result: {...}, state: {...} }
//
// On load the viewer posts { pm: "viewer_ready", viewer, version, commands } to its parent. Commands only change
// the view (camera, modes, selection, simulated playback); nothing here writes to the graph or to a source.
// `undo` puts the view back as it was before the last command. Same-window callers (tests, render_check) use
// window.viewerApi.run(cmd, args), which returns the same receipt.
const Commands = (() => {
  const VERSION = 1;

  function create({ viewer, handlers, state, restore, onChange }) {
    const history = [];
    const all = {
      ...handlers,
      state: () => state(),
      list: () => Object.keys(all),
      undo: () => {
        const prev = history.pop();
        if (!prev) throw new Error("nothing to undo");
        restore(prev);
        return { restored: true };
      },
    };
    const READ_ONLY = new Set(["state", "list", "undo", "parts", "values", "points"]);

    async function run(cmd, args = {}) {
      const fn = all[cmd];
      if (!fn) return { pm: "receipt", cmd, ok: false, error: `unknown command ${cmd}; known: ${Object.keys(all).join(", ")}` };
      const before = READ_ONLY.has(cmd) ? null : state();
      try {
        const result = await fn(args || {});
        if (!READ_ONLY.has(cmd)) onChange?.(cmd);  // e.g. the scene may move for a while: its shadow is redrawn
        if (before) { history.push(before); if (history.length > 50) history.shift(); }
        return { pm: "receipt", cmd, ok: true, result: result ?? null, state: state() };
      } catch (e) {
        return { pm: "receipt", cmd, ok: false, error: String(e?.message || e), state: state() };
      }
    }

    // Only the embedding page (or this window) may drive the viewer.
    addEventListener("message", async e => {
      const m = e.data;
      if (!m || m.pm !== "cmd" || (e.source !== parent && e.source !== window && e.source !== opener)) return;
      const receipt = { ...(await run(m.cmd, m.args)), id: m.id ?? null };
      (e.source || parent).postMessage(receipt, "*");
    });
    const api = { run, commands: () => Object.keys(all), state, viewer, version: VERSION };
    window.viewerApi = api;
    if (parent !== window) parent.postMessage({ pm: "viewer_ready", viewer, version: VERSION, commands: Object.keys(all) }, "*");
    return api;
  }

  // Small argument helpers shared by the viewers.
  const num = (v, name, lo = 0, hi = 1) => {
    const x = Number(v);
    if (!Number.isFinite(x)) throw new Error(`${name} must be a number from ${lo} to ${hi}`);
    return Math.min(hi, Math.max(lo, x));
  };
  const toggle = (v, current) => (v === undefined || v === null || v === "toggle" ? !current : !!v);

  return { create, num, toggle, VERSION };
})();
