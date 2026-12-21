// Which model the agent works on. Two places, one source: the model lists Claude Code (`initialize`) and
// Antigravity (`agy models`) report, served in the settings (server side: Live.model_settings).
// - by the message box: the chat model and its effort, the way the Claude app picks them;
// - the Models page: a model for each background task, ready-made sets and what each task cost today.
import { S, $, esc, api, toast, current } from './app.js';

const I18N = {
  en: {
    tools: { claude: 'Claude Code', agy: 'Antigravity' },
    more: 'More models', less: 'Fewer models', refresh: 'Refresh', fetched: (t) => `lists from claude and agy models · ${t}`,
    noList: (e) => `No model list${e ? `: ${e}` : ''}`, effort: 'Effort', effortAuto: 'model default',
    efforts: { low: 'low', medium: 'medium', high: 'high', xhigh: 'very high', max: 'max' },
    title: 'Models', lead: 'Lists come from the installed tools. The chat model is also picked by the message box.',
    sets: 'Ready-made sets', setNames: { quality: 'Quality', balanced: 'Balanced', saving: 'Saving' }, custom: 'your own choice',
    task: 'Task', model: 'Model', today: 'Today',
    tasks: {
      chat: ['Chat', 'conversation with the agent, meeting proposals'],
      analysis: ['Live questions', 'every few minutes of a recording, and the goal'],
      spot: ['Spotting', 'every few sentences: what is worth checking'],
      research: ['Web checks', 'facts from the conversation, checked online'],
    },
    calls: (n) => `${n} ${n === 1 ? 'call' : 'calls'}`, unknownCost: 'cost not reported', noCalls: '—',
    envSet: (v) => `set by ${v}`, claudeOnly: 'Live questions, spotting and web checks run on Claude Code only.',
    needClaude: 'needs Claude Code', saved: 'Saved', costNote: 'Cost as the agent CLI reports it, at list prices. With a subscription you pay in limit, not in dollars.',
    defaultTag: 'default', recommended: 'recommended by Claude Code', agyDefault: 'Antigravity default',
  },
  pl: {
    tools: { claude: 'Claude Code', agy: 'Antigravity' },
    more: 'Więcej modeli', less: 'Mniej modeli', refresh: 'Odśwież', fetched: (t) => `listy z claude i agy models · ${t}`,
    noList: (e) => `Brak listy modeli${e ? `: ${e}` : ''}`, effort: 'Wysiłek', effortAuto: 'domyślny modelu',
    efforts: { low: 'niski', medium: 'średni', high: 'wysoki', xhigh: 'bardzo wysoki', max: 'maks.' },
    title: 'Modele', lead: 'Listy pochodzą z zainstalowanych narzędzi. Model czatu wybierasz też przy polu wiadomości.',
    sets: 'Gotowe zestawy', setNames: { quality: 'Jakość', balanced: 'Zrównoważony', saving: 'Oszczędny' }, custom: 'Twój wybór',
    task: 'Zadanie', model: 'Model', today: 'Dziś',
    tasks: {
      chat: ['Czat', 'rozmowa z agentem, propozycje po spotkaniu'],
      analysis: ['Pytania na żywo', 'co kilka minut nagrania, i cel rozmowy'],
      spot: ['Wychwytywanie', 'co kilka zdań: co warto sprawdzić'],
      research: ['Sprawdzanie w sieci', 'fakty z rozmowy sprawdzane w internecie'],
    },
    calls: (n) => `${n} ${n === 1 ? 'wywołanie' : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20)) ? 'wywołania' : 'wywołań'}`,
    unknownCost: 'koszt nieznany', noCalls: '—',
    envSet: (v) => `ustawione zmienną ${v}`, claudeOnly: 'Pytania na żywo, wychwytywanie i sprawdzanie w sieci działają tylko na Claude Code.',
    needClaude: 'wymaga Claude Code', saved: 'Zapisano', costNote: 'Koszt podaje CLI agenta, według cennika. Przy abonamencie płacisz limitem, nie dolarami.',
    defaultTag: 'domyślny', recommended: 'zalecany przez Claude Code', agyDefault: 'domyślny Antigravity',
  },
};
const L = () => I18N[S.lang === 'pl' ? 'pl' : 'en'];
const TASKS = ['chat', 'analysis', 'spot', 'research'];
const ENV = { chat: 'FDE_LIVE_MODEL', analysis: 'FDE_LIVE_ANALYSIS_MODEL', spot: 'FDE_LIVE_SPOT_MODEL', research: 'FDE_LIVE_RESEARCH_MODEL' };

