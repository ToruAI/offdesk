// FDE live screen: chat with the FDE's Claude Code, live transcript, analysis cards,
// company map and tabs written by the agent. Plain ES module, no build step.
import { startStt } from './stt.js';

const TOKEN = document.querySelector('meta[name="fde-token"]').content;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
};

async function api(path, body, method = 'POST') {
  const r = await fetch(path, {
    method, headers: { 'Content-Type': 'application/json', 'X-FDE-Token': TOKEN },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
  return d;
}

let toastTimer;
function toast(text, ms = 4000) {
  const t = $('toast');
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, ms);
}
const hhmm = (iso) => (iso ? String(iso).slice(11, 16) : '');
const mmss = (ms) => {
  const s = Math.floor((ms || 0) / 1000);
  const p = (n) => String(n).padStart(2, '0');
  return s >= 3600 ? `${p(Math.floor(s / 3600))}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}` : `${p(Math.floor(s / 60))}:${p(s % 60)}`;
};

// ---------- markdown (small, escapes first) ----------
function inline(s) {
  return esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>');
}
function md(src) {
  const lines = String(src || '').split('\n');
  const out = [];
  const block = /^(```|#{1,4} |\s*[-*] |\s*\d+[.)] |\|)/;
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith('```')) {
      const buf = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith('```')) buf.push(lines[i++]);
      i += 1;
      out.push(`<pre>${esc(buf.join('\n'))}</pre>`);
    } else if (/^\s*[-*] /.test(l)) {
      const items = [];
      while (i < lines.length && /^\s*[-*] /.test(lines[i])) items.push(`<li>${inline(lines[i++].replace(/^\s*[-*] /, ''))}</li>`);
      out.push(`<ul>${items.join('')}</ul>`);
    } else if (/^\s*\d+[.)] /.test(l)) {
      const items = [];
      while (i < lines.length && /^\s*\d+[.)] /.test(lines[i])) items.push(`<li>${inline(lines[i++].replace(/^\s*\d+[.)] /, ''))}</li>`);
      out.push(`<ol>${items.join('')}</ol>`);
    } else if (/^#{1,4} /.test(l)) {
      out.push(`<h4>${inline(l.replace(/^#+ /, ''))}</h4>`);
      i += 1;
    } else if (l.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++]);
      const cells = rows.filter((r) => !/^\|[\s:|-]+\|?$/.test(r)).map((r) => r.replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim())));
      out.push(`<pre>${cells.map((c) => c.join('  ·  ')).join('\n').replace(/<\/?(strong|em|code)>/g, '')}</pre>`);
    } else if (!l.trim()) {
      i += 1;
    } else {
      const para = [];
      while (i < lines.length && lines[i].trim() && !block.test(lines[i])) para.push(inline(lines[i++]));
      out.push(`<p>${para.join('<br>')}</p>`);
    }
  }
  return out.join('');
}
// while streaming: a finished fde-question block reads as its question, an open one is hidden; cards replace them at the end
const visibleText = (t) => String(t || '').replace(/```fde-question\s*\n([\s\S]*?)```/g, (block, json) => {
  try { return [].concat(JSON.parse(json)).map((q) => `\n\n**„${q.text}”**\n\n`).join(''); } catch { return block; }
}).replace(/```fde-question(?![\s\S]*```)[\s\S]*$/, '').trim();

// ---------- state ----------
const S = {
  stage: null, cards: new Map(), tabs: [], recording: null, transcriptStamp: null,
  busy: false, seenTabs: new Set(), conversations: [], conv: store.get('fde-active-conv', 'main'),
  agentBackend: 'claude', agentBackends: [],
};
let pending = null; // agent message being streamed: { el, text, trace }
const isChatScope = (sc) => sc === 'main' || String(sc || '').startsWith('conv-');

// ---------- tabs ----------
function show(p) {
  document.querySelectorAll('.tab[data-p]').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.p === p)));
  document.querySelectorAll('.pane[data-pane]').forEach((x) => { x.hidden = x.dataset.pane !== p; });
  $('form').hidden = !(p === 'chat' || p === 'new');
  const navBtn = document.querySelector(`.tab[data-p="${CSS.escape(p)}"]`);
  navBtn?.classList.remove('fresh');
  navBtn?.scrollIntoView({ block: 'nearest' });
  document.body.classList.remove('nav-open');
  $('navBurger')?.setAttribute('aria-expanded', 'false'); // tabs have their own agent; the transcript gets the whole height
  if (p === 'map' && $('mapFrame').src === 'about:blank') reloadMap();
  syncLive();
  if (p === 'chat') scrollChat();
}
$('tabs').addEventListener('click', (e) => {
  const x = e.target.closest('.x');
  const t = e.target.closest('.tab[data-p]');
  if (x && t) {
    e.stopPropagation();
    closeTab(t.dataset.p.slice(2));
    return;
  }
  if (t) show(t.dataset.p);
});
function current() {
  const t = document.querySelector('.tab[aria-selected="true"]');
  return t ? t.dataset.p : 'chat';
}

function hiddenTabs() { return store.get('fde-hidden-tabs', {}); }
function closeTab(name) {
  const tab = S.tabs.find((t) => t.name === name);
  const h = hiddenTabs();
  h[name] = tab ? tab.mtime : 0;
  store.set('fde-hidden-tabs', h);
  if (current() === `t:${name}`) show('chat');
  renderTabs(S.tabs, false);
}
async function deleteTab(name) {
  if (!confirm(`Usunąć plik view/tabs/${name}? Zakładka zniknie też z repozytorium klienta po commicie.`)) return;
  try {
    await api(`/api/tabs/${encodeURIComponent(name)}`, undefined, 'DELETE');
    if (current() === `t:${name}`) show('chat');
  } catch (e) { toast(`Nie udało się usunąć: ${e.message}`); }
}

