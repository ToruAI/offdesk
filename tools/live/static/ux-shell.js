// The page around a thread: the bar over the middle column (where am I, the recording), the two tabs of the right panel,
// the theme, the end of a recording and what the quick search finds. Everything here only shows state kept elsewhere.
import * as app from './app.js';
import { openMeeting, openRecorded, openWaiting, isOpen, backTo, meetings } from './analysis.js';
import { library, openLibrary, redraw, titleOf } from './ux-library.js';
import { screen } from './storage.js';

const { $, T, S, store, toast } = app;

// ---------- theme ----------
const system = matchMedia('(prefers-color-scheme: dark)');
const dark = () => (document.documentElement.dataset.theme || (system.matches ? 'dark' : 'light')) === 'dark';
function setTheme(theme) {
  if (theme) document.documentElement.dataset.theme = theme; else delete document.documentElement.dataset.theme;
  try { if (theme) localStorage.setItem('fde-theme', theme); else localStorage.removeItem('fde-theme'); } catch { /* private mode */ }
  for (const id of ['mapFrame', 'anMapFrame']) $(id)?.contentWindow?.postMessage({ fde: 'theme', theme: theme || '' }, '*');
  bar();
}
$('themeBtn').addEventListener('click', () => setTheme(dark() ? 'light' : 'dark'));
system.addEventListener('change', () => bar());

// ---------- settings that concern this browser only ----------
const prefs = () => ({ open: screen.get('fde-trans-open', true), size: screen.get('fde-trans-size', '13.5') });
const applySize = () => document.documentElement.style.setProperty('--talk-size', `${prefs().size}px`);
function fillSettings() {
  $('setTheme').value = document.documentElement.dataset.theme || '';
  $('setTransOpen').checked = prefs().open; $('setTransSize').value = String(prefs().size);
}
$('openSettings').addEventListener('click', fillSettings);
$('settingsForm').addEventListener('submit', () => {
  setTheme($('setTheme').value);
  screen.set('fde-trans-open', $('setTransOpen').checked); screen.set('fde-trans-size', $('setTransSize').value);
  applySize();
});
applySize();

// ---------- right panel: sources of the thread or the transcript ----------
function side(name) {
  for (const b of document.querySelectorAll('[data-side]')) b.setAttribute('aria-selected', String(b.dataset.side === name));
  $('srcPane').hidden = name !== 'src'; $('textPane').hidden = name !== 'text';
  if (name === 'text' && S.recording) $('lines').scrollTop = $('lines').scrollHeight;
  document.body.dataset.side = name;
}
document.querySelector('.side-tabs').addEventListener('click', (e) => { const b = e.target.closest('[data-side]'); if (b) side(b.dataset.side); });
document.querySelector('.side-tabs').addEventListener('keydown', (e) => {
  if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  const next = document.body.dataset.side === 'src' ? 'text' : 'src'; side(next); document.querySelector(`[data-side="${next}"]`).focus();
});
window.addEventListener('fde:side', (e) => { side(e.detail); if (document.body.classList.contains('live-hidden')) app.setLive(false); });

// ---------- the bar over the middle ----------
const titleOfThread = (id) => app.displayConvTitle(S.conversations.find((c) => c.id === id) || { id, title: '' });
function elapsed() {
  if (app.isLocalRecording()) return $('clock').textContent;
  const from = Date.parse(S.recording?.started || '');
  return from ? app.mmss(Math.max(0, Date.now() - from)) : '';
}
function bar() {
  const t = T(), pane = app.current(), inMeeting = isOpen(), tab = S.tabs.find((x) => `a:${x.name}` === pane);
  const from = inMeeting && backTo();
  $('midBack').hidden = !inMeeting;
  if (inMeeting) $('midBack').textContent = from?.pane === 'map' ? t.backMap : t.backThread(titleOfThread(from?.scope || S.conv));
  $('midTitle').hidden = inMeeting;
  $('midTitle').textContent = pane === 'map' ? t.tab_map : pane === 'chat' ? titleOfThread(S.conv) : tab?.title || document.querySelector(`.ttab[data-p="${CSS.escape(pane)}"] .lbl`)?.textContent || '';
  const on = app.isLocalRecording() || !!S.recording, scope = app.recordingScope();
  $('liveStatus').hidden = !on; document.body.dataset.pane = inMeeting ? 'meeting' : pane === 'chat' || pane === 'map' ? pane : 'tab';
  $('toLive').textContent = t.toLive;
  finished();
  document.body.classList.toggle('is-rec', on);
  const away = on && scope && (scope !== S.conv || pane !== 'chat' || inMeeting);
  $('recThread').hidden = !away; $('recThread').textContent = away ? t.recordingIn(titleOfThread(scope)) : '';
  if (on && !app.isLocalRecording()) $('clock').textContent = elapsed().padStart(8, '00:');
  $('audioPick').hidden = on;
  $('themeLbl').textContent = dark() ? t.themeLight : t.themeDark;
  $('themeBtn').title = t.themeSwitch; $('themeBtn').setAttribute('aria-label', `${t.themeSwitch}: ${dark() ? t.themeLight : t.themeDark}`);
  [...$('setTransSize').options].forEach((o, i) => { o.textContent = t.sizes[i]; });
  $('liveHide').title = t.hideSide; $('liveHide').setAttribute('aria-label', t.hideSide);
  $('liveShow').title = t.showSide; $('liveShow').setAttribute('aria-label', t.showSide);
  const mode = $('audioMode'); $('consentWhat').textContent = `${t.audioPick}: ${mode.options[mode.selectedIndex]?.textContent || ''}`;
  suggest();
}
$('midBack').addEventListener('click', () => window.dispatchEvent(new CustomEvent('fde:leave', { detail: { back: true } })));
$('recThread').addEventListener('click', () => { const scope = app.recordingScope(); app.leaveMeeting(); app.show('chat'); if (scope && scope !== S.conv) app.switchConversation(scope); });
$('audioMode').addEventListener('change', bar);
setInterval(() => { if (S.recording && !app.isLocalRecording()) $('clock').textContent = elapsed().padStart(8, '00:'); }, 1000);

