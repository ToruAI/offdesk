// Process map ("Mapa procesu"): linear order-path board computed directly from the Relate graph.
(() => {
  const host = document.getElementById('process');
  if (!host) return;
  const D = JSON.parse(document.getElementById('data').textContent);
  const U = D.ui, P = U.process || {}, WORK = D.mode === 'work';
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const byId = new Map(D.nodes.map((n) => [n.id, n]));
  const PLUMBING = new Set(['SOURCED_FROM', 'HAS_VALUE', 'JOINS']);
  const domain = D.edges.filter((e) => !PLUMBING.has(e.r));

  // ---------- derive linear steps from process entities ----------
  const processes = D.nodes.filter((n) => n.type === 'Entity' && n.category === 'process');
  if (!processes.length) {
    host.innerHTML = `<p class="empty">${esc(P.empty || 'No process steps yet.')}</p>`;
    return;
  }

  const numStep = (n) => {
    const v = n.journey_step;
    if (v === null || v === undefined || v === '') return null;
    const num = Number(v);
    return Number.isFinite(num) ? num : null;
  };
  const procIds = new Set(processes.map((p) => p.id));
  // Topological order for processes without numeric journey_step using FEEDS edges
  const feedsOut = new Map(processes.map((p) => [p.id, []]));
  const feedsIn = new Map(processes.map((p) => [p.id, 0]));
  domain.forEach((e) => {
    if (e.r === 'FEEDS' && procIds.has(e.s) && procIds.has(e.t) && e.s !== e.t) {
      feedsOut.get(e.s).push(e.t);
      feedsIn.set(e.t, (feedsIn.get(e.t) || 0) + 1);
    }
  });
  const topoRank = new Map();
  {
    const q = processes.filter((p) => (feedsIn.get(p.id) || 0) === 0).sort((a, b) => a.name.localeCompare(b.name));
    let idx = 0;
    while (q.length) {
      const cur = q.shift();
      if (topoRank.has(cur.id)) continue;
      topoRank.set(cur.id, idx++);
      for (const nxt of feedsOut.get(cur.id) || []) {
        feedsIn.set(nxt, feedsIn.get(nxt) - 1);
        if (feedsIn.get(nxt) === 0) q.push(byId.get(nxt));
      }
    }
    processes.forEach((p) => { if (!topoRank.has(p.id)) topoRank.set(p.id, idx++); });
  }

  const orderedProcs = [...processes].sort((a, b) => {
    const na = numStep(a), nb = numStep(b);
    if (na !== null && nb !== null && na !== nb) return na - nb;
    if (na !== null && nb === null) return -1;
    if (na === null && nb !== null) return 1;
    return (topoRank.get(a.id) - topoRank.get(b.id)) || a.name.localeCompare(b.name);
  });

  // Group processes sharing the same numeric journey_step into one column; unique ones get their own column
  const steps = [];
  const stepByKey = new Map();
  const procToStep = new Map();
  for (const p of orderedProcs) {
    const n = numStep(p);
    const key = n !== null ? `num:${n}` : `id:${p.id}`;
    if (!stepByKey.has(key)) {
      const idx = steps.length;
      stepByKey.set(key, idx);
      steps.push({ idx, num: n ?? idx + 1, name: p.name, sub: p.summary || p.description || '', procs: [] });
    }
    const idx = stepByKey.get(key);
    steps[idx].procs.push(p);
    procToStep.set(p.id, idx);
  }
  const S = steps.length;

  // ---------- map other nodes to step columns via Relate edges ----------
  const adj = new Map(D.nodes.map((n) => [n.id, []]));
  domain.forEach((e) => {
    if (adj.has(e.s) && adj.has(e.t)) {
      adj.get(e.s).push({ id: e.t, r: e.r, dir: 'out' });
      if (e.t !== e.s) adj.get(e.t).push({ id: e.s, r: e.r, dir: 'in' });
    }
  });
  const directSteps = new Map();
  D.nodes.forEach((n) => {
    if (procToStep.has(n.id)) { directSteps.set(n.id, new Set([procToStep.get(n.id)])); return; }
    const s = new Set();
    for (const nb of adj.get(n.id) || []) if (procToStep.has(nb.id)) s.add(procToStep.get(nb.id));
    directSteps.set(n.id, s);
  });
  const nodeSteps = new Map();
  D.nodes.forEach((n) => {
    const s = new Set(directSteps.get(n.id));
    if (!s.size) {
      // 1-hop transitive inference (e.g. problem -> system/DataSource -> process)
      for (const nb of adj.get(n.id) || []) {
        const o = byId.get(nb.id);
        if (!o || o.category === 'company' || o.category === 'department') continue;
        for (const st of directSteps.get(nb.id) || []) s.add(st);
      }
    }
    nodeSteps.set(n.id, [...s].sort((a, b) => a - b));
  });

  const colOf = (n) => { const st = nodeSteps.get(n.id) || []; return st.length ? st[0] : S; };
  const problems = D.nodes.filter((n) => n.type === 'problem');
  const people = D.nodes.filter((n) => n.type === 'Entity' && (n.category === 'person' || n.category === 'department'));
  const systems = D.nodes.filter((n) => (n.type === 'Entity' && n.category === 'system') || (n.type === 'DataSource' && (adj.get(n.id)?.length || 0) > 0));
  const money = D.nodes.filter((n) => n.type === 'Entity' && (n.category === 'money_flow' || n.category === 'metric' || n.category === 'service'));
  const solutions = D.nodes.filter((n) => n.type === 'solution');

  const solOf = (pid) => domain.filter((e) => e.r === 'ADDRESSES' && e.t === pid).map((e) => byId.get(e.s)).filter(Boolean);
  const rankProb = (a, b) => ((b.loss_low ?? -1) - (a.loss_low ?? -1))
    || ((adj.get(b.id)?.length || 0) - (adj.get(a.id)?.length || 0))
    || ((b.sources?.length || 0) - (a.sources?.length || 0))
    || a.name.localeCompare(b.name);

  const hasOff = problems.some((p) => colOf(p) === S) || money.some((m) => colOf(m) === S);
  const COLS = S + (hasOff ? 1 : 0);
  const cols = [...Array(COLS).keys()];

  const sysOn = systems.filter((s) => (nodeSteps.get(s.id) || []).length > 0)
    .sort((a, b) => (nodeSteps.get(a.id)[0] - nodeSteps.get(b.id)[0]) || (nodeSteps.get(b.id).length - nodeSteps.get(a.id).length) || a.name.localeCompare(b.name));
  const sysRest = systems.filter((s) => (nodeSteps.get(s.id) || []).length === 0);
  const peopleBehind = people.filter((p) => (nodeSteps.get(p.id) || []).length === 0);

  // Interval-pack system bars onto shared rows whenever their step ranges do not overlap!
  const sysRows = []; // each row: array of { s, segs }
  const sysPlacements = [];
  for (const s of sysOn) {
    const segs = [];
    (nodeSteps.get(s.id) || []).forEach((x) => {
      const last = segs[segs.length - 1];
      if (last && x === last[1] + 1) last[1] = x; else segs.push([x, x]);
    });
    const spanStart = segs[0][0], spanEnd = segs[segs.length - 1][1];
    let rowIdx = sysRows.findIndex((occ) => occ.every(([a, b]) => spanEnd < a || spanStart > b));
    if (rowIdx === -1) { rowIdx = sysRows.length; sysRows.push([]); }
    segs.forEach((g) => sysRows[rowIdx].push(g));
    sysPlacements.push({ s, segs, rowIdx });
  }
  const sysRowCount = sysRows.length;

  const cls = (n) => `${n.review === 'proposed' && WORK ? ' proposed' : ''}${WORK && n.gaps && n.gaps.length ? ' q' : ''}`;
  const at = (row, i) => `grid-row:${row};grid-column:${i + 2}`;
  const off = (i) => (i === S ? ' offcol' : '');
  const parts = [];
  const R = { steps: 1, pins: 2, proc: 3, people: 4, behind: 5, sys: 6, rest: 6 + sysRowCount, money: 7 + sysRowCount };
  const lane = (row, title, sub, span = 1) => parts.push(`<div class="p-lane" style="grid-row:${row} / span ${span}">${esc(title)}${sub ? `<small>${esc(sub)}</small>` : ''}</div>`);

  // Header row (steps — sticky at top!)
  parts.push(`<div class="p-corner" style="grid-row:1;grid-column:1">${esc(P.path_label || 'Process path')}</div>`);
  steps.forEach((st, i) => {
    const ref = st.procs.length === 1 ? st.procs[0].id : `step:${i}`;
    parts.push(`<button type="button" class="p-step${i === S - 1 ? ' last' : ''}" data-step-col="${i}" data-ref="${esc(ref)}" style="${at(R.steps, i)}" title="${esc(st.name)}"><span class="n">${esc(st.num)}</span><span class="nm">${esc(st.name)}</span>${st.sub ? `<span class="sub">${esc(st.sub)}</span>` : ''}</button>`);
  });
  if (hasOff) {
    parts.push(`<div class="p-step offcol" style="${at(R.steps, S)}"><span class="n">·</span><span class="nm">${esc(P.off_title || 'Outside path')}</span><span class="sub">${esc(P.off_sub || '')}</span></div>`);
  }

  // Lane 1: Problems
  lane(R.pins, P.lane_pain || 'Problems', P.lane_pain_sub || '');
  const pinHtml = (p) => {
    const sols = solOf(p.id).length;
    const nq = (p.sources || []).length;
    const strong = p.loss_low != null || (adj.get(p.id)?.length || 0) >= 3 ? ' strong' : '';
    return `<button type="button" class="p-pin${strong}${cls(p)}" data-ref="${esc(p.id)}">${p.amount ? `<span class="amt">${esc(p.amount)}</span>` : ''}<span class="what">${esc(p.name)}</span><span class="meta">${nq ? `<span>${esc(P.quotes || 'quotes')}: ${nq}</span>` : ''}${sols ? `<span class="idea">${esc(P.idea || 'solution')}</span>` : ''}</span></button>`;
  };
  cols.forEach((i) => {
    const items = problems.filter((p) => colOf(p) === i).sort(rankProb).map(pinHtml).join('');
    parts.push(`<div class="p-cell pins${off(i)}" style="${at(R.pins, i)}">${items}</div>`);
  });

  // Lane 2: Processes
  lane(R.proc, P.lane_proc || 'Processes', P.lane_proc_sub || '');
  const chip = (n, extra = '', sub = '') => `<button type="button" class="p-chip${cls(n)}${extra}" data-ref="${esc(n.id)}">${esc(n.name)}${sub ? `<small>${esc(sub)}</small>` : ''}</button>`;
  cols.forEach((i) => {
    const items = i < S ? steps[i].procs.map((p) => chip(p)).join('') : '';
    parts.push(`<div class="p-cell${off(i)}" style="${at(R.proc, i)}">${items}</div>`);
  });

  // Lane 3: People & departments
  lane(R.people, P.lane_people || 'People', P.lane_people_sub || '', peopleBehind.length ? 2 : 1);
  cols.forEach((i) => {
    const items = i < S ? people.filter((p) => (nodeSteps.get(p.id) || []).includes(i)).map((p) => chip(p, '', p.role || U.types[p.category] || '')).join('') : '';
    parts.push(`<div class="p-cell${off(i)}" style="${at(R.people, i)}">${items}</div>`);
  });
  if (peopleBehind.length) {
    parts.push(`<div class="p-cell behind" style="grid-row:${R.behind};grid-column:2 / -1"><span class="lbl">${esc(P.lane_behind || 'Company-wide')}:</span>${peopleBehind.map((p) => chip(p, '', p.role)).join('')}</div>`);
  }

  // Lane 4: Systems & DataSources packed compactly into non-overlapping rows
  if (sysRowCount + sysRest.length) {
    lane(R.sys, P.lane_sys || 'Systems & data', P.lane_sys_sub || '', sysRowCount + (sysRest.length ? 1 : 0));
    parts.push(`<div class="p-sys-line" style="grid-row:${R.sys}"></div>`);
    sysPlacements.forEach(({ s, segs, rowIdx }) => {
      const row = R.sys + rowIdx;
      const tag = s.type === 'DataSource' ? (U.kinds[s.kind] || s.kind) : (s.access || '');
      const label = `<b>${esc(s.name)}</b>${tag ? `<small>${esc(tag)}</small>` : ''}`;
      segs.forEach((g, j) => {
        parts.push(`<button type="button" class="p-bar${cls(s)}${j ? ' cont' : ''}" data-ref="${esc(s.id)}" style="grid-row:${row};grid-column:${g[0] + 2} / ${g[1] + 3}" title="${esc(s.name)}">${label}</button>`);
      });
    });
    if (sysRest.length) {
      parts.push(`<div class="p-cell behind" style="grid-row:${R.rest};grid-column:2 / -1"><span class="lbl">${esc(P.lane_sys_rest || 'Other')}:</span>${sysRest.map((s) => chip(s)).join('')}</div>`);
    }
  }

  // Lane 5: Money, metrics, services
  if (money.length) {
    lane(R.money, P.lane_money || 'Money & metrics', P.lane_money_sub || '');
    cols.forEach((i) => {
      const items = money.filter((m) => colOf(m) === i)
        .map((m) => chip(m, m.category === 'metric' ? ' metric' : '', U.types[m.category] || '')).join('');
      parts.push(`<div class="p-cell${off(i)}" style="${at(R.money, i)}">${items}</div>`);
    });
  }

  // Brief ledgers below board
  const topProbs = [...problems].sort(rankProb).slice(0, 6);
  const maxScore = Math.max(1, ...topProbs.map((p) => p.loss_low ?? ((adj.get(p.id)?.length || 1) * 10)));
  const topHtml = topProbs.length ? `<div class="p-ledger"><h3>${esc(P.top || 'Top problems')}</h3><p class="sub">${esc(P.top_sub || '')}</p>${topProbs.map((p, i) => {
    const score = p.loss_low ?? ((adj.get(p.id)?.length || 1) * 10);
    const st = nodeSteps.get(p.id) || [];
    const stepName = st.length ? steps[st[0]].name : '';
    return `<button type="button" class="p-row" data-go="${esc(p.id)}"><span class="rk">${i + 1}</span><span class="nm">${esc(p.name)}</span><span class="amt${p.amount ? '' : ' none'}">${esc(p.amount || P.no_value || U.none)}</span><span class="p-meter"><i style="width:${Math.min(100, (score / maxScore) * 100).toFixed(1)}%"></i></span><span class="p-tags">${stepName ? `<span class="p-tag">${esc(stepName)}</span>` : ''}${p.sources?.length ? `<span class="p-tag">${esc(P.quotes || 'quotes')}: ${p.sources.length}</span>` : ''}</span></button>`;
  }).join('')}</div>` : '';
  const solHtml = solutions.length ? `<div class="p-ledger"><h3>${esc(P.ideas || 'Solutions')}</h3><p class="sub">${esc(P.ideas_sub || '')}</p>${solutions.map((s, i) => {
    const targets = domain.filter((e) => e.r === 'ADDRESSES' && e.s === s.id).map((e) => byId.get(e.t)).filter(Boolean);
    return `<button type="button" class="p-row" data-go="${esc(s.id)}"><span class="rk">${i + 1}</span><span class="nm">${esc(s.name)}</span><span></span><span class="p-tags">${targets.map((t) => `<span class="p-tag">${esc(t.name)}</span>`).join('')}</span></button>`;
  }).join('')}</div>` : '';

  const stepPills = steps.map((st, i) => {
    const cnt = problems.filter((p) => colOf(p) === i).length;
    const short = st.name.length > 22 ? `${st.name.slice(0, 21).trimEnd()}…` : st.name;
    return `<button type="button" class="p-pill${cnt ? ' has-pain' : ''}" data-jump-step="${i}" title="${esc(st.num)}. ${esc(st.name)}${cnt ? ` (${cnt})` : ''}"><b>${esc(st.num)}</b> ${esc(short)}${cnt ? '<i></i>' : ''}</button>`;
  }).join('');

  const colWidth = S > 7 ? 'minmax(170px,1fr)' : 'minmax(168px,1fr)';
  host.innerHTML = `<div class="p-wrap">
    <div class="p-head"><div><h2>${esc(P.path_label || 'Process map')}</h2><p>${esc(P.path_sub || '')}</p></div>
    <div class="p-legend"><span><i></i>${esc(U.types.process || 'element')}</span>${WORK ? `<span><i class="prop"></i>${esc(U.proposed)}</span><span><i class="gap"></i>${esc(U.gaps_label || 'gap')}</span>` : ''}</div></div>
    ${S > 4 ? `<div class="p-nav"><button type="button" class="p-nav-btn" id="pLeft" aria-label="Przewiń w lewo">‹</button><div class="p-pills">${stepPills}</div><button type="button" class="p-nav-btn" id="pRight" aria-label="Przewiń w prawo">›</button></div>` : ''}
    <div class="p-board-wrap" id="pWrap"><div class="p-board" id="pBoard" style="grid-template-columns:144px repeat(${COLS},${colWidth});min-width:${144 + COLS * 172}px">${parts.join('')}</div><svg class="p-wires" id="pWires" aria-hidden="true"></svg></div>
    ${topHtml || solHtml ? `<section class="p-brief">${topHtml}${solHtml}</section>` : ''}
  </div><aside class="p-drawer" id="pDrawer" hidden></aside>`;

  const wrap = document.getElementById('pWrap');
  const board = document.getElementById('pBoard');
  const wires = document.getElementById('pWires');
  const drawer = document.getElementById('pDrawer');

  // Horizontal navigation buttons, quick step jump pills, and drag-to-pan on empty board space
  document.getElementById('pLeft')?.addEventListener('click', () => wrap.scrollBy({ left: -360, behavior: 'smooth' }));
  document.getElementById('pRight')?.addEventListener('click', () => wrap.scrollBy({ left: 360, behavior: 'smooth' }));
  let pan = null, panned = false;
  wrap.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0 || ev.target.closest('button')) return;
    pan = { x: ev.clientX, y: ev.clientY, sl: wrap.scrollLeft, st: wrap.scrollTop };
    panned = false;
  });
  window.addEventListener('pointermove', (ev) => {
    if (!pan) return;
    const dx = ev.clientX - pan.x, dy = ev.clientY - pan.y;
    if (!panned && Math.hypot(dx, dy) < 5) return;
    panned = true;
    wrap.classList.add('panning');
    wrap.scrollLeft = pan.sl - dx;
    wrap.scrollTop = pan.st - dy;
  });
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, () => { pan = null; wrap.classList.remove('panning'); });
  const onBoard = new Set([...board.querySelectorAll('[data-ref]')].map((el) => el.dataset.ref));
  let selected = null;

  function relatedIds(ref) {
    if (ref.startsWith('step:')) {
      const idx = Number(ref.slice(5));
      return D.nodes.filter((n) => (nodeSteps.get(n.id) || []).includes(idx)).map((n) => n.id);
    }
    const out = new Set();
    for (const nb of adj.get(ref) || []) out.add(nb.id);
    return [...out].filter((x) => x !== ref);
  }

  function drawWires() {
    wires.innerHTML = '';
    if (!selected || !onBoard.has(selected) || host.hidden) return;
    const hits = new Set(relatedIds(selected));
    const box = board.getBoundingClientRect();
    if (box.width < 10) return;
    wires.setAttribute('width', box.width);
    wires.setAttribute('height', box.height);
    wires.setAttribute('viewBox', `0 0 ${box.width} ${box.height}`);
    const src = board.querySelector(`[data-ref="${CSS.escape(selected)}"]`);
    if (!src) return;
    const a = src.getBoundingClientRect();
    const ax = a.left + Math.min(a.width / 2, 70) - box.left;
    const isProb = byId.get(selected)?.type === 'problem';
    let svg = '';
    const seen = new Set();
    board.querySelectorAll('[data-ref]').forEach((el) => {
      const r = el.dataset.ref;
      if (!hits.has(r) || el.classList.contains('cont') || seen.has(r)) return;
      seen.add(r);
      const b = el.getBoundingClientRect();
      const below = b.top >= a.bottom - 2;
      const sy = (below ? a.bottom : a.top) - box.top;
      const by = (below ? b.top : b.bottom) - box.top;
      const bx = b.left + Math.min(b.width / 2, 70) - box.left;
      const mid = (sy + by) / 2;
      svg += `<path class="${isProb ? '' : 'sel'}" d="M${ax},${sy} C${ax},${mid} ${bx},${mid} ${bx},${by}"/>`;
    });
    wires.innerHTML = svg;
  }

  const quotes = (list) => (list || []).map((s) => `<blockquote>„${esc(s.quote)}”<small>${esc(s.name)}</small></blockquote>`).join('');
  function openDrawer(ref) {
    if (ref.startsWith('step:')) {
      const st = steps[Number(ref.slice(5))];
      const items = relatedIds(ref).map((id) => byId.get(id)).filter(Boolean);
      drawer.innerHTML = `<button class="x" type="button" aria-label="${esc(U.close)}">×</button><h2>${esc(st.num)}. ${esc(st.name)}</h2><small>${esc(P.step || 'Step')}</small>`
        + (st.sub ? `<p>${esc(st.sub)}</p>` : '')
        + (items.length ? `<h3>${esc(P.here || 'In this step')}</h3><ul>${items.map((o) => `<li><small>${esc(U.types[o.category || o.type] || '')}</small> <button type="button" data-go="${esc(o.id)}">${esc(o.name)}</button></li>`).join('')}</ul>` : '');
    } else {
      const n = byId.get(ref);
      if (!n) return;
      const type = [U.types[n.category || n.type] || n.type, n.role, n.review === 'proposed' && WORK ? U.proposed : ''].filter(Boolean).join(' · ');
      const rel = (adj.get(n.id) || []).map((nb) => {
        const o = byId.get(nb.id);
        if (!o) return '';
        const word = esc(U.rels[nb.r.toLowerCase()] || nb.r);
        return nb.dir === 'out'
          ? `<li><small>${word}</small> <button type="button" data-go="${esc(o.id)}">${esc(o.name)}</button></li>`
          : `<li><button type="button" data-go="${esc(o.id)}">${esc(o.name)}</button> <small>${word}</small></li>`;
      }).filter(Boolean);
      const values = D.edges.filter((e) => e.r === 'HAS_VALUE' && e.s === n.id).map((e) => byId.get(e.t)).filter(Boolean);
      const section = (title, body) => (body ? `<h3>${esc(title)}</h3>${body}` : '');
      const gapsHtml = WORK && n.gaps && n.gaps.length
        ? section(U.gaps_label || 'To ask', `<div class="q-box"><ul>${n.gaps.map((g) => `<li>${esc(g)}</li>`).join('')}</ul></div>`) : '';
      drawer.innerHTML = `<button class="x" type="button" aria-label="${esc(U.close)}">×</button><h2>${esc(n.name)}</h2><small>${esc(type)}</small>`
        + (n.amount ? `<p><small>${esc(U.value_kinds.annual_loss)}</small><br><span class="amount">${esc(n.amount)}</span></p>` : '')
        + [...new Set([n.description, n.summary].filter(Boolean))].map((t) => `<p>${esc(t)}</p>`).join('')
        + (n.symptom ? `<blockquote>„${esc(n.symptom)}”</blockquote>` : '')
        + `<button type="button" class="jump-btn" data-jump-map="${esc(n.id)}">${esc(U.show_on_map || 'Show on graph')}</button>`
        + section(U.values, values.map((v) => `<p>${esc(U.value_kinds[v.kind] || v.kind)}: <b>${esc(v.value)}</b> <small>${esc(v.trust)}</small></p>${quotes(v.sources)}`).join(''))
        + gapsHtml
        + section(U.links, rel.length ? `<ul>${rel.join('')}</ul>` : '')
        + section(U.said, quotes(n.sources));
    }
    drawer.hidden = false;
    drawer.scrollTop = 0;
    host.classList.add('drawer-open');
  }

  function clear() {
    selected = null;
    board.classList.remove('focus');
    board.querySelectorAll('.self,.hit').forEach((el) => el.classList.remove('self', 'hit'));
    wires.innerHTML = '';
    drawer.hidden = true;
    host.classList.remove('drawer-open');
  }

  function select(ref) {
    if (!ref || (!ref.startsWith('step:') && !byId.has(ref))) { clear(); return; }
    selected = ref;
    const hits = new Set(relatedIds(ref));
    board.classList.toggle('focus', onBoard.has(ref));
    board.querySelectorAll('[data-ref]').forEach((el) => {
      el.classList.toggle('self', el.dataset.ref === ref);
      el.classList.toggle('hit', hits.has(el.dataset.ref));
    });
    openDrawer(ref);
    const el = board.querySelector(`[data-ref="${CSS.escape(ref)}"]`);
    if (el) el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    requestAnimationFrame(drawWires);
    setTimeout(drawWires, 220);
  }

  host.addEventListener('click', (ev) => {
    if (panned) { panned = false; return; }
    if (ev.target.closest('.x')) { clear(); return; }
    const js = ev.target.closest('[data-jump-step]');
    if (js) {
      const colEl = board.querySelector(`[data-step-col="${CSS.escape(js.dataset.jumpStep)}"]`);
      if (colEl) wrap.scrollTo({ left: Math.max(0, colEl.offsetLeft - 150), behavior: 'smooth' });
      return;
    }
    const jm = ev.target.closest('[data-jump-map]');
    if (jm && window.__FDE_VIEW__) { window.__FDE_VIEW__.selectOnMap(jm.dataset.jumpMap); return; }
    const go = ev.target.closest('[data-go]');
    if (go) { select(go.dataset.go); return; }
    const ref = ev.target.closest('[data-ref]');
    if (ref && board.contains(ref)) {
      if (selected === ref.dataset.ref) clear(); else select(ref.dataset.ref);
      return;
    }
    if (selected && !ev.target.closest('#pDrawer')) clear();
  });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && selected && !host.hidden) clear(); });
  window.addEventListener('resize', drawWires);
  window.addEventListener('fde:tab', (ev) => { if (ev.detail?.name === 'process') requestAnimationFrame(drawWires); });
  window.addEventListener('fde:process-select', (ev) => { if (ev.detail?.id) select(ev.detail.id); });
  new ResizeObserver(drawWires).observe(board);
})();