const initials = (t) => (String(t || '?').match(/[\p{L}\p{N}]+/gu) || ['?']).slice(0, 2).map((w) => w[0].toUpperCase()).join('');
function reopenTab(name) {
  const h = hiddenTabs();
  if (name in h) { delete h[name]; store.set('fde-hidden-tabs', h); renderTabs(S.tabs, false); }
  show(`t:${name}`);
}

// ---------- side bar: collapse, phone menu, quick search (⌘K) ----------
if (store.get('fde-nav-collapsed', false)) document.body.classList.add('nav-collapsed');
$('navCollapse').addEventListener('click', () => {
  const on = !document.body.classList.contains('nav-collapsed');
  document.body.classList.toggle('nav-collapsed', on);
  store.set('fde-nav-collapsed', on);
  $('navCollapse').textContent = on ? '»' : '«';
});
$('navCollapse').textContent = document.body.classList.contains('nav-collapsed') ? '»' : '«';
$('navBurger').addEventListener('click', () => {
  const on = !document.body.classList.contains('nav-open');
  document.body.classList.toggle('nav-open', on);
  $('navBurger').setAttribute('aria-expanded', String(on));
});
document.addEventListener('click', (e) => {
  if (document.body.classList.contains('nav-open') && !e.target.closest('#tabs, #navBurger')) {
    document.body.classList.remove('nav-open');
    $('navBurger').setAttribute('aria-expanded', 'false');
  }
});
const FIXED = [['chat', 'Agent', 'praca'], ['map', 'Mapa firmy', 'praca'], ['trans', 'Transkrypcja', 'praca'], ['new', 'Nowy widok', 'widoki']];
let palItems = [];
let palSel = 0;
const fold = (x) => String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l');
function palRender() {
  const q = fold($('palInput').value.trim());
  const all = [...FIXED.filter(([p]) => p !== 'trans' || window.matchMedia('(max-width: 820px)').matches).map(([p, t, k]) => ({ p, t, k })),
    ...S.tabs.map((t) => ({ p: `t:${t.name}`, t: t.title, k: 'widok' }))];
  palItems = q ? all.filter((x) => q.split(/\s+/).every((w) => fold(x.t).includes(w))) : all;
  palSel = Math.min(palSel, Math.max(0, palItems.length - 1));
  $('palList').innerHTML = palItems.length
    ? palItems.map((x, i) => `<li role="option" data-i="${i}" aria-selected="${i === palSel}"><span>${esc(x.t)}</span><small>${esc(x.k)}</small></li>`).join('')
    : '<li class="none">Nic nie pasuje</li>';
  $('palList').querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
}
function palOpen() { $('palette').hidden = false; $('palInput').value = ''; palSel = 0; palRender(); $('palInput').focus(); }
function palClose() { $('palette').hidden = true; }
function palGo(i) {
  const x = palItems[i];
  if (!x) return;
  palClose();
  if (x.p.startsWith('t:')) reopenTab(x.p.slice(2)); else show(x.p);
}
$('openPalette').addEventListener('click', palOpen);
$('palInput').addEventListener('input', () => { palSel = 0; palRender(); });
$('palInput').addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown') { e.preventDefault(); palSel = Math.min(palSel + 1, palItems.length - 1); palRender(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); palSel = Math.max(palSel - 1, 0); palRender(); }
  else if (e.key === 'Enter') { e.preventDefault(); palGo(palSel); }
  else if (e.key === 'Escape') { e.preventDefault(); palClose(); }
});
$('palList').addEventListener('click', (e) => { const li = e.target.closest('[data-i]'); if (li) palGo(Number(li.dataset.i)); });
$('palette').addEventListener('click', (e) => { if (e.target === $('palette')) palClose(); });
document.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); if ($('palette').hidden) palOpen(); else palClose(); }
});

function renderTabs(tabs, announce) {
  const fresh = tabs.filter((t) => !S.seenTabs.has(`${t.name}:${t.mtime}`));
  S.tabs = tabs;
  const h = hiddenTabs();
  const shown = tabs.filter((t) => !(t.name in h) || t.mtime > h[t.name]);
  const bar = $('agentTabs');
  const panes = $('agentPanes');
  const sel = current();
  const freshNames = new Set(fresh.map((t) => t.name));
  const wasFresh = new Set([...bar.querySelectorAll('.tab.fresh')].map((b) => b.dataset.p.slice(2)));
  bar.innerHTML = shown.map((t) => `<button class="tab${(announce && freshNames.has(t.name)) || wasFresh.has(t.name) ? ' fresh' : ''}" role="tab" data-p="t:${esc(t.name)}" aria-selected="false" title="${esc(t.title)}"><span class="ic letter">${esc(initials(t.title))}</span><span class="lbl">${esc(t.title)}</span><span class="dot" aria-hidden="true"></span><span class="x" role="button" aria-label="Zamknij zakładkę" title="Zamknij (plik zostaje)">×</span></button>`).join('');
  const keep = new Set(shown.map((t) => `t:${t.name}`));
  panes.querySelectorAll('.pane').forEach((p) => { if (!keep.has(p.dataset.pane)) { side.delete(scopeOf(p.dataset.pane)); p.remove(); } });
  for (const t of shown) {
    let pane = panes.querySelector(`.pane[data-pane="t:${CSS.escape(t.name)}"]`);
    if (!pane) {
      pane = document.createElement('div');
      pane.className = 'pane pane-frame';
      pane.dataset.pane = `t:${t.name}`;
      pane.hidden = true;
      pane.innerHTML = `<div class="framehead"><h3></h3><span class="meta"></span><span class="acts"><button class="btn small" data-act="reload" type="button">Odśwież</button><button class="btn small" data-act="delete" type="button">Usuń plik</button></span></div><div class="frame-wrap"><iframe sandbox="allow-scripts" title=""></iframe></div>`;
      pane.querySelector('[data-act="reload"]').addEventListener('click', () => { pane.querySelector('iframe').src = `/view/tabs/${encodeURIComponent(t.name)}?v=${Date.now()}`; });
      pane.querySelector('[data-act="delete"]').addEventListener('click', () => deleteTab(t.name));
      panes.appendChild(pane);
      const sc = scopeOf(`t:${t.name}`);
      if (!side.has(sc)) side.set(sc, new SideChat(sc, pane, t.title));
    }
    pane.querySelector('h3').textContent = t.title;
    pane.querySelector('.meta').textContent = `view/tabs/${t.name} · ${new Date(t.mtime * 1000).toLocaleTimeString('pl-PL', { hour: '2-digit', minute: '2-digit' })}`;
    const frame = pane.querySelector('iframe');
    frame.title = t.title;
    if (frame.dataset.v !== String(t.mtime)) {
      frame.dataset.v = String(t.mtime);
      frame.src = `/view/tabs/${encodeURIComponent(t.name)}?v=${t.mtime}`;
    }
  }
  tabs.forEach((t) => S.seenTabs.add(`${t.name}:${t.mtime}`));
  if (announce && fresh.length) {
    const t = fresh[fresh.length - 1];
    show(`t:${t.name}`);
    toast(`Nowa zakładka od agenta: ${t.title}`);
  } else {
    show(document.querySelector(`.tab[data-p="${CSS.escape(sel)}"]`) ? sel : 'chat');
  }
}

