// Company map: units and people as a tree on top, processes left to right in the middle, systems and data below.
// - Every node has its label inside its box. A problem sits under each node it affects; pointing at one shows all its places.
// - Lines run around the boxes. At rest the map draws the lines that fit without crossing another one; the rest appears when
//   you point at or select something, or with "More links" in the legend. The layout is computed from types and relations only.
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
    .map((e) => ({ s: e.s, t: e.t, r: e.r, label: U.rels[e.r.toLowerCase()] || e.r, src: e.src || [], proposed: e.review === 'proposed' && D.mode === 'work', weak: STRUCTURE.has(e.r), bad: e.r === 'AFFECTS' || e.r === 'CAUSED_BY' }));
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
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); select(it.id); frameFocus(it.id); $('info').querySelector('.x')?.focus({ preventScroll: true }); } });
    g.addEventListener('pointerenter', () => { if (!drag) setHover(it.id); });
    g.addEventListener('pointerleave', () => { if (!drag) setHover(null); });
  }

  function makeEdgeSvg(e) {
    const g = el('g', { class: `edge${e.weak ? ' weak' : ''}${e.tether ? ' tether' : ''}${e.r === 'SPINE' ? ' spine' : ''}${e.proposed ? ' proposed' : ''}`, 'data-ends': `${e.a.key}|${e.b.key}` }, edgeLayer);
    const ln = el('path', { class: 'ln' }, g);
    e.arrow = !e.tether && !e.weak && e.r !== 'SPINE';
    if (e.arrow) ln.setAttribute('marker-end', 'url(#arrow)');
    const hit = el('path', { class: 'hit' }, g);
    const lg = el('g', { class: `edge${e.weak ? ' weak' : ''}${e.tether ? ' tether' : ''}` }, labelLayer);
    const text = el('text', { 'dominant-baseline': 'central' }, lg, e.tether && !around.length ? '' : e.label);
    e.g = g; e.ln = ln; e.hit = hit; e.lg = lg; e.text = text;
    for (const grp of [g, lg]) {
      grp.addEventListener('click', (ev) => { ev.stopPropagation(); if (!moved && e.r !== 'SPINE') { select(e.id || e.a.id); frameFocus(e.id || e.a.id); } });
      grp.addEventListener('pointerenter', () => {
        if (!e.tether) { lg.classList.add('on'); g.classList.add('on'); if (e.arrow) ln.setAttribute('marker-end', 'url(#arrow-on)'); }
      });
      grp.addEventListener('pointerleave', () => {
        const active = isEdgeActive(e);
        lg.classList.toggle('on', active);
        g.classList.toggle('on', active);
        if (e.arrow) ln.setAttribute('marker-end', active ? 'url(#arrow-on)' : 'url(#arrow)');
      });
    }
  }

  function border(it, x, y, pad = 2) {
    const dx = x - it.x, dy = y - it.y;
    const s = Math.min((it.w / 2 + pad) / Math.abs(dx || 1e-6), (it.h / 2 + pad) / Math.abs(dy || 1e-6));
    return [it.x + dx * s, it.y + dy * s];
  }
  /** A simple curve: the narrow panel, a node that is being dragged, a link for which there was no way around the boxes. */
  function routeEdge(e) {
    const { a, b } = e;
    if (a === b) {
      const x = a.x + a.w / 2 - 14, y = a.y - a.h / 2 - 2;
      e.q = [[x - 20, y], [x, y - 48], [x + 8, y]];
    } else {
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const bend = e.bend || 0, mid = (by) => [(a.x + b.x) / 2 - (dy / d) * by, (a.y + b.y) / 2 + (dx / d) * by];
      const meets = ([cx, cy]) => items.filter((it) => it !== a && it !== b && [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8].some((t) => { // through somebody else's box
        const x = (1 - t) ** 2 * a.x + 2 * t * (1 - t) * cx + t * t * b.x, y = (1 - t) ** 2 * a.y + 2 * t * (1 - t) * cy + t * t * b.y;
        return Math.abs(x - it.x) < it.w / 2 + 6 && Math.abs(y - it.y) < it.h / 2 + 4;
      })).length;
      const [mx, my] = mid(sectioned ? [bend, 90, -90, 130, -130, 180, -180, 260, -260, 340, -340].reduce((best, by) => (meets(mid(by)) < meets(mid(best)) ? by : best)) : bend);
      e.q = [border(a, mx, my, 2), [mx, my], border(b, mx, my, e.tether ? 2 : 5)];
    }
    if (e.tether && !sectioned) { e.ln.setAttribute('d', ''); e.hit.setAttribute('d', ''); return; } // the pill touches its box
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
      drawEdges.push({ sKey: a.key, tKey: b.key, a, b, r: e.r, label: e.label, weak: e.weak, proposed: e.proposed, tether: false, id: e.id, pk });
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

    if (!sectioned) { // steps in order, also where nobody said yet what goes from one to the next
      const steps = items.filter((it) => it.sec === 'processes' && it.node.journey_step != null && it.node.journey_step !== '').sort((a, b) => a.node.journey_step - b.node.journey_step);
      steps.slice(1).forEach((b, i) => { const a = steps[i]; if (!drawEdges.some((e) => e.a === a && e.b === b)) drawEdges.push({ sKey: a.key, tKey: b.key, a, b, r: 'SPINE', label: '', weak: false, tether: false, bend: 0 }); });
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

  // ---------- layout of the whole map ----------
  const GAP = 5, STACK = 5; // pills under a box, boxes hanging under a unit
  const stepOf = (it) => (it.node.journey_step != null && it.node.journey_step !== '' ? Number(it.node.journey_step) : Infinity);
  const mean = (list) => (list.length ? list.reduce((a, b) => a + b, 0) / list.length : null);

  function layoutCompany() {
    const ents = items.filter((it) => !it.isProb), links = drawEdges.filter((e) => !e.tether && e.a !== e.b);
    const pills = new Map(ents.map((it) => [it.key, []]));
    items.forEach((it) => { if (it.isProb && it.anchorKey) pills.get(it.anchorKey)?.push(it); });
    pills.forEach((list) => list.sort((a, b) => !!a.isMore - !!b.isMore || problemRank(a.node, b.node)));
    for (const it of ents) { // a box with its pills is one thing for the layout and for the lines
      const list = pills.get(it.key);
      it.fw = Math.max(it.w, ...list.map((s) => s.w)) + 4;
      it.fh = it.h + list.reduce((h, s) => h + s.h + GAP, 0) + (list.length ? 2 : 0);
    }
    const put = (it, x, top) => { // x: the middle, top: the upper edge of the box
      it.x = x; it.y = top + it.h / 2;
      let y = top + it.h + GAP;
      for (const s of pills.get(it.key)) { s.x = x; s.y = y + s.h / 2; y += s.h + GAP; }
    };

    // 1. the order of processes: steps, then what feeds what
    const procs = ents.filter((it) => it.sec === 'processes'), procSet = new Set(procs), order = [];
    const into = (it) => links.filter((e) => e.b === it && procSet.has(e.a) && !order.includes(e.a)).length;
    const todo = [...procs].sort((a, b) => stepOf(a) - stepOf(b) || a.node.name.localeCompare(b.node.name));
    while (todo.length) {
      let i = stepOf(todo[0]) < Infinity ? 0 : todo.findIndex((it) => !into(it));
      if (i < 0) i = 0;
      order.push(...todo.splice(i, 1));
    }
    const rank = new Map(order.map((it, i) => [it, i]));
    const nb = new Map(ents.map((it) => [it, []]));
    links.forEach((e) => { nb.get(e.a).push(e.b); nb.get(e.b).push(e.a); });

    // 2. the tree: companies, departments and people by PART_OF and WORKS_IN
    const folk = ents.filter((it) => it.sec === 'people'), parent = new Map(), kids = new Map(folk.map((it) => [it, []]));
    const isUnit = (it) => it.node.category !== 'person';
    for (const e of [...links].filter((x) => x.weak && kids.has(x.a) && kids.has(x.b)).sort((a, b) => (a.r === 'WORKS_IN') - (b.r === 'WORKS_IN') || isUnit(b.b) - isUnit(a.b) || (b.b.node.category === 'department') - (a.b.node.category === 'department'))) {
      let up = e.b; while (up && up !== e.a) up = parent.get(up);
      if (!parent.has(e.a) && !up) { parent.set(e.a, e.b); kids.get(e.b).push(e.a); e.tree = true; }
    }
    const pull = new Map(); // where the processes of a branch are
    const pullOf = (it) => {
      if (pull.has(it)) return pull.get(it);
      pull.set(it, null);
      const own = nb.get(it).filter((x) => rank.has(x)).map((x) => rank.get(x));
      pull.set(it, mean([...own, ...kids.get(it).map(pullOf).filter((x) => x !== null)]));
      return pull.get(it);
    };
    const byPull = (a, b) => (pullOf(a) ?? 1e3) - (pullOf(b) ?? 1e3) || a.node.name.localeCompare(b.node.name);
    const chunks = (list, n) => Array.from({ length: Math.ceil(list.length / n) }, (_, i) => list.slice(i * n, (i + 1) * n));
    const lines = []; // the lines of the tree: they are drawn by the layout itself and never cross
    const HANG = 20, ROW = 16, SIDE = 26, DROP = 34;
    /** A unit with everything under it: size first, then place(x of its left edge, top). */
    function block(it) {
      const below = [...kids.get(it)].sort(byPull), big = below.filter((k) => kids.get(k).length), small = below.filter((k) => !kids.get(k).length);
      const units = small.filter(isUnit), folks = small.filter((k) => !isUnit(k)), hangUnits = units.length > 4 || (units.length && !big.length && below.length === units.length && units.length > 3);
      const stack = (list) => ({ w: HANG + Math.max(...list.map((k) => k.fw)), h: list.reduce((h, k) => h + k.fh + ROW, -ROW), pull: mean(list.map(pullOf).filter((x) => x !== null)), list });
      const cells = [...chunks(folks, STACK).map(stack), ...(hangUnits ? chunks(units, 3).map(stack) : []), ...[...big, ...(hangUnits ? [] : units)].map((k) => ({ ...block(k), pull: pullOf(k) }))]
        .sort((a, b) => (a.pull ?? 1e3) - (b.pull ?? 1e3));
      const inner = cells.reduce((w, c) => w + c.w + SIDE, -SIDE), lone = cells.length === 1 && cells[0].list;
      const w = Math.max(it.fw, lone ? cells[0].w + 10 : inner), h = it.fh + (cells.length ? DROP + Math.max(...cells.map((c) => c.h)) : 0);
      return { w, h, it, place(x, top) {
        const cx = lone ? x + it.fw / 2 : x + w / 2, base = top + it.fh, bus = base + DROP / 2;
        put(it, cx, top);
        let left = lone ? x + 10 : x + (w - inner) / 2;
        for (const c of cells) {
          const y = base + DROP;
          if (c.list) {
            const rail = left + 7; let ky = y;
            for (const k of c.list) {
              put(k, left + HANG + (c.w - HANG) / 2, ky);
              lines.push({ a: k, b: it, pts: lone ? [[rail, base], [rail, k.y], [k.x - k.w / 2, k.y]] : [[cx, base], [cx, bus], [rail, bus], [rail, k.y], [k.x - k.w / 2, k.y]] });
              ky += k.fh + ROW;
            }
          } else {
            c.place(left, y);
            lines.push({ a: c.it, b: it, pts: [[cx, base], [cx, bus], [c.it.x, bus], [c.it.x, y]] });
          }
          left += c.w + SIDE;
        }
      } };
    }
    const roots = folk.filter((it) => !parent.has(it)), trees = roots.filter((it) => kids.get(it).length).sort(byPull).map(block);
    const alone = roots.filter((it) => !kids.get(it).length).sort((a, b) => isUnit(b) - isUnit(a) || byPull(a, b));
    for (const list of chunks(alone, 3)) {
      const w = Math.max(...list.map((it) => it.fw)), h = list.reduce((a, it) => a + it.fh + ROW, -ROW);
      trees.push({ w, h, place(x, top) { let y = top; for (const it of list) { put(it, x + w / 2, y); y += it.fh + ROW; } } });
    }
    const treeW = trees.reduce((w, t) => w + t.w + 44, -44), treeH = Math.max(0, ...trees.map((t) => t.h));
    let left = -treeW / 2;
    for (const t of trees) { t.place(left, 0); left += t.w + 44; }

    // 3. rows under it: every box as close as possible to what it belongs to, without overlaps
    const band = [];
    /** Places of minimal total shift for boxes in a fixed order (neighbours that collide are moved together). */
    function spread(list, want, gap) {
      const groups = [];
      list.forEach((it, i) => {
        let g = { items: [it], w: it.fw, at: want[i] }; // at: wished middle of the group
        while (groups.length) {
          const p = groups.at(-1); if (p.at + p.w / 2 + gap <= g.at - g.w / 2) break;
          const n1 = p.items.length, n2 = g.items.length, w = p.w + gap + g.w;
          const at = ((p.at - p.w / 2 + w / 2) * n1 + (g.at + g.w / 2 - w / 2) * n2) / (n1 + n2);
          groups.pop(); g = { items: [...p.items, ...g.items], w, at };
        }
        groups.push(g);
      });
      const xs = new Map();
      for (const g of groups) { let x = g.at - g.w / 2; for (const it of g.items) { xs.set(it, x + it.fw / 2); x += it.fw + gap; } }
      return xs;
    }
    const placed = new Set(folk);
    let y = treeH + (folk.length ? 88 : 0);
    if (order.length) {
      const per = order.length > 9 ? Math.ceil(order.length / Math.ceil(order.length / 8)) : order.length;
      band.push(['processes', y]);
      for (const row of chunks(order, per)) {
        const pitch = 46, w = row.reduce((s2, it) => s2 + it.fw + pitch, -pitch);
        let x = -w / 2; const even = row.map((it) => { const c = x + it.fw / 2; x += it.fw + pitch; return c; });
        const want = row.map((it, i) => mean(nb.get(it).filter((n) => folk.includes(n) && isUnit(n)).map((n) => n.x)) ?? even[i]);
        const xs = spread(row, want.map((v, i) => (v + even[i]) / 2), pitch);
        row.forEach((it) => { put(it, xs.get(it), y); placed.add(it); });
        y += Math.max(...row.map((it) => it.fh)) + 72;
      }
    }
    const extent = () => { const on = [...placed]; return on.length ? Math.max(...on.map((it) => it.x + it.fw / 2)) - Math.min(...on.map((it) => it.x - it.fw / 2)) : 0; };
    let first = true;
    for (const rest of [ents.filter((it) => !placed.has(it) && it.node.type !== 'DataSource'), ents.filter((it) => !placed.has(it) && it.node.type === 'DataSource')]) {
      if (!rest.length) continue;
      const room = Math.max(1080, extent()), mid = (it) => mean((nb.get(it).filter((n) => procSet.has(n)).length ? nb.get(it).filter((n) => procSet.has(n)) : nb.get(it).filter((n) => placed.has(n))).map((n) => n.x));
      const total = rest.reduce((w, it) => w + it.fw + 40, -40), rows = Math.ceil(total / room);
      const list = rest.map((it) => ({ it, at: mid(it) ?? 0 })).sort((a, b) => a.at - b.at || a.it.node.name.localeCompare(b.it.node.name));
      if (first) { band.push(['systems', y]); first = false; }
      for (let r = 0; r < rows; r += 1) { // neighbours go to different rows, so lines find a way between them
        const row = list.filter((_, i) => i % rows === r), xs = spread(row.map((x) => x.it), row.map((x) => x.at), 40);
        row.forEach(({ it }) => put(it, xs.get(it), y));
        y += Math.max(...row.map(({ it }) => it.fh)) + 54;
      }
      rest.forEach((it) => placed.add(it));
    }
    if (folk.length) band.unshift(['people', 0]);
    const free = items.filter((it) => it.isProb && !it.anchorKey);
    if (free.length) {
      const w = free.reduce((a, p) => a + p.w + 14, -14); let x = -w / 2;
      for (const p of free) { p.x = x + p.w / 2; p.y = y + 14; x += p.w + 14; }
    }
    if (band.length > 1) {
      const x = Math.min(...items.map((it) => it.x - (it.fw || it.w) / 2)) - 18;
      band.forEach(([key, top]) => el('text', { class: 'band-lbl', x, y: top - 15 }, labelLayer, (U.sections && U.sections[key]) || key));
    }
    drawLines(ents, links, lines);
  }

  // ---------- lines around the boxes ----------
  const FLOW = { ARROW: 0, SPINE: 0, FEEDS: 0, USES: 1, PART_OF: 2, WORKS_IN: 2, OWNS: 3, DECIDES_ON: 3 };
  /** Right-angled paths on a grid made of the edges of the boxes. A line that can be drawn without crossing another stays visible. */
  function drawLines(ents, links, tree) {
    const M = 9, tracks = [M, M + 8, M + 16], xs = [], ys = [];
    const rects = ents.map((it) => ({ it, x1: it.x - it.fw / 2, x2: it.x + it.fw / 2, y1: it.y - it.h / 2, y2: it.y - it.h / 2 + it.fh }));
    const rectOf = new Map(rects.map((r) => [r.it, r]));
    for (const r of rects) {
      tracks.forEach((t) => { xs.push(r.x1 - t, r.x2 + t); ys.push(r.y1 - t, r.y2 + t); });
      xs.push(r.it.x - 24, r.it.x, r.it.x + 24); ys.push(r.it.y - 8, r.it.y + 8);
    }
    const exact = tree.flatMap((l) => l.pts);
    const axis = (list, keep) => { // lines closer than 4 px are one, those of the tree stay where they are
      const fixed = [...new Set(keep.map((v) => Math.round(v * 10) / 10))], out = [...fixed];
      const near = (v) => out.some((o) => Math.abs(o - v) < 4);
      for (const v of list) if (!near(v)) out.push(v);
      return out.sort((a, b) => a - b);
    };
    const X = axis(xs, exact.map((p) => p[0])), Y = axis(ys, exact.map((p) => p[1])), W = X.length, H = Y.length, at = (i, j) => j * W + i;
    const lower = (list, v) => { let a = 0, b = list.length; while (a < b) { const m = (a + b) >> 1; if (list[m] < v) a = m + 1; else b = m; } return a; };
    const closest = (list, v) => { const i = lower(list, v); return i && (i === list.length || v - list[i - 1] < list[i] - v) ? i - 1 : i; };
    const shut = new Uint8Array(W * H * 2); // [segment to the right, segment down]
    const inside = (a, b, lo, hi) => a < hi - 0.5 && b > lo + 0.5;
    for (const r of rects) {
      const p = 4, i1 = Math.max(0, lower(X, r.x1 - p) - 1), i2 = lower(X, r.x2 + p), j1 = Math.max(0, lower(Y, r.y1 - p) - 1), j2 = lower(Y, r.y2 + p);
      for (let j = j1; j <= Math.min(H - 1, j2); j += 1) for (let i = i1; i <= Math.min(W - 1, i2); i += 1) {
        if (i + 1 < W && inside(X[i], X[i + 1], r.x1 - p, r.x2 + p) && Y[j] > r.y1 - p && Y[j] < r.y2 + p) shut[at(i, j) * 2] = 1;
        if (j + 1 < H && inside(Y[j], Y[j + 1], r.y1 - p, r.y2 + p) && X[i] > r.x1 - p && X[i] < r.x2 + p) shut[at(i, j) * 2 + 1] = 1;
      }
    }
    const usedH = new Map(), usedV = new Map(); // grid point -> who passes it that way
    const seg = new Map(); // segment -> who runs along it
    const take = (cells, bus) => cells.forEach(([i, j], n) => {
      if (!n) return;
      const [pi, pj] = cells[n - 1], flat = pj === j, di = Math.sign(i - pi), dj = Math.sign(j - pj);
      for (let a = pi, b = pj; a !== i || b !== j; a += di, b += dj) seg.set(flat ? at(Math.min(a, a + di), b) * 2 : at(a, Math.min(b, b + dj)) * 2 + 1, bus);
      for (let a = pi, b = pj; ; a += di, b += dj) { (flat ? usedH : usedV).set(at(a, b), bus); if (a === i && b === j) break; }
    });
    const draw1 = (e, pts, cells) => {
      const flat = pts.filter((p, i) => !i || i === pts.length - 1 || !((p[0] === pts[i - 1][0] && p[0] === pts[i + 1][0]) || (p[1] === pts[i - 1][1] && p[1] === pts[i + 1][1])));
      let d = `M${flat[0][0].toFixed(1)},${flat[0][1].toFixed(1)}`, best = 0, spot = flat[0];
      for (let i = 1; i < flat.length; i += 1) {
        const [x0, y0] = flat[i - 1], [x1, y1] = flat[i], len = Math.hypot(x1 - x0, y1 - y0), next = flat[i + 1];
        const weight = len * (y0 === y1 ? 1.4 : 1); if (weight > best) { best = weight; spot = [(x0 + x1) / 2, (y0 + y1) / 2]; }
        if (!next) { d += ` L${x1.toFixed(1)},${y1.toFixed(1)}`; continue; }
        const r = Math.min(7, len / 2, Math.hypot(next[0] - x1, next[1] - y1) / 2), back = [x1 - Math.sign(x1 - x0) * r, y1 - Math.sign(y1 - y0) * r], on = [x1 + Math.sign(next[0] - x1) * r, y1 + Math.sign(next[1] - y1) * r];
        d += ` L${back[0].toFixed(1)},${back[1].toFixed(1)} Q${x1.toFixed(1)},${y1.toFixed(1)} ${on[0].toFixed(1)},${on[1].toFixed(1)}`;
      }
      e.ln.setAttribute('d', d); e.hit.setAttribute('d', d); e.text.setAttribute('x', spot[0].toFixed(1)); e.text.setAttribute('y', spot[1].toFixed(1));
      e.pts = flat;
    };
    for (const l of tree) {
      const e = links.find((x) => x.tree && x.a === l.a && x.b === l.b), cells = l.pts.map(([x, y2]) => [closest(X, x), closest(Y, y2)]);
      take(cells, `tree${l.b.key}`);
      if (e) { draw1(e, [...l.pts].reverse(), cells); e.more = false; }
    }
    // where a line may leave or reach a box: [grid point, direction of leaving, point on the box]
    const ports = (it) => {
      const r = rectOf.get(it), out = [], offs = it.w > 80 ? [0, -24, 24] : [0];
      for (const o of offs) { const i = closest(X, it.x + o); if (X[i] > r.x1 + 5 && X[i] < r.x2 - 5) out.push([at(i, closest(Y, r.y1 - M)), 3, [X[i], r.y1]], [at(i, closest(Y, r.y2 + M)), 1, [X[i], r.y2]]); }
      for (const o of [-8, 8]) { const j = closest(Y, it.y + o); if (Y[j] > r.y1 + 3 && Y[j] < r.y1 + it.h - 3) out.push([at(closest(X, r.x1 - M), j), 2, [it.x - it.w / 2, Y[j]]], [at(closest(X, r.x2 + M), j), 0, [it.x + it.w / 2, Y[j]]]); }
      return out;
    };
    const taken = new Map(); // point on a box -> bus
    const STEP = [[1, 0], [0, 1], [-1, 0], [0, -1]];
    function path(e) {
      const bus = `${e.b.key}|${e.r}`, far = Math.abs(e.a.x - e.b.x) + Math.abs(e.a.y - e.b.y), limit = far * 2.4 + 420;
      const cost = new Map(), from = new Map(), heap = [], goal = new Map(), tb = rectOf.get(e.b);
      const push = (f, st) => { heap.push([f, st]); let i = heap.length - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= heap[i][0]) break; [heap[p], heap[i]] = [heap[i], heap[p]]; i = p; } };
      const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let i = 0; for (;;) { let m = i; for (const c of [2 * i + 1, 2 * i + 2]) if (c < heap.length && heap[c][0] < heap[m][0]) m = c; if (m === i) break; [heap[m], heap[i]] = [heap[i], heap[m]]; i = m; } } return top; };
      const guess = (n) => { const x = X[n % W], y2 = Y[(n / W) | 0]; return Math.max(0, tb.x1 - x, x - tb.x2) + Math.max(0, tb.y1 - y2, y2 - tb.y2); };
      const pen = (pt, own) => { const who = taken.get(pt.map(Math.round).join()); return who && who !== own ? 500 : 0; };
      for (const [n, dir, pt] of ports(e.b)) { const g = { dir: (dir + 2) % 4, pt, extra: M + pen(pt, bus) }; if (!goal.has(n)) goal.set(n, []); goal.get(n).push(g); }
      for (const [n, dir, pt] of ports(e.a)) { const st = n * 4 + dir, c = M + pen(pt, null); if (c < (cost.get(st) ?? Infinity)) { cost.set(st, c); from.set(st, { start: pt }); push(c + guess(n), st); } }
      let end = null, best = Infinity, steps = 0;
      while (heap.length && steps < 24000) {
        const [f, st] = pop(); if (f >= best || f > limit + 1000) break;
        const n = (st / 4) | 0, dir = st % 4, c = cost.get(st); if (f > c + guess(n) + 0.01) continue;
        steps += 1;
        for (const g of goal.get(n) || []) { if (g.dir === (dir + 2) % 4) continue; const total = c + g.extra + (g.dir === dir ? 0 : 26); if (total < best) { best = total; end = { st, pt: g.pt }; } }
        const i = n % W, j = (n / W) | 0;
        for (let d = 0; d < 4; d += 1) {
          if (d === (dir + 2) % 4) continue;
          const ni = i + STEP[d][0], nj = j + STEP[d][1]; if (ni < 0 || nj < 0 || ni >= W || nj >= H) continue;
          const s2 = d === 0 ? n * 2 : d === 2 ? (n - 1) * 2 : d === 1 ? n * 2 + 1 : (n - W) * 2 + 1; if (shut[s2]) continue;
          const m = nj * W + ni, along = seg.get(s2), cross = (d % 2 ? usedH : usedV).get(m), same = (d % 2 ? usedV : usedH).get(m);
          let c2 = c + Math.abs(X[ni] - X[i]) + Math.abs(Y[nj] - Y[j]) + (d === dir ? 0 : 26);
          if (along !== undefined && along !== bus) c2 += 900; else if (along === bus) c2 -= Math.min(6, Math.abs(X[ni] - X[i]) + Math.abs(Y[nj] - Y[j])) * 0.5;
          if (cross !== undefined && cross !== bus) c2 += 320; else if (same !== undefined && same !== bus && along === undefined) c2 += 320;
          const st2 = m * 4 + d; if (c2 < (cost.get(st2) ?? Infinity) - 0.01) { cost.set(st2, c2); from.set(st2, st); push(c2 + guess(m), st2); }
        }
      }
      if (!end) return null;
      const cells = []; let st = end.st, start;
      for (;;) { const n = (st / 4) | 0; cells.push([n % W, (n / W) | 0]); const p = from.get(st); if (typeof p === 'object') { start = p.start; break; } st = p; }
      cells.reverse();
      let clean = pen(start, null) === 0 && pen(end.pt, bus) === 0;
      cells.forEach(([i, j], n) => {
        const way = (k) => cells[k + 1] && cells[k] ? (cells[k][1] === cells[k + 1][1] ? 0 : 1) : null, a = n ? way(n - 1) : null, b = way(n), m = at(i, j);
        if ((a === 0 || b === 0 || a === null) && usedV.has(m) && usedV.get(m) !== bus) clean = false;
        if ((a === 1 || b === 1 || a === null) && usedH.has(m) && usedH.get(m) !== bus) clean = false;
        if (b !== null) { const [i2, j2] = cells[n + 1], s2 = b ? at(i, Math.min(j, j2)) * 2 + 1 : at(Math.min(i, i2), j) * 2; if (seg.has(s2) && seg.get(s2) !== bus) clean = false; }
      });
      return { cells, pts: [start, ...cells.map(([i, j]) => [X[i], Y[j]]), end.pt], clean: clean && best <= limit, bus, start, end: end.pt };
    }
    const size = (e) => Math.abs(e.a.x - e.b.x) + Math.abs(e.a.y - e.b.y);
    for (const e of links.filter((x) => !x.tree).sort((a, b) => (FLOW[a.r] ?? 4) - (FLOW[b.r] ?? 4) || size(a) - size(b))) {
      const p = path(e);
      if (!p) { routeEdge(e); e.more = true; continue; }
      draw1(e, p.pts, p.cells); e.more = !p.clean;
      if (p.clean) { take(p.cells, p.bus); taken.set(p.start.map(Math.round).join(), `out${e.a.key}${e.r}`); taken.set(p.end.map(Math.round).join(), p.bus); }
    }
    drawEdges.filter((e) => !e.tether && e.a === e.b).forEach(routeEdge);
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
  let shownView = view, told = 0;
  const apply = (v = view) => { shownView = { ...v }; world.setAttribute('transform', `translate(${v.x.toFixed(1)},${v.y.toFixed(1)}) scale(${v.k.toFixed(4)})`); tell(); };
  /** The page around the map keeps the place, so a map made again after a change opens where it was. */
  function tell() {
    if (window.parent === window || around.length) return;
    clearTimeout(told); told = setTimeout(() => window.parent.postMessage({ fde: 'place', view: touched ? view : null, id: lockedFocus?.id || null }, '*'), 120);
  }
  function fit(whole = false) {
    const r = stage.getBoundingClientRect();
    if (!items.length || r.width < 10) return;
    let x1 = Math.min(...items.map((it) => it.x - it.w / 2)) - 40;
    let x2 = Math.max(...items.map((it) => it.x + it.w / 2)) + 40;
    let y1 = Math.min(...items.map((it) => it.y - it.h / 2)) - 30;
    let y2 = Math.max(...items.map((it) => it.y + it.h / 2)) + 45;
    if (sectioned) { y1 = Math.min(y1, -10); }
    const side = $('info').hidden || r.width < 700 ? 0 : 360, w = r.width - side, foot = around.length ? 0 : 44; // the legend
    let k = Math.min(1.15, Math.max(0.18, Math.min((w - 36) / Math.max(1, x2 - x1), (r.height - foot - 28) / Math.max(1, y2 - y1))));
    const small = r.width < 700 && !whole && !around.length && k < 0.62; // on a phone: readable from the top, the button shows the whole
    if (small) k = 0.62;
    const top = items.reduce((a, it) => (it.y - it.h / 2 < a.y - a.h / 2 ? it : a));
    view = small ? { k, x: w / 2 - top.x * k, y: 24 - y1 * k } : { k, x: (w - (x1 + x2) * k) / 2, y: (r.height - foot - (y1 + y2) * k) / 2 };
    touched = false; before = null;
    stopMoving(); apply();
  }
  // ---------- smooth moves: the new place counts at once, the way there is only drawn ----------
  let moving = 0, before = null;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  function stopMoving() { if (!moving) return; cancelAnimationFrame(moving); moving = 0; apply(); }
  function moveTo(to) {
    const now = shownView, t0 = performance.now();
    cancelAnimationFrame(moving); moving = 0; view = to; touched = true;
    if (calm.matches || document.hidden) { apply(); return; }
    const frame = (t) => {
      const u = Math.min(1, Math.max(0, (t - t0) / 290)), f = 1 - (1 - u) ** 3;
      if (u >= 1) { moving = 0; apply(); return; }
      apply({ x: now.x + f * (to.x - now.x), y: now.y + f * (to.y - now.y), k: now.k + f * (to.k - now.k) });
      moving = requestAnimationFrame(frame);
    };
    moving = requestAnimationFrame(frame);
  }
  document.addEventListener('visibilitychange', stopMoving);
  for (const name of ['wheel', 'pointerdown']) stage.addEventListener(name, (ev) => { if (!ev.target.closest('#info, #legend')) { if (moving) { cancelAnimationFrame(moving); moving = 0; view = shownView; } } }, { capture: true, passive: true });
  /** Come closer to what was picked and what it touches; back to the earlier view when nothing is picked. */
  function frameFocus(id) {
    const r = stage.getBoundingClientRect(); if (r.width < 50) return;
    if (!id) { if (before) { const back = before; before = null; moveTo(back); } return; }
    const own = itemsById.get(id) || items.filter((it) => drawEdges.some((e) => e.id === id && (e.a === it || e.b === it)));
    if (!own.length) return;
    if (!before) before = { ...view };
    const info = $('info').getBoundingClientRect(), bottom = info.width > r.width * 0.7; // the details cover the side, on a phone the bottom
    const w = bottom ? r.width : r.width - info.width, h = bottom ? r.height - info.height : r.height;
    const box = (list) => {
      const x1 = Math.min(...list.map((it) => it.x - it.w / 2)), x2 = Math.max(...list.map((it) => it.x + it.w / 2));
      const y1 = Math.min(...list.map((it) => it.y - it.h / 2)), y2 = Math.max(...list.map((it) => it.y + it.h / 2));
      return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, k: Math.min((w - 70) / (x2 - x1), (h - 70) / (y2 - y1)) };
    };
    const keys = lockedFocus?.keys || new Set(), all = box(items.filter((it) => keys.has(it.key) || own.includes(it)));
    const to = all.k >= 0.72 ? all : { ...box(own.slice(0, 1)), k: Math.max(1, before.k) }; // too far apart to show them together
    const k = Math.min(1.25, to.k);
    moveTo({ k, x: w / 2 - to.x * k, y: h / 2 - to.y * k });
  }
  stage.addEventListener('wheel', (ev) => {
    if (ev.target.closest('#info') || ev.target.closest('#legend')) return;
    ev.preventDefault();
    const r = stage.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const delta = Math.max(-60, Math.min(60, ev.deltaY * (ev.deltaMode ? 20 : 1)));
    const k = Math.min(3.5, Math.max(0.18, view.k * Math.exp(-delta * (ev.ctrlKey ? 0.012 : 0.003))));
    view = { k, x: mx - (mx - view.x) * (k / view.k), y: my - (my - view.y) * (k / view.k) };
    touched = true; before = null;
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
    } else { before = null; stage.classList.add('pan'); view.x = drag.ox + dx; view.y = drag.oy + dy; apply(); }
  });
  for (const end of ['pointerup', 'pointercancel']) window.addEventListener(end, () => {
    if (drag?.it && moved && !sectioned) drawEdges.forEach((e) => { if (e.more !== undefined && (e.a === drag.it || e.b === drag.it)) routeEdge(e); });
    drag = null; stage.classList.remove('pan'); });
  stage.addEventListener('click', (ev) => {
    if (moved || ev.target.closest('#info') || ev.target.closest('#legend')) return;
    const it = items.find((x) => x.g.contains(ev.target));
    if (it && it.isMore) { toggleAnchor(it.anchorKey); return; }
    if (it || lockedFocus) { select(it ? it.id : null); frameFocus(it ? it.id : null); }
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
      if (e.arrow) e.ln.setAttribute('marker-end', on ? 'url(#arrow-on)' : 'url(#arrow)');
    });
    drawSyncArcs();
  }

  const link = (n) => `<button type="button" data-go="${esc(n.id)}">${esc(n.name)}</button>`;
  const quotes = (list) => (list || []).map((s) => `<blockquote>„${esc(s.quote)}”<small>${esc(s.name)}</small></blockquote>`).join('');
  function details(n) {
    const rel = everyEdge.filter((e) => e.id !== n.id && (e.s === n.id || e.t === n.id)).map((e) => {
      const a = byId.get(e.s), b = byId.get(e.t);
      if (!a || !b) return '';
      const why = e.src?.length ? `<details class="why"><summary>${esc((U.link_sources || 'sources: {n}').replace('{n}', e.src.length))}</summary>${quotes(e.src)}</details>` : '';
      return e.s === n.id ? `<li><small>${esc(e.label)}</small> ${link(b)}${why}</li>` : `<li>${link(a)} <small>${esc(e.label)}</small>${why}</li>`;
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
      + `<div class="info-acts">${D.mode === 'work' ? `<button type="button" class="jump-btn" data-ask="${esc((U.ask_about || 'Tell me more about “{name}”: what do we know for sure and what is worth asking?').replace('{name}', n.name))}">${esc(U.ask_agent || 'Ask the agent')}</button>` : ''}${jumpProcess}</div>`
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
    if (ev.target.closest('.x')) { const was = lockedFocus?.id; select(null); frameFocus(null); itemsById.get(was)?.[0]?.g.focus?.({ preventScroll: true }); }
    const go = ev.target.closest('[data-go]');
    if (go) { select(go.dataset.go); frameFocus(go.dataset.go); }
    const ask = ev.target.closest('[data-ask]');
    if (ask) sendAsk(ask);
    const jp = ev.target.closest('[data-jump-process]');
    if (jp && window.__FDE_VIEW__) window.__FDE_VIEW__.selectOnProcess(jp.dataset.jumpProcess);
  });
  function closeDetails() {
    $('find').value = ''; if (!lockedFocus) return;
    const was = lockedFocus.id; select(null); frameFocus(null);
    if (document.activeElement === document.body) itemsById.get(was)?.[0]?.g.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') closeDetails(); });

  const fold = (s) => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l');
  $('find').addEventListener('input', () => {
    const q = fold($('find').value.trim());
    select(null);
    if (!q) return;
    const hitItems = items.filter((it) => fold(`${it.node.name} ${it.sub || ''} ${typeName(it.node)}`).includes(q));
    lockedFocus = { id: null, isProb: false, ids: new Set(hitItems.map((x) => x.id)), keys: new Set(hitItems.map((x) => x.key)), edges: new Set() };
    paint();
  });
  $('find').addEventListener('keydown', (ev) => { if (ev.key === 'Enter' && lockedFocus) { const first = [...lockedFocus.ids][0]; if (first) { select(first); frameFocus(first); } } });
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
  $('fit').addEventListener('click', () => { select(null); fit(true); });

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
  function sendAsk(b) {
    const text = b.dataset.ask || '';
    if (window.self !== window.top) {
      window.parent.postMessage({ fde: 'ask', text }, '*');
    } else if (navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(() => {});
      const prev = b.textContent;
      b.textContent = '✓';
      setTimeout(() => { b.textContent = prev; }, 1200);
    }
  }
  document.querySelectorAll('[data-ask]').forEach((b) => b.addEventListener('click', () => sendAsk(b)));

  // ---------- interactive legend ----------
  let showMore = false;
  function renderLegend() {
    const leg = $('legend');
    if (!leg) return;
    const counts = new Map();
    linkedNodes.forEach((n) => { const s = sectionOf(n); counts.set(s, (counts.get(s) || 0) + 1); });
    const present = SECTION_ORDER.filter((k) => counts.get(k));
    leg.hidden = !present.length;
    const more = drawEdges.filter((e) => e.more && !e.tether).length;
    leg.innerHTML = present.map((k) => {
      const label = (U.sections && U.sections[k]) || k;
      return `<button type="button" class="g-leg${hiddenGroups.has(k) ? ' off' : ''}" data-grp="${k}" aria-pressed="${!hiddenGroups.has(k)}"><i style="background:${SECTION_COLOR[k]}"></i>${esc(label)} <small>${counts.get(k)}</small></button>`;
    }).join('') + (more ? `<button type="button" class="g-leg g-more" id="moreLinks" aria-pressed="${showMore}" title="${esc(U.more_links_hint || '')}">${esc(U.more_links || 'More links')} <small>${more}</small></button>` : '');
    stage.classList.toggle('show-more', showMore);
  }
  $('legend')?.addEventListener('click', (ev) => {
    if (ev.target.closest('#moreLinks')) { showMore = !showMore; renderLegend(); return; }
    const b = ev.target.closest('[data-grp]');
    if (!b) return;
    const g = b.dataset.grp;
    if (hiddenGroups.has(g)) hiddenGroups.delete(g); else hiddenGroups.add(g);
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
  document.querySelectorAll('[data-node]').forEach((b) => b.addEventListener('click', () => { open('map'); select(b.dataset.node); frameFocus(b.dataset.node); }));
  window.__FDE_VIEW__ = {
    open,
    selectOnMap(id) {
      open('map');
      if (hiddenGroups.size) { hiddenGroups.clear(); draw(); }
      select(id);
    },
    selectOnProcess(id) { open('process'); window.dispatchEvent(new CustomEvent('fde:process-select', { detail: { id } })); },
  };

  if (loose.length) {
    $('loose').hidden = false;
    $('loose').innerHTML = `<span>${esc(U.loose)}</span>${loose.map(link).join('')}`;
    $('loose').addEventListener('click', (ev) => { const b = ev.target.closest('[data-go]'); if (b) { select(b.dataset.go); frameFocus(b.dataset.go); } });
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
    if (items.length) (around.length ? layoutAround : layoutCompany)();
    items.forEach(placeItem);
    drawEdges.forEach((e) => {
      if (sectioned || e.tether) routeEdge(e);
      for (const g of [e.g, e.lg]) g.classList.toggle('more', !sectioned && !!e.more);
    });
    renderLegend();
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
    frameFocus(id);
  }
  stage.addEventListener('pointerdown', () => { wanted = null; });
  window.addEventListener('message', (ev) => {
    if (ev.source !== window.parent || window.parent === window) return;
    if (ev.data?.fde === 'focus') focusOn(String(ev.data.id));
    if (ev.data?.fde === 'theme') setTheme(ev.data.theme);
    if (ev.data?.fde === 'escape') closeDetails(); // Esc pressed on the page around the map
    if (ev.data?.fde === 'review') { // a decision made beside the map is visible before the page is made again
      const n = byId.get(String(ev.data.id)), approved = ev.data.review === 'approved'; if (!n) return;
      n.review = ev.data.review;
      for (const it of itemsById.get(n.id) || []) { it.g.classList.toggle('proposed', n.review === 'proposed'); it.g.classList.toggle('gone', n.review === 'rejected'); it.g.classList.toggle('noted', approved); }
      if (lockedFocus?.id === n.id) details(n);
    }
  });

  draw();
  const kept = (new URLSearchParams(location.hash.slice(1)).get('at') || '').split(',').map(Number), keptId = new URLSearchParams(location.hash.slice(1)).get('sel');
  if (keptId && byId.has(keptId)) select(keptId);
  if (kept.length === 3 && kept.every(Number.isFinite) && kept[2] > 0) { view = { x: kept[0], y: kept[1], k: kept[2] }; touched = true; apply(); }
  if (around.length) { lockedFocus = buildFocus(around[0]); paint(); }
  new ResizeObserver(() => { if (wanted) focusOn(wanted); else if (!touched) fit(); }).observe(stage);
})();
