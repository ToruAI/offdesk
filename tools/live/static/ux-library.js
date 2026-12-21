// Client sources: which materials a thread uses (right panel and the tags over the message), and the whole library
// on a full screen. Data: /api/library/ (tools/live/library.py). A switch changes the screen at once; the server
// answers later, and only a refusal turns it back. Nothing here waits for an animation to finish its work.
import * as app from './app.js';
import { openMeeting, toDecide, isOpen, recordingTitle, shortName, lines, put, day } from './analysis.js';
import { BASE } from './storage.js';

const { $, esc, toast, T, S } = app;
const MAX_FILE = 50_000_000, ROWS = 60;
const fold = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ł/gi, 'l').toLowerCase();
const reduced = matchMedia('(prefers-reduced-motion: reduce)'), narrow = matchMedia('(max-width: 820px)');
const animate = (el, frames, duration) => (reduced.matches || !el ? Promise.resolve() : el.animate(frames, { duration, easing: 'cubic-bezier(.2,.8,.2,1)' }).finished.catch(() => {}));

// ---------- data ----------
const D = { ready: false, error: '', items: [], folder: 0, favourites: [], threads: {}, groups: null };
const bodies = new Map(); // ref -> what GET item answered
let sending = 0, queue = Promise.resolve();
const find = (ref) => D.items.find((i) => i.ref === ref) || D.groups?.flatMap((g) => g.items).find((i) => i.ref === ref);
const attached = (scope = S.conv) => D.threads[scope] || [];
app.hooks.sources = (scope) => (D.ready ? [...attached(scope)] : undefined);

function take(d) {
  if (d.items) { Object.assign(D, { items: d.items, folder: d.folder, ready: true, error: '' }); if (!d.folder) D.groups = []; }
  if (sending) return; // the switches on the screen are newer than this answer
  const before = JSON.stringify(attached());
  Object.assign(D, { favourites: d.favourites, threads: d.threads });
  if (before !== JSON.stringify(attached())) arrange();
}
async function get(path) {
  const r = await fetch(`/api/library/${path}`, { cache: 'no-store' }), d = await r.json();
  if (!r.ok) throw new Error(T().errors[d.code] || d.error);
  return d;
}
let loading = null, again = false;
function load() {
  if (loading) { again = true; return loading; }
  loading = (async () => {
    do {
      again = false;
      try {
        const known = new Set(D.items.map((i) => i.ref)), d = await get('list');
        take(d);
        if (d.items.length !== known.size || d.items.some((i) => !known.has(i.ref))) arrange();
        if (D.groups && lib.open && folderOpen) D.groups = (await get('folder')).groups;
      } catch (e) { D.error = e.message || T().loadFail; }
    } while (again);
    loading = null;
    draw();
  })();
  return loading;
}
/** Change the screen now, tell the server in order, and read everything again if it refused. */
function change(path, body, apply) {
  apply(); draw();
  sending += 1;
  queue = queue.then(() => app.api(`/api/library/${path}`, body)).then((d) => { sending -= 1; take(d); }, (e) => { sending -= 1; toast(e.message, 6000); return load(); }).then(draw);
  return queue;
}
function attach(ref, on, scope = S.conv) {
  return change('attach', { scope, ref, on }, () => {
    const was = attached(scope), folderItem = !D.items.some((i) => i.ref === ref) && find(ref);
    if (folderItem) D.items = [folderItem, ...D.items]; // chosen: from now on it is a material, not just a file that lies there
    D.threads = { ...D.threads, [scope]: on ? [...was.filter((r) => r !== ref), ref] : was.filter((r) => r !== ref) };
  });
}
function favourite(ref, on) {
  return change('favourite', { ref, on }, () => {
    const folderItem = !D.items.some((i) => i.ref === ref) && find(ref);
    if (folderItem) D.items = [folderItem, ...D.items];
    D.favourites = on ? [...D.favourites, ref] : D.favourites.filter((r) => r !== ref);
  });
}