// ---------- tab agents: one chat per tab, working only on that tab ----------
const side = new Map(); // scope -> SideChat
const scopeOf = (pane) => (pane === 'map' ? 'map' : pane.startsWith('t:') ? `tab-${pane.slice(2).replace(/\.html$/, '')}` : 'main');
class SideChat {
  constructor(scope, pane, label, hint, openByDefault = true) {
    this.scope = scope;
    this.pending = null;
    this.loaded = false;
    this.busy = false;
    pane.classList.add('has-side');
    const open = store.get(`fde-side-${scope}`, openByDefault);
    pane.classList.toggle('side-open', open);
    const box = document.createElement('aside');
    box.className = 'side';
    box.innerHTML = `<header class="side-head"><span class="dot"></span><div class="who"><strong>Zmień widok</strong><small></small></div><button class="btn ghost small" data-act="hide" type="button" title="Schowaj panel" aria-label="Schowaj panel">⟩</button></header>
      <div class="side-log"><p class="side-empty"></p></div>
      <form class="side-form"><textarea rows="2" placeholder="Co zmienić w tym widoku?" aria-label="Co zmienić w tym widoku"></textarea><div class="side-row"><span class="hint">Enter wysyła</span><button class="btn small" data-act="stop" type="button" hidden>Zatrzymaj</button><button class="btn primary small" type="submit">Wyślij</button></div></form>`;
    box.querySelector('small').textContent = label;
    box.querySelector('.side-empty').textContent = hint || 'Napisz, co zmienić w tym widoku, np. „dodaj kolumnę ze źródłem” albo „pokaż tylko problemy z wyceną”.';
    pane.appendChild(box);
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'btn small agent-toggle';
    toggle.innerHTML = '<span class="dot"></span>Zmień widok';
    const head = pane.querySelector('.framehead');
    let acts = head.querySelector('.acts');
    if (!acts) { acts = document.createElement('span'); acts.className = 'acts'; head.appendChild(acts); }
    acts.prepend(toggle);
    this.pane = pane; this.box = box; this.log = box.querySelector('.side-log');
    this.ta = box.querySelector('textarea'); this.toggleBtn = toggle;
    const setOpen = (v) => { pane.classList.toggle('side-open', v); store.set(`fde-side-${scope}`, v); if (v) { this.load(); this.ta.focus(); } };
    toggle.addEventListener('click', () => setOpen(!pane.classList.contains('side-open')));
    box.querySelector('[data-act="hide"]').addEventListener('click', () => setOpen(false));
    box.querySelector('[data-act="stop"]').addEventListener('click', () => api('/api/chat/stop', { scope }).catch((e) => toast(e.message)));
    box.querySelector('form').addEventListener('submit', (e) => {
      e.preventDefault();
      const v = this.ta.value.trim();
      if (!v || this.busy) return;
      this.ta.value = '';
      this.load().then(() => api('/api/chat', { text: v, scope })).catch((err) => toast(err.message));
    });
    this.ta.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); box.querySelector('form').requestSubmit(); } });
    if (open) this.load();
  }
  async load() {
    if (this.loaded) return;
    this.loaded = true;
    try {
      const d = await fetch(`/api/chat?scope=${encodeURIComponent(this.scope)}`).then((r) => r.json());
      (d.chat || []).forEach((m) => (m.role === 'user' ? this.user(m) : this.agent(m)));
      if (d.busy) this.start();
    } catch (e) { this.loaded = false; toast(`Czat zakładki: ${e.message}`); }
  }
  add(node) { this.log.querySelector('.side-empty')?.remove(); this.log.appendChild(node); this.log.scrollTop = this.log.scrollHeight; return node; }
  user(m) { const d = el('msg me', '<div class="bubble"></div>'); d.querySelector('.bubble').textContent = m.text; return this.add(d); }
  agent(m) {
    const d = el('msg agent', '<div class="text"></div>');
    d.querySelector('.text').innerHTML = md(m.text);
    if (m.error) d.appendChild(el('err', esc(`Błąd: ${m.error}`)));
    if (m.cost != null) d.appendChild(el('foot', esc(`${hhmm(m.at)} · ok. $${Number(m.cost).toFixed(3)}`)));
    return this.add(d);
  }
  start() {
    if (!this.pending) this.pending = { el: this.add(el('msg agent', '<div class="text"></div><div class="trace"><span class="run">Myślę…</span></div>')), text: '' };
    this.setBusy(true);
  }
  setBusy(b) {
    this.busy = b;
    this.box.querySelector('[data-act="stop"]').hidden = !b;
    this.box.querySelector('[type="submit"]').disabled = b;
    this.toggleBtn.classList.toggle('working', b);
    document.querySelector(`.tab[data-p="${CSS.escape(this.pane.dataset.pane)}"]`)?.classList.toggle('working', b);
    this.box.classList.toggle('working', b);
  }
  onUser(m) { if (!this.loaded) { this.setBusy(true); return; } this.user(m); this.start(); }
  onDelta(d) {
    if (!this.loaded) return;
    this.start();
    this.pending.text += d.text;
    this.pending.el.querySelector('.text').innerHTML = md(visibleText(this.pending.text));
    this.log.scrollTop = this.log.scrollHeight;
  }
  onTool(t) {
    if (!this.loaded) return;
    this.start();
    const tr = this.pending.el.querySelector('.trace');
    tr.querySelector('.run')?.classList.remove('run');
    const line = document.createElement('span');
    line.className = 'run';
    line.textContent = `${t.name}${t.detail ? ` · ${t.detail}` : ''}`;
    tr.appendChild(line);
    while (tr.children.length > 3) tr.firstChild.remove();
  }
  onDone(m) {
    if (this.pending) this.pending.el.remove();
    this.pending = null;
    if (this.loaded) this.agent(m);
    this.setBusy(false);
  }
}
function sideFor(scope) { return side.get(scope); }