let wasRecording = null;
window.addEventListener('fde:rec', () => {
  const stamp = S.recording?.stamp || null;
  if (stamp && stamp !== wasRecording) { // the live view appears with the recording, also on the map
    if (prefs().open) { side('text'); if (app.isLocalRecording()) app.setLive(false); }
  }
  wasRecording = stamp; bar();
});
window.addEventListener('fde:recorded', (e) => {
  const { stamp, scope, waiting } = e.detail, t = T();
  store.set('fde-finished', { scope, stamp }); finished();
  if (waiting) return toast(t.recordedWaiting(waiting), 12000, t.showMeeting, () => openRecording(stamp));
  // the analysis follows the talk at once; whoever has the next meeting leaves it there and it waits
  openRecorded(stamp).then((ok) => { if (ok) { store.set('fde-finished', null); finished(); } else if ($('finished').hidden) toast(t.recorded, 12000, t.showMeeting, () => openRecording(stamp)); });
});
function openRecording(stamp) {
  store.set('fde-finished', null); $('toast').hidden = true;
  const i = library.items.find((x) => x.ref === `rec:${stamp}`);
  if (i) openMeeting(i); else openLibrary(null, 0);
}
/** One quiet line in the thread the meeting belongs to, until it is opened or closed. */
function finished() {
  const box = $('finished'), it = store.get('fde-finished', null), t = T();
  box.hidden = !it || S.recording || it.scope !== S.conv || app.current() !== 'chat';
  if (box.hidden) return;
  const at = /(\d\d)(\d\d)(?:-\d+)?$/.exec(it.stamp), html = `<span>${app.esc(t.finishedIn(at ? `${at[1]}:${at[2]}` : ''))}</span><button type="button" class="btn small" data-open>${app.esc(t.showMeeting)}</button><button type="button" class="fact-btn" data-close aria-label="${app.esc(t.dismiss)}" title="${app.esc(t.dismiss)}">×</button>`;
  if (box.was !== html) { box.innerHTML = html; box.was = html; }
}
$('finished').addEventListener('click', (e) => {
  const it = store.get('fde-finished', null); if (!it || !e.target.closest('button')) return;
  store.set('fde-finished', null); finished();
  if (e.target.closest('[data-open]')) openRecording(it.stamp);
});
// the chat gets shorter when a question appears over it: whoever read its end keeps reading its end
let chatEnd = true;
const chatPane = $('chatScroll');
chatPane.addEventListener('scroll', () => { chatEnd = chatPane.scrollHeight - chatPane.scrollTop - chatPane.clientHeight < 48; }, { passive: true });
new ResizeObserver(() => { if (chatEnd && $('chat').querySelector('.msg')) app.scrollChat(); }).observe(chatPane);

// ---------- two questions at hand after an answer ----------
function suggest() {
  const box = $('suggest'), last = [...$('chat').querySelectorAll('.msg')].at(-1), was = box.hidden, p = $('chatScroll');
  const stuck = p.scrollHeight - p.scrollTop - p.clientHeight < 48;
  box.hidden = S.busy || !last?.classList.contains('agent') || !(library.threads[S.conv] || []).length || !!S.recording;
  const html = T().suggest.map((x) => `<button type="button">${app.esc(x)}</button>`).join('');
  if (box.was !== html) { box.innerHTML = html; box.was = html; }
  if (was && !box.hidden && stuck) app.scrollChat();
}
$('suggest').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) app.sendChat(b.textContent); });

// ---------- quick search ----------
app.palMore.push(
  () => [{ p: 'waiting', t: T().waitingNav, k: T().palKinds.work, go: openWaiting }, { p: 'library', t: T().library, k: T().palKinds.work, go: () => openLibrary() }],
  () => meetings().map((m) => ({ p: `m:${m.key}`, t: m.title, k: T().palKinds.meeting, go: () => openMeeting({ source_id: m.sid || (m.loose ? m.key : null), recording_id: m.rec?.id }) })),
  () => library.items.filter((i) => i.kind !== 'meeting').map((i) => ({ p: `s:${i.ref}`, t: titleOf(i), k: T().palKinds.source, go: () => openLibrary(i.ref) })),
);

for (const name of ['fde:thread', 'fde:shown', 'fde:left', 'fde:meetings', 'fde:chat']) window.addEventListener(name, () => bar());
new MutationObserver(() => { redraw(); bar(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
new MutationObserver(() => bar()).observe($('convList'), { childList: true, subtree: true });
new MutationObserver(() => bar()).observe(document.body, { attributes: true, attributeFilter: ['data-mode', 'data-full'] });
new MutationObserver(() => suggest()).observe($('chat'), { childList: true });
side(S.recording && prefs().open ? 'text' : 'src');
bar();