// ---------- words ----------
export const titleOf = (i) => (i.title ? shortName(i.title) : recordingTitle(i));
const live = (i) => !!S.recording && i.ref === `rec:${S.recording.stamp}`;
const size = (n) => (n ? (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`) : '');
function about(i, where = true) {
  const t = T(), state = i.kind === 'meeting' ? (live(i) ? t.recordingNow : t.meetingState[i.status || 'saved']) : '';
  return [day(i.date), i.time, i.kind === 'meeting' ? state : t.libKinds[i.kind], where && i.origin !== 'recording' ? t.origins[i.origin] : ''].filter(Boolean).join(' · ');
}
const ICONS = { meeting: 'M3 6h12v12H3z M15 10l6-3v10l-6-3', note: 'M5 3h14v14l-4 4H5z M9 9h6 M9 13h5 M15 21v-4h4', document: 'M5 3h9l5 5v13H5z M14 3v6h5 M9 14h6 M9 17h4', link: 'M10 14l4-4 M7 12l-2 2a4 4 0 0 0 6 6l3-3 M17 12l2-2a4 4 0 0 0-6-6l-3 3' };
const icon = (i) => `<span class="ux-ico k-${i.kind}" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${ICONS[i.kind]}"/></svg></span>`;
const thread = () => app.displayConvTitle(S.conversations.find((c) => c.id === S.conv) || { id: S.conv, title: '' });
const knob = (i, on) => `<input type="checkbox" class="knob" data-knob="${esc(i.ref)}"${on ? ' checked' : ''} aria-label="${esc(`${T().attachTo}: ${titleOf(i)}`)}">`;

// ---------- preview, the same in the panel and in the library ----------
async function bodyOf(ref) {
  if (bodies.has(ref)) return bodies.get(ref);
  const d = await get(`item?ref=${encodeURIComponent(ref)}`);
  bodies.set(ref, d);
  return d;
}
const fileUrl = (ref) => `${BASE}/api/library/file?ref=${encodeURIComponent(ref)}`;
function bodyHtml(d) {
  const t = T(), i = d.item, url = fileUrl(i.ref);
  if (i.kind === 'link') return `<p class="ux-url">${esc(i.url)}</p><p><a class="btn small" href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">${t.openPage}</a></p><p class="muted">${t.linkNote}</p>`;
  if (d.image) return `<a href="${url}" target="_blank" rel="noopener"><img class="ux-img" src="${url}" alt="${esc(titleOf(i))}"></a>`;
  const open = d.file && i.kind !== 'meeting' ? `<p><a class="btn small" href="${url}" target="_blank" rel="noopener">${d.pdf || /^\.(txt|md|csv)$/.test(i.ext || '') ? t.openFile : t.download}</a></p>` : '';
  if (d.pdf) return `${narrow.matches ? '' : `<iframe class="ux-pdf" src="${url}" title="${esc(titleOf(i))}"></iframe>`}${open}`;
  if (!d.text) return `<p class="muted">${i.kind === 'meeting' ? t.noText : `${t.noPreview} ${i.readable ? '' : t.unreadable}`}</p>${open}`;
  const text = i.kind === 'meeting'
    ? `<div class="ux-talk">${lines(d.text).map((l) => `<div class="ux-ln"><time>${esc(l.time || '')}</time><p>${l.who ? `<b>${esc(l.who)}</b> ` : ''}${esc(l.chars.join(''))}</p></div>`).join('')}</div>`
    : `<div class="ux-text">${esc(d.text)}</div>`;
  return `${text}${d.more ? `<p class="muted">${t.cut}</p>` : ''}${open}`;
}
/** Fill `slot` with the content of a material; a slow answer about another one is dropped. */
async function fillBody(slot, ref, still) {
  if (!bodies.has(ref)) slot.innerHTML = '<div class="ux-loading"></div>';
  try {
    const fresh = !bodies.has(ref), d = await bodyOf(ref);
    if (!still()) return;
    slot.innerHTML = bodyHtml(d);
    if (fresh) animate(slot, [{ opacity: 0.35 }, { opacity: 1 }], 200);
  } catch (e) { if (still()) slot.innerHTML = `<p class="an-note bad">${esc(e.message)}</p>`; }
}

// ---------- right panel: sources of the thread ----------
const P = { scope: null, groups: [], look: null, scroll: 0 };
/** Which row stands where. A switch never moves a row under the finger; a new material or another thread does. */
function arrange() {
  const on = attached(), rest = D.items.filter((i) => !on.includes(i.ref) && i.origin !== 'folder');
  const meetings = rest.filter((i) => i.kind === 'meeting').slice(0, 4);
  const added = (i) => i.added_at || i.date || '';
  const recent = rest.filter((i) => i.kind !== 'meeting').sort((a, b) => added(b).localeCompare(added(a))).slice(0, 4);
  P.scope = S.conv;
  P.groups = [['inThread', [...on].reverse()], ['moreMeetings', meetings.map((i) => i.ref)], ['recent', recent.map((i) => i.ref)]];
}
function row(ref) {
  const i = find(ref), t = T();
  if (!i) return '';
  const talk = i.kind === 'meeting';
  return `<div class="ux-src"><input type="checkbox" class="knob" data-knob="${esc(ref)}"${attached().includes(ref) ? ' checked' : ''} aria-label="${esc(`${t.attachTo}: ${titleOf(i)}`)}"><div><button type="button" class="ux-name" data-ux="look" data-a="${esc(ref)}">${esc(titleOf(i))}</button><small>${esc(about(i))}</small>${live(i) ? '' : `<span class="ux-links"><button type="button" class="an-lnk" data-ux="look" data-a="${esc(ref)}">${talk ? t.readTranscript : t.preview}</button>${talk ? `<button type="button" class="an-lnk" data-ux="analysis" data-a="${esc(ref)}">${t.openAnalysis}</button>` : ''}</span>`}</div></div>`;
}
function drawPanel() {
  const t = T(), pane = $('srcPane');
  if (P.scope !== S.conv) { arrange(); P.look = null; }
  const i = P.look && find(P.look);
  if (P.look && i) {
    const key = `${P.look}|${S.lang}|${attached().includes(P.look)}`;
    if (pane.dataset.look === key) return;
    const same = pane.dataset.look?.startsWith(`${P.look}|${S.lang}`), body = same && pane.querySelector('.ux-body');
    pane.dataset.look = key; pane.was = null;
    pane.innerHTML = `<div class="ux-look"><button type="button" class="an-lnk" data-ux="unlook">${t.backToSources}</button><h3>${esc(titleOf(i))}</h3><p class="muted">${esc(about(i))}</p><label class="ux-on">${knob(i, attached().includes(i.ref))} ${t.inThreadCol}</label>${i.kind === 'meeting' && !live(i) ? `<button type="button" class="btn small" data-ux="analysis" data-a="${esc(i.ref)}">${t.openAnalysis}</button>` : ''}${i.kind !== 'meeting' && toDecide(i.source_id) ? `<button type="button" class="btn small" data-ux="analysis" data-a="${esc(i.ref)}">${t.decide(toDecide(i.source_id))}</button>` : ''}<div class="ux-body"></div></div>`;
    if (body) pane.querySelector('.ux-body').replaceWith(body); else fillBody(pane.querySelector('.ux-body'), i.ref, () => P.look === i.ref);
    return;
  }
  delete pane.dataset.look;
  const list = D.ready
    ? P.groups.map(([name, refs], n) => { const rows = refs.map(row).join(''); return rows || !n ? `<p class="nav-h">${t[name]}</p>${rows || `<p class="ux-none">${t.none}</p>`}` : ''; }).join('')
    : D.error ? `<p class="an-note bad">${esc(D.error)}</p><button type="button" class="btn small" data-ux="reload">${t.retry}</button>` : '<div class="ux-loading"></div>';
  put(pane, `<div class="ux-srchead"><b>${esc(thread())}</b><button type="button" class="an-lnk" data-ux="library">${t.wholeLibrary}</button><button type="button" class="btn small" data-ux="add">${t.add}</button></div><div class="ux-list" data-sc="src">${list}</div>`);
  pane.querySelectorAll('[data-knob]').forEach((x) => { x.checked = attached().includes(x.dataset.knob); });
}
export function lookAt(ref) {
  if (isOpen() || (narrow.matches && !document.body.classList.contains('mobile-trans'))) { openLibrary(ref); return; }
  P.scroll = $('srcPane').querySelector('.ux-list')?.scrollTop || 0;
  P.look = ref;
  window.dispatchEvent(new CustomEvent('fde:side', { detail: 'src' }));
  drawPanel();
  $('srcPane').querySelector('[data-ux="unlook"]')?.focus({ preventScroll: true });
}

// ---------- tags over the message ----------
let comeBack = null; // the library item the FDE left for a thread
function drawTags() {
  const t = T(), box = $('tags'), x = box.scrollLeft;
  const html = `${comeBack ? `<button type="button" data-ux="comeBack">${t.backToSource}</button>` : ''}${[...attached()].reverse().map((ref) => { const i = find(ref); return i ? `<button type="button" data-ux="look" data-a="${esc(ref)}" title="${esc(titleOf(i))}">${esc(titleOf(i))}</button>` : ''; }).join('')}`;
  if (box.was !== html) { box.innerHTML = html; box.was = html; box.scrollLeft = x; }
}

// ---------- the library ----------
const el = (html) => { const x = document.createElement('template'); x.innerHTML = html.trim(); return x.content.firstElementChild; };
const lib = el('<dialog id="library" aria-labelledby="libTitle"></dialog>'), add = el('<dialog id="addition" aria-labelledby="addTitle"></dialog>');
document.body.append(lib, add);
let open = null, scope = 0, folderOpen = false, from = null, leaving = false, query = '', kindOf = '', shownLang = '';
const justOff = new Set(); // detached in the "in the thread" view: the row stays until the view changes, to switch it on again
const keepToast = () => { const top = add.open ? add : lib.open ? lib : document.body; if ($('toast').parentElement !== top) top.append($('toast')); }; // a dialog covers everything outside it

function frame() {
  const t = T();
  if (shownLang === S.lang) return;
  shownLang = S.lang;
  lib.innerHTML = `<header class="lib-head"><button type="button" class="lnk" id="backLib"></button><span class="lib-crumb"><span id="libClient"></span><i>/</i>${t.library}</span><button type="button" class="btn lib-rec" id="libRec" hidden></button><button type="button" class="btn primary" id="plus"><span>＋ ${t.addSource}</span></button></header>
    <div class="shelf"><div class="lib-row lib-title"><h1 id="libTitle">${t.library}</h1><div id="searchBox"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="M15 15L21 21"/></svg><input id="findSource" type="search" autocomplete="off" placeholder="${t.find}" aria-label="${t.findLabel}"><kbd>⌘ K</kbd></div></div>
    <div class="lib-row lib-controls"><div id="scope" class="glide" role="group">${[t.libAll, t.libThread, t.libFav].map((x, n) => `<button type="button" data-ux="scope" data-a="${n}">${x}</button>`).join('')}</div><select id="category" aria-label="${t.libKinds['']}">${Object.entries(t.libKinds).map(([k, n]) => `<option value="${k}">${n}</option>`).join('')}</select></div>
    <div class="book"><section class="lib-list"><div class="lib-row section-title"><b id="total"></b><span class="muted">${t.inThreadCol}</span></div><div id="rows"></div></section><section id="preview" tabindex="-1"></section></div></div>
    <footer class="lib-foot"><span id="linked" aria-live="polite"></span></footer><div id="ghost" hidden></div>`;
  add.innerHTML = `<form id="addForm" novalidate><div class="lib-row"><h2 id="addTitle">${t.addH}</h2><button type="button" class="lnk" data-ux="cancelAdd">${t.cancel}</button></div>
    <div class="glide" id="types" role="group">${t.addKinds.map((x, n) => `<button type="button" data-ux="kind" data-a="${n}">${x}</button>`).join('')}</div>
    <label id="upload"><input type="file" id="files" multiple><b id="dropText">${t.drop}</b><small>${t.dropNote}</small></label>
    <label id="titleBox">${t.sourceName}<input id="caption" maxlength="160" placeholder="${esc(t.sourceNamePh)}"></label>
    <label id="bodyBox">${t.noteText}<textarea id="bodyText" rows="6"></textarea></label>
    <label id="urlBox">${t.address}<input type="url" id="address" placeholder="https://…" autocomplete="off"><small>${t.addressNote}</small></label>
    <label class="ux-on"><input class="knob" id="attachNew" type="checkbox" checked> <span id="dest"></span></label><p class="an-note bad" id="addError" role="alert" hidden></p>
    <button class="btn primary" id="addSubmit"><span>${t.addGo}</span></button></form>`;
  $('findSource').value = query; $('category').value = kindOf;
}
/** The white pad under the chosen part of a switch runs to its place; each side at its own pace, so it stretches like a drop. */
function glide(box, n) {
  const b = box.children[n], old = box.querySelector('[aria-pressed="true"]'), forward = !old || old.offsetLeft <= b.offsetLeft;
  [...box.children].forEach((x, j) => x.setAttribute('aria-pressed', String(j === n)));
  for (const [k, v] of Object.entries({ x: `${b.offsetLeft}px`, r: `${box.clientWidth - b.offsetLeft - b.offsetWidth}px`, ld: forward ? '70ms' : '0ms', rd: forward ? '0ms' : '70ms' })) box.style.setProperty(`--${k}`, v);
}
export function openLibrary(ref = null, only = null) {
  if (lib.open) return;
  document.body.classList.remove('nav-open');
  from = { trigger: document.activeElement, place: app.chatPlace(), list: $('srcPane').querySelector('.ux-list')?.scrollTop || 0 };
  frame(); justOff.clear();
  if (only !== null) scope = only;
  open = ref || (open && find(open) ? open : null);
  lib.classList.toggle('detail', !!ref);
  lib.showModal(); keepToast();
  if (!bodies.size || D.error) load();
  drawLib(); drawPreview(true);
  animate(lib, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], 180);
  if (ref) $('preview').focus({ preventScroll: true }); else $('backLib').focus({ preventScroll: true });
}
async function closeLibrary(then = null) {
  if (!lib.open || leaving) return;
  leaving = true; stopHold(); endDrag();
  const was = from;
  if (document.visibilityState === 'visible') await Promise.race([animate(lib, [{ opacity: 1 }, { opacity: 0, transform: 'translateY(8px)' }], 120), new Promise((ok) => setTimeout(ok, 160))]);
  lib.close(); leaving = false; keepToast(); lib.classList.remove('detail');
  arrange(); draw();
  if (then) { then(); return; }
  app.toPlace(was.place);
  const list = $('srcPane').querySelector('.ux-list'); if (list) list.scrollTop = was.list;
  if (was.trigger?.isConnected) was.trigger.focus({ preventScroll: true }); else if (!narrow.matches) $('msg').focus({ preventScroll: true });
}
const listOnly = () => { lib.classList.remove('detail'); rowOf(open)?.querySelector('button')?.focus(); };
const back = () => { if (narrow.matches && lib.classList.contains('detail')) listOnly(); else closeLibrary(); };
const rowOf = (ref) => ref && [...lib.querySelectorAll('.bookrow')].find((x) => x.dataset.ref === ref);

const threadsOf = (ref) => Object.entries(D.threads).filter(([id, refs]) => refs.includes(ref) && S.conversations.some((c) => c.id === id)).map(([id]) => id);
const matches = (i) => (!kindOf || i.kind === kindOf) && (!query || fold([titleOf(i), i.file, i.url, i.date, T().libKinds[i.kind]].join(' ')).includes(fold(query)));
function visible() {
  const on = attached();
  return D.items.filter((i) => matches(i) && (scope === 0 || (scope === 1 ? on.includes(i.ref) || justOff.has(i.ref) : D.favourites.includes(i.ref))));
}
const bookrow = (i, where) => `<div class="bookrow" data-ref="${esc(i.ref)}">${icon(i)}<button type="button" data-ux="choose" data-a="${esc(i.ref)}"><b>${esc(titleOf(i))}</b><small>${esc(about(i, false))} · <span class="ux-n"></span>${where ? ` · ${esc(where)}` : ''}</small></button>${knob(i, false)}</div>`;
function drawLib() {
  if (!lib.open) return;
  const t = T(), ids = visible(), searching = !!query.trim();
  $('backLib').textContent = document.body.dataset.mode === 'analysis' ? t.backMeeting : app.current() === 'map' ? t.backMap : t.backThread(thread());
  $('libClient').textContent = $('client').textContent;
  glide($('scope'), scope);
  $('total').textContent = t.sourcesN(ids.length);
  let html = ids.map((i) => bookrow(i, i.origin === 'recording' ? '' : t.origins[i.origin])).join('');
  // files that merely lie in the client folder: one closed group, read and built only when it is opened or searched
  const files = scope === 0 && (!kindOf || kindOf === 'document') && D.folder;
  if (files) {
    const listed = new Set(D.items.map((i) => i.ref)), groups = (D.groups || []).map((g) => ({ ...g, items: g.items.filter((i) => !listed.has(i.ref) && matches(i)) })).filter((g) => g.items.length);
    const n = searching ? (D.groups ? groups.reduce((s, g) => s + g.items.length, 0) : 0) : D.folder, isOpened = folderOpen || (searching && n > 0);
    if (!searching || n || !D.groups) html += `<button type="button" class="lib-folder" data-ux="folder" aria-expanded="${isOpened}"><span class="chev" aria-hidden="true">›</span><span><b>${t.folderN(n)}</b><small>${t.folderHint}</small></span></button>`;
    if (isOpened && !D.groups) html += '<div class="ux-loading"></div>';
    if (isOpened) {
      let left = ROWS;
      for (const g of groups) {
        if (left <= 0) break;
        html += `<p class="nav-h lib-sub">${/^(raw|evidence)$/.test(g.folder) ? `${t.inRoot} ` : ''}${esc(g.folder)}/</p>${g.items.slice(0, left).map((i) => bookrow(i)).join('')}`;
        left -= g.items.length;
      }
      if (n > ROWS) html += `<p class="ux-none">${t.moreN(n - ROWS)}</p>`;
    }
  }
  if (!D.ready) html = D.error ? `<div class="ux-empty"><p class="an-note bad">${esc(D.error)}</p><button type="button" class="btn small" data-ux="reload">${t.retry}</button></div>` : '<div class="ux-loading"></div>';
  else if (!html) html = `<div class="ux-empty"><b>${t.emptyList}</b><button type="button" class="an-lnk" data-ux="showAll">${t.showAll}</button></div>`;
  const rows = $('rows');
  if (rows.was !== html) {
    const at = document.activeElement?.closest?.('.bookrow')?.dataset.ref, onKnob = document.activeElement?.matches?.('.knob'), y = rows.scrollTop;
    rows.innerHTML = html; rows.was = html; rows.scrollTop = y;
    if (at) rowOf(at)?.querySelector(onKnob ? '.knob' : 'button')?.focus({ preventScroll: true });
  }
  syncRows();
}
function syncRows() {
  const t = T(), on = attached();
  for (const x of lib.querySelectorAll('.bookrow')) {
    const ref = x.dataset.ref, off = scope === 1 && !on.includes(ref);
    x.classList.toggle('chosen', ref === open); x.classList.toggle('faded', off);
    x.querySelector('.knob').checked = on.includes(ref);
    x.querySelector('.ux-n').textContent = off ? t.detachedRow : t.threadsN(threadsOf(ref).length);
    x.querySelector('button').setAttribute('aria-current', String(ref === open));
  }
  $('linked').textContent = t.footer(thread(), on.length, D.items.length);
  const rec = $('libRec'); rec.hidden = !S.recording && !app.isLocalRecording();
  rec.innerHTML = `<i class="stop" aria-hidden="true"></i>${esc(t.recStop)} <span>${esc(app.isLocalRecording() ? $('clock').textContent : '')}</span>`;
  const b = $('libAttach'), i = open && find(open);
  if (b && i) {
    b.textContent = on.includes(open) ? t.detach : `＋ ${t.attachTo}`;
    $('libHeart').setAttribute('aria-pressed', String(D.favourites.includes(open)));
    const rel = threadsOf(open).map((id) => `<button type="button" class="ux-thread" data-ux="thread" data-a="${esc(id)}">${esc(app.displayConvTitle(S.conversations.find((c) => c.id === id)))} ›</button>`).join('') || `<small class="muted">${t.noThreads}</small>`;
    if ($('relations').was !== rel) { $('relations').innerHTML = rel; $('relations').was = rel; }
  }
}
const HEART = 'M12 21C9 18 2 14 2 8A5.5 5.5 0 0 1 12 5A5.5 5.5 0 0 1 22 8C22 14 15 18 12 21Z';
let drawn = '';
function drawPreview(fresh = false) {
  if (!lib.open) return;
  if (!open && !narrow.matches && D.ready) open = visible()[0]?.ref || null;
  const i = open && find(open), t = T(), box = $('preview'), key = `${open}|${S.lang}|${i?.status}|${i?.cited}|${!!i && live(i)}`;
  if (!fresh && key === drawn) { syncRows(); return; }
  stopHold(); drawn = key;
  if (!i) { box.innerHTML = ''; return; }
  box.scrollTop = 0;
  box.innerHTML = `<button type="button" class="lnk list-back" data-ux="list">${t.listBack}</button><div class="lib-row"><span class="muted">${esc([about(i), size(i.size)].filter(Boolean).join(' · '))}</span><button type="button" class="heart" id="libHeart" data-ux="heart" aria-label="${t.favourite}"><svg width="25" height="25" viewBox="0 0 24 24"><defs><clipPath id="inside"><path d="${HEART}"/></clipPath></defs><g clip-path="url(#inside)"><g class="liquid"><path class="wave" d="M-25 3q6-4 12 0t12 0t12 0t12 0t12 0t12 0v30h-72z" fill="currentColor"/></g></g><path d="${HEART}" fill="none" stroke="currentColor" stroke-width="1.7"/></svg></button></div>
    <h2>${esc(titleOf(i))}</h2><div class="ux-acts"><button type="button" class="btn small" id="libAttach" data-ux="attach"></button>${i.kind === 'meeting' && !live(i) ? `<button type="button" class="btn small" data-ux="analysis" data-a="${esc(i.ref)}">${t.openAnalysis}</button>` : ''}${i.kind !== 'meeting' && toDecide(i.source_id) ? `<button type="button" class="btn small" data-ux="analysis" data-a="${esc(i.ref)}">${t.decide(toDecide(i.source_id))}</button>` : ''}</div>
    ${i.file && i.origin === 'folder' ? `<p class="muted ux-path">${esc(i.file)}</p>` : ''}${i.kind === 'meeting' ? '' : '<div class="ux-body"></div>'}<h3>${t.relatedThreads}</h3><div id="relations"></div>${i.kind === 'meeting' ? `<h3>${t.fromTranscript}</h3><div class="ux-body"></div>` : ''}
    ${i.removable ? `<p><button type="button" class="btn small" id="hold">${t.hold}</button></p>` : i.origin === 'library' || i.cited ? `<p class="muted">${t.cited}</p>` : ''}`;
  fillBody(box.querySelector('.ux-body'), i.ref, () => open === i.ref && lib.open);
  syncRows();
  if (!fresh) animate(box, [{ opacity: 0.42 }, { opacity: 1 }], 110);
}
function choose(ref, detail = true) {
  open = ref; syncRows(); drawPreview();
  if (narrow.matches && detail) { lib.classList.add('detail'); $('preview').focus({ preventScroll: true }); animate($('preview'), [{ transform: 'translateX(32px)', opacity: 0.3 }, { transform: 'none', opacity: 1 }], 180); }
}
function toggle(ref) {
  const on = !attached().includes(ref);
  if (on) justOff.delete(ref); else justOff.add(ref);
  attach(ref, on);
  if (lib.open) animate($('linked'), [{ color: 'var(--primary)', transform: 'translateY(-2px)' }, { transform: 'none' }], 240);
  if (!on && lib.open && scope === 1) toast(T().detachedToast, 5000, T().undoLabel, () => { if (!attached().includes(ref)) toggle(ref); });
}
async function openFolder() {
  if (D.groups) return;
  try { D.groups = (await get('folder')).groups; } catch (e) { toast(e.message); folderOpen = false; }
  drawLib();
}

// ---------- press and hold to delete; a short click does nothing ----------
let holding = null;
function stopHold() { clearTimeout(holding); holding = null; $('hold')?.classList.remove('holding'); }
function startHold() {
  if (holding) return;
  const ref = open;
  $('hold').classList.add('holding');
  holding = setTimeout(async () => {
    stopHold();
    try {
      const d = await app.api('/api/library/remove', { ref });
      open = null; take(d); arrange(); lib.classList.remove('detail'); draw(); drawPreview(true);
      if (d.undo === false) { toast(T().removedRec, 6000); return; } // a recording: moved aside on disk, no undo here
      toast(T().removed, 9000, T().undoLabel, async () => {
        try { const b = await app.api('/api/library/restore', { ref }); open = ref; take(b); arrange(); draw(); drawPreview(true); } catch (e) { toast(e.message); }
      });
    } catch (e) { toast(e.message, 6000); load(); }
  }, 850);
}

// ---------- adding ----------
let adding = 0;
function kind(n) {
  adding = n; glide($('types'), n); $('addError').hidden = true;
  ['upload', 'titleBox', 'bodyBox', 'urlBox'].forEach((id, j) => {
    const on = [n === 0, n !== 0, n === 1, n === 2][j], x = $(id), was = x.hidden;
    x.hidden = !on; x.querySelector('input, textarea').disabled = !on;
    if (on && was) animate(x, [{ opacity: 0.3, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }], 160);
  });
}
let addScope = 'main';
export function openAdd(trigger = null) {
  if (add.open) return;
  frame(); addScope = S.conv;
  $('dest').textContent = T().attachNow(thread());
  add.showModal(); keepToast(); kind(adding);
  const r = (trigger || $('plus')).getBoundingClientRect(), a = add.getBoundingClientRect();
  add.style.transformOrigin = `${r.x + r.width / 2 - a.x}px ${r.y + r.height / 2 - a.y}px`;
  animate(add, [{ opacity: 0, transform: 'scale(.89)' }, { opacity: 1, transform: 'none' }], 210);
}
function closeAdd() { if ($('addSubmit').disabled) return; add.close(); keepToast(); } // what was written there waits for the next time
async function submitAdd() {
  const t = T(), b = $('addSubmit'), name = $('caption').value.trim(), text = $(adding === 1 ? 'bodyText' : 'address').value.trim(), files = [...$('files').files];
  const fail = (msg, field) => { $('addError').textContent = msg; $('addError').hidden = false; field?.focus(); };
  if (b.disabled) return;
  $('addError').hidden = true;
  if (adding === 0) {
    if (!files.length) { $('files').focus(); return; }
    const big = files.find((f) => f.size > MAX_FILE); if (big) { fail(t.tooBig(big.name)); return; }
  } else if (adding === 1 && !name) { $('caption').focus(); return; } else if (!text) { $(adding === 1 ? 'bodyText' : 'address').focus(); return; }
  const to = $('attachNew').checked ? addScope : undefined;
  b.disabled = true; b.classList.add('busy'); b.firstChild.textContent = t.adding;
  let last = null, already = false, left = files;
  try {
    if (adding === 0) for (const f of files) {
      last = await app.upload(`/api/library/files?name=${encodeURIComponent(f.name)}${to ? `&scope=${encodeURIComponent(to)}` : ''}`, f);
      already = !!last.already; left = left.slice(1);
    } else last = await app.api(`/api/library/${adding === 1 ? 'notes' : 'links'}`, adding === 1 ? { title: name, text, scope: to } : { title: name, url: text, scope: to });
    $('addForm').reset(); $('dropText').textContent = t.drop;
  } catch (e) {
    if (adding === 0 && left.length) { const rest = new DataTransfer(); left.forEach((f) => rest.items.add(f)); $('files').files = rest.files; $('dropText').textContent = left.map((f) => f.name).join(', '); }
    fail(e.message);
  }
  b.disabled = false; b.classList.remove('busy'); b.firstChild.textContent = t.addGo;
  if (!last) return;
  open = last.ref; take(last); arrange();
  if ($('addError').hidden) { add.close(); keepToast(); }
  if (lib.open) { scope = 0; query = ''; kindOf = ''; $('findSource').value = ''; $('category').value = ''; $('rows').scrollTop = 0; }
  draw(); drawPreview(true);
  animate(rowOf(open), [{ background: 'var(--ok-bg)' }, { background: 'var(--accent-bg)' }], 640);
  if ($('addError').hidden) toast(already ? t.already : to ? t.addedBoth : t.added, 4500);
}

// ---------- events ----------
const A = {
  library: (a, x) => openLibrary(null, x.closest('#form') ? 0 : null), look: lookAt, reload: () => { D.error = ''; draw(); load(); },
  unlook: () => { P.look = null; drawPanel(); const l = $('srcPane').querySelector('.ux-list'); if (l) l.scrollTop = P.scroll; },
  analysis: (ref) => { const i = find(ref), go = () => openMeeting(i); if (lib.open) closeLibrary(go); else go(); },
  add: (a, x) => openAdd(x.id === 'plusAttach' ? $('attachBtn') : x), // from the + by the message box: the same dialog, focus goes back to the + comeBack: () => { const ref = comeBack; comeBack = null; openLibrary(ref); drawTags(); },
  scope: (n) => { scope = Number(n); justOff.clear(); drawLib(); }, choose, list: listOnly,
  folder: () => { folderOpen = !folderOpen; drawLib(); if (folderOpen) openFolder().then(() => lib.querySelector('.lib-folder')?.scrollIntoView({ block: 'start', behavior: reduced.matches ? 'auto' : 'smooth' })); },
  showAll: () => { scope = 0; query = ''; kindOf = ''; $('findSource').value = ''; $('category').value = ''; drawLib(); },
  attach: () => toggle(open), heart: () => favourite(open, !D.favourites.includes(open)),
  thread: (id) => { const ref = open; closeLibrary(() => { comeBack = ref; app.leaveMeeting(); app.show('chat'); app.switchConversation(id); }); },
  kind: (n) => kind(Number(n)), cancelAdd: closeAdd,
};
document.addEventListener('click', (e) => { const x = e.target.closest('[data-ux]'); if (x && !x.disabled) A[x.dataset.ux](x.dataset.a, x); });
document.addEventListener('change', (e) => {
  if (e.target.dataset.knob) toggle(e.target.dataset.knob);
  else if (e.target.id === 'category') { kindOf = e.target.value; drawLib(); }
  else if (e.target.id === 'files') $('dropText').textContent = [...e.target.files].map((f) => f.name).join(', ') || T().drop;
});
$('openLibrary').addEventListener('click', () => openLibrary());
lib.addEventListener('click', (e) => { if (e.target.closest('#backLib')) closeLibrary(); else if (e.target.closest('#plus')) openAdd(); else if (e.target.closest('#libRec')) { $('rec').click(); syncRows(); } });
lib.addEventListener('cancel', (e) => { if (e.target !== lib) return; e.preventDefault(); back(); });
add.addEventListener('cancel', (e) => { if (e.target !== add) return; e.preventDefault(); closeAdd(); });
add.addEventListener('submit', (e) => { e.preventDefault(); submitAdd(); });
for (const d of [lib, add]) d.addEventListener('keydown', (e) => { if (e.key === 'Escape') e.stopPropagation(); }); // the page under the dialog has its own Esc
let waitQuery;
lib.addEventListener('input', (e) => {
  if (e.target.id !== 'findSource') return;
  query = e.target.value; drawLib();
  clearTimeout(waitQuery); if (query.trim() && D.folder && !D.groups) waitQuery = setTimeout(openFolder, 200);
});
lib.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); if (!narrow.matches || !lib.classList.contains('detail')) $('findSource').focus(); return; }
  if (['ArrowUp', 'ArrowDown'].includes(e.key) && e.target.closest('#rows, #findSource') && !e.target.matches('.knob')) {
    const rows = [...lib.querySelectorAll('.bookrow')]; if (!rows.length) return;
    e.preventDefault();
    const x = rows[Math.max(0, Math.min(rows.length - 1, rows.indexOf(e.target.closest('.bookrow')) + (e.key === 'ArrowDown' ? 1 : -1)))];
    x.querySelector('button').focus(); choose(x.dataset.ref, false);
  }
  if (e.target.id === 'hold' && [' ', 'Enter'].includes(e.key)) { e.preventDefault(); if (!e.repeat) startHold(); }
});
lib.addEventListener('keyup', (e) => { if (e.target.id === 'hold') stopHold(); });
lib.addEventListener('focusout', (e) => { if (e.target.id === 'hold') stopHold(); });