// The map runs in a sandboxed frame without the API token: it asks here, we write through the API.
let mapEdit = false;
window.addEventListener('message', async (ev) => {
  const d = ev.data;
  if (ev.source !== $('mapFrame').contentWindow || !d || typeof d !== 'object') return;
  if (d.fde === 'edit') { mapEdit = !!d.on; return; }
  if (d.fde !== 'link') return;
  const reply = (r) => { try { ev.source.postMessage({ fde: 'link-result', id: d.id, ...r }, '*'); } catch { /* frame reloaded */ } };
  try {
    await api('/api/links', { op: d.op, from: d.from, rel: d.rel, to: d.to });
    reply({ ok: true });
    toast(d.op === 'add' ? 'Połączenie dodane do modelu.' : 'Połączenie usunięte z modelu.');
  } catch (e) { reply({ ok: false, error: e.message }); toast(`Połączenie: ${e.message}`); }
});

function reloadMap() {
  $('mapFrame').src = `/view/index.html?v=${Date.now()}${mapEdit ? '#edit' : ''}`;
}

// ---------- stage ----------
const STAGE_LABEL = { start: () => 'start', 'before-visit': (s) => `przed wizytą ${s.visit}`, 'after-visit': (s) => `po wizycie ${s.visit}`, poc: () => 'POC', questions: () => 'między wizytami' };
function renderStage(st) {
  S.stage = st;
  const label = (STAGE_LABEL[st.stage] || (() => st.stage))(st);
  $('stage').textContent = S.recording ? `wizyta ${st.stage === 'after-visit' ? st.visit : (st.visit || 1)} · nagrywanie` : label;
  $('stage').title = st.sentence || '';
  $('welcomeStage').textContent = st.sentence || '';
  const sugg = {
    start: ['zaczynamy'],
    'before-visit': ['zaczynamy', 'Przypomnij trzy najważniejsze pytania na tę wizytę', 'Pokaż ścieżkę zamówienia'],
    'after-visit': ['zaczynamy', 'Zróbmy after-visit z ostatniego nagrania'],
    poc: ['zaczynamy', 'Który problem nadaje się na POC i czego jeszcze brakuje?'],
    questions: ['zaczynamy', 'Przygotuj pytania na następną wizytę'],
  }[st.stage] || ['zaczynamy'];
  $('welcomeSugg').innerHTML = sugg.map((s, i) => `<button type="button" class="${i === 0 ? 'primary' : ''}">${esc(s)}</button>`).join('');
}
$('welcomeSugg').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) sendChat(b.textContent); });
$('newSugg').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { $('msg').value = b.textContent; $('msg').focus(); } });

// ---------- conversations ----------
function activeConvObj() {
  return S.conversations.find((c) => c.id === S.conv) || S.conversations[0] || { id: 'main', title: 'Rozmowa główna', description: '' };
}
function renderConversations() {
  const list = S.conversations.length ? S.conversations : [{ id: 'main', title: 'Rozmowa główna', description: '' }];
  if (!list.some((c) => c.id === S.conv)) S.conv = 'main';
  const sel = $('convSelect');
  sel.innerHTML = list.map((c) => `<option value="${esc(c.id)}">${esc(c.title)}</option>`).join('');
  sel.value = S.conv;
  const cur = activeConvObj();
  $('convDesc').textContent = cur.description || '';
  $('convDesc').title = cur.description || '';
}
async function switchConversation(id) {
  if (!id) return;
  S.conv = id;
  store.set('fde-active-conv', id);
  renderConversations();
  try {
    const d = await fetch(`/api/chat?scope=${encodeURIComponent(id)}`).then((r) => r.json());
    renderMainChat(d.chat || [], d.busy);
  } catch (e) { toast(`Rozmowa: ${e.message}`); }
}
function openConvEditor() {
  const cur = activeConvObj();
  $('convTitleInput').value = cur.auto_title ? '' : cur.title;
  $('convDescInput').value = cur.description || '';
  $('convForm').hidden = false;
  $('convTitleInput').focus();
}
$('convSelect').addEventListener('change', () => switchConversation($('convSelect').value));
$('newConvBtn').addEventListener('click', async () => {
  $('convForm').hidden = true;
  try {
    const created = await api('/api/conversations', {});
    if (!S.conversations.some((c) => c.id === created.id)) S.conversations.push(created);
    await switchConversation(created.id);
    $('msg').focus();
  } catch (err) { toast(err.message); }
});
$('editConvBtn').addEventListener('click', openConvEditor);
$('convCancelBtn').addEventListener('click', () => { $('convForm').hidden = true; });
$('convForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const title = $('convTitleInput').value.trim();
  const description = $('convDescInput').value.trim();
  try {
    const updated = await api(`/api/conversations/${encodeURIComponent(S.conv)}`, { title, description });
    $('convForm').hidden = true;
    S.conversations = S.conversations.map((c) => (c.id === updated.id ? updated : c));
    renderConversations();
    toast('Zapisano opis rozmowy.');
  } catch (err) { toast(err.message); }
});

