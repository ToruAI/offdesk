// Company map: Process-spine backbone + readable boxed nodes + zero-gravity problem satellites.
// - Every node has its label cleanly inside its box (always visible, zero overlapping text).
// - Edge labels appear only on hover or selection so lines stay calm at rest.
// - Process steps run left-to-right; people sit above; systems & data sit below.
// - Problems exert ZERO gravity on entities: each problem attaches as a compact pill stack
//   directly on every node it affects. Hovering or clicking any instance highlights ALL places
//   where that same problem appears across the company, connected by subtle sync arcs.
(() => {
  const D = JSON.parse(document.getElementById('data').textContent), U = D.ui;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  if (window.self !== window.top) document.documentElement.classList.add('embedded');
  const byId = new Map(D.nodes.map((n) => [n.id, n]));

  // ---------- graph model ----------
  const PLUMBING = new Set(['SOURCED_FROM', 'HAS_VALUE', 'STEMS_FROM', 'JOINS']);
  const STRUCTURE = new Set(['PART_OF', 'WORKS_IN']);
  const isData = (id) => byId.get(id)?.type === 'DataSource';
  const domain = D.edges.filter((e) => !PLUMBING.has(e.r) && !(isData(e.s) && isData(e.t)));
  const touching = new Map(D.nodes.map((n) => [n.id, []]));
  domain.forEach((e) => {
    if (touching.has(e.s)) touching.get(e.s).push(e);
    if (e.t !== e.s && touching.has(e.t)) touching.get(e.t).push(e);
  });
  const arrows = new Map();
  for (const n of D.nodes) {
    const es = touching.get(n.id), from = es.filter((e) => e.r === 'FROM' && e.s === n.id), to = es.filter((e) => e.r === 'TO' && e.s === n.id);
    if (n.type === 'Entity' && es.length === 2 && from.length === 1 && to.length === 1) arrows.set(n.id, { from: from[0].t, to: to[0].t });
  }
  for (const [id, a] of [...arrows]) if (arrows.has(a.from) || arrows.has(a.to)) arrows.delete(id);
  const onMap = (n) => !['source', 'value', 'solution', 'trial'].includes(n.type) && !arrows.has(n.id)
    && (n.type !== 'DataSource' || touching.get(n.id).length > 0);
  const all = D.nodes.filter(onMap), drawn = new Set(all.map((n) => n.id));
  const everyEdge = domain.filter((e) => drawn.has(e.s) && drawn.has(e.t))
    .map((e) => ({ s: e.s, t: e.t, r: e.r, label: U.rels[e.r.toLowerCase()] || e.r, weak: STRUCTURE.has(e.r), bad: e.r === 'AFFECTS' || e.r === 'CAUSED_BY' }));
  arrows.forEach((a, id) => everyEdge.push({ s: a.from, t: a.to, r: 'ARROW', label: byId.get(id).name, id }));
  const everLinked = new Set(everyEdge.flatMap((e) => [e.s, e.t]));
  const loose = all.filter((n) => !everLinked.has(n.id));
  // The live screen passes the theme chosen there (#theme=dark); on its own the page follows the system.
  const setTheme = (t) => { if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme; };
  setTheme(new URLSearchParams(location.hash.slice(1)).get('theme'));
  // The analysis mode opens the map with #around=<id>: only this node and what it touches, or #around=<id,id>: the two ends of a link.
  const around = (new URLSearchParams(location.hash.slice(1)).get('around') || '').split(',').filter((id) => drawn.has(id));
  const near = new Set(around);
  if (around.length) {
    document.documentElement.classList.add('around');
    if (around.length === 1) everyEdge.filter((e) => e.s === around[0] || e.t === around[0]).forEach((e) => near.add(e.s).add(e.t));
  }
  const linkedNodes = all.filter((n) => everLinked.has(n.id) && (!around.length || near.has(n.id)));
  const groundedIn = (id) => D.edges.filter((e) => e.r === 'STEMS_FROM' && e.s === id).map((e) => byId.get(e.t)).filter(Boolean);

  // ---------- classification & text wrapping ----------
  const degOfId = (id) => touching.get(id)?.length || 0;
  const maxLoss = Math.max(0, ...linkedNodes.filter((n) => n.type === 'problem' && n.loss_low != null).map((n) => n.loss_low));
  const problemRank = (a, b) => ((b.loss_low ?? -1) - (a.loss_low ?? -1)) || (degOfId(b.id) - degOfId(a.id)) || a.name.localeCompare(b.name);
  const sectionOf = (n) => {
    if (n.type === 'problem') return 'problems';
    if (n.category === 'process') return 'processes';
    if (n.category === 'person' || n.category === 'department' || n.category === 'company') return 'people';
    if (n.category === 'system' || n.type === 'DataSource') return 'systems';
    return 'money';
  };
  const SECTION_ORDER = ['problems', 'processes', 'people', 'systems', 'money'];
  const SECTION_COLOR = {
    problems: 'var(--c-problem)', processes: 'var(--c-process)', people: 'var(--c-people)',
    systems: 'var(--c-system)', money: 'var(--c-money)',
  };
  const hiddenGroups = new Set();

  // ---------- SVG layers ----------
  const svg = $('graph'), stage = $('stage'), NS = 'http://www.w3.org/2000/svg';
  const el = (tag, attrs, parent, text) => {
    const x = document.createElementNS(NS, tag);
    for (const k in attrs) x.setAttribute(k, attrs[k]);
    if (text !== undefined) x.textContent = text;
    parent.appendChild(x);
    return x;
  };
  const world = el('g', {}, svg);
  const bgLayer = el('g', {}, world);
  const edgeLayer = el('g', {}, world);
  const syncLayer = el('g', {}, world);
  const nodeLayer = el('g', {}, world);
  const labelLayer = el('g', {}, world);

  const ctx = document.createElement('canvas').getContext('2d');
  const textWidth = (s, font) => { ctx.font = `${font} Inter, system-ui, sans-serif`; return ctx.measureText(s).width; };
  const clip = (s, font, max) => { let t = s; while (t && textWidth(t, font) > max) t = t.slice(0, -1); return t === s ? s : `${t.trimEnd()}…`; };
  function wrap(s, font, max, maxLines = 2) {
    const lines = [''];
    for (const w of String(s || '').split(/\s+/)) {
      const next = lines.at(-1) ? `${lines.at(-1)} ${w}` : w;
      if (!lines.at(-1) || textWidth(next, font) <= max) lines[lines.length - 1] = next; else lines.push(w);
    }
    const out = lines.length > maxLines ? [...lines.slice(0, maxLines - 1), lines.slice(maxLines - 1).join(' ')] : lines;
    return out.map((l) => clip(l, font, max));
  }
  const typeName = (n) => U.types[n.category || n.type] || '';

  // Active render items
  let items = [];
  let itemByKey = new Map();
  let itemsById = new Map();
  let drawEdges = [];
  const expandedAnchors = new Set();
  const MAX_VISIBLE_PROBS = 2;

  function measureBox(it) {
    const n = it.node;
    if (it.isMore) {
      const font = '700 10px';
      it.lines = [it.label];
      it.sub = '';
      it.w = Math.max(54, Math.round(textWidth(it.label, font) + 20));
      it.h = 20;
      it.lh = 12;
    } else if (it.isProb) {
      const font = '500 10.5px', subFont = '600 9.5px', maxW = 156;
      it.lines = wrap(n.name, font, maxW, 1);
      it.sub = n.amount_short ? clip(n.amount_short, subFont, maxW) : '';
      const contentW = Math.max(96, ...it.lines.map((l) => textWidth(l, font)), it.sub ? textWidth(it.sub, subFont) : 0);
      it.w = Math.min(180, Math.round(contentW + 20));
      it.h = 10 + it.lines.length * 13 + (it.sub ? 11 : 0);
      it.lh = 13;
    } else {
      const font = '600 11.5px', subFont = '400 10px';
      const maxW = it.sec === 'processes' ? 156 : 162;
      it.lines = wrap(n.name, font, maxW, 2);
      const rawSub = it.sec === 'processes' ? '' : (n.role || (n.category === 'object' ? '' : typeName(n)));
      it.sub = rawSub ? clip(rawSub, subFont, maxW) : '';
      const contentW = Math.max(108, ...it.lines.map((l) => textWidth(l, font)), it.sub ? textWidth(it.sub, subFont) : 0);
      it.w = Math.min(186, Math.round(contentW + 24));
      it.h = 16 + it.lines.length * 15 + (it.sub ? 13 : 0);
      it.lh = 15;
    }
  }

  function makeItemSvg(it) {
    const n = it.node;
    if (it.isMore) {
      const g = el('g', {
        class: `node prob-more${it.expanded ? ' expanded' : ''}`,
        tabindex: 0, role: 'button', 'aria-label': it.label,
      }, nodeLayer);
      el('rect', { class: 'box', x: -it.w / 2, y: -it.h / 2, width: it.w, height: it.h, rx: 10 }, g);
      el('text', { class: 'lbl', y: 3.5 }, g, it.label);
      it.g = g;
      g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggleAnchor(it.anchorKey); } });
      g.addEventListener('pointerenter', () => { if (!drag) setHover(it.anchorKey); });
      g.addEventListener('pointerleave', () => { if (!drag) setHover(null); });
      return;
    }
    const prop = n.review === 'proposed' && D.mode === 'work' ? ' proposed' : '';
    const g = el('g', {
      class: `node ${n.type} sec-${it.sec}${prop}`,
      tabindex: 0, role: 'button', 'aria-label': n.name,
    }, nodeLayer);
    el('rect', { class: 'box', x: -it.w / 2, y: -it.h / 2, width: it.w, height: it.h, rx: it.isProb ? 6 : 8 }, g);
    const startY = -it.h / 2 + (it.isProb ? 13.5 : 18);
    it.lines.forEach((l, i) => el('text', { class: 'lbl', y: startY + i * it.lh }, g, l));
    if (it.sub) el('text', { class: 'sub', y: it.h / 2 - (it.isProb ? 5 : 8) }, g, it.sub);

    // Compact badge on corner: step number for processes, ×N for multi-place problems
    if (it.sec === 'processes' && n.journey_step != null && n.journey_step !== '') {
      const bx = -it.w / 2 + 2, by = -it.h / 2 + 2;
      el('circle', { class: 'badge-bg', cx: bx, cy: by, r: 9.5 }, g);
      el('text', { class: 'badge-txt', x: bx, y: by }, g, String(n.journey_step));
    } else if (it.isProb && it.multiCount > 1) {
      const bx = it.w / 2 - 2, by = -it.h / 2 + 2;
      el('rect', { class: 'badge-bg', x: bx - 11, y: by - 7.5, width: 22, height: 15, rx: 7.5 }, g);
      el('text', { class: 'badge-txt', x: bx, y: by }, g, `×${it.multiCount}`);
    }

    it.g = g;
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') select(it.id); });
    g.addEventListener('pointerenter', () => { if (!drag) setHover(it.id); });
    g.addEventListener('pointerleave', () => { if (!drag) setHover(null); });
  }

  function makeEdgeSvg(e) {
    const g = el('g', { class: `edge${e.weak ? ' weak' : ''}${e.tether ? ' tether' : ''}` }, edgeLayer);
    const ln = el('path', { class: 'ln' }, g);
    if (!e.tether) ln.setAttribute('marker-end', 'url(#arrow)');
    const hit = el('path', { class: 'hit' }, g);
    const lg = el('g', { class: `edge${e.weak ? ' weak' : ''}${e.tether ? ' tether' : ''}` }, labelLayer);
    const text = el('text', { 'dominant-baseline': 'central' }, lg, e.tether && !around.length ? '' : e.label);
    e.g = g; e.ln = ln; e.hit = hit; e.lg = lg; e.text = text;
    for (const grp of [g, lg]) {
      grp.addEventListener('click', (ev) => { ev.stopPropagation(); if (!moved) select(e.id || e.a.id); });
      grp.addEventListener('pointerenter', () => {
        if (!e.tether) { lg.classList.add('on'); g.classList.add('on'); ln.setAttribute('marker-end', 'url(#arrow-on)'); }
      });
      grp.addEventListener('pointerleave', () => {
        const active = isEdgeActive(e);
        lg.classList.toggle('on', active);
        g.classList.toggle('on', active);
        if (!e.tether) ln.setAttribute('marker-end', active ? 'url(#arrow-on)' : 'url(#arrow)');
      });
    }
  }

  function border(it, x, y, pad = 2) {
    const dx = x - it.x, dy = y - it.y;
    const s = Math.min((it.w / 2 + pad) / Math.abs(dx || 1e-6), (it.h / 2 + pad) / Math.abs(dy || 1e-6));
    return [it.x + dx * s, it.y + dy * s];
  }
  function routeEdge(e) {
    const { a, b } = e;
    if (a === b) {
      const x = a.x + a.w / 2 - 14, y = a.y - a.h / 2 - 2;
      e.q = [[x - 20, y], [x, y - 48], [x + 8, y]];
    } else {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const bend = e.bend || 0;
      const mx = (a.x + b.x) / 2 - (dy / d) * bend, my = (a.y + b.y) / 2 + (dx / d) * bend;
      e.q = [border(a, mx, my, 2), [mx, my], border(b, mx, my, e.tether ? 2 : 5)];
    }
    const path = `M${e.q[0][0].toFixed(1)},${e.q[0][1].toFixed(1)} Q${e.q[1][0].toFixed(1)},${e.q[1][1].toFixed(1)} ${e.q[2][0].toFixed(1)},${e.q[2][1].toFixed(1)}`;
    e.ln.setAttribute('d', path);
    e.hit.setAttribute('d', path);
    const m = [0.25 * e.q[0][0] + 0.5 * e.q[1][0] + 0.25 * e.q[2][0], 0.25 * e.q[0][1] + 0.5 * e.q[1][1] + 0.25 * e.q[2][1]];
    e.text.setAttribute('x', m[0].toFixed(1));
    e.text.setAttribute('y', m[1].toFixed(1));
  }
  const placeItem = (it) => it.g.setAttribute('transform', `translate(${it.x.toFixed(1)},${it.y.toFixed(1)})`);

  // ---------- build scene: entities + zero-gravity problem satellites ----------
  let sectioned = false;

  function buildScene(entityNodes, entityEdges, problemNodes, allBaseEdges) {
    bgLayer.innerHTML = ''; edgeLayer.innerHTML = ''; syncLayer.innerHTML = ''; nodeLayer.innerHTML = ''; labelLayer.innerHTML = '';
    items = []; itemByKey = new Map(); itemsById = new Map(); drawEdges = [];
    const register = (it) => {
      measureBox(it);
      items.push(it);
      itemByKey.set(it.key, it);
      if (!itemsById.has(it.id)) itemsById.set(it.id, []);
      itemsById.get(it.id).push(it);
    };

    const probTargets = new Map(problemNodes.map((p) => [p.id, []]));
    const visibleEntityIds = new Set(entityNodes.map((n) => n.id));
    allBaseEdges.forEach((e) => {
      if (probTargets.has(e.s) && visibleEntityIds.has(e.t)) probTargets.get(e.s).push({ target: e.t, label: e.label, r: e.r });
      else if (probTargets.has(e.t) && visibleEntityIds.has(e.s)) probTargets.get(e.t).push({ target: e.s, label: e.label, r: e.r });
    });

    for (const n of entityNodes) {
      const sec = sectionOf(n);
      register({ key: n.id, id: n.id, node: n, sec, weight: degOfId(n.id), isProb: false, anchorKey: null, multiCount: 1, x: 0, y: 0 });
    }

    const pairCount = new Map();
    for (const e of entityEdges) {
      const a = itemByKey.get(e.s), b = itemByKey.get(e.t);
      if (!a || !b) continue;
      const pk = [e.s, e.t].sort().join();
      pairCount.set(pk, (pairCount.get(pk) || 0) + 1);
      drawEdges.push({ sKey: a.key, tKey: b.key, a, b, r: e.r, label: e.label, weak: e.weak, tether: false, id: e.id, pk });
    }
    const pairIdx = new Map();
    drawEdges.forEach((e) => {
      const cnt = pairCount.get(e.pk) || 1;
      const i = pairIdx.get(e.pk) || 0;
      pairIdx.set(e.pk, i + 1);
      e.bend = cnt > 1 ? (i - (cnt - 1) / 2) * 34 * (e.sKey <= e.tKey ? 1 : -1) : 0;
    });

    if (sectioned) {
      for (const p of problemNodes) {
        const targets = probTargets.get(p.id) || [];
        const it = { key: p.id, id: p.id, node: p, sec: 'problems', weight: targets.length, isProb: true, anchorKey: null, multiCount: 1, x: 0, y: 0 }; // drawn once here
        register(it);
        const seenT = new Set();
        for (const t of targets) {
          if (seenT.has(t.target)) continue;
          seenT.add(t.target);
          const b = itemByKey.get(t.target);
          if (b) drawEdges.push({ sKey: it.key, tKey: b.key, a: it, b, r: t.r, label: t.label, weak: false, tether: true, bend: 0 });
        }
      }
      for (const e of allBaseEdges) { // one problem causes another
        const a = itemByKey.get(e.s), b = itemByKey.get(e.t);
        if (a?.isProb && b?.isProb && a !== b) drawEdges.push({ sKey: a.key, tKey: b.key, a, b, r: e.r, label: e.label, weak: false, tether: true, bend: 0 });
      }
    } else {
      const anchorMap = new Map(); // anchorKey -> [{ p, t, totalTargets }]
      for (const p of problemNodes) {
        const uniqueTargets = [];
        const seen = new Set();
        for (const t of probTargets.get(p.id) || []) { if (!seen.has(t.target)) { seen.add(t.target); uniqueTargets.push(t); } }
        if (!uniqueTargets.length) {
          register({ key: `${p.id}@free`, id: p.id, node: p, sec: 'problems', weight: 1, isProb: true, anchorKey: null, multiCount: 1, x: 0, y: 0 });
        } else {
          for (const t of uniqueTargets) {
            const anchor = itemByKey.get(t.target);
            if (!anchor) continue;
            if (!anchorMap.has(anchor.key)) anchorMap.set(anchor.key, []);
            anchorMap.get(anchor.key).push({ p, t, totalTargets: uniqueTargets.length });
          }
        }
      }
      anchorMap.forEach((entries, anchorKey) => {
        const anchor = itemByKey.get(anchorKey);
        if (!anchor) return;
        entries.sort((a, b) => problemRank(a.p, b.p));
        const isExp = expandedAnchors.has(anchorKey);
        const visible = isExp ? entries : entries.slice(0, MAX_VISIBLE_PROBS);
        const hidden = isExp ? [] : entries.slice(MAX_VISIBLE_PROBS);
        for (const { p, t, totalTargets } of visible) {
          const sat = {
            key: `${p.id}@${anchorKey}`, id: p.id, node: p, sec: 'problems',
            weight: totalTargets, isProb: true, anchorKey, multiCount: totalTargets, x: 0, y: 0,
          };
          register(sat);
          drawEdges.push({ sKey: sat.key, tKey: anchorKey, a: sat, b: anchor, r: t.r, label: t.label, weak: false, tether: true, bend: 0 });
        }
        if (hidden.length) {
          const chip = {
            key: `more@${anchorKey}`, id: `more@${anchorKey}`, node: anchor.node, sec: 'problems',
            weight: hidden.length, isProb: true, isMore: true, expanded: false,
            anchorKey, hiddenIds: new Set(hidden.map((h) => h.p.id)),
            label: `+${hidden.length}`, x: 0, y: 0,
          };
          register(chip);
          for (const { p } of hidden) {
            if (!itemsById.has(p.id)) itemsById.set(p.id, []);
            itemsById.get(p.id).push(chip);
          }
          drawEdges.push({ sKey: chip.key, tKey: anchorKey, a: chip, b: anchor, r: 'MORE', label: '', weak: false, tether: true, bend: 0 });
        } else if (isExp && entries.length > MAX_VISIBLE_PROBS) {
          const chip = {
            key: `less@${anchorKey}`, id: `less@${anchorKey}`, node: anchor.node, sec: 'problems',
            weight: 0, isProb: true, isMore: true, expanded: true,
            anchorKey, hiddenIds: new Set(), label: '−', x: 0, y: 0,
          };
          register(chip);
          drawEdges.push({ sKey: chip.key, tKey: anchorKey, a: chip, b: anchor, r: 'MORE', label: '', weak: false, tether: true, bend: 0 });
        }
      });
    }

    drawEdges.forEach(makeEdgeSvg);
    items.forEach(makeItemSvg);
  }

  function toggleAnchor(anchorKey) {
    const oldAnchor = itemByKey.get(anchorKey);
    const oldPos = oldAnchor ? { x: oldAnchor.x, y: oldAnchor.y } : null;
    if (expandedAnchors.has(anchorKey)) expandedAnchors.delete(anchorKey);
    else expandedAnchors.add(anchorKey);
    const prevSel = lockedFocus?.id || null;
    draw({ keepSelection: prevSel, preserveView: true, pinAnchor: oldPos ? { key: anchorKey, ...oldPos } : null });
  }

  // ---------- layout: Wide landscape Process-spine + capped problem chips + balanced horizontal bands ----------
  function layoutProcessBackbone() {
    const entItems = items.filter((it) => !it.isProb);
    const entEdges = drawEdges.filter((e) => !e.tether);
    const strongEntEdges = entEdges.filter((e) => !e.weak);

    // Group satellites (pills + optional +N chip) by anchor so row spacing guarantees zero overlap
    const byAnchor = new Map();
    const freeProbs = [];
    for (const it of items) {
      if (!it.isProb) continue;
      if (it.anchorKey) {
        if (!byAnchor.has(it.anchorKey)) byAnchor.set(it.anchorKey, []);
        byAnchor.get(it.anchorKey).push(it);
      } else {
        freeProbs.push(it);
      }
    }
    byAnchor.forEach((sats) => sats.sort((a, b) => {
      if (!!a.isMore !== !!b.isMore) return a.isMore ? 1 : -1;
      return problemRank(a.node, b.node);
    }));
    const stackH = (key) => {
      const sats = byAnchor.get(key) || [];
      if (!sats.length) return 0;
      return 12 + sats.reduce((s, p) => s + p.h + 5, 0);
    };
    const footprintW = (it) => Math.max(it.w, ...((byAnchor.get(it.key) || []).map((s) => s.w)));

    // 1. Process spine at Y = 0, spaced wide enough that every column clears the widest box + padding
    const procItems = entItems.filter((it) => it.sec === 'processes').sort((a, b) => {
      const na = a.node.journey_step != null && a.node.journey_step !== '' ? Number(a.node.journey_step) : 9999;
      const nb = b.node.journey_step != null && b.node.journey_step !== '' ? Number(b.node.journey_step) : 9999;
      return (na - nb) || a.node.name.localeCompare(b.node.name);
    });
    const hasSpine = procItems.length >= 2;
    const COL_GAP = 216;
    const spineStart = -((procItems.length - 1) * COL_GAP) / 2;
    const procX = new Map();
    let maxProcStack = 0;
    procItems.forEach((it, i) => {
      it.x = spineStart + i * COL_GAP;
      it.y = 0;
      procX.set(it.key, it.x);
      maxProcStack = Math.max(maxProcStack, stackH(it.key));
    });

    // Build shared column grid aligned with the process spine (at least 6 wide columns for landscape balance)
    const minCols = Math.max(procItems.length, 6);
    const colXs = hasSpine
      ? Array.from({ length: minCols }, (_, i) => {
          const extra = minCols - procItems.length;
          const leftPad = Math.floor(extra / 2);
          return spineStart + (i - leftPad) * COL_GAP;
        })
      : Array.from({ length: minCols }, (_, i) => (i - (minCols - 1) / 2) * COL_GAP);

    // 2. Column-aligned band packing: every node stays directly above/below its process step(s)
    // instead of a hub step pushing later steps' systems across the entire canvas.
    const peopleY = -(Math.max(120, maxProcStack + 86));
    const sysY = 128;
    const adjEnt = new Map(entItems.map((it) => [it.key, []]));
    strongEntEdges.forEach((e) => { adjEnt.get(e.a.key)?.push(e.b); adjEnt.get(e.b.key)?.push(e.a); });
    const adjAll = new Map(entItems.map((it) => [it.key, []]));
    entEdges.forEach((e) => { adjAll.get(e.a.key)?.push(e.b); adjAll.get(e.b.key)?.push(e.a); });

    const affinityOf = (it, i, total) => {
      const strongNb = adjEnt.get(it.key) || [];
      const linkedProcs = strongNb.filter((nb) => procX.has(nb.key));
      if (hasSpine && linkedProcs.length) {
        return { x: linkedProcs.reduce((s, p) => s + p.x, 0) / linkedProcs.length, span: linkedProcs.length, direct: true };
      }
      const weakProcs = (adjAll.get(it.key) || []).filter((nb) => procX.has(nb.key));
      if (hasSpine && weakProcs.length) {
        return { x: weakProcs.reduce((s, p) => s + p.x, 0) / weakProcs.length, span: weakProcs.length, direct: true };
      }
      // 2nd-hop affinity: average X of linked entities that touch a process
      const hop2 = (adjEnt.get(it.key) || []).flatMap((nb) => (adjEnt.get(nb.key) || []).filter((p) => procX.has(p.key)));
      if (hasSpine && hop2.length) {
        return { x: hop2.reduce((s, p) => s + p.x, 0) / hop2.length, span: hop2.length + 10, direct: false };
      }
      const fallbackX = colXs[Math.min(colXs.length - 1, Math.floor((i / Math.max(1, total)) * colXs.length))];
      return { x: fallbackX, span: 99, direct: false };
    };

    const nearestCol = (x) => {
      let best = 0, bestD = Infinity;
      for (let c = 0; c < colXs.length; c++) {
        const d = Math.abs(colXs[c] - x);
        if (d < bestD) { bestD = d; best = c; }
      }
      return best;
    };

    const packRows = (groups, baseY, direction) => {
      const GAP_Y = 26;
      const rows = [];
      for (const group of groups) {
        if (!group.length) continue;
        // Compute ideal column for each item in this group
        const meta = group.map((it, i) => {
          const aff = affinityOf(it, i, group.length);
          return { it, prefX: aff.x, idealC: nearestCol(aff.x), span: aff.span, direct: aff.direct };
        });
        // Most specific items (directly linked to 1 step) get first pick of Row 0 in their own column
        meta.sort((a, b) => (a.span - b.span) || (b.it.weight - a.it.weight) || a.it.node.name.localeCompare(b.it.node.name));

        const gRows = []; // each: { used: Set<colIdx>, items: [] }
        const ensureRow = (r) => { while (gRows.length <= r) gRows.push({ used: new Set(), items: [] }); return gRows[r]; };
        const placed = new Set();

        // Pass 1: give every column its #1 best-matching direct owner in Row 0 so no step gets displaced
        for (const m of meta) {
          if (!m.direct) continue;
          const r0 = ensureRow(0);
          if (!r0.used.has(m.idealC)) {
            r0.used.add(m.idealC);
            m.it.x = colXs[m.idealC];
            r0.items.push(m.it);
            placed.add(m.it);
          }
        }

        // Pass 2: pack remaining items close to their ideal column (preferring <=1 col drift & low row count)
        const rest = meta.filter((m) => !placed.has(m.it));
        rest.sort((a, b) => (a.idealC - b.idealC) || (a.span - b.span) || a.it.node.name.localeCompare(b.it.node.name));
        for (const m of rest) {
          let chosen = null;
          let bestScore = Infinity;
          const maxTryRow = Math.max(gRows.length, 2);
          for (let r = 0; r <= maxTryRow; r++) {
            const row = gRows[r];
            for (let c = 0; c < colXs.length; c++) {
              if (row && row.used.has(c)) continue;
              const drift = Math.abs(c - m.idealC);
              // Keep directly-linked nodes tightly anchored under/adjacent to their process step (drift <= 1);
              // unlinked / 2nd-hop items can fill wider rows nicely.
              if (m.direct && drift > 1 && r < maxTryRow) continue;
              const score = drift * 2.4 + r * 1.6 + (row ? 0 : 0.4);
              if (score < bestScore) { bestScore = score; chosen = { r, c }; }
            }
          }
          const row = ensureRow(chosen.r);
          row.used.add(chosen.c);
          m.it.x = colXs[chosen.c];
          row.items.push(m.it);
        }

        for (const gr of gRows) {
          if (!gr.items.length) continue;
          let maxUp = 0, maxDown = 0, leftX = Infinity;
          for (const it of gr.items) {
            const st = stackH(it.key);
            maxUp = Math.max(maxUp, it.h / 2 + (direction < 0 ? st : 0));
            maxDown = Math.max(maxDown, it.h / 2 + (direction > 0 ? st : 0));
            leftX = Math.min(leftX, it.x - footprintW(it) / 2);
          }
          rows.push({ items: gr.items, maxUp, maxDown, leftX });
        }
      }
      let curY = baseY;
      rows.forEach((row, idx) => {
        if (idx > 0) {
          const prev = rows[idx - 1];
          curY += direction * (direction < 0 ? (prev.maxUp + row.maxDown + GAP_Y) : (prev.maxDown + row.maxUp + GAP_Y));
        }
        row.items.forEach((it) => { it.y = curY; });
      });
      return rows;
    };

    const peopleItems = entItems.filter((it) => it.sec === 'people');
    const coreSysMoney = entItems.filter((it) => (it.sec === 'systems' && it.node.type !== 'DataSource') || it.sec === 'money');
    const dataSourceItems = entItems.filter((it) => it.sec === 'systems' && it.node.type === 'DataSource');

    const peopleRows = packRows([peopleItems], peopleY, -1);
    const sysRows = packRows([coreSysMoney, dataSourceItems], sysY, +1);

    if (hasSpine) {
      const d = procItems.map((it, i) => `${i === 0 ? 'M' : 'L'}${it.x.toFixed(1)},${it.y.toFixed(1)}`).join(' ');
      el('path', { class: 'spine-line', d }, bgLayer);
      const minLeft = Math.min(
        spineStart - 105,
        ...[...peopleRows, ...sysRows].map((r) => r.leftX),
      );
      const labelX = minLeft - 26;
      if (peopleItems.length) el('text', { class: 'band-lbl', x: labelX, y: peopleY + 4, 'text-anchor': 'end' }, bgLayer, (U.sections && U.sections.people) || 'People');
      el('text', { class: 'band-lbl', x: labelX, y: 4, 'text-anchor': 'end' }, bgLayer, (U.sections && U.sections.processes) || 'Process');
      if (sysRows.length) el('text', { class: 'band-lbl', x: labelX, y: sysY + 4, 'text-anchor': 'end' }, bgLayer, (U.sections && U.sections.systems) || 'Systems');
    }

    // 3. Stack compact problem chips cleanly beside their anchor (ZERO overlaps!)
    byAnchor.forEach((sats, anchorKey) => {
      const a = itemByKey.get(anchorKey);
      if (!a) return;
      const goUp = a.sec === 'processes' || a.sec === 'people';
      let cursor = a.y + (goUp ? -(a.h / 2 + 12) : (a.h / 2 + 12));
      for (const sat of sats) {
        sat.x = a.x;
        sat.y = goUp ? (cursor - sat.h / 2) : (cursor + sat.h / 2);
        cursor += goUp ? -(sat.h + 5) : (sat.h + 5);
      }
    });

    // 4. Company-wide unattached problems neatly in a row at the bottom
    if (freeProbs.length) {
      const maxY = Math.max(sysY + 80, ...items.filter((x) => x.anchorKey || !x.isProb).map((x) => x.y + x.h / 2));
      const rowY = maxY + 52;
      const gap = 14;
      const totalW = freeProbs.reduce((s, p) => s + p.w, 0) + (freeProbs.length - 1) * gap;
      let cx = -totalW / 2;
      for (const p of freeProbs) { p.x = cx + p.w / 2; p.y = rowY; cx += p.w + gap; }
    }
  }

  /** A few nodes in a narrow panel: one band under another in the order of the big map, wrapped to the width. */
  function layoutAround() {
    const GAP_X = 80, GAP_Y = 66, room = Math.max(380, stage.getBoundingClientRect().width - 60);
    const step = (it) => Number(it.node.journey_step ?? 9999), rowOf = (row) => row.reduce((s, it) => s + it.w, 0) + GAP_X * (row.length - 1);
    const focused = (row) => row.some((it) => around.includes(it.id));
    let y = 0;
    for (const sec of ['people', 'processes', 'problems', 'systems', 'money']) {
      const rows = [[]];
      items.filter((it) => it.sec === sec).sort((a, b) => focused([b]) - focused([a]) || step(a) - step(b) || a.node.name.localeCompare(b.node.name)).forEach((it) => {
        if (rows.at(-1).length && rowOf([...rows.at(-1), it]) > room) rows.push([]);
        rows.at(-1).push(it);
      });
      for (const [i, row] of rows.filter((x) => x.length).entries()) {
        const h = Math.max(...row.map((it) => it.h));
        let x = -rowOf(row) / 2;
        if (rows.length > 1 && !focused(row)) x += (i % 2 ? 1 : -1) * Math.min(rowOf(row) / 2 + 14, Math.max(0, room - rowOf(row)) / 2); // lines go past it
        for (const it of row) { it.x = x + it.w / 2; it.y = y + h / 2; x += it.w + GAP_X; }
        y += h + GAP_Y;
      }
    }
  }

  function layoutColumns() {
    bgLayer.innerHTML = '';
    const cols = SECTION_ORDER.map((key) => ({ key, items: items.filter((it) => it.sec === key) })).filter((c) => c.items.length);
    let x = 0;
    const GAP_X = 72, GAP_Y = 14, HEAD = 44, PAD = 18;
    cols.forEach((col) => {
      if (col.key === 'problems') col.items.sort((a, b) => problemRank(a.node, b.node));
      else if (col.key === 'processes') col.items.sort((a, b) => (Number(a.node.journey_step ?? 9999) - Number(b.node.journey_step ?? 9999)) || a.node.name.localeCompare(b.node.name));
      else col.items.sort((a, b) => (b.weight - a.weight) || a.node.name.localeCompare(b.node.name));
      const colW = Math.max(196, ...col.items.map((it) => it.w)) + PAD * 2;
      let y = HEAD + PAD;
      col.items.forEach((it) => {
        it.x = x + colW / 2;
        it.y = y + it.h / 2;
        y += it.h + GAP_Y;
      });
      const colH = Math.max(180, y - GAP_Y + PAD);
      el('rect', { class: 'sec-col', x, y: 0, width: colW, height: colH }, bgLayer);
      el('text', { class: 'sec-title', x: x + PAD, y: 27 }, bgLayer, `${(U.sections && U.sections[col.key]) || col.key} (${col.items.length})`);
      x += colW + GAP_X;
    });
  }

  // ---------- zoom, pan & drag ----------
  let view = { x: 0, y: 0, k: 1 }, touched = false, moved = false, drag = null;
  const apply = () => world.setAttribute('transform', `translate(${view.x.toFixed(1)},${view.y.toFixed(1)}) scale(${view.k.toFixed(4)})`);
  function fit() {
    const r = stage.getBoundingClientRect();
    if (!items.length || r.width < 10) return;
    let x1 = Math.min(...items.map((it) => it.x - it.w / 2)) - 40;
    let x2 = Math.max(...items.map((it) => it.x + it.w / 2)) + 40;
    let y1 = Math.min(...items.map((it) => it.y - it.h / 2)) - 30;
    let y2 = Math.max(...items.map((it) => it.y + it.h / 2)) + 45;
    if (sectioned) { y1 = Math.min(y1, -10); }
    const side = $('info').hidden || r.width < 700 ? 0 : 360, w = r.width - side;
    const k = Math.min(1.15, Math.max(0.22, Math.min((w - 36) / Math.max(1, x2 - x1), (r.height - 48) / Math.max(1, y2 - y1))));
    view = { k, x: (w - (x1 + x2) * k) / 2, y: (r.height - (y1 + y2) * k) / 2 };
    touched = false;
    apply();
  }
  stage.addEventListener('wheel', (ev) => {
    if (ev.target.closest('#info') || ev.target.closest('#legend')) return;
    ev.preventDefault();
    const r = stage.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const delta = Math.max(-60, Math.min(60, ev.deltaY * (ev.deltaMode ? 20 : 1)));
    const k = Math.min(3.5, Math.max(0.18, view.k * Math.exp(-delta * (ev.ctrlKey ? 0.012 : 0.003))));
    view = { k, x: mx - (mx - view.x) * (k / view.k), y: my - (my - view.y) * (k / view.k) };
    touched = true;
    apply();
  }, { passive: false });
  stage.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0 || ev.target.closest('#info') || ev.target.closest('#legend')) return;
    const it = items.find((x) => x.g.contains(ev.target));
    drag = { it, x: ev.clientX, y: ev.clientY, ox: it ? it.x : view.x, oy: it ? it.y : view.y };
    moved = false;
  });
  window.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    moved = touched = true;
    if (drag.it) {
      const oldX = drag.it.x, oldY = drag.it.y;
      drag.it.x = drag.ox + dx / view.k; drag.it.y = drag.oy + dy / view.k;
      const ddx = drag.it.x - oldX, ddy = drag.it.y - oldY;
      placeItem(drag.it);
      if (!drag.it.isProb) {
        items.forEach((sat) => {
          if (sat.anchorKey === drag.it.key) { sat.x += ddx; sat.y += ddy; placeItem(sat); }
        });
      }
      drawEdges.forEach((e) => {
        if (e.a === drag.it || e.b === drag.it || e.a.anchorKey === drag.it.key || e.b.anchorKey === drag.it.key) routeEdge(e);
      });
      drawSyncArcs();
    } else { stage.classList.add('pan'); view.x = drag.ox + dx; view.y = drag.oy + dy; apply(); }
  });
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, () => { drag = null; stage.classList.remove('pan'); });
  stage.addEventListener('click', (ev) => {
    if (moved || ev.target.closest('#info') || ev.target.closest('#legend')) return;
    const it = items.find((x) => x.g.contains(ev.target));
    if (it && it.isMore) { toggleAnchor(it.anchorKey); return; }
    select(it ? it.id : null);
  });

  // ---------- synchronized problem spotlight + selection ----------
  let lockedFocus = null;
  let hoverFocus = null;
  const activeFocus = () => hoverFocus || lockedFocus;
  const isEdgeActive = (e) => { const f = activeFocus(); return !!f && f.edges.has(e); };

  function buildFocus(id) {
    if (!id) return null;
    const instances = itemsById.get(id) || [];
    const instKeys = new Set(instances.map((it) => it.key));
    const es = new Set(drawEdges.filter((e) => e.id === id || instKeys.has(e.sKey) || instKeys.has(e.tKey)));
    const ids = new Set([id, ...[...es].flatMap((e) => [e.a.id, e.b.id])]);
    const keys = new Set([...instKeys, ...[...es].flatMap((e) => [e.sKey, e.tKey])]);
    return { id, isProb: byId.get(id)?.type === 'problem', ids, keys, edges: es };
  }

  function drawSyncArcs() {
    syncLayer.innerHTML = '';
    const f = activeFocus();
    if (!f || !f.isProb || sectioned) return;
    const insts = (itemsById.get(f.id) || []).slice().sort((a, b) => a.x - b.x || a.y - b.y);
    if (insts.length < 2) return;
    for (let i = 0; i < insts.length - 1; i++) {
      const a = insts[i], b = insts[i + 1];
      const d = Math.hypot(b.x - a.x, b.y - a.y) || 1;
      const lift = Math.min(110, d * 0.22);
      const mx = (a.x + b.x) / 2, my = Math.min(a.y, b.y) - lift;
      el('path', { class: 'sync-arc', d: `M${a.x.toFixed(1)},${a.y.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}` }, syncLayer);
    }
  }

  function setHover(id) {
    hoverFocus = id ? buildFocus(id) : null;
    paint();
  }

  function paint() {
    const f = activeFocus();
    items.forEach((it) => {
      const sameTarget = Boolean(f && (it.id === f.id || (it.isMore && it.hiddenIds && it.hiddenIds.has(f.id))));
      const hit = Boolean(f && (sameTarget || f.keys.has(it.key)));
      it.g.classList.toggle('dim', Boolean(f && !hit));
      it.g.classList.toggle('same-prob', Boolean(sameTarget && it.isProb));
      it.g.classList.toggle('sel', Boolean(lockedFocus && lockedFocus.id === it.id));
    });
    drawEdges.forEach((e) => {
      const on = !!f && f.edges.has(e);
      for (const g of [e.g, e.lg]) {
        g.classList.toggle('on', on);
        g.classList.toggle('dim', !!f && !on);
      }
      if (!e.tether) e.ln.setAttribute('marker-end', on ? 'url(#arrow-on)' : 'url(#arrow)');
    });
    drawSyncArcs();
  }

  const link = (n) => `<button type="button" data-go="${esc(n.id)}">${esc(n.name)}</button>`;
  const quotes = (list) => (list || []).map((s) => `<blockquote>„${esc(s.quote)}”<small>${esc(s.name)}</small></blockquote>`).join('');
  function details(n) {
    const rel = everyEdge.filter((e) => e.id !== n.id && (e.s === n.id || e.t === n.id)).map((e) => {
      const a = byId.get(e.s), b = byId.get(e.t);
      if (!a || !b) return '';
      return e.s === n.id ? `<li><small>${esc(e.label)}</small> ${link(b)}</li>` : `<li>${link(a)} <small>${esc(e.label)}</small></li>`;
    }).filter(Boolean);
    for (const e of touching.get(n.id) || []) {
      const o = byId.get(e.s === n.id ? e.t : e.s);
      if (!o || (drawn.has(n.id) && (drawn.has(o.id) || arrows.has(o.id)))) continue;
      const word = esc(U.rels[e.r.toLowerCase()] || e.r);
      rel.push(e.s === n.id ? `<li><small>${word}</small> ${link(o)}</li>` : `<li>${link(o)} <small>${word}</small></li>`);
    }
    const data = groundedIn(n.id).map((d) => `<li><code>${esc(d.name)}</code> <small>${esc(U.kinds[d.kind] || d.kind)}</small>${d.on ? `<br><code>${esc(d.on)}</code>` : ''}</li>`);
    const values = D.edges.filter((e) => e.r === 'HAS_VALUE' && e.s === n.id).map((e) => byId.get(e.t)).filter(Boolean);
    const section = (title, body) => (body ? `<h3>${esc(title)}</h3>${body}` : '');
    const places = n.type === 'problem' ? (itemsById.get(n.id) || []).length : 0;
    const type = [typeName(n), n.role, places > 1 ? (U.in_places || 'in {n} places').replace('{n}', places) : '', n.review === 'proposed' && D.mode === 'work' ? U.proposed : ''].filter(Boolean).join(' · ');
    const gapsHtml = D.mode === 'work' && n.gaps && n.gaps.length
      ? section(U.gaps_label || 'Do zapytania', `<div class="q-box"><ul>${n.gaps.map((g) => `<li>${esc(g)}</li>`).join('')}</ul></div>`) : '';
    const jumpProcess = D.nodes.some((x) => x.category === 'process')
      ? `<button type="button" class="jump-btn" data-jump-process="${esc(n.id)}">${esc(U.show_on_process || 'Process map')}</button>` : '';
    $('info').innerHTML = `<button class="x" type="button" aria-label="${esc(U.close)}">×</button><h2>${esc(n.name)}</h2><small>${esc(type)}</small>`
      + (n.amount ? `<p><small>${esc(n.amount_label || U.value_kinds.annual_loss)}</small><br><span class="amount">${esc(n.amount)}</span></p>` : '')
      + [...new Set([n.description, n.summary].filter(Boolean))].map((t) => `<p>${esc(t)}</p>`).join('')
      + (n.symptom ? `<blockquote>„${esc(n.symptom)}”</blockquote>` : '')
      + jumpProcess
      + section(U.values, values.map((v) => `<p>${esc(U.value_kinds[v.kind] || v.kind)}: <b>${esc(v.value)}</b> <small>${esc(v.trust)}</small></p>${quotes(v.sources)}`).join(''))
      + gapsHtml
      + section(U.links, rel.length ? `<ul>${rel.join('')}</ul>` : '')
      + section(U.data, data.length ? `<ul>${data.join('')}</ul>` : '')
      + section(U.said, quotes(n.sources));
    $('info').scrollTop = 0;
  }

  function select(id) {
    const n = byId.get(id);
    $('info').hidden = !n;
    hoverFocus = null;
    lockedFocus = null;
    if (n) {
      lockedFocus = buildFocus(id);
      details(n);
    }
    paint();
  }
  $('info').addEventListener('click', (ev) => {
    if (ev.target.closest('.x')) select(null);
    const go = ev.target.closest('[data-go]');
    if (go) select(go.dataset.go);
    const jp = ev.target.closest('[data-jump-process]');
    if (jp && window.__FDE_VIEW__) window.__FDE_VIEW__.selectOnProcess(jp.dataset.jumpProcess);
  });
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') { $('find').value = ''; select(null); } });

  const fold = (s) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l');
  $('find').addEventListener('input', () => {
    const q = fold($('find').value.trim());
    select(null);
    if (!q) return;
    const hitItems = items.filter((it) => fold(`${it.node.name} ${it.sub || ''} ${typeName(it.node)}`).includes(q));
    lockedFocus = { id: null, isProb: false, ids: new Set(hitItems.map((x) => x.id)), keys: new Set(hitItems.map((x) => x.key)), edges: new Set() };
    paint();
  });
  $('find').addEventListener('keydown', (ev) => { if (ev.key === 'Enter' && lockedFocus) { const first = [...lockedFocus.ids][0]; if (first) select(first); } });
  const zoomBy = (factor) => {
    const r = stage.getBoundingClientRect();
    const mx = r.width / 2, my = r.height / 2;
    const k = Math.min(3.5, Math.max(0.18, view.k * factor));
    view = { k, x: mx - (mx - view.x) * (k / view.k), y: my - (my - view.y) * (k / view.k) };
    touched = true;
    apply();
  };
  $('zoomIn')?.addEventListener('click', () => zoomBy(1.28));
  $('zoomOut')?.addEventListener('click', () => zoomBy(1 / 1.28));
  $('fit').addEventListener('click', () => { select(null); fit(); });

  // Gaps category filter + Ask in chat / copy action + direct jump to Process map from Problem cards
  document.querySelectorAll('[data-proc-node]').forEach((b) => b.addEventListener('click', () => {
    if (window.__FDE_VIEW__) window.__FDE_VIEW__.selectOnProcess(b.dataset.procNode);
  }));
  document.querySelectorAll('[data-gcat]').forEach((b) => b.addEventListener('click', () => {
    const cat = b.dataset.gcat;
    document.querySelectorAll('[data-gcat]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.gcat === cat)));
    document.querySelectorAll('.gap-card').forEach((card) => {
      let visible = 0;
      card.querySelectorAll('.gap-row').forEach((row) => {
        const show = cat === 'all' || row.dataset.cat === cat;
        row.hidden = !show;
        if (show) visible += 1;
      });
      card.hidden = visible === 0;
      const cnt = card.querySelector('.gap-cnt');
      if (cnt) cnt.textContent = String(visible);
    });
  }));
  document.querySelectorAll('[data-ask]').forEach((b) => b.addEventListener('click', () => {
    const text = b.dataset.ask || '';
    if (window.self !== window.top) {
      window.parent.postMessage({ fde: 'ask', text }, '*');
    } else if (navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(() => {});
      const prev = b.textContent;
      b.textContent = '✓';
      setTimeout(() => { b.textContent = prev; }, 1200);
    }
  }));

  // ---------- interactive legend ----------
  function renderLegend() {
    const leg = $('legend');
    if (!leg) return;
    const counts = new Map();
    linkedNodes.forEach((n) => { const s = sectionOf(n); counts.set(s, (counts.get(s) || 0) + 1); });
    const present = SECTION_ORDER.filter((k) => counts.get(k));
    leg.hidden = !present.length;
    leg.innerHTML = present.map((k) => {
      const label = (U.sections && U.sections[k]) || k;
      return `<button type="button" class="g-leg${hiddenGroups.has(k) ? ' off' : ''}" data-grp="${k}"><i style="background:${SECTION_COLOR[k]}"></i>${esc(label)} <small>${counts.get(k)}</small></button>`;
    }).join('');
  }
  $('legend')?.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-grp]');
    if (!b) return;
    const g = b.dataset.grp;
    if (hiddenGroups.has(g)) hiddenGroups.delete(g); else hiddenGroups.add(g);
    renderLegend();
    draw();
  });

  // ---------- tabs & shared view bridge ----------
  const tabs = [...document.querySelectorAll('[data-view]')];
  function open(name) {
    tabs.forEach((b) => { b.setAttribute('aria-selected', String(b.dataset.view === name)); $(b.dataset.view).hidden = b.dataset.view !== name; });
    document.querySelector('.tools').hidden = name !== 'map';
    window.dispatchEvent(new CustomEvent('fde:tab', { detail: { name } }));
    if (name === 'map' && !touched) requestAnimationFrame(fit);
  }
  tabs.forEach((b) => b.addEventListener('click', () => open(b.dataset.view)));
  document.querySelectorAll('[data-node]').forEach((b) => b.addEventListener('click', () => { open('map'); select(b.dataset.node); }));
  window.__FDE_VIEW__ = {
    open,
    selectOnMap(id) {
      open('map');
      if (hiddenGroups.size) { hiddenGroups.clear(); renderLegend(); draw(); }
      select(id);
    },
    selectOnProcess(id) { open('process'); window.dispatchEvent(new CustomEvent('fde:process-select', { detail: { id } })); },
  };

  if (loose.length) {
    $('loose').hidden = false;
    $('loose').innerHTML = `<span>${esc(U.loose)}</span>${loose.map(link).join('')}`;
    $('loose').addEventListener('click', (ev) => { const b = ev.target.closest('[data-go]'); if (b) select(b.dataset.go); });
  }

  function draw(opts = {}) {
    const { keepSelection = null, preserveView = false, pinAnchor = null } = opts || {};
    sectioned = around.length > 0;
    let baseEdges = everyEdge.filter((e) => !e.weak);
    if (!baseEdges.length) baseEdges = everyEdge;

    const vis = (n) => !hiddenGroups.has(sectionOf(n));
    const keepIds = new Set(linkedNodes.filter(vis).map((n) => n.id));

    const problemNodes = linkedNodes.filter((n) => n.type === 'problem' && keepIds.has(n.id));
    const entityNodes = linkedNodes.filter((n) => n.type !== 'problem' && keepIds.has(n.id));
    const entSet = new Set(entityNodes.map((n) => n.id));
    const entityEdges = everyEdge.filter((e) => entSet.has(e.s) && entSet.has(e.t));

    buildScene(entityNodes, entityEdges, problemNodes, baseEdges);
    $('nothing').hidden = items.length > 0;
    if (items.length) (around.length ? layoutAround : layoutProcessBackbone)();
    items.forEach(placeItem);
    drawEdges.forEach(routeEdge);
    select(keepSelection);
    if (preserveView) {
      if (pinAnchor) {
        const next = itemByKey.get(pinAnchor.key);
        if (next) {
          view.x += (pinAnchor.x - next.x) * view.k;
          view.y += (pinAnchor.y - next.y) * view.k;
        }
      }
      touched = true;
      apply();
    } else if (!keepSelection) {
      fit();
    }
  }

  // ---------- a node picked outside the map (the screen asks for it, the frame itself is sandboxed) ----------
  let wanted = null;
  function focusOn(id) {
    wanted = id;
    if (!drawn.has(id)) return;
    touched = true; // open() would fit the whole map again
    window.__FDE_VIEW__.selectOnMap(id);
    const r = stage.getBoundingClientRect(), info = $('info').getBoundingClientRect();
    const bottom = info.width > r.width * 0.7; // the details cover the side, on a phone the bottom
    const w = bottom ? r.width : r.width - info.width, h = bottom ? r.height - info.height : r.height;
    const box = (list) => {
      const x1 = Math.min(...list.map((it) => it.x - it.w / 2)), x2 = Math.max(...list.map((it) => it.x + it.w / 2));
      const y1 = Math.min(...list.map((it) => it.y - it.h / 2)), y2 = Math.max(...list.map((it) => it.y + it.h / 2));
      return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, k: Math.min((w - 60) / (x2 - x1), (h - 60) / (y2 - y1)) };
    };
    const hit = items.filter((it) => lockedFocus?.keys.has(it.key) || it.hiddenIds?.has(id));
    if (!hit.length || r.width < 10) return;
    let to = box(hit);
    if (to.k < 0.55) to = box(itemsById.get(id).slice(0, 1)); // its places are too far apart to show them together
    const k = Math.min(1, to.k);
    view = { k, x: w / 2 - to.x * k, y: h / 2 - to.y * k };
    touched = true;
    apply();
  }
  stage.addEventListener('pointerdown', () => { wanted = null; });
  window.addEventListener('message', (ev) => {
    if (ev.source !== window.parent || window.parent === window) return;
    if (ev.data?.fde === 'focus') focusOn(String(ev.data.id));
    if (ev.data?.fde === 'theme') setTheme(ev.data.theme);
  });

  renderLegend();
  draw();
  if (around.length) { lockedFocus = buildFocus(around[0]); paint(); }
  new ResizeObserver(() => { if (wanted) focusOn(wanted); else if (!touched) fit(); }).observe(stage);
})();