// the mouse: hold to delete, drag a row onto the thread at the bottom, the button that leans towards the pointer
const ghost = () => $('ghost');
let drag = null;
function endDrag() { drag = null; if (ghost()) { ghost().hidden = true; $('linked').classList.remove('target'); } }
lib.addEventListener('pointerdown', (e) => {
  if (e.button) return;
  if (e.target.id === 'hold') { startHold(); return; }
  const x = e.target.closest('.bookrow');
  if (x && e.pointerType === 'mouse' && !e.target.matches('.knob')) drag = { ref: x.dataset.ref, x: e.clientX, y: e.clientY, t: e.timeStamp, moving: false };
});
lib.addEventListener('pointermove', (e) => {
  const plus = e.target.closest?.('#plus');
  if (plus && e.pointerType === 'mouse' && !reduced.matches) { const b = plus.getBoundingClientRect(), x = (e.clientX - b.x - b.width / 2) * 0.07, y = (e.clientY - b.y - b.height / 2) * 0.13; plus.style.translate = `${x}px ${y}px`; plus.firstChild.style.translate = `${x * 0.6}px ${y * 0.6}px`; }
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.moving && Math.hypot(dx, dy) < 7) return;
  drag.moving = true; ghost().hidden = false; ghost().textContent = titleOf(find(drag.ref));
  const tilt = reduced.matches ? 0 : Math.max(-11, Math.min(11, dx * 5 / Math.max(1, e.timeStamp - drag.t)));
  ghost().style.transform = `translate(${e.clientX + 8}px, ${e.clientY - 18}px) rotate(${tilt}deg)`;
  Object.assign(drag, { x: e.clientX, y: e.clientY, t: e.timeStamp });
  $('linked').classList.add('target');
});
lib.addEventListener('pointerout', (e) => { const plus = e.target.closest?.('#plus'); if (plus && !plus.contains(e.relatedTarget)) { plus.style.translate = ''; plus.firstChild.style.translate = ''; } if (e.target.id === 'hold') stopHold(); });
lib.addEventListener('pointerup', (e) => {
  stopHold();
  if (drag?.moving) {
    if (e.target.closest('.lib-foot') && !attached().includes(drag.ref)) toggle(drag.ref);
    lib.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopPropagation(); }, { capture: true, once: true, signal: AbortSignal.timeout(80) });
  }
  endDrag();
});
lib.addEventListener('pointercancel', () => { stopHold(); endDrag(); });
window.addEventListener('blur', () => { stopHold(); endDrag(); });
window.addEventListener('resize', () => { if (lib.open) glide($('scope'), scope); if (add.open) glide($('types'), adding); });
setInterval(() => { if (lib.open && app.isLocalRecording()) $('libRec').querySelector('span').textContent = $('clock').textContent; }, 500);

function draw() { drawPanel(); drawTags(); drawLib(); if (lib.open) drawPreview(); }
export const redraw = () => { if (lib.open || add.open) { frame(); if (add.open) kind(adding); } draw(); };
export const library = D;

window.addEventListener('fde:thread', () => { if (comeBack && !find(comeBack)) comeBack = null; draw(); });
window.addEventListener('fde:rec', () => draw());
window.addEventListener('fde:meetings', () => { bodies.forEach((d, ref) => { if (d.item.kind === 'meeting') bodies.delete(ref); }); load(); });
$('form').addEventListener('submit', () => { comeBack = null; drawTags(); });
window.addEventListener('fde:stream', (e) => listen(e.detail));
function listen(es) {
  if (!es) return;
  let soon;
  const later = () => { clearTimeout(soon); soon = setTimeout(load, 120); };
  es.addEventListener('library', (e) => { if (JSON.parse(e.data || '{}').what !== 'threads' || !sending) later(); });
  es.addEventListener('conversations', () => setTimeout(draw)); // renamed or deleted threads
  es.addEventListener('open', later);
}
listen(app.activeEs);
load();