// ---------- agent backend selector ----------
function renderAgentBackends(active, available) {
  S.agentBackend = active || S.agentBackend;
  if (Array.isArray(available)) S.agentBackends = available;
  const box = $('agentPick'), sel = $('agentBackend');
  const list = S.agentBackends;
  box.hidden = list.length < 2;
  if (list.length >= 2) {
    sel.innerHTML = list.map((b) => `<option value="${esc(b)}">${b === 'agy' ? 'agy -p' : 'claude -p'}</option>`).join('');
    sel.value = S.agentBackend;
  }
}
$('agentBackend').addEventListener('change', async () => {
  try {
    const r = await api('/api/agent', { backend: $('agentBackend').value });
    renderAgentBackends(r.backend, r.available);
    toast(`Backend agenta: ${r.backend}`);
  } catch (e) { toast(e.message); $('agentBackend').value = S.agentBackend; }
});

// ---------- chat ----------
const chat = $('chat');
function scrollChat() { const p = $('chatScroll') || chat.parentElement; p.scrollTop = p.scrollHeight; }
function add(el) { chat.appendChild(el); $('welcome').hidden = true; scrollChat(); return el; }
function el(cls, html) { const d = document.createElement('div'); d.className = cls; d.innerHTML = html; return d; }

function renderMainChat(messages, busy) {
  chat.querySelectorAll('.msg, .card, .sys').forEach((x) => x.remove());
  $('welcome').hidden = false;
  const items = [...messages.map((m) => ({ at: m.at, m }))];
  if (S.conv === 'main') {
    for (const c of S.cards.values()) if (c.source !== 'chat') items.push({ at: c.at, c });
  }
  items.sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
  for (const it of items) {
    if (it.c) add(cardEl(it.c));
    else if (it.m.role === 'user') userMsg(it.m);
    else agentMsg(it.m);
  }
  pending = null;
  setBusy(false);
  if (busy) startPending();
  requestAnimationFrame(scrollChat);
}

function userMsg(entry) {
  const d = el('msg me', '<div class="bubble"></div>');
  d.querySelector('.bubble').textContent = entry.text;
  return add(d);
}
function agentMsg(entry) {
  // parts keep the order the agent wrote; entries saved before parts existed list their cards after the text
  const parts = entry.parts || [{ text: entry.text }, ...(entry.cards || []).map((card) => ({ card }))];
  let last = null;
  for (const p of parts) {
    if (p.card) {
      if (S.cards.has(p.card)) { add(cardEl(S.cards.get(p.card))); last = null; }
    } else {
      last = add(el('msg agent', '<div class="text"></div>'));
      last.querySelector('.text').innerHTML = md(p.text);
    }
  }
  if (!entry.error && entry.cost == null && !entry.backend) return;
  last = last || add(el('msg', ''));
  if (entry.error) last.appendChild(el('err', esc(`Błąd: ${entry.error}`)));
  const bits = [hhmm(entry.at), entry.backend ? entry.backend : '', entry.cost != null ? `koszt ok. $${Number(entry.cost).toFixed(3)}` : ''].filter(Boolean);
  if (bits.length && (entry.cost != null || entry.backend === 'agy')) last.appendChild(el('foot', esc(bits.join(' · '))));
  scrollChat();
}
const RULE_KIND = { question: 'pytanie', note: 'uwaga' };
function cardEl(c) {
  const d = el(`card ${c.kind}`, '');
  d.dataset.id = c.id;
  fillCard(d, c);
  return d;
}
function fillCard(d, c) {
  const head = [RULE_KIND[c.kind] || c.kind, c.rule, c.t].filter(Boolean).join(' · ');
  const done = c.state === 'asked' || c.state === 'skipped';
  d.classList.toggle('done', done);
  const label = { asked: 'zadane', skipped: c.kind === 'note' ? 'ukryte' : 'pominięte', later: 'na później' }[c.state];
  const acts = c.kind === 'note'
    ? '<button class="btn small" data-s="skipped" type="button">Ukryj</button>'
    : '<button class="btn small" data-s="asked" type="button">Zadane</button><button class="btn small" data-s="later" type="button">Później</button><button class="btn small" data-s="skipped" type="button">Pomiń</button>';
  d.innerHTML = `<span class="kind">${esc(head)}</span><div class="q">${c.kind === 'question' ? `„${esc(c.text)}”` : esc(c.text)}</div>${c.why ? `<div class="why">${esc(c.why)}</div>` : ''}${
    done ? `<span class="state">${esc(label)}<button class="btn small" data-s="open" type="button">cofnij</button></span>`
      : `${c.state === 'later' ? `<span class="state">${esc(label)}</span>` : ''}<div class="acts">${acts}</div>`}`;
}
chat.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-s]');
  if (!b) return;
  const card = b.closest('.card');
  try { await api(`/api/cards/${card.dataset.id}`, { state: b.dataset.s }); } catch (err) { toast(err.message); }
});
function upsertCard(c) {
  S.cards.set(c.id, c);
  const existing = chat.querySelectorAll(`.card[data-id="${CSS.escape(c.id)}"]`); // a repeated question is shown twice
  existing.forEach((d) => fillCard(d, c));
  if (!existing.length && c.source !== 'chat') add(cardEl(c)); // chat cards are placed by their message
}

