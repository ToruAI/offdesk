// Company map: a gravity layout of the model. D (the model as JSON) comes from tools/render.py.
// Concepts and people are nodes. Their data source is a caption, and a relationship Entity is an arrow.
(() => {
  const D = JSON.parse(document.getElementById('data').textContent), U = D.ui;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  if (window.self !== window.top) document.documentElement.classList.add('embedded');
  const byId = new Map(D.nodes.map((n) => [n.id, n]));

  // ---------- what is drawn ----------
  const PLUMBING = new Set(['SOURCED_FROM', 'HAS_VALUE', 'STEMS_FROM', 'JOINS']);
  const isData = (id) => byId.get(id).type === 'DataSource';
  const domain = D.edges.filter((e) => !PLUMBING.has(e.r) && !(isData(e.s) && isData(e.t)));
  const touching = new Map(D.nodes.map((n) => [n.id, []]));
  domain.forEach((e) => { touching.get(e.s).push(e); if (e.t !== e.s) touching.get(e.t).push(e); });
  const arrows = new Map(); // relationship or money flow with exactly two ends: drawn as one arrow
  for (const n of D.nodes) {
    const es = touching.get(n.id), from = es.filter((e) => e.r === 'FROM' && e.s === n.id), to = es.filter((e) => e.r === 'TO' && e.s === n.id);
    if (n.type === 'Entity' && es.length === 2 && from.length === 1 && to.length === 1) arrows.set(n.id, { from: from[0].t, to: to[0].t });
  }
  // An arrow needs drawn ends: one that points at another arrow stays a node.
  for (const [id, a] of [...arrows]) if (arrows.has(a.from) || arrows.has(a.to)) arrows.delete(id);
  const onMap = (n) => !['source', 'value', 'solution', 'trial'].includes(n.type) && !arrows.has(n.id)
    && (n.type !== 'DataSource' || touching.get(n.id).length > 0);
  const all = D.nodes.filter(onMap), drawn = new Set(all.map((n) => n.id));
  const STRUCTURE = new Set(['PART_OF', 'WORKS_IN']); // who belongs where: off until asked for
  const everyEdge = domain.filter((e) => drawn.has(e.s) && drawn.has(e.t))
    .map((e) => ({ s: e.s, t: e.t, label: U.rels[e.r.toLowerCase()] || e.r, weak: STRUCTURE.has(e.r), bad: e.r === 'AFFECTS' || e.r === 'CAUSED_BY' }));
  arrows.forEach((a, id) => everyEdge.push({ s: a.from, t: a.to, label: byId.get(id).name, id }));
  const ends = (list) => new Set(list.flatMap((e) => [e.s, e.t]));
  const everLinked = ends(everyEdge), loose = all.filter((n) => !everLinked.has(n.id));
  const everyNode = all.filter((n) => everLinked.has(n.id));
  let nodes = [], edges = [];
  const groundedIn = (id) => D.edges.filter((e) => e.r === 'STEMS_FROM' && e.s === id).map((e) => byId.get(e.t));

  // ---------- drawing ----------
  const svg = $('graph'), stage = $('stage'), NS = 'http://www.w3.org/2000/svg';
  const el = (tag, attrs, parent, text) => {
    const x = document.createElementNS(NS, tag);
    for (const k in attrs) x.setAttribute(k, attrs[k]);
    if (text !== undefined) x.textContent = text;
    parent.appendChild(x);
    return x;
  };
  const world = el('g', {}, svg), edgeLayer = el('g', {}, world), nodeLayer = el('g', {}, world), labelLayer = el('g', {}, world);
  const ctx = document.createElement('canvas').getContext('2d');
  const textWidth = (s, font) => { ctx.font = `${font} Inter, system-ui, sans-serif`; return ctx.measureText(s).width; };
  const clip = (s, font, max) => { let t = s; while (t && textWidth(t, font) > max) t = t.slice(0, -1); return t === s ? s : `${t.trimEnd()}…`; };
  function wrap(s, font, max) {
    const lines = [''];
    for (const w of s.split(/\s+/)) {
      const next = lines.at(-1) ? `${lines.at(-1)} ${w}` : w;
      if (!lines.at(-1) || textWidth(next, font) <= max) lines[lines.length - 1] = next; else lines.push(w);
    }
    return (lines.length > 2 ? [lines[0], lines.slice(1).join(' ')] : lines).map((l) => clip(l, font, max));
  }
  const typeName = (n) => U.types[n.category || n.type] || '';
  function caption(n) {
    if (n.type === 'problem') return n.amount || U.none;
    return [n.role || (n.category === 'object' ? '' : typeName(n)), groundedIn(n.id)[0]?.name].filter(Boolean).join(' · ');
  }
  for (const n of everyNode) {
    n.lines = wrap(n.name, '600 13px', 190);
    n.sub = clip(caption(n), '600 11px', 200);
    n.w = Math.max(84, ...n.lines.map((l) => textWidth(l, '600 13px')), textWidth(n.sub, '600 11px')) + 26;
    n.h = 18 + n.lines.length * 17 + (n.sub ? 14 : 0);
    n.g = el('g', { class: `node ${n.type}${n.review === 'proposed' && D.mode === 'work' ? ' proposed' : ''}`, tabindex: 0, role: 'button', 'aria-label': n.name }, nodeLayer);
    el('rect', { x: -n.w / 2, y: -n.h / 2, width: n.w, height: n.h, rx: 7 }, n.g);
    n.lines.forEach((l, i) => el('text', { y: -n.h / 2 + 22 + i * 17 }, n.g, l));
    if (n.sub) el('text', { class: 'sub', y: n.h / 2 - 10 }, n.g, n.sub);
    n.g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') select(n.id); });
  }
  const pairs = new Map();
  for (const e of everyEdge) {
    e.a = byId.get(e.s); e.b = byId.get(e.t);
    const key = [e.s, e.t].sort().join();
    if (!pairs.has(key)) pairs.set(key, []);
    pairs.get(key).push(e);
    e.g = el('g', { class: `edge${e.weak ? ' weak' : ''}${e.bad ? ' bad' : ''}` }, edgeLayer);
    e.ln = el('path', { class: 'ln', 'marker-end': 'url(#arrow)' }, e.g);
    e.hit = el('path', { class: 'hit' }, e.g);
    e.lg = el('g', { class: 'edge' }, labelLayer);
    e.text = el('text', { 'dominant-baseline': 'central' }, e.lg, e.label);
    e.tw = textWidth(e.label, '400 11px') + 8;
    for (const g of [e.g, e.lg]) {
      g.addEventListener('click', (ev) => { ev.stopPropagation(); if (!moved) select(e.id || e.s); });
      g.addEventListener('pointerenter', () => e.lg.classList.add('on'));
      g.addEventListener('pointerleave', () => e.lg.classList.toggle('on', !!focus && focus.edges.has(e)));
    }
  }
  pairs.forEach((list) => list.forEach((e, i) => { e.bend = (i - (list.length - 1) / 2) * 46 * (e.s <= e.t ? 1 : -1); }));

  function border(n, x, y) { // where the line towards x,y leaves the box
    const dx = x - n.x, dy = y - n.y, s = Math.min((n.w / 2 + 3) / Math.abs(dx || 1e-6), (n.h / 2 + 3) / Math.abs(dy || 1e-6));
    return [n.x + dx * s, n.y + dy * s];
  }
  function route(e) {
    const { a, b } = e;
    if (a === b) {
      const x = a.x + a.w / 2 - 14, y = a.y - a.h / 2 - 3;
      e.q = [[x - 24, y], [x, y - 60], [x + 8, y]];
    } else {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const m = [(a.x + b.x) / 2 - (dy / d) * e.bend, (a.y + b.y) / 2 + (dx / d) * e.bend];
      e.q = [border(a, ...m), m, border(b, ...m)];
    }
    const path = `M${e.q[0]} Q${e.q[1]} ${e.q[2]}`;
    e.ln.setAttribute('d', path); e.hit.setAttribute('d', path);
  }
  const at = (q, t) => [0, 1].map((i) => (1 - t) ** 2 * q[0][i] + 2 * t * (1 - t) * q[1][i] + t * t * q[2][i]);
  function labels() { // a label shows where it covers nothing; the rest appear on hover or selection
    const taken = nodes.map((n) => [n.x - n.w / 2, n.y - n.h / 2, n.x + n.w / 2, n.y + n.h / 2]);
    const order = focus ? [...edges].sort((x, y) => focus.edges.has(y) - focus.edges.has(x)) : edges;
    for (const e of order) {
      if (e.bad && !(focus && focus.edges.has(e))) { // red says enough
        const m = at(e.q, 0.5);
        e.text.setAttribute('x', m[0]); e.text.setAttribute('y', m[1]); e.lg.classList.remove('lab');
        continue;
      }
      let free = false, p;
      for (const t of [0.5, 0.4, 0.6, 0.3, 0.7]) {
        p = at(e.q, t);
        const box = [p[0] - e.tw / 2, p[1] - 8, p[0] + e.tw / 2, p[1] + 8];
        free = !taken.some((r) => box[0] < r[2] && r[0] < box[2] && box[1] < r[3] && r[1] < box[3]);
        if (free) { taken.push(box); break; }
      }
      if (!free) p = at(e.q, 0.5);
      e.text.setAttribute('x', p[0]); e.text.setAttribute('y', p[1]);
      e.lg.classList.toggle('lab', free);
    }
  }
  const place = (n) => n.g.setAttribute('transform', `translate(${n.x},${n.y})`);

  // ---------- gravity ----------
  function settle(turn) {
    const N = nodes.length, R = 60 * Math.sqrt(N) + 120, STEPS = N > 120 ? 180 : 500;
    // Seed neighbours next to each other, so the result is the same each time and has few crossings.
    const seen = new Set(), order = [], degree = (n) => touching.get(n.id).length;
    const near = new Map(nodes.map((n) => [n, []]));
    edges.forEach((e) => { near.get(e.a).push(e.b); near.get(e.b).push(e.a); });
    for (const start of [...nodes].sort((a, b) => degree(b) - degree(a) || a.name.localeCompare(b.name))) {
      const queue = [start];
      while (queue.length) { const n = queue.shift(); if (!seen.has(n)) { seen.add(n); order.push(n); queue.push(...near.get(n)); } }
    }
    order.forEach((n, i) => { const t = i * 2.4 + turn, r = R * (turn % 2 ? 1 : 0.7) * Math.sqrt((i + 0.5) / N); n.x = Math.cos(t) * r * 1.4; n.y = Math.sin(t) * r; n.vx = n.vy = 0; });
    for (let step = 0; step < STEPS; step++) {
      const cool = 1 - step / STEPS;
      nodes.forEach((n) => { n.fx = -n.x * 0.012; n.fy = -n.y * 0.024; });
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
        const a = nodes[i], b = nodes[j], dx = a.x - b.x || 0.1, dy = a.y - b.y || 0.1, d2 = dx * dx + dy * dy, d = Math.sqrt(d2), f = 150000 / (d2 + 400);
        let fx = (dx / d) * f, fy = (dy / d) * f;
        const ox = (a.w + b.w) / 2 + 34 - Math.abs(dx), oy = (a.h + b.h) / 2 + 34 - Math.abs(dy);
        if (ox > 0 && oy > 0) { if (ox < oy) fx += Math.sign(dx) * ox * 0.5; else fy += Math.sign(dy) * oy * 0.5; }
        a.fx += fx; a.fy += fy; b.fx -= fx; b.fy -= fy;
      }
      for (const e of edges) {
        if (e.a === e.b) continue;
        const dx = e.b.x - e.a.x, dy = e.b.y - e.a.y, d = Math.hypot(dx, dy) || 1, f = (d - 190) * 0.035;
        e.a.fx += (dx / d) * f; e.a.fy += (dy / d) * f; e.b.fx -= (dx / d) * f; e.b.fy -= (dy / d) * f;
        if (step < STEPS / 3 || N > 120) continue;
        for (const n of nodes) { // push boxes off lines that are not theirs
          if (n === e.a || n === e.b) continue;
          const t = ((n.x - e.a.x) * dx + (n.y - e.a.y) * dy) / (d * d);
          if (t < 0.05 || t > 0.95) continue;
          const px = n.x - e.a.x - t * dx, py = n.y - e.a.y - t * dy, gap = Math.hypot(px, py) || 1;
          const nx = gap > 0.5 ? px / gap : -dy / d, ny = gap > 0.5 ? py / gap : dx / d;
          const need = Math.abs(nx) * n.w / 2 + Math.abs(ny) * n.h / 2 + 14;
          if (gap < need) { n.fx += nx * (need - gap) * 0.45; n.fy += ny * (need - gap) * 0.45; }
        }
      }
      for (const n of nodes) {
        n.vx = (n.vx + n.fx) * 0.6; n.vy = (n.vy + n.fy) * 0.6;
        const v = Math.hypot(n.vx, n.vy), max = 2 + 28 * cool, k = v > max ? max / v : 1;
        n.x += n.vx * k; n.y += n.vy * k;
      }
    }
  }

  // What a tangle costs, in pixels of arrow length: one crossing is worth a detour of about CROSSING px.
  const LENGTH = 215, CROSSING = 300, BOX_ON_LINE = 750, OVERLAP = 2000;
  const side = (p, q, o) => Math.sign((q.x - p.x) * (o.y - p.y) - (q.y - p.y) * (o.x - p.x));
  const crosses = (e, f) => e.a !== f.a && e.a !== f.b && e.b !== f.a && e.b !== f.b
    && side(e.a, e.b, f.a) !== side(e.a, e.b, f.b) && side(f.a, f.b, e.a) !== side(f.a, f.b, e.b);
  function covers(n, e) { // does the box lie on a line that is not its own?
    if (n === e.a || n === e.b) return false;
    let from = 0, to = 1;
    for (const [p, d, c, half] of [[e.a.x, e.b.x - e.a.x, n.x, n.w / 2 + 6], [e.a.y, e.b.y - e.a.y, n.y, n.h / 2 + 6]]) {
      if (Math.abs(d) < 1e-6) { if (Math.abs(p - c) > half) return false; continue; }
      const t1 = (c - half - p) / d, t2 = (c + half - p) / d;
      from = Math.max(from, Math.min(t1, t2)); to = Math.min(to, Math.max(t1, t2));
    }
    return from < to;
  }
  function cost(n, own) { // the part of the picture that changes when n moves
    let sum = Math.hypot(n.x * 0.7, n.y) * 0.15;
    for (const m of nodes) {
      if (m === n) continue;
      const dx = Math.abs(m.x - n.x), dy = Math.abs(m.y - n.y);
      if (dx < (m.w + n.w) / 2 + 24 && dy < (m.h + n.h) / 2 + 24) sum += OVERLAP;
      sum += Math.max(0, 230 - Math.hypot(dx, dy)) * 0.6;
    }
    for (const e of edges) if (covers(n, e)) sum += BOX_ON_LINE;
    for (const e of own) {
      sum += Math.abs(Math.hypot(e.a.x - e.b.x, e.a.y - e.b.y) - LENGTH);
      for (const f of edges) if (f !== e && crosses(e, f)) sum += CROSSING;
      for (const m of nodes) if (m !== n && covers(m, e)) sum += BOX_ON_LINE;
    }
    return sum;
  }
  function untangle() { // each box tries places around itself and its neighbours, and moves where it costs less
    for (let pass = 0; pass < 8; pass++) {
      let better = false;
      for (const n of nodes) {
        const own = edges.filter((e) => e.a !== e.b && (e.a === n || e.b === n));
        const home = [n.x, n.y], tries = [];
        for (const c of [n, ...own.map((e) => (e.a === n ? e.b : e.a))]) {
          for (const radius of c === n ? [40, 110] : [LENGTH - 50, LENGTH + 30]) {
            for (let i = 0; i < 12; i++) tries.push([c.x + Math.cos(i * Math.PI / 6) * radius * 1.15, c.y + Math.sin(i * Math.PI / 6) * radius]);
          }
        }
        let best = home, least = cost(n, own) - 1;
        for (const t of tries) {
          [n.x, n.y] = t;
          const c = cost(n, own);
          if (c < least) { least = c; best = t; }
        }
        [n.x, n.y] = best;
        if (best !== home) better = true;
      }
      if (!better) break;
    }
  }
  function total() {
    let sum = 0;
    edges.forEach((e, i) => {
      sum += Math.abs(Math.hypot(e.a.x - e.b.x, e.a.y - e.b.y) - LENGTH) * 0.5;
      for (let j = i + 1; j < edges.length; j++) if (crosses(e, edges[j])) sum += CROSSING;
      for (const n of nodes) if (covers(n, e)) sum += BOX_ON_LINE;
    });
    return sum;
  }
  function gravity() {
    const size = nodes.length * edges.length, big = size > 16000;
    const starts = Math.max(1, Math.min(8, Math.round(5000 / size))); // fixed by size, so the map looks the same each time
    let best = null;
    for (let i = 0; i < starts; i++) {
      settle(i);
      if (!big) untangle();
      const score = total();
      if (!best || score < best.score) best = { score, at: nodes.map((n) => [n.x, n.y]) };
    }
    nodes.forEach((n, i) => { [n.x, n.y] = best.at[i]; });
  }

  // ---------- zoom and pan: the wheel only zooms, dragging only moves ----------
  let view = { x: 0, y: 0, k: 1 }, touched = false, moved = false, drag = null;
  const apply = () => world.setAttribute('transform', `translate(${view.x},${view.y}) scale(${view.k})`);
  function fit() {
    const r = stage.getBoundingClientRect();
    if (!nodes.length || r.width < 10) return;
    const x1 = Math.min(...nodes.map((n) => n.x - n.w / 2)), x2 = Math.max(...nodes.map((n) => n.x + n.w / 2));
    const y1 = Math.min(...nodes.map((n) => n.y - n.h / 2)), y2 = Math.max(...nodes.map((n) => n.y + n.h / 2));
    const side = $('info').hidden || r.width < 700 ? 0 : 340, w = r.width - side;
    const k = Math.min(1.25, (w - 48) / (x2 - x1), (r.height - 48) / (y2 - y1));
    view = { k, x: (w - (x1 + x2) * k) / 2, y: (r.height - (y1 + y2) * k) / 2 };
    touched = false;
    apply();
  }
  stage.addEventListener('wheel', (ev) => {
    if (ev.target.closest('#info')) return;
    ev.preventDefault();
    const r = stage.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const delta = Math.max(-60, Math.min(60, ev.deltaY * (ev.deltaMode ? 20 : 1)));
    const k = Math.min(3, Math.max(0.15, view.k * Math.exp(-delta * (ev.ctrlKey ? 0.012 : 0.003))));
    view = { k, x: mx - (mx - view.x) * (k / view.k), y: my - (my - view.y) * (k / view.k) };
    touched = true;
    apply();
  }, { passive: false });
  stage.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0 || ev.target.closest('#info')) return;
    const n = nodes.find((x) => x.g.contains(ev.target));
    drag = { n, x: ev.clientX, y: ev.clientY, ox: n ? n.x : view.x, oy: n ? n.y : view.y };
    moved = false;
  });
  window.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    moved = touched = true;
    if (drag.n) {
      drag.n.x = drag.ox + dx / view.k; drag.n.y = drag.oy + dy / view.k;
      place(drag.n);
      edges.forEach((e) => { if (e.a === drag.n || e.b === drag.n) route(e); });
      labels();
    } else { stage.classList.add('pan'); view.x = drag.ox + dx; view.y = drag.oy + dy; apply(); }
  });
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, () => { drag = null; stage.classList.remove('pan'); });
  stage.addEventListener('click', (ev) => {
    if (moved || ev.target.closest('#info')) return;
    const n = nodes.find((x) => x.g.contains(ev.target));
    select(n ? n.id : null);
  });

  // ---------- selection and details ----------
  let focus = null;
  function paint() {
    nodes.forEach((n) => { n.g.classList.toggle('dim', !!focus && !focus.nodes.has(n.id)); n.g.classList.toggle('sel', !!focus && focus.id === n.id); });
    edges.forEach((e) => {
      const on = !!focus && focus.edges.has(e);
      for (const g of [e.g, e.lg]) { g.classList.toggle('on', on); g.classList.toggle('dim', !!focus && !on); }
    });
    labels();
  }
  const link = (n) => `<button type="button" data-go="${esc(n.id)}">${esc(n.name)}</button>`;
  const quotes = (list) => (list || []).map((s) => `<blockquote>„${esc(s.quote)}”<small>${esc(s.name)}</small></blockquote>`).join('');
  function details(n) {
    const rel = everyEdge.filter((e) => e.id !== n.id && (e.s === n.id || e.t === n.id)).map((e) => (e.s === n.id
      ? `<li><small>${esc(e.label)}</small> ${link(e.b)}</li>` : `<li>${link(e.a)} <small>${esc(e.label)}</small></li>`));
    for (const e of touching.get(n.id)) { // ends that are not on the map: solutions, trials, the ends of an arrow
      const o = byId.get(e.s === n.id ? e.t : e.s);
      if (drawn.has(n.id) && (drawn.has(o.id) || arrows.has(o.id))) continue;
      const word = esc(U.rels[e.r.toLowerCase()] || e.r);
      rel.push(e.s === n.id ? `<li><small>${word}</small> ${link(o)}</li>` : `<li>${link(o)} <small>${word}</small></li>`);
    }
    const data = groundedIn(n.id).map((d) => `<li><code>${esc(d.name)}</code> <small>${esc(U.kinds[d.kind] || d.kind)}</small>${d.on ? `<br><code>${esc(d.on)}</code>` : ''}</li>`);
    const values = D.edges.filter((e) => e.r === 'HAS_VALUE' && e.s === n.id).map((e) => byId.get(e.t));
    const section = (title, body) => (body ? `<h3>${esc(title)}</h3>${body}` : '');
    const type = [typeName(n), n.role, n.review === 'proposed' && D.mode === 'work' ? U.proposed : ''].filter(Boolean).join(' · ');
    $('info').innerHTML = `<button class="x" type="button" aria-label="${esc(U.close)}">×</button><h2>${esc(n.name)}</h2><small>${esc(type)}</small>`
      + (n.amount ? `<p><small>${esc(U.value_kinds.annual_loss)}</small><br><span class="amount">${esc(n.amount)}</span></p>` : '')
      + [...new Set([n.description, n.summary].filter(Boolean))].map((t) => `<p>${esc(t)}</p>`).join('')
      + section(U.values, values.map((v) => `<p>${esc(U.value_kinds[v.kind] || v.kind)}: <b>${esc(v.value)}</b> <small>${esc(v.trust)}</small></p>${quotes(v.sources)}`).join(''))
      + section(U.links, rel.length ? `<ul>${rel.join('')}</ul>` : '')
      + section(U.data, data.length ? `<ul>${data.join('')}</ul>` : '')
      + section(U.said, quotes(n.sources));
    $('info').scrollTop = 0;
  }
  function select(id) {
    const n = byId.get(id);
    $('info').hidden = !n;
    focus = null;
    if (n) {
      const es = new Set(edges.filter((e) => e.id === id || e.s === id || e.t === id));
      if (es.size) focus = { id, edges: es, nodes: new Set([...es].flatMap((e) => [e.s, e.t])) };
      details(n);
      const width = stage.clientWidth, right = n.g && nodes.includes(n) ? view.x + (n.x + n.w / 2) * view.k : 0;
      if (width >= 700 && right > width - 360) { view.x -= right - (width - 360); apply(); } // not under the panel
    }
    paint();
  }
  $('info').addEventListener('click', (ev) => {
    if (ev.target.closest('.x')) select(null);
    const go = ev.target.closest('[data-go]');
    if (go) select(go.dataset.go);
  });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') { $('find').value = ''; select(null); } });

  const fold = (s) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ł/g, 'l');
  $('find').addEventListener('input', () => {
    const q = fold($('find').value.trim());
    select(null);
    if (!q) return;
    const hit = new Set(nodes.filter((n) => fold(`${n.name} ${n.sub}`).includes(q)).map((n) => n.id));
    const es = new Set(edges.filter((e) => e.id && fold(e.label).includes(q)));
    es.forEach((e) => { hit.add(e.s); hit.add(e.t); });
    focus = { id: null, edges: es, nodes: hit };
    paint();
  });
  $('find').addEventListener('keydown', (ev) => { if (ev.key === 'Enter' && focus) { const first = [...focus.nodes][0]; if (first) select(first); } });
  $('fit').addEventListener('click', fit);

  // ---------- tabs ----------
  const tabs = [...document.querySelectorAll('[data-view]')];
  function open(name) {
    tabs.forEach((b) => { b.setAttribute('aria-selected', String(b.dataset.view === name)); $(b.dataset.view).hidden = b.dataset.view !== name; });
    document.querySelector('.tools').hidden = name !== 'map';
  }
  tabs.forEach((b) => b.addEventListener('click', () => open(b.dataset.view)));
  document.querySelectorAll('[data-node]').forEach((b) => b.addEventListener('click', () => { open('map'); select(b.dataset.node); }));

  if (loose.length) {
    $('loose').hidden = false;
    $('loose').innerHTML = `<span>${esc(U.loose)}</span>${loose.map(link).join('')}`;
    $('loose').addEventListener('click', (ev) => { const b = ev.target.closest('[data-go]'); if (b) select(b.dataset.go); });
  }
  function draw() {
    const structure = $('structure').getAttribute('aria-pressed') === 'true';
    edges = everyEdge.filter((e) => structure || !e.weak);
    if (!edges.length) edges = everyEdge;
    const used = ends(edges);
    nodes = everyNode.filter((n) => used.has(n.id) || (n.type === 'problem' && everLinked.has(n.id)));
    const shown = new Set(nodes);
    everyNode.forEach((n) => { n.g.style.display = shown.has(n) ? '' : 'none'; });
    everyEdge.forEach((e) => { for (const g of [e.g, e.lg]) g.style.display = edges.includes(e) ? '' : 'none'; });
    $('nothing').hidden = nodes.length > 0;
    if (nodes.length) gravity();
    nodes.forEach(place);
    edges.forEach(route);
    select(null);
    fit();
  }
  $('structure').hidden = !everyEdge.some((e) => e.weak);
  $('structure').addEventListener('click', () => {
    $('structure').setAttribute('aria-pressed', String($('structure').getAttribute('aria-pressed') !== 'true'));
    draw();
  });
  draw();
  new ResizeObserver(() => { if (!touched) fit(); }).observe(stage);
})();
