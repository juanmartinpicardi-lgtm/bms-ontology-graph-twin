/* The story the Overview page The workflow tells (overview/workflow.py), and the pieces that play it. Every name, page and number is an example.
   Story.docs(el), Story.onto(el), Story.agent(el, graph) fill a box and return { play(), end() }.
   Story.stepper(phases) plays the phases in turn; a click on a box jumps to it. */
(function () {
  let timers = [];
  const at = (ms, fn) => timers.push(setTimeout(fn, ms));
  const stop = () => { timers.forEach(clearTimeout); timers = []; };
  const $$ = (el, q) => [...el.querySelectorAll(q)];

  const ICON = {
    drawing: '<svg viewBox="0 0 22 26"><rect x="1" y="1" width="20" height="24" rx="1"/><path d="M4 6h14v10H4zM4 11h7M11 6v10M4 20h8"/></svg>',
    table: '<svg viewBox="0 0 22 26"><rect x="1" y="1" width="20" height="24" rx="1"/><path d="M4 6h14M4 10h14M4 14h14M4 18h14M9 6v12"/></svg>',
    text: '<svg viewBox="0 0 22 26"><rect x="1" y="1" width="20" height="24" rx="1"/><path d="M4 6h14M4 9h12M4 12h14M4 15h10M4 18h13"/></svg>',
    file: '<svg viewBox="0 0 22 26"><path d="M1 1h13l7 7v17H1z"/><path d="M14 1v7h7M5 14h12M5 18h8"/></svg>',
  };
  const DOCS = [
    ['drawing', 'M-401 · Floor 2 HVAC plan', 'Drawn for an engineer to look at'],
    ['table', 'M-601 · Equipment schedule', 'A table for a contractor to order from'],
    ['text', 'Sequence of operation', 'Prose for a programmer to read'],
    ['table', 'Points list', 'A spreadsheet for the integrator'],
    ['file', 'Controller export', 'Names only the installer understands'],
  ];
  const TERMS = ['Outside air temp', 'Economizer', 'OA damper', 'AHU-2', 'Supply air temp'];
  const MATCH = [
    ['Outside air temp', 'Temperature sensor', 'sensor'],
    ['Economizer', 'Sequence', 'seq'],
    ['OA damper', 'Damper command', 'cmd'],
    ['AHU-2', 'AHU', 'ahu'],
  ];
  const TEST = [
    ['Look up AHU-2', 'Feeds VAV-2-14 and VAV-2-15, which serve Rooms 204 and 205', ['ahu2', 'v214', 'v215', 'r204', 'r205']],
    ['Find the sequence it runs', 'Economizer, from the sequence of operation §3.2', ['ahu2', 's_eco']],
    ['Find the points it uses', 'Outside air, mixed air, OA damper, supply air and its setpoint', ['s_eco', 'p_oat', 'p_mat', 'p_oad', 'p_sat', 'p_sasp']],
    ['Write the test from the sequence', 'Outside air at 58 °F, under the 65 °F changeover: the OA damper should open and hold supply air at 55 °F', ['s_eco', 'p_oat', 'p_oad', 'p_sat', 'p_sasp']],
    ['Run it with the technician', 'OA damper 0 → 72 %, supply air 55.4 °F. Within tolerance', ['s_eco', 'p_oad', 'p_sat']],
  ];

  function docs(el, o = {}) {
    el.innerHTML = '<div class="docs">' + DOCS.map(d => `<div class="doc">${ICON[d[0]]}<div><b>${d[1]}</b><span>${d[2]}</span></div><em class="badge">rev B</em></div>`).join('') + '</div>' +
      `<div class="read"><div class="scan"></div><div class="h">Sequence of operation · §3.2 · page 14</div>
       <p>When the <b>outside air temperature</b> is below <span class="co">65 °F</span>, the <b>economizer</b> shall modulate the <b>outside air damper</b> of <b>AHU-2</b> to hold <b>supply air temperature</b> at setpoint.</p></div>
       <div class="found">${TERMS.map(t => `<span class="fc">${t}</span>`).join('')}</div>`;
    const rows = $$(el, '.doc'), read = el.querySelector('.read'), terms = $$(el, '.read b'), chips = $$(el, '.found .fc');
    function reset() { rows.forEach(r => r.classList.remove('rd')); read.classList.remove('go'); terms.concat(chips).forEach(x => x.classList.remove('on')); }
    return {
      play() {
        reset();
        rows.forEach((r, i) => at(i * 260, () => r.classList.add('rd')));
        at(1500, () => read.classList.add('go'));
        terms.forEach((t, i) => at(1900 + i * 650, () => { t.classList.add('on'); chips[i].classList.add('on'); }));
      },
      end() { reset(); rows.forEach(r => r.classList.add('rd')); terms.concat(chips).forEach(x => x.classList.add('on')); },
      reset,
      row(i) { rows.forEach((r, k) => r.classList.toggle('rd', k === i)); },
      revise(on) {
        rows[2].classList.toggle('new', on);
        el.querySelector('.co').innerHTML = on ? '<b class="on" style="box-shadow:inset 0 -2px 0 #1792e5;background:rgba(23,146,229,.14)">60 °F</b>' : '65 °F';
      },
    };
  }

  const TIERS = [
    ['Building', '<span class="kd">Building</span>', 'contains ↓'],
    ['Floors & spaces', '<span class="kd">Floor</span><span class="ed">has</span><span class="kd">Space</span>', 'serves ↑'],
    ['Equipment', '<span class="kd">Chiller</span><span class="ed">feeds</span><span class="kd" data-c="ahu">AHU</span><span class="ed">feeds</span><span class="kd">VAV box</span>', 'controls ↑'],
    ['Sequences', '<span class="kd" data-c="seq">Sequence</span>', 'reads and writes ↓'],
    ['Points', '<span class="kd" data-c="sensor">Temperature sensor</span><span class="kd" data-c="cmd">Damper command</span><span class="kd">Setpoint</span>', ''],
  ];
  function onto(el) {
    el.innerHTML = '<div class="tiers">' + TIERS.map((t, i) => `<div class="tier"><span class="tn">${t[0]}</span>${t[1]}</div>` + (t[2] ? `<div class="rel">${t[2]}</div>` : '')).join('') + '</div>' +
      '<div class="match">' + MATCH.map(m => `<div class="m"><span class="fc">${m[0]}</span><span class="ed">is a</span><span class="kd on">${m[1]}</span></div>`).join('') + '</div>';
    const ms = $$(el, '.m'), tiers = $$(el, '.tier');
    function reset() { ms.forEach(m => m.classList.remove('on')); $$(el, '.tier .kd').forEach(k => k.classList.remove('on')); tiers.forEach(t => t.classList.remove('on')); }
    function hit(i) { ms[i].classList.add('on'); $$(el, `.tier .kd[data-c="${MATCH[i][2]}"]`).forEach(k => k.classList.add('on')); }
    return {
      play() { reset(); tiers.forEach((t, i) => { at(i * 300, () => t.classList.add('on')); at(i * 300 + 600, () => t.classList.remove('on')); }); MATCH.forEach((m, i) => at(1700 + i * 700, () => hit(i))); },
      end() { reset(); MATCH.forEach((m, i) => hit(i)); },
      reset,
      tier(i) { tiers.forEach((t, k) => t.classList.toggle('on', k === i)); },
    };
  }

  function agent(el, g, o = {}) {
    el.innerHTML = `<div class="job"><span class="eyebrow">Functional test</span><div class="t">AHU-2 · economizer</div>
      <ol class="steps">${TEST.map(s => `<li><i></i><div><b>${s[0]}</b><span>${s[1]}</span></div></li>`).join('')}</ol>
      <div class="result"><b>Pass.</b> Five steps, each traced to the page it came from.</div></div>`;
    const li = $$(el, '.steps li'), res = el.querySelector('.result');
    const step = o.step || 1900;
    function reset() { li.forEach(l => l.className = ''); res.classList.remove('on'); g && g.highlight([]); }
    return {
      play() {
        reset();
        TEST.forEach((s, i) => at(300 + i * step, () => { if (i) li[i - 1].className = 'done'; li[i].className = 'run'; g && g.highlight(s[2]); }));
        at(300 + TEST.length * step, () => { li[TEST.length - 1].className = 'done'; res.classList.add('on'); g && g.highlight(['ahu2', 's_eco', 'p_oat', 'p_oad', 'p_sat', 'p_sasp', 'v214', 'r204']); });
      },
      end() { reset(); li.forEach(l => l.className = 'done'); res.classList.add('on'); },
      reset,
      revise(on) {
        li[3].querySelector('span').textContent = on ? 'Outside air at 55 °F, under the new 60 °F changeover (rev B): the OA damper should open and hold supply air at 55 °F' : TEST[3][1];
        res.innerHTML = on ? '<b>Test updated</b> from the graph when rev B arrived. No one re-read the PDFs.' : '<b>Pass.</b> Five steps, each traced to the page it came from.';
      },
    };
  }

  /* phases: [{ box, arrowsLit, ms, run() }]. Boxes before the open one keep their end state; boxes after it wait. */
  function stepper(phases, o = {}) {
    const boxes = [...document.querySelectorAll('.box')], arrs = [...document.querySelectorAll('.arr')];
    let i = 0, t;
    function show(k) {
      stop(); clearTimeout(t); i = k; const p = phases[k];
      boxes.forEach((b, j) => {
        b.classList.remove('on'); void b.offsetWidth;
        const on = (p.boxes || [p.box]).includes(j);
        b.classList.toggle('on', on); b.classList.toggle('wait', !on && j > p.box);
        b.style.setProperty('--dur', p.ms + 'ms');
      });
      arrs.forEach((a, j) => a.classList.toggle('lit', j < p.box));
      p.run();
      t = setTimeout(() => show((i + 1) % phases.length), p.ms);
    }
    boxes.forEach((b, j) => b.addEventListener('click', e => {
      if (e.target.closest('canvas')) return;
      const k = phases.findIndex(p => p.box === j); if (k >= 0) show(k);
    }));
    show(0);
    return { show };
  }

  window.Story = { docs, onto, agent, stepper, at, stop, TEST };
})();