function startPending() {
  const d = add(el('msg agent', '<div class="text"></div><div class="trace"><span class="run">Myślę…</span></div>'));
  pending = { el: d, text: '' };
  setBusy(true);
}
function setBusy(b) {
  S.busy = b;
  $('send').disabled = b;
  $('stop').hidden = !b;
  $('hint').textContent = b ? 'Agent odpowiada…' : 'Enter wysyła, Shift+Enter nowa linia';
}

async function sendChat(text, auto = false) {
  text = String(text || '').trim();
  if (!text || S.busy) return;
  show('chat');
  try {
    await api('/api/chat', { text, auto, scope: S.conv });
  } catch (e) { toast(e.message); }
}
$('form').addEventListener('submit', (e) => {
  e.preventDefault();
  const v = $('msg').value;
  if (!v.trim() || S.busy) return;
  $('msg').value = '';
  sendChat(v);
});
$('msg').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('form').requestSubmit(); }
});
$('stop').addEventListener('click', () => api('/api/chat/stop', { scope: S.conv }).catch((e) => toast(e.message)));

// ---------- transcript ----------
function lineEl(t, text, partial) {
  const d = document.createElement('div');
  d.className = `line${partial ? ' partial' : ''}`;
  d.innerHTML = `<time>${esc(t)}</time><span>${esc(text)}</span>`;
  return d;
}
function addSpans(spans) {
  for (const box of [$('lines'), $('linesPhone')]) {
    box.querySelector('.empty')?.remove();
    const partial = box.querySelector('.line.partial');
    for (const s of spans) box.insertBefore(lineEl(mmss(s.t0), s.text, false), partial);
    box.scrollTop = box.scrollHeight;
  }
}
function showPartial(text) {
  for (const box of [$('lines'), $('linesPhone')]) {
    let p = box.querySelector('.line.partial');
    if (!text) { p?.remove(); continue; }
    if (!p) { p = lineEl('…', '', true); box.appendChild(p); }
    p.querySelector('span').textContent = text;
    box.scrollTop = box.scrollHeight;
  }
}
function emptyTranscript() {
  for (const box of [$('lines'), $('linesPhone')]) box.innerHTML = '<p class="empty">Zaznacz zgodę rozmówców i kliknij „nagrywaj”. Tekst pojawi się tutaj na bieżąco.</p>';
}
const STT_LABEL = { connecting: 'łączę…', reconnecting: 'łączę ponownie…', live: 'na żywo', failed: 'transkrypcja niedostępna', stopped: 'zatrzymana' };
function sttState(s) {
  const el2 = $('sttStatus');
  el2.textContent = STT_LABEL[s.status] || s.status;
  el2.className = s.status === 'live' ? 'live-on' : s.status === 'failed' ? 'bad' : '';
  el2.title = s.error || '';
  if (s.status === 'failed' && s.error) toast(`Transkrypcja: ${s.error}`, 8000);
}

// ---------- recording ----------
let local = null; // { stamp, stream, mr, stt, t0, chain, clock }
function setLive(hidden) {
  document.body.classList.toggle('live-hidden', hidden);
  store.set('fde-live-hidden', hidden);
}
// The map takes the transcript's place while nothing is being recorded.
function syncLive() {
  document.body.classList.toggle('live-hidden', store.get('fde-live-hidden', false) || (current() === 'map' && !local && !S.recording));
}
syncLive();
$('liveHide').addEventListener('click', () => setLive(true));
$('liveShow').addEventListener('click', () => setLive(false));
$('audioMode').value = store.get('fde-audio-mode', 'mic');
$('audioMode').addEventListener('change', () => store.set('fde-audio-mode', $('audioMode').value));
function setRecUi() {
  const on = !!local;
  if (on) syncLive();
  $('liveShow').classList.toggle('rec', !!local || !!S.recording);
  const elsewhere = !local && !!S.recording;
  $('rec').classList.toggle('off', !on);
  $('rec').setAttribute('aria-pressed', String(on));
  $('recLabel').textContent = on ? 'stop' : elsewhere ? 'nagrywa inne okno' : 'nagrywaj';
  $('rec').disabled = !on && !elsewhere && !$('consent').checked;
  $('consent').disabled = on;
  $('audioMode').disabled = on;
  $('consentBox').classList.toggle('locked', on);
  if (S.stage) renderStage(S.stage);
}
$('consent').addEventListener('change', setRecUi);
$('rec').addEventListener('click', () => {
  if (local) return stopRec();
  if (S.recording) {
    if (confirm('Nagrywanie trwa w innym oknie albo zostało przerwane. Zakończyć je?')) api('/api/recording/stop', { stamp: S.recording.stamp }).catch((e) => toast(e.message));
    return;
  }
  startRec();
});