let st = null;          // the last settings from the server
let showMore = false;   // older Claude models in the picker
const cat = () => st?.catalog || { claude: [], agy: [] };
const claudeById = (id) => cat().claude.find((m) => m.id === id);
// "Default (recommended)" says nothing on its own: name the model it stands for.
function claudeName(id) {
  const m = claudeById(id);
  if (!m) return id || '';
  if (id !== 'default') return m.label;
  const real = cat().claude.find((x) => x.id !== 'default' && x.resolved && x.resolved === m.resolved);
  return real ? real.label : m.label;
}
const onAgy = () => st?.agent_backend === 'agy';
const chatName = () => (onAgy() ? st.agy_chat?.label || L().tools.agy : claudeName(st.models?.chat));
function effortsNow() {
  if (onAgy()) {
    const fam = cat().agy.find((f) => f.label === st.agy_chat?.label);
    return Object.keys(fam?.levels || {}).filter(Boolean);
  }
  return st?.effort_flag ? claudeById(st.models?.chat)?.efforts || [] : [];
}
const effortNow = () => (onAgy() ? st.agy_chat?.level || '' : st.chat_effort || '');
const when = (iso) => (iso ? new Date(iso).toLocaleTimeString(S.lang === 'pl' ? 'pl-PL' : 'en-GB', { hour: '2-digit', minute: '2-digit' }) : '');
const money = (v) => `$${(v || 0).toFixed(2).replace('.', S.lang === 'pl' ? ',' : '.')}`;

async function save(body) {
  try { take(await api('/api/settings', body)); } catch (e) { toast(e.message); }
}
function take(next) { if (next) { st = next; render(); } }

// ---------- A: by the message box ----------
function renderPill() {
  const box = $('modelPick');
  const any = cat().claude.length || cat().agy.length;
  box.hidden = !st || !any;
  if (box.hidden) return;
  const tool = onAgy() ? 'agy' : 'claude';
  $('modelPill').innerHTML = `<span class="tool-mark ${tool}"></span>${esc(chatName())}<span class="caret">▾</span>`;
  $('modelPill').title = L().tools[tool];
  const levels = effortsNow();
  const seg = $('effortSeg');
  seg.hidden = !levels.length;
  const opts = onAgy() ? levels : ['', ...levels];
  seg.innerHTML = levels.length ? `<label class="sr-only" for="effortSel">${esc(L().effort)}</label><select id="effortSel" title="${esc(L().effort)}">${opts.map((e) => `<option value="${esc(e)}"${e === effortNow() ? ' selected' : ''}>${esc(e ? L().efforts[e] || e : L().effortAuto)}</option>`).join('')}</select>` : '';
}
function renderPop() {
  const pop = $('modelPop'), t = L(), c = cat();
  const claudeMain = c.claude.filter((m) => !m.more), claudeMore = c.claude.filter((m) => m.more);
  const row = (tool, id, name, desc, on) => `<button type="button" class="mp-opt${on ? ' on' : ''}" role="option" aria-selected="${on}" data-tool="${tool}" data-model="${esc(id)}"><span class="mp-chk">${on ? '✓' : ''}</span><span class="mp-name">${esc(name)}</span><span class="mp-desc">${esc(desc)}</span></button>`;
  const chatId = st.models?.chat;
  let html = '';
  if (c.claude.length || c.claude_error) {
    html += `<div class="mp-h"><span class="tool-mark claude"></span>${t.tools.claude}</div>`;
    html += claudeMain.map((m) => row('claude', m.id, m.id === 'default' ? `${t.defaultTag[0].toUpperCase()}${t.defaultTag.slice(1)} (${claudeName('default')})` : m.label, m.id === 'default' ? t.recommended : m.description, !onAgy() && m.id === chatId)).join('');
    if (claudeMore.length) {
      html += `<button type="button" class="mp-more" data-more="1">${showMore ? t.less : t.more} (${claudeMore.length}) ${showMore ? '▴' : '▾'}</button>`;
      if (showMore) html += claudeMore.map((m) => row('claude', m.id, m.label, m.description, !onAgy() && m.id === chatId)).join('');
    }
    if (!c.claude.length) html += `<div class="mp-err">${esc(t.noList(c.claude_error))}</div>`;
  }
  if (c.agy.length || c.agy_error) {
    html += `<div class="mp-h"><span class="tool-mark agy"></span>${t.tools.agy}</div>`;
    html += c.agy.map((f) => {
      const n = Object.keys(f.levels).filter(Boolean).length;
      return row('agy', f.label, f.label, n ? `${n} ${S.lang === 'pl' ? (n < 5 ? 'poziomy' : 'poziomów') : 'levels'}` : '', onAgy() && st.agy_chat?.label === f.label);
    }).join('');
    if (!c.agy.length) html += `<div class="mp-err">${esc(t.noList(c.agy_error))}</div>`;
  }
  html += `<div class="mp-foot"><span>${esc(t.fetched(when(c.fetched_at)))}</span><button type="button" class="mp-refresh" data-refresh="1">↻ ${t.refresh}</button></div>`;
  pop.innerHTML = html;
}
function openPop(open) {
  $('modelPop').hidden = !open;
  $('modelPill').setAttribute('aria-expanded', String(open));
  if (open) renderPop();
}
async function refresh() {
  try { take(await api('/api/models/refresh', {})); if (!$('modelPop').hidden) renderPop(); } catch (e) { toast(e.message); }
}
$('modelPill').addEventListener('click', (e) => { e.stopPropagation(); openPop($('modelPop').hidden); });
$('modelPop').addEventListener('click', (e) => {
  e.stopPropagation();
  if (e.target.closest('[data-more]')) { showMore = !showMore; renderPop(); return; }
  if (e.target.closest('[data-refresh]')) { refresh(); return; }
  const b = e.target.closest('.mp-opt'); if (!b) return;
  openPop(false);
  const keep = b.dataset.tool === 'claude' ? (claudeById(b.dataset.model)?.efforts || []).includes(st.chat_effort) ? st.chat_effort : '' : '';
  save({ chat: { tool: b.dataset.tool, model: b.dataset.model, effort: keep } });
});
document.addEventListener('click', () => { if (!$('modelPop').hidden) openPop(false); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('modelPop').hidden) openPop(false); });
$('effortSeg').addEventListener('change', (e) => {
  if (e.target.id !== 'effortSel') return;
  save({ chat: { tool: onAgy() ? 'agy' : 'claude', model: onAgy() ? st.agy_chat?.label : st.models?.chat, effort: e.target.value } });
});