async function captureAudioStream(mode) {
  const rawTracks = [];
  let mixCtx = null;
  // Disable browser AEC in call/mic-raw modes so macOS/Chrome does not duck the microphone or switch Bluetooth to HFP.
  const micConstraints = mode === 'mic'
    ? { echoCancellation: true, noiseSuppression: true, channelCount: 1 }
    : { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
  const micStream = await navigator.mediaDevices.getUserMedia({ audio: micConstraints });
  rawTracks.push(...micStream.getTracks());
  if (mode !== 'call') return { stream: micStream, rawTracks, mixCtx };
  let sysStream = null;
  try {
    sysStream = await navigator.mediaDevices.getDisplayMedia({
      video: { width: 1, height: 1, frameRate: 1 },
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
  } catch (e) {
    toast('Nie udostępniono dźwięku z komputera — nagrywam sam mikrofon.', 5000);
    return { stream: micStream, rawTracks, mixCtx };
  }
  // Video track is only needed so Chrome offers audio sharing; stop it immediately.
  sysStream.getVideoTracks().forEach((t) => t.stop());
  const sysAudio = sysStream.getAudioTracks();
  if (!sysAudio.length) {
    toast('Brak ścieżki audio z karty/ekranu (zaznacz „Udostępnij dźwięk”) — nagrywam sam mikrofon.', 6000);
    return { stream: micStream, rawTracks, mixCtx };
  }
  rawTracks.push(...sysAudio);
  mixCtx = new AudioContext();
  if (mixCtx.state === 'suspended') await mixCtx.resume().catch(() => {});
  const dest = mixCtx.createMediaStreamDestination();
  const micSrc = mixCtx.createMediaStreamSource(micStream);
  const sysSrc = mixCtx.createMediaStreamSource(new MediaStream(sysAudio));
  const micGain = mixCtx.createGain(); micGain.gain.value = 1.0;
  const sysGain = mixCtx.createGain(); sysGain.gain.value = 1.0;
  micSrc.connect(micGain).connect(dest);
  sysSrc.connect(sysGain).connect(dest);
  return { stream: dest.stream, rawTracks, mixCtx };
}

async function startRec() {
  if (!$('consent').checked) { toast('Najpierw zaznacz zgodę rozmówców na nagranie.'); return; }
  $('rec').disabled = true;
  const mode = $('audioMode').value || 'mic';
  let captured;
  try {
    captured = await captureAudioStream(mode);
  } catch (e) {
    toast(`Brak dostępu do mikrofonu: ${e.message}`);
    setRecUi();
    return;
  }
  const { stream, rawTracks, mixCtx } = captured;
  const curConv = activeConvObj();
  const who = S.conv !== 'main' ? curConv.title : (curConv.description || '');
  let rec;
  try {
    rec = await api('/api/recording/start', { consent: true, who });
  } catch (e) {
    rawTracks.forEach((t) => t.stop());
    if (mixCtx) mixCtx.close().catch(() => {});
    toast(e.message);
    setRecUi();
    return;
  }
  const t0 = performance.now();
  const L = { stamp: rec.stamp, stream, rawTracks, mixCtx, t0, chain: Promise.resolve(), spanChain: Promise.resolve(), lastAnalysis: Date.now() };
  local = L;
  S.recording = rec;
  if (S.transcriptStamp !== rec.stamp) { S.transcriptStamp = rec.stamp; for (const box of [$('lines'), $('linesPhone')]) box.innerHTML = ''; }
  const mime = ['audio/webm;codecs=opus', 'audio/webm'].find((m) => window.MediaRecorder && MediaRecorder.isTypeSupported(m));
  if (mime) {
    L.mr = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 64000 });
    L.mr.ondataavailable = (e) => {
      if (!e.data.size) return;
      L.chain = L.chain.then(() => fetch(`/api/recording/audio?stamp=${encodeURIComponent(L.stamp)}`, {
        method: 'POST', headers: { 'X-FDE-Token': TOKEN, 'Content-Type': 'application/octet-stream' }, body: e.data,
      })).catch((err) => toast(`Zapis audio: ${err.message}`));
    };
    L.mr.start(5000);
  } else {
    toast('Ta przeglądarka nie zapisze pliku audio (brak audio/webm). Transkrypcja działa dalej.');
  }
  L.stt = startStt({
    stream, clock: () => performance.now() - t0,
    token: () => api('/api/stt-token', {}).then((d) => d.token),
    onSpan: (s) => { L.spanChain = L.spanChain.then(() => api('/api/recording/transcript', { stamp: L.stamp, spans: [s] })).catch((e) => toast(`Zapis transkryptu: ${e.message}`)); },
    onPartial: showPartial,
    onState: sttState,
  });
  L.clock = setInterval(() => { $('clock').textContent = mmss(performance.now() - t0).padStart(8, '00:'); }, 500);
  setRecUi();
}

async function stopRec() {
  const L = local;
  if (!L) return;
  $('rec').disabled = true;
  $('recLabel').textContent = 'kończę…';
  try { await L.stt.stop(); } catch { /* closed */ }
  if (L.mr && L.mr.state !== 'inactive') {
    await new Promise((resolve) => { L.mr.addEventListener('stop', resolve, { once: true }); L.mr.stop(); });
  }
  await L.chain;
  await L.spanChain;
  (L.rawTracks || L.stream.getTracks()).forEach((t) => t.stop());
  if (L.mixCtx) await L.mixCtx.close().catch(() => {});
  clearInterval(L.clock);
  local = null;
  try { await api('/api/recording/stop', { stamp: L.stamp }); } catch (e) { toast(e.message); }
  showPartial('');
  toast(`Nagranie zapisane: raw/${L.stamp}.webm, transkrypt raw/live/${L.stamp}.md`, 6000);
  setRecUi();
}
window.addEventListener('beforeunload', (e) => { if (local) { e.preventDefault(); e.returnValue = ''; } });

// ---------- analysis ----------
$('auto').checked = store.get('fde-auto', true);
$('interval').value = String(store.get('fde-interval', 3));
$('auto').addEventListener('change', () => {
  store.set('fde-auto', $('auto').checked);
  add(el('sys', $('auto').checked ? 'analiza na żywo włączona' : 'analiza na żywo wyłączona · transkrypcja leci dalej'));
});
$('interval').addEventListener('change', () => store.set('fde-interval', Number($('interval').value)));
async function analyse(auto) {
  if ($('analyze').disabled) return;
  $('analyze').disabled = true;
  $('analyze').textContent = 'Analizuję…';
  if (local) local.lastAnalysis = Date.now();
  try {
    const r = await api('/api/analyze', { auto });
    if (!auto || (r.cards && r.cards.length)) toast(r.message || 'Analiza gotowa.');
    if (!auto && r.cards && r.cards.length) show('chat');
  } catch (e) { toast(`Analiza: ${e.message}`); }
  $('analyze').disabled = false;
  $('analyze').textContent = 'Analizuj teraz';
}
$('analyze').addEventListener('click', () => analyse(false));
setInterval(() => {
  if (!local || !$('auto').checked) return;
  if (Date.now() - local.lastAnalysis >= Number($('interval').value) * 60000) analyse(true);
}, 10000);

// ---------- setup check (tools/doctor.py) ----------
function renderSetup(all) {
  const list = all.filter((r) => r.level === 'error'); // minor notes stay in the terminal (tools/doctor.py)
  const box = $('setup');
  box.replaceChildren();
  box.hidden = !list.length;
  if (!list.length) return;
  const h = document.createElement('strong');
  h.textContent = 'Zanim zaczniesz, popraw instalację:';
  box.appendChild(h);
  const ul = document.createElement('ul');
  for (const r of list) {
    const li = document.createElement('li');
    li.className = r.level;
    const b = document.createElement('b'); b.textContent = r.label;
    li.append(b, document.createTextNode(` — ${r.fix}`));
    ul.appendChild(li);
  }
  box.appendChild(ul);
}

// ---------- load + events ----------
async function load() {
  const st = await fetch('/api/state').then((r) => r.json());
  $('client').textContent = st.client;
  document.title = `FDE na żywo · ${st.client}`;
  S.recording = st.recording;
  renderStage(st.stage);
  renderSetup(st.setup || []);
  S.conversations = st.conversations || [{ id: 'main', title: 'Rozmowa główna', description: '' }];
  renderConversations();
  renderAgentBackends(st.agent_backend, st.agent_backends || []);
  S.cards = new Map(st.cards.map((c) => [c.id, c]));
  if (S.conv !== 'main') {
    await switchConversation(S.conv);
  } else {
    renderMainChat(st.chat || [], st.busy);
  }
  S.transcriptStamp = st.transcript.stamp;
  if (st.transcript.spans.length) { for (const box of [$('lines'), $('linesPhone')]) box.innerHTML = ''; addSpans(st.transcript.spans); } else emptyTranscript();
  if (!st.stt) { $('sttStatus').textContent = 'brak klucza ElevenLabs'; $('sttStatus').className = 'bad'; }
  if (!st.claude && !st.agy) toast('Nie znaleziono polecenia claude ani agy: czat i analiza nie zadziałają.', 8000);
  st.tabs.forEach((t) => S.seenTabs.add(`${t.name}:${t.mtime}`));
  renderTabs(st.tabs, false);
  if ($('mapFrame').src !== 'about:blank' || st.map) reloadMap();
  for (const sc of st.busy_scopes || []) if (!isChatScope(sc)) sideFor(sc)?.start();
  setRecUi();
  if (document.fonts) document.fonts.ready.then(scrollChat);
  requestAnimationFrame(scrollChat);
  return st;
}

function connect() {
  const es = new EventSource('/api/events');
  let broken = false;
  let first = true;
  es.addEventListener('open', () => {
    if (first) {
      first = false;
      load().then((st) => {
        // stage start: the chat opens with the interview from guidelines/start.md (once a day)
        if (st.stage.stage === 'start' && S.conv === 'main' && !st.chat.length && !st.busy && (st.claude || st.agy)) sendChat('zaczynamy', true);
      }).catch((e) => toast(`Nie udało się wczytać stanu: ${e.message}`, 10000));
    } else if (broken) { broken = false; load().catch(() => {}); }
  });
  es.addEventListener('error', () => { broken = true; });
  const on = (name, fn) => es.addEventListener(name, (e) => fn(JSON.parse(e.data)));
  const routed = (fn) => (d) => {
    const sc = d.scope || 'main';
    if (!isChatScope(sc)) { const c = sideFor(sc); if (c) fn.side(c, d); return; }
    if (sc !== S.conv) return;
    fn.main(d);
  };
  on('chat_user', routed({ side: (c, m) => c.onUser(m), main: (m) => { userMsg(m); startPending(); } }));
  on('chat_delta', routed({ side: (c, d) => c.onDelta(d), main: (d) => {
    if (!pending) startPending();
    pending.text += d.text;
    pending.el.querySelector('.text').innerHTML = md(visibleText(pending.text));
    scrollChat();
  } }));
  on('chat_tool', routed({ side: (c, t) => c.onTool(t), main: (t) => {
    if (!pending) startPending();
    const tr = pending.el.querySelector('.trace');
    tr.querySelector('.run')?.classList.remove('run');
    const line = document.createElement('span');
    line.className = 'run';
    line.textContent = `${t.name}${t.detail ? ` · ${t.detail}` : ''}`;
    tr.appendChild(line);
    while (tr.children.length > 4) tr.firstChild.remove();
    scrollChat();
  } }));
  on('chat_done', routed({ side: (c, m) => c.onDone(m), main: (m) => {
    if (pending) {
      pending.el.remove();
      pending = null;
    }
    agentMsg(m);
    setBusy(false);
  } }));
  on('card', upsertCard);
  on('conversations', (list) => { S.conversations = list || []; renderConversations(); });
  on('agent', (a) => renderAgentBackends(a.backend, a.available));
  on('tabs', (tabs) => renderTabs(tabs, true));
  on('map', () => reloadMap());
  on('stage', renderStage);
  on('setup', renderSetup);
  on('transcript', (d) => {
    if (d.stamp !== S.transcriptStamp) { S.transcriptStamp = d.stamp; for (const box of [$('lines'), $('linesPhone')]) box.innerHTML = ''; }
    addSpans(d.spans);
  });
  on('recording', (r) => { S.recording = r; setRecUi(); });
  on('analysis', (a) => { if (!a.running) { $('analyze').disabled = false; $('analyze').textContent = 'Analizuj teraz'; } });
}

connect();