// ---------- D: the Models page ----------
function setSummary(p) { // "Opus 5.5 everywhere" or "chat Opus 5.5, the rest Sonnet 5.5", read from the set itself
  const t = L(), groups = {};
  for (const task of TASKS) (groups[p[task]] ||= []).push(task);
  const keys = Object.keys(groups);
  if (keys.length === 1) return `${claudeName(keys[0])}: ${S.lang === 'pl' ? 'wszędzie' : 'everywhere'}`;
  return keys.map((m) => `${groups[m].map((x) => t.tasks[x][0].toLowerCase()).join(', ')}: ${claudeName(m)}`).join(' · ');
}
function modelSelect(task) {
  const c = cat(), t = L(), chosen = st.models?.[task];
  const claudeOpts = (list) => list.map((m) => `<option value="claude:${esc(m.id)}"${!(task === 'chat' && onAgy()) && m.id === chosen ? ' selected' : ''}>${esc(m.id === 'default' ? `${claudeName('default')} (${t.defaultTag})` : m.label)}</option>`).join('');
  let html = `<optgroup label="${t.tools.claude}">${claudeOpts(c.claude.filter((m) => !m.more))}</optgroup>`;
  const older = c.claude.filter((m) => m.more);
  if (older.length) html += `<optgroup label="${t.tools.claude} · ${t.more.toLowerCase()}">${claudeOpts(older)}</optgroup>`;
  if (task === 'chat' && c.agy.length) html += `<optgroup label="${t.tools.agy}"><option value="agy:"${onAgy() && !st.agy_chat?.label ? ' selected' : ''}>${esc(t.agyDefault)}</option>${c.agy.map((f) => `<option value="agy:${esc(f.label)}"${onAgy() && st.agy_chat?.label === f.label ? ' selected' : ''}>${esc(f.label)}</option>`).join('')}</optgroup>`;
  const env = (st.models_env || []).includes(task);
  return `<select class="mt-sel" data-task="${task}"${env ? ' disabled' : ''}>${html}</select>${env ? `<small class="mt-env">${esc(t.envSet(ENV[task]))}</small>` : ''}`;
}
function usageCell(task) {
  const u = st.usage?.[task] || { calls: 0, cost_usd: 0, unknown: 0 }, t = L();
  if (!u.calls) return `<span class="mt-none">${t.noCalls}</span>`;
  const known = u.calls - u.unknown;
  return `<b>${known ? money(u.cost_usd) : '?'}${u.unknown && known ? '+' : ''}</b><small>${t.calls(u.calls)}${u.unknown ? ` · ${u.unknown}× ${t.unknownCost}` : ''}</small>`;
}
function renderPage() {
  const page = $('modelsPage'), t = L(), c = cat();
  if (!st) { page.innerHTML = ''; return; }
  const hasClaude = c.claude.length > 0;
  const costs = TASKS.map((x) => st.usage?.[x]?.cost_usd || 0), top = Math.max(...costs);
  const presets = Object.entries(st.presets || {});
  page.innerHTML = `
    <header class="mp-head"><div><h2>${t.title}</h2><p>${esc(t.lead)}</p></div>
      <button type="button" class="btn small" data-refresh="1">↻ ${t.refresh}</button></header>
    ${presets.length ? `<section><h3>${t.sets}</h3><div class="mp-sets">${presets.map(([name, p]) => `
      <button type="button" class="mp-set${st.preset === name ? ' on' : ''}" data-preset="${name}"><b>${esc(t.setNames[name] || name)}</b><span>${esc(setSummary(p))}</span></button>`).join('')}
      ${st.preset ? '' : `<div class="mp-set custom on"><b>${t.custom}</b><span>${esc(setSummary(st.models || {}))}</span></div>`}</div></section>` : ''}
    <section><table class="mp-table"><thead><tr><th>${t.task}</th><th>${t.model}</th><th>${t.today}</th></tr></thead><tbody>
      ${TASKS.map((task) => {
        const needs = task !== 'chat' && !hasClaude;
        const paid = TASKS.filter((x) => (st.usage?.[x]?.cost_usd || 0) > 0).length;
        const hot = paid > 1 && (st.usage?.[task]?.cost_usd || 0) === top;
        return `<tr><td><b>${t.tasks[task][0]}</b><small>${t.tasks[task][1]}</small></td>
          <td>${needs ? `<span class="mt-none">${t.needClaude}</span>` : modelSelect(task)}</td>
          <td class="mt-cost${hot ? ' hot' : ''}">${usageCell(task)}</td></tr>`;
      }).join('')}
    </tbody></table>
    <p class="mp-note">${onAgy() || !hasClaude ? `${esc(t.claudeOnly)} ` : ''}${esc(t.costNote)}</p>
    <p class="mp-note">${esc(t.fetched(when(c.fetched_at)))}${c.claude_error ? ` · Claude: ${esc(c.claude_error)}` : ''}${c.agy_error ? ` · agy: ${esc(c.agy_error)}` : ''}</p></section>`;
}
$('modelsPage').addEventListener('click', (e) => {
  if (e.target.closest('[data-refresh]')) { refresh(); return; }
  const p = e.target.closest('[data-preset]');
  if (p) save({ preset: p.dataset.preset });
});
$('modelsPage').addEventListener('change', (e) => {
  const sel = e.target.closest('.mt-sel'); if (!sel) return;
  const [tool, ...rest] = sel.value.split(':'), model = rest.join(':'), task = sel.dataset.task;
  if (task === 'chat') save({ chat: { tool, model, effort: tool === 'claude' && (claudeById(model)?.efforts || []).includes(st.chat_effort) ? st.chat_effort : '' } });
  else save({ models: { [task]: model } });
});

function render() { renderPill(); if (!$('modelPop').hidden) renderPop(); renderPage(); }
// The lists are asked for once the page is open, not when the server starts: asking runs both CLIs.
let asked = false;
function ensureLists() {
  if (asked || !st || st.catalog?.fetched_at || !(st.agent_backends || []).length) return;
  asked = true; refresh();
}
window.addEventListener('fde:settings', (e) => { st = e.detail; render(); ensureLists(); });
window.addEventListener('fde:shown', async () => {
  if (current() !== 'models') return;
  try { take(await api('/api/settings', undefined, 'GET')); } catch { /* the page keeps the last numbers */ }
});
if (S.settings) { st = S.settings; render(); ensureLists(); }
