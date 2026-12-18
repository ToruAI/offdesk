// Analysis of a meeting: everything after a conversation, in the same page. It opens from a meeting (or from "What is
// waiting") and goes back to the thread it was opened from, to the same place in the chat.
// Middle: one step of one conversation (transcript, proposals one at a time, debrief, questions).
// Right: the conversation with the quote, the same agent chat as in Live (its nodes are moved here), the map around
// the open proposal. Data: /api/analysis/ (tools/live/README.md). State is in V and D, draw() turns it into HTML.
import * as app from './app.js';
import { TEXT } from './analysis-i18n.js';
import { BASE, store as keep, tabStore } from './storage.js';

const { $, esc, toast } = app;
const MAX_UPLOAD = 50_000_000;
const AUDIO = '.m4a,.mp3,.wav,.webm,.ogg,.opus,.mp4,.aac,.flac,.aiff';
const L = () => TEXT[app.S.lang] || TEXT.en;

const saved = keep.get('fde-analysis', {});
const V = { // what is on the screen
  mode: 'live', view: saved.view || 'home', key: saved.key || null, step: saved.step || 'talk', prop: saved.prop || null,
  full: null, panel: 'ctx', panelOpen: true, fullPanel: false, sheet: null, // sheet: a panel as a full screen on a phone
  form: null, hl: null, ed: null, redo: null, dlg: null, qfile: null, more: new Set(), busy: false, uploading: false, stopping: false,
};
const D = { ready: false, error: null, ov: null, recs: [], props: [], busy: false, files: [], next: null, draft: {}, src: {}, deb: {}, run: {}, q: null };
/** Corrections being written. They survive the chat, the server, moving on and a reload of the page. Each belongs to one
 *  version of one proposal (`rev`); when the proposal changed since, the text waits until the FDE asks for it. */
const texts = (p) => JSON.stringify([p.title, p.fields]);
const typed = {
  key: (p) => `fix:${p.id}:${p.rev || ''}`,
  get: (p) => tabStore.get(typed.key(p), null)?.fields,
  set: (p, fields) => tabStore.set(typed.key(p), { fields, texts: texts(p) }),
  begun: (p) => Object.keys(typed.get(p) || {}).some((k) => k !== 'why'),
  delete: (id) => tabStore.keys().filter((k) => k.startsWith(`fix:${id}:`)).forEach((k) => tabStore.remove(k)),
  earlier: (p) => tabStore.keys().find((k) => k.startsWith(`fix:${p.id}:`) && k !== typed.key(p)),
  /** The same words under a new version (only its links changed), or just a reason for rejecting: the text goes along. Otherwise false. */
  follow(p) {
    const k = typed.earlier(p), old = k && tabStore.get(k, null);
    if (!old) return true;
    if (old.texts !== texts(p) && Object.keys(old.fields).some((x) => x !== 'why')) return false;
    tabStore.remove(k); if (!typed.get(p)) typed.set(p, old.fields);
    return true;
  },
  recall(p) { const k = typed.earlier(p), old = tabStore.get(k, null); tabStore.remove(k); if (old) typed.set(p, old.fields); },
};
const decided = new Map(); // proposals decided since the page was opened: id -> {item, decision, reason}
const corrected = new Map(); // proposals the agent changed while they were waiting: id -> {field: [before, after]}
let order = [], mapVersion = 1, lastHit = '', origin = null, allMeetings = false; // origin: {scope, pane, place} the meeting was opened from

// ---------- server ----------
async function req(path, body, raw = false) {
  const send = () => fetch(`${BASE}/api/analysis/${path}`, body === undefined ? { cache: 'no-store' } : {
    method: 'POST', body: raw ? body : JSON.stringify(body),
    headers: { 'Content-Type': raw ? 'application/octet-stream' : 'application/json', 'X-FDE-Token': document.querySelector('meta[name="fde-token"]').content },
  });
  let r;
  try {
    r = await send();
    if (r.status === 403 && body !== undefined && await app.refreshToken()) r = await send(); // the server was restarted
  } catch { throw Object.assign(new Error(L().errors.offline), { code: 'offline' }); }
  const d = await r.json().catch(() => ({}));
  const known = L().errors[d.code];
  if (!r.ok) throw Object.assign(new Error((typeof known === 'function' ? known(d) : known) || d.error || `HTTP ${r.status}`), { code: d.code, data: d });
  return d;
}

/** A decision on its way. A list read before its answer is already old: refresh() drops it and reads again. */
let writing = null, written = 0;
async function settle(path, body) {
  const job = req(path, body);
  writing = job.catch(() => undefined);
  try { return await job; } finally { written += 1; writing = null; }
}
let going = null, again = false;
function refresh() {
  if (going) { again = true; return going; }
  going = (async () => {
    do {
      again = false;
      const at = written;
      try {
        const [ov, recs, props, qs] = await Promise.all([req('overview'), req('recordings'), req('proposals'), req('questions')]);
        if (writing || at !== written) { await writing; again = true; continue; }
        Object.assign(D, { ov, recs: recs.recordings, busy: props.busy, files: qs.files, next: qs.next, error: null });
        takeProposals(props.proposals);
        await details();
      } catch (e) { D.error = e; }
      D.ready = true;
      draw();
      window.dispatchEvent(new CustomEvent('fde:meetings'));
    } while (again);
    going = null;
  })();
  return going;
}

/** What the open step needs beyond the lists. */
async function details() {
  const e = entry(), jobs = [];
  const get = (path, put) => jobs.push(req(path).then(put).catch((err) => { if (err.code !== 'no_draft') throw err; }));
  if (V.view === 'conv' && e) {
    if (e.sid) {
      if (!D.src[e.sid]) get(`sources/${e.sid}`, (d) => { D.src[e.sid] = d; });
      get(`run?source=${e.sid}`, (d) => { D.run[e.sid] = d.run; });
      if (V.step === 'debrief') get(`debrief/${e.sid}`, (d) => { D.deb[e.sid] = d; });
    }
    if (e.rec?.draft && V.step === 'talk' && (!e.sid || V.redo === e.key)) get(`recordings/${e.rec.id}`, (d) => { if (!editing) D.draft[e.rec.id] = d; });
  }
  if (V.step === 'questions' || V.step === 'debrief') {
    if (!D.files.some((f) => f.name === V.qfile)) V.qfile = null;
    const name = V.qfile || D.next;
    if (name) get(`questions/${encodeURIComponent(name)}`, (d) => { D.q = d; }); else D.q = null;
    if (V.step === 'debrief') await Promise.all(jobs.splice(0)).then(() => Promise.all((D.deb[e?.sid]?.visit_questions || []).map((f) => req(`questions/${encodeURIComponent(f)}`)))).then((files) => { if (e?.sid) D.deb[e.sid].prepared = files.flatMap((f) => f.questions); });
  }
  await Promise.all(jobs);
  await sourceOfQuote();
}
async function sourceOfQuote() { // a quote can stand in another conversation than the open one
  const sid = activeQuote()?.source_id;
  if (sid && !D.src[sid]) D.src[sid] = await req(`sources/${sid}`);
}

const same = (a, b) => JSON.stringify(a === '' ? null : a ?? null) === JSON.stringify(b === '' ? null : b ?? null); // empty is empty

/** Keep decided proposals at their place in the pager and notice what the agent corrected. */
function takeProposals(list) {
  const before = new Map(D.props.map((p) => [p.id, p])), now = new Set(list.map((p) => p.id));
  for (const p of list) {
    decided.delete(p.id);
    if (!typed.follow(p) && V.form === 'fix' && V.prop === p.id) V.form = null; // the new version first, the text on request
    const old = before.get(p.id);
    if (!old || old.rev === p.rev) continue;
    const diff = { ...corrected.get(p.id) };
    for (const k of new Set(['name', ...Object.keys(old.fields), ...Object.keys(p.fields)])) {
      const [a, b] = k === 'name' ? [old.title, p.title] : [old.fields[k], p.fields[k]];
      if (k === 'name' && p.type === 'value') continue;
      if (same(a, b)) continue;
      const first = diff[k] ? diff[k][0] : a;
      if (same(first, b)) delete diff[k]; else diff[k] = [first, b];
    }
    if (Object.keys(diff).length) corrected.set(p.id, diff); else corrected.delete(p.id);
  }
  const next = list.map((p) => p.id);
  for (const id of order) {
    if (!decided.has(id) || now.has(id)) continue;
    const prev = order.slice(0, order.indexOf(id)).reverse().find((x) => next.includes(x));
    next.splice(prev ? next.indexOf(prev) + 1 : 0, 0, id);
  }
  order = next;
  D.props = [...list, ...[...decided.values()].map((d) => d.item)];
}

/** One action at a time: buttons are off while it runs, an error is shown and the data is read again. */
async function act(fn) {
  if (V.busy) return;
  V.busy = true; draw();
  try { await fn(); } catch (e) {
    toast(e.message, 6000);
    if (['stale', 'decided', 'source_cited', 'no_recording', 'no_source', 'no_questions', 'changed_since', 'undone', 'reopen'].includes(e.code)) { D.draft = {}; await refresh(); }
  } finally { V.busy = false; draw(); }
}

// ---------- conversations ----------
const STAMP = /^(\d{4}-\d{2}-\d{2})(?:-(\d{2})(\d{2}))?(?:-\d+)?[-_ ]*/;
export function recordingTitle(r) {
  const stem = r.file.split('/').pop().replace(/\.[^.]+$/, ''), m = stem.match(STAMP);
  const rest = (m ? stem.slice(m[0].length) : stem).replace(/[-_]+/g, ' ').trim();
  if (rest) return rest[0].toUpperCase() + rest.slice(1);
  return m?.[2] ? L().recordingAt(`${m[2]}:${m[3]}`) : L().recording;
}
export const day = (d) => { const x = new Date(`${d}T12:00`); return Number.isNaN(+x) ? d || '' : x.toLocaleDateString(app.S.lang === 'pl' ? 'pl-PL' : 'en-GB', { day: 'numeric', month: 'long', ...(x.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' }) }); };
export const shortName = (name) => name.replace(/^(Rozmowa|Conversation) \d{4}-\d{2}-\d{2}: /, '');
const inSource = (p, sid) => (sid ? p.quotes.some((q) => q.source_id === sid) : !p.quotes.some((q) => q.source_id));
const listed = (sid) => order.map((id) => D.props.find((p) => p.id === id)).filter((p) => p && inSource(p, sid));
const waiting = (sid) => listed(sid).filter((p) => !decided.has(p.id));

function entries() {
  if (!D.ov) return [];
  const bySource = new Map(D.recs.filter((r) => r.source_id).map((r) => [r.source_id, r]));
  const out = D.ov.conversations.map((c) => ({ key: c.id, sid: c.id, title: shortName(c.name), date: c.date, rec: bySource.get(c.id), run: c.run }));
  const known = new Set(out.map((e) => e.sid));
  for (const p of D.props) for (const q of p.quotes) { // documents and notes with something to decide
    if (!q.source_id || known.has(q.source_id)) continue;
    known.add(q.source_id);
    out.push({ key: q.source_id, sid: q.source_id, title: shortName(q.source || ''), date: q.date, rec: bySource.get(q.source_id), run: null, other: !bySource.has(q.source_id) });
  }
  if (D.props.some((p) => inSource(p, null))) out.push({ key: 'none', sid: null, loose: true, other: true, title: L().noQuotes, date: '', run: 'done' });
  for (const r of D.recs) if (!r.source_id) out.push({ key: r.id, sid: null, title: recordingTitle(r), date: r.date, rec: r });
  for (const e of out) {
    e.left = e.sid || e.loose ? waiting(e.sid) : [];
    const working = D.busy && D.ov.run?.source_id === e.sid && e.sid;
    e.state = !e.sid && !e.loose ? e.rec.status : working ? 'running' : e.run === 'running' ? 'cut' : e.run === 'interrupted' ? 'cut' : e.run || 'saved';
  }
  return out.sort((a, b) => (b.date || '').localeCompare(a.date || '') || a.title.localeCompare(b.title));
}
const entry = () => entries().find((e) => e.key === V.key || (e.rec && e.rec.id === V.key)) || null;
const isSaved = (e) => !!(e.sid || e.loose);

// ---------- text of a conversation ----------
const LINE = /^\[(\d+(?::\d{2}){1,2})\]\s*(?:([^:\n]{1,80}):\s*)?/;
export function lines(body) { // offsets count characters like the server does, not UTF-16 units
  const all = Array.from(body), out = [];
  for (let start = 0, i = 0; i <= all.length; i += 1) {
    if (i < all.length && all[i] !== '\n') continue;
    const text = all.slice(start, i).join(''), m = text.match(LINE), from = start + (m ? Array.from(m[0]).length : 0);
    if (text.trim()) out.push({ from, to: i, time: m?.[1], who: m?.[2], chars: all.slice(from, i) });
    start = i + 1;
  }
  return out;
}
const toMs = (time) => time.split(':').reduce((s, x) => s * 60 + Number(x), 0) * 1000;
const clock = (ms) => { const s = Math.floor(ms / 1000), p = (n) => String(n).padStart(2, '0'); return s >= 3600 ? `${Math.floor(s / 3600)}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}` : `${p(Math.floor(s / 60))}:${p(s % 60)}`; };
const length = (sec) => (sec ? `${Math.floor(sec / 60)}:${String(Math.round(sec) % 60).padStart(2, '0')}` : '');
const quoted = (s) => (app.S.lang === 'pl' ? `„${s}”` : `“${s}”`);

function transcript(sid, hl, also = []) {
  const s = D.src[sid];
  if (!s) return `<p class="muted">${L().loading}</p>`;
  const people = [], marks = [...also.map((q) => [q.place, '']), [hl?.place, 'on']].filter(([p]) => p);
  return lines(s.body).map((l) => {
    if (l.who && !people.includes(l.who)) people.push(l.who);
    let hit = false;
    const cls = l.chars.map(() => null);
    for (const [p, c] of marks) for (let i = Math.max(p.start, l.from); i < Math.min(p.end, l.to); i += 1) { cls[i - l.from] = c; if (c) hit = true; }
    let html = '', open = null;
    l.chars.forEach((ch, i) => { if (cls[i] !== open) { html += (open === null ? '' : '</mark>') + (cls[i] === null ? '' : `<mark class="${cls[i]}">`); open = cls[i]; } html += esc(ch); });
    if (open !== null) html += '</mark>';
    const n = people.indexOf(l.who) % 3;
    return `<div class="an-ln${hit ? ' hit' : ''}">${timeMark(l.time && toMs(l.time), l.time || '', s.recording)}<div>${l.who ? `<span class="an-sp s${n}">${esc(l.who)}</span>` : ''}<p>${html}</p></div></div>`;
  }).join('');
}
const timeMark = (ms, text, rid) => (rid && text ? `<button type="button" class="an-tm" data-an="play" data-a="${esc(rid)}:${ms}" title="${esc(L().play)}">${text}</button>` : `<span class="an-tm">${text}</span>`);

const player = new Audio();
player.addEventListener('error', () => { if (player.src) toast(L().playFailed); });

// ---------- proposals ----------
const typeName = (t) => L().types[t] || t;
const number = (n) => new Intl.NumberFormat(app.S.lang === 'pl' ? 'pl-PL' : 'en-US', { maximumFractionDigits: 2, useGrouping: 'always' }).format(n);
const range = (f) => `${f.low === f.high ? number(f.low) : `${number(f.low)}–${number(f.high)}`} ${L().units[f.unit] || f.unit || ''}`.trim();
function title(p) {
  if (p.type === 'value') return `${L().kinds[p.fields.kind] || p.fields.kind}: ${range(p.fields)}`;
  if (p.item === 'link') return `${p.ends.source.name} ${L().rel[p.fields.relation] || p.fields.relation} ${p.ends.target.name}`;
  return p.title;
}
function pick(e) {
  const all = listed(e.sid), left = waiting(e.sid);
  return all.find((p) => p.id === V.prop) || left[0] || null;
}
const openProposal = () => { const e = V.view === 'conv' && V.step === 'props' && !V.sum && entry(); return e ? pick(e) : null; };
const quotesOf = (p) => { const fresh = p.quotes.filter((q) => q.new !== false); return fresh.length ? fresh : p.quotes; };
function activeQuote() {
  if (V.hl) return V.hl;
  const p = openProposal(), sid = entry()?.sid;
  return p ? quotesOf(p).find((q) => q.source_id === sid) || quotesOf(p)[0] || null : null;
}
const HIDDEN = new Set(['low', 'high', 'unit', 'kind', 'basis', 'author', 'category', 'relation', 'type', 'summary', 'description', 'created_at', 'updated_at', 'fde_only', 'data', 'name']);
const shown = (k, v) => (v === null || v === undefined || v === '' ? `<span class="muted">${L().empty}</span>` : esc(k === 'stage' ? L().stages[v] || v : k === 'category' ? typeName(v) : Array.isArray(v) ? v.join(', ') : typeof v === 'number' ? number(v) : v));
const changes = (c) => Object.entries(c).filter(([, [a, b]]) => !same(a, b)).sort(([a], [b]) => (b === 'name') - (a === 'name')).map(([k, [a, b]]) => `<div class="an-chg"><div><b>${L().was} · ${esc(L().fields[k] || k)}</b>${shown(k, a)}</div><div><b>${L().now}</b>${shown(k, b)}</div></div>`).join('');

const btn = (name, a, text, cls = '', off = false) => `<button type="button" class="btn ${cls}" data-an="${name}" data-a="${esc(a)}"${off || V.busy ? ' disabled' : ''}>${esc(text)}</button>`;
const lnk = (name, a, text, cls = '') => `<button type="button" class="an-lnk ${cls}" data-an="${name}" data-a="${esc(a)}">${esc(text)}</button>`;

function cite(q, i, e) {
  const active = activeQuote(), t = L();
  const where = q.place ? [q.place.time, q.place.speaker].filter(Boolean).join(', ') : t.noPlace;
  return `<blockquote class="an-cit${active === q ? ' on' : ''}" data-an="quote" data-a="${i}">${quoted(esc(q.text))}<small>${esc(where)}${q.source_id !== e.sid && q.source ? ` · ${esc(shortName(q.source))}` : ''} ${lnk('inTalk', i, t.inTalk, 'an-m')}</small></blockquote>`;
}
/** The same link said in several places is one link with several quotes, as on the map. */
const sameLink = (a, b) => a.relation === b.relation && a.outgoing === b.outgoing && a.other.id === b.other.id;
const openOf = (id) => alike(id).filter((l) => l.review === 'proposed');
/** What exactly is about to be rejected, when the link has more than one record; those approved before stay. */
const unlinkQuotes = (id) => { const all = openOf(id), stay = alike(id).length - all.length; return all.length + stay > 1 ? `<p>${stay ? L().unlinkSome : L().unlinkAll(all.length)}</p>${all.map((l) => `<blockquote class="an-cit">${quoted(esc(l.quote.text))}<small>${esc([l.quote.place?.time, l.quote.place?.speaker].filter(Boolean).join(', ') || L().noPlace)}</small></blockquote>`).join('')}` : ''; };
const alike = (id) => { const all = openProposal().links, l = all.find((x) => x.id === id); return all.filter((x) => sameLink(x, l)); };
function chips(p) {
  const t = L(), done = decided.has(p.id);
  return p.links.filter((l, i, all) => all.findIndex((x) => sameLink(x, l)) === i).map((l) => { const all = p.links.filter((x) => sameLink(x, l)), open = all.filter((x) => x.review === 'proposed'); return `<span class="an-tag n"><button type="button" class="an-chip" data-an="linkQuote" data-a="${esc(l.id)}" title="${esc(t.showLink)}">${esc((l.outgoing ? t.rel : t.relIn)[l.relation] || l.relation)}: ${esc(l.other.name)}${all.every((x) => x.first_hand === false) && /OWNS|DECIDES_ON/.test(l.relation) ? ` (${t.secondHand})` : ''}${all.length > 1 ? ` · ${t.quotesN(all.length)}` : ''}</button>${done || !open.length ? '' : `<button type="button" class="an-ib xs" data-an="unlink" data-a="${esc(l.id)}" title="${esc(t.unlink)}" aria-label="${esc(t.unlink)}: ${esc(l.other.name)}">×</button>`}</span>`; }).join('');
}
function fixForm(p) {
  const t = L(), can = (k) => p.editable.includes(k), id = (k) => `f-${k}-${p.id}`;
  const val = (k) => (k === 'name' ? p.title : p.fields[k]);
  const field = (k) => {
    const v = typed.get(p)?.[k] ?? val(k), label = `<label class="an-lbl" for="${id(k)}">${esc(t.fields[k] || k)}</label>`;
    if (k === 'category' || k === 'stage') {
      const all = k === 'stage' ? Object.entries(t.stages) : ['company', 'department', 'person', 'process', 'system', 'service', 'metric', 'money_flow', 'object'].map((c) => [c, typeName(c)]);
      return `<div>${label}<select class="an-in" id="${id(k)}" data-f="${k}" data-keep>${all.map(([c, n]) => `<option value="${c}"${c === v ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></div>`;
    }
    const text = Array.isArray(v) ? v.join(', ') : typeof v === 'number' ? number(v) : v ?? '';
    return `<div>${label}${['summary', 'description', 'note', 'definition'].includes(k) ? `<textarea class="an-in" rows="3" id="${id(k)}" data-f="${k}" data-keep>${esc(text)}</textarea>` : `<input class="an-in" id="${id(k)}" data-f="${k}" data-keep value="${esc(text)}"${k === 'low' || k === 'high' ? ' inputmode="decimal"' : ''}>`}</div>`;
  };
  if (p.type === 'value') return `<div class="an-two">${['low', 'high', 'unit'].filter(can).map(field).join('')}</div>${can('note') ? field('note') : ''}`;
  const main = ['name', 'summary'].filter(can);
  return [...main, ...Object.keys(p.fields).filter((k) => can(k) && !main.includes(k) && p.fields[k] !== null && k !== 'kind')].map(field).join('');
}
const whyForm = (id, p = { id }) => { const t = L(); return `<div><label class="an-lbl" for="why-${esc(id)}">${t.why}</label><input class="an-in" id="why-${esc(id)}" data-why data-keep placeholder="${esc(t.whyPh)}" value="${esc(typed.get(p)?.why || '')}"></div><div class="an-row">${t.whys.map((w) => `<button type="button" class="btn small" data-an="why" data-a="${esc(w)}">${esc(w)}</button>`).join('')}</div>`; };

/** Every proposal of this meeting with its state; a click opens it, also a decided one. */
function overviewList(e) {
  const t = L();
  return listed(e.sid).map((p) => {
    const d = decided.get(p.id);
    return `<button type="button" class="an-sumrow" data-an="pickOne" data-a="${esc(p.id)}"><span><b>${esc(title(p))}</b><small>${esc(typeName(p.type))}${d?.reason ? ` · ${esc(d.reason)}` : ''}</small></span><span class="an-tag ${!d ? 'w' : d.decision === 'approve' ? 'g' : 'n'}">${!d ? t.waits : d.decision === 'approve' ? t.approved : t.rejected}</span></button>`;
  }).join('');
}
function proposalView(e) {
  const t = L(), all = listed(e.sid), p = pick(e), left = waiting(e.sid), run = D.run[e.sid];
  if (p && V.sum) {
    const n = (x) => all.filter((i) => decided.get(i.id)?.decision === x).length;
    return `<div class="an-body" data-sc="sum"><div class="an-one"><h3>${t.summary}</h3><p class="muted">${t.doneP(n('approve'), n('reject'))}${left.length ? `, ${t.waitsN(left.length)}` : ''}</p>${overviewList(e)}</div></div><div class="an-foot"><div class="an-row">${left.length ? btn('pickOne', left[0].id, t.goOn, 'primary big') : btn('step', 'debrief', t.toDebrief, 'primary big')}${btn('decisions', '', t.decisions)}</div></div>`;
  }
  if (!p) {
    const of = [...decided.values()].filter((d) => inSource(d.item, e.sid)), count = (x) => of.filter((d) => d.decision === x).length;
    return one(`<h3>${of.length || !run ? t.doneH : t.noneH}</h3><p class="muted">${of.length ? t.doneP(count('approve'), count('reject')) : run ? t.noneP : ''}</p>${of.length ? overviewList(e) : ''}<div class="an-row">${e.sid ? btn('step', 'debrief', t.toDebrief, 'primary') : ''}${btn('decisions', '', t.decisions)}${e.sid ? lnk('run', '', run ? t.runAgain : t.runGo) : ''}</div>`);
  }
  const i = all.indexOf(p), minor = left.filter((x) => x.minor).length, d = decided.get(p.id), f = p.fields, fixed = !d && corrected.get(p.id);
  const blocked = D.busy && D.ov.run ? `<p class="an-note">${esc(t.otherRun(shortName(D.ov.run.source)))}</p>` : '';
  const cut = !blocked && ['stopped', 'error', 'cut'].includes(e.state) ? `<p class="an-note">${e.state === 'stopped' ? t.stoppedP : e.state === 'cut' ? t.cutP : t.errorP} ${t.partial} ${lnk('run', '', t.runAgain)}</p>` : '';
  const body = [f.summary, f.description].filter((x, n, a) => x && a.indexOf(x) === n && !p.change?.summary && !fixed?.summary).map((x) => `<p class="an-sum">${esc(x)}</p>`).join('');
  const rest = Object.entries(f).filter(([k, v]) => !HIDDEN.has(k) && v !== null && v !== '' && !(k === 'stage' && v === 'open') && t.fields[k] && !p.change?.[k] && !fixed?.[k]);
  const controls = d
    ? `<div class="an-row"><span class="an-tag ${d.decision === 'approve' ? 'g' : 'n'}">${d.decision === 'approve' ? t.approved : `${t.rejected}${d.reason ? `: ${esc(d.reason)}` : ''}`}</span>${d.decision === 'approve' && f.verdict !== 'confirmed' && p.type === 'value' ? `<span class="an-tag w">${t.stillUnverified}</span>` : ''}${lnk('undo', p.id, t.undo)}</div>`
    : V.form === 'fix' ? `<div class="an-row">${btn('fixGo', p.id, t.fixGo, 'primary big', D.busy)}${btn('form', '', t.cancel, 'ghost')}</div>`
      : V.form === 'reject' ? `<div class="an-row">${btn('reject', p.id, t.reject, 'no big', D.busy)}${btn('form', '', t.cancel, 'ghost')}</div>`
        : `<div class="an-row">${btn('approve', p.id, t.approve, 'primary big', D.busy)}${p.editable.length ? btn('form', 'fix', typed.begun(p) ? t.fixMore : t.fix, 'big', D.busy) : ''}${btn('form', 'reject', t.reject, 'no big', D.busy)}</div>`;
  return `<div class="an-body" data-sc="p-${esc(p.id)}"><div class="an-one"><div class="an-pager"><button type="button" class="an-ib" data-an="go" data-a="-1" aria-label="${t.prev}">‹</button><span>${t.of(i + 1, all.length)}</span><button type="button" class="an-ib" data-an="go" data-a="1" aria-label="${t.nextOne}">›</button><span class="an-grow"></span>${minor > 1 && !D.busy ? lnk('minor', '', t.minor(minor)) : ''}${all.length > 1 ? lnk('summary', '', t.summary) : ''}</div>
    ${blocked}${cut}${!d && typed.earlier(p) ? `<div class="an-note"><p>${t.fixOld}</p><div class="an-row">${btn('recall', p.id, t.fixRecall, 'small')}${btn('dropFix', p.id, t.fixDrop, 'small ghost')}</div></div>` : ''}<div class="an-row"><span class="an-tag">${esc(typeName(p.type))}${p.change ? `, ${t.change}` : ''}</span>${fixed ? `<span class="an-tag g">${t.fixedByAgent}</span>` : ''}</div><h3>${esc(title(p))}</h3>
    ${p.type === 'value' && p.problem ? `<p class="muted an-of">${t.problem}: ${esc(p.problem.name)}</p>` : ''}
    ${p.type === 'value' ? `<div class="an-row"><span class="an-tag n">${t.basis[f.basis] || esc(f.basis || '')}</span><span class="an-tag ${p.verdict === 'confirmed' ? 'g' : 'w'}">${t.verdict[p.verdict] || esc(p.verdict || '')}</span></div>` : ''}
    ${p.first_hand === false && p.type === 'responsibility' ? `<div class="an-row"><span class="an-tag w">${t.secondHand}</span></div>` : ''}
    ${V.form === 'fix' ? '' : `${fixed ? changes(fixed) : ''}${p.change ? changes(Object.fromEntries(Object.entries(p.change).filter(([k]) => !fixed?.[k]))) : ''}${body}`}
    ${p.links.length ? `<div class="an-row">${chips(p)}</div>` : ''}${quotesOf(p).map((q, n) => cite(q, n, e)).join('')}${V.form === 'fix' ? '' : `${rest.length ? `<dl class="an-dl">${rest.map(([k, v]) => `<dt>${esc(t.fields[k])}</dt><dd>${shown(k, v)}</dd>`).join('')}</dl>` : ''}`}
    ${d ? '' : V.form === 'fix' ? `<div class="an-form">${fixForm(p)}</div>` : V.form === 'reject' ? `<div class="an-form">${whyForm(p.id, p)}</div>` : ''}</div></div><div class="an-foot">${controls}</div>`;
}

// ---------- the other steps ----------
const one = (html) => `<div class="an-body"><div class="an-one plain">${html}</div></div>`;
const bar = (n) => `<div class="an-bar${n ? '' : ' any'}">${n ? [1, 2, 3].map((i) => `<i class="${i < n ? 'done' : i === n ? 'now' : ''}"></i>`).join('') : '<i></i>'}</div>`;

function recordingView(e) {
  const t = L(), r = e.rec, key = app.S.settings ? app.S.settings.has_elevenlabs_key : true, file = `<p class="muted">${esc(r.file.split('/').pop())}${r.seconds ? ` · ${length(r.seconds)}` : ''}</p>`;
  if (r.status === 'transcribing') return one(`<h3>${t.transcribingH}</h3>${file}${bar()}<p class="muted">${t.transcribingP}</p>`);
  const remove = `<p class="an-remove">${lnk('removeRec', V.askRemove ? 'go' : '', V.askRemove ? t.removeSure : t.removeRec, 'danger')}${V.askRemove ? ` ${lnk('removeRec', 'no', t.removeNo)}` : ''}</p>`; // a recording the map does not quote yet can go
  if (r.status === 'no_audio') return one(`<h3>${t.noAudioH}</h3><p>${t.noAudioP}</p>${file}${remove}`);
  const head = r.status === 'failed' ? `<h3>${t.failedH}</h3>${file}<p class="an-note bad">${esc(r.error || '')}</p>` : r.status === 'interrupted' ? `<h3>${t.interruptedH}</h3>${file}<p>${t.interruptedP}</p>` : `<h3>${t.newH}</h3>${file}`;
  const blocked = !key && !r.already_paid;
  return one(`${head}${r.same_day_source ? `<p class="an-note">${esc(t.sameDay(shortName(r.same_day_source.name)))}</p>` : ''}
    ${blocked ? `<p class="an-note bad">${t.noKey}</p><div class="an-row">${btn('settings', '', t.openSettings, 'primary')}</div>` : `<div class="an-row"><label class="an-lbl" for="people">${t.people}</label><select class="an-in" id="people" data-keep>${[2, 3, 4, 5, 6, 1].map((n) => `<option>${n}</option>`).join('')}<option value="">${t.unknown}</option></select></div>
    <div class="an-row">${btn('transcribe', '', t.transcribe, 'primary big')}<span class="muted">${r.already_paid ? t.alreadyPaid : t.paid}</span></div>`}${remove}`);
}
/** Right after a talk recorded here: go through it now, or let the agent prepare everything and decide later. */
const fresh = (e) => !e.sid && !e.loose && e.rec?.live && e.rec.status === 'draft' && V.walk !== e.key;
function afterView(e) {
  const t = L(), r = e.rec, can = !!r.consent_live;
  return one(`<h3>${t.afterH}</h3>${r.summary ? `<p class="an-lead">${esc(r.summary)}</p>` : ''}
    <div class="an-row an-after">${btn('walk', e.key, t.walkGo, 'primary big')}${can ? btn('auto', r.id, t.autoGo, 'big') : ''}</div>
    <p class="muted">${can ? t.autoP : t.autoNoConsent}</p>
    <p class="an-remove">${lnk('removeRec', V.askRemove ? 'go' : '', V.askRemove ? t.removeSure : t.removeRec, 'danger')}${V.askRemove ? ` ${lnk('removeRec', 'no', t.removeNo)}` : ''}</p>`);
}
const speakerName = (d, id) => d.speakers[id]?.name || d.speakers[id]?.role || L().speaker(Object.keys(d.speakers).indexOf(id) + 1);
function draftView(e) {
  const t = L(), d = D.draft[e.rec.id], ids = d && Object.keys(d.speakers);
  if (!d) return one(`<p class="muted">${t.loading}</p>`);
  return `<div class="an-body" data-sc="d"><div class="an-text">${d.segments.map((s) => {
    const flags = d.flags.filter((f) => f.segment === s.id);
    let html = esc(s.text);
    for (const f of new Set(flags.map((x) => x.text))) html = html.split(esc(f)).join(`<mark class="hint">${esc(f)}</mark>`);
    const who = `<select class="an-sp s${ids.indexOf(s.speaker) % 3}" data-assign="${s.id}" aria-label="${t.changeSpeaker}" title="${t.changeSpeaker}">${ids.map((i) => `<option value="${i}"${i === s.speaker ? ' selected' : ''}>${esc(speakerName(d, i))}</option>`).join('')}<option value="new">${t.newSpeaker}</option></select>`;
    const body = V.ed === s.id ? `<textarea class="an-in" id="es-${s.id}" rows="3" data-keep>${esc(s.text)}</textarea><div class="an-acts">${btn('saveSeg', s.id, t.saveText, 'small primary')}${btn('split', s.id, t.split, 'small')}${s.text !== s.original ? btn('reset', s.id, t.original, 'small') : ''}${btn('editSeg', '', t.cancel, 'small ghost')}</div>`
      : `<p class="tx">${html}</p><div class="an-acts">${s.removed ? '' : lnk('editSeg', s.id, t.edit)}${lnk('rm', s.id, s.removed ? t.restore : t.remove)}${s.removed ? '' : flags.filter((f, i) => flags.findIndex((g) => g.text === f.text) === i).map((f) => lnk('cut', `${s.id}|${f.text}`, t.cut[f.kind])).join('')}</div>`;
    return `<div class="an-ln ${s.removed ? 'cut' : ''}" id="seg-${s.id}">${timeMark(s.t0, clock(s.t0), e.rec.id)}<div>${who}${body}</div></div>`;
  }).join('')}</div></div>`;
}
function saveForm(e) {
  const t = L(), d = D.draft[e.rec.id];
  if (!d) return '';
  const used = Object.keys(d.speakers).filter((id) => d.segments.some((s) => s.speaker === id && !s.removed)), removed = d.segments.filter((s) => s.removed).length;
  const list = D.files.find((f) => f.name === D.next);
  return `<div class="an-side2" data-sc="s">${used.map((id) => { const s = d.speakers[id]; return `<fieldset><legend class="an-lbl">${speakerName({ speakers: Object.fromEntries(Object.keys(d.speakers).map((k) => [k, {}])) }, id)}</legend><div class="an-who"><input class="an-in" id="n-${id}" data-who="${id}" data-keep placeholder="${t.firstName}" aria-label="${t.firstName}" value="${esc(s.name)}"><input class="an-in" id="r-${id}" data-who="${id}" data-keep placeholder="${t.role}" aria-label="${t.role}" value="${esc(s.role)}"></div><label class="an-ck"><input type="checkbox" id="m-${id}" data-who="${id}"${s.me ? ' checked' : ''}>${t.thatsMe}</label></fieldset>`; }).join('')}
    <div><label class="an-lbl" for="day">${t.day}</label><input class="an-in" type="date" id="day" data-day value="${d.date}">${e.rec.date_known || d.rev > 1 ? '' : `<small class="muted">${t.dayUnknown}</small>`}</div>
    ${d.flags.map((f) => `<button type="button" class="an-tag w" data-an="seg" data-a="${f.segment}">${t.flag[f.kind]} ${t.at} ${clock(f.t0)}</button>`).join('')}
    ${removed ? `<span class="muted">${t.removedN(removed)}</span>` : ''}
    ${list && list.date !== d.date ? `<label class="an-ck"><input type="checkbox" id="used" data-keep>${esc(t.usedList(list.title.split(' — ')[1] || list.title))}</label>` : ''}
    <label class="an-ck"><input type="checkbox" id="consent" data-keep>${t.consent}</label>${btn('save', '', t.saveTalk, 'primary')}${d.live ? (e.rec.file.endsWith('.jsonl') ? '' : lnk('transcribe', 'live', t.paidBetter)) : lnk('transcribe', 'again', t.again)}${e.rec.source_id ? '' : `${lnk('removeRec', V.askRemove ? 'go' : '', V.askRemove ? t.removeSure : t.removeRec, 'danger')}${V.askRemove ? lnk('removeRec', 'no', t.removeNo) : ''}`}</div>`;
}
function savedView(e) {
  const t = L(), free = e.rec?.draft && e.state === 'saved' && !listed(e.sid).length;
  return `<div class="an-body" data-sc="t-${e.sid}"><div class="an-text"><p class="an-row"><span class="an-tag n">${free ? t.canFix : t.fixed}</span>${free ? lnk('redo', e.key, t.fixAgain) : ''}</p>${e.rec?.auto ? `<p class="an-note">${t.autoNote}</p>` : ''}${transcript(e.sid, V.hl)}</div></div>`;
}
function runView(e) {
  const t = L(), run = D.run[e.sid], claude = !app.S.agentBackends.length ? false : app.S.agentBackends.includes('claude');
  if (e.state === 'running') {
    const r = D.ov.run, sum = Object.entries(r.counts).filter(([, n]) => n).map(([k, n]) => `${t.counts[k]}: ${n}`).join(', ');
    return one(`<h3>${t.runningH}</h3><p class="muted" aria-live="polite">${t.phase[r.phase] || ''}${sum ? ` (${sum})` : ''}</p>${bar({ reading: 1, proposing: 2, debrief: 3 }[r.phase] || 1)}<ul class="an-steps">${r.steps.slice(-5).map((s) => `<li>${esc(t.tools[s.tool] || String(s.tool).replaceAll('_', ' '))}${s.text ? `: <span>${esc(t.rel[s.text] || t.kinds[s.text] || s.text)}</span>` : ''}</li>`).join('')}</ul>${V.stopping ? btn('stop', '', t.stopping, 'no', true) : btn('stop', '', t.stop, 'no')}`);
  }
  const why = e.state === 'stopped' ? t.stoppedP : e.state === 'cut' ? t.cutP : e.state === 'error' ? t.errorP : t.runP;
  return one(`<h3>${t.runH}</h3><p>${why}</p>${e.state === 'error' && run?.error ? `<p class="an-note bad">${esc(run.error)}</p>` : ''}${D.busy ? `<p class="an-note">${esc(t.otherRun(shortName(D.ov.run.source)))}</p>` : ''}
    ${claude ? `<div class="an-row">${btn('run', '', run ? t.runAgain : t.runGo, 'primary big', D.busy)}</div>` : `<p class="an-note bad">${t.noAgent}</p>`}`);
}
function debriefView(e) {
  const t = L(), d = D.deb[e.sid];
  if (!d) return one(`<p class="muted">${t.loading}</p>`);
  if (!d.debrief) return one(`<h3>${t.noDebriefH}</h3><p class="muted">${t.noDebriefP}</p>`);
  const item = (x, good, n) => `<div class="an-deb"><div><span class="an-tag ${good ? 'g' : 'w'}">${good ? t.worked : t.improve}</span></div><p>${esc(x.text)}</p>${x.quote ? `<blockquote class="an-cit${V.hl?.text === x.quote ? ' on' : ''}" data-an="debQuote" data-a="${n}">${quoted(esc(x.quote))}<small>${esc([x.place?.time, x.place?.speaker].filter(Boolean).join(', '))} ${lnk('debTalk', n, t.inTalk, 'an-m')}</small></blockquote>` : ''}</div>`;
  const ready = d.prepared || [];
  const more = (x, n, tag, cls) => `<div class="an-deb"><div><span class="an-tag ${cls}">${esc(tag)}</span>${x.technique ? ` <small class="muted">${esc(x.technique)}</small>` : ''}</div><p>${esc(x.text)}${x.who || x.when ? ` <span class="muted">(${esc([x.who, x.when].filter(Boolean).join(', '))})</span>` : ''}</p>${x.quote ? `<blockquote class="an-cit${V.hl?.text === x.quote ? ' on' : ''}" data-an="debQuote" data-a="${n}">${quoted(esc(x.quote))}<small>${esc([x.place?.time, x.place?.speaker].filter(Boolean).join(', '))} ${lnk('debTalk', n, t.inTalk, 'an-m')}</small></blockquote>` : ''}</div>`;
  const agreed = (d.debrief.agreed || []).map((x, n) => more(x, `a${n}`, t.agreed, 'n')).join(''), sales = (d.debrief.sales || []).map((x, n) => more(x, `s${n}`, t.sales, 'n')).join('');
  return `<div class="an-body" data-sc="b"><div class="an-text"><p class="an-lead">${esc(d.debrief.summary)}</p>${agreed}${d.debrief.worked ? item(d.debrief.worked, true, -1) : ''}${d.debrief.improve.map((x, n) => item(x, false, n)).join('')}${sales}
    ${ready.length ? `<details class="an-more"><summary>${t.prepared} (${ready.length})</summary>${ready.map((q) => { const s = (q.fields.status || '').match(/^(answered|partly|not asked)(?:\s+[—-]\s+(.*))?/); return `<div class="an-q"><p>${esc(q.text)}</p>${s ? `<span class="an-tag ${s[1] === 'answered' ? 'g' : s[1] === 'partly' ? 'w' : 'n'}">${t.qStatus[s[1]]}</span>${s[2] ? `<small class="muted">${esc(s[2])}</small>` : ''}` : ''}</div>`; }).join('')}</details>` : ''}
    <div class="an-row an-end">${btn('step', 'questions', t.toQuestions, 'primary')}</div></div></div>`;
}
function questionsView() {
  const t = L(), q = D.q;
  if (!q) return `<div class="an-body"><div class="an-text">${V.form === 'list' ? `<h3>${t.next}</h3>${dateRow('', '', true)}<div class="an-row an-end">${btn('createList', '', t.create, 'primary')}${btn('form', '', t.cancel, 'ghost')}</div>` : `<h3>${t.noQuestionsH}</h3><p class="muted">${t.noQuestionsP}</p>${btn('form', 'list', t.create, 'primary')}`}</div></div>`;
  return `<div class="an-body" data-sc="q"><div class="an-text">${D.files.length > 1 ? `<div class="an-row an-lists"><label class="an-lbl" for="qfile">${t.list}</label><select class="an-in" id="qfile">${D.files.map((f) => `<option value="${esc(f.name)}"${f.name === q.name ? ' selected' : ''}>${esc([f.date || t.noDate, f.title.split(' — ')[1]].filter(Boolean).join(', '))}</option>`).join('')}</select></div>` : ''}
    ${dateRow(q.who, q.date || '', !q.date)}
    ${q.questions.map((x, i) => {
    const more = Object.entries(x.fields).filter(([k, v]) => t.qField[k] && v && !(k === 'status' && v.startsWith('(')) && !/^[0-9a-f]{8}-/.test(v));
    return `<div class="an-q2${x.closed ? ' closed' : ''}"><span class="n">${i + 1}</span><div><div class="an-qt" contenteditable="plaintext-only" role="textbox" aria-label="${t.questions} ${i + 1}" id="q-${x.id}" data-q="${x.id}" data-keep data-base="${esc(x.text)}">${esc(x.text)}</div>${V.more.has(x.text) ? `<dl class="an-dl">${more.map(([k, v]) => `<dt>${t.qField[k]}</dt><dd>${esc(v)}</dd>`).join('')}</dl>` : ''}</div>
      <span class="an-ibs">${more.length ? `<button type="button" class="an-ib" data-an="qmore" data-a="${esc(x.text)}" aria-expanded="${V.more.has(x.text)}" aria-label="${t.more}" title="${t.more}">⋯</button>` : ''}<button type="button" class="an-ib" data-an="qup" data-a="${i}" aria-label="${t.up}" title="${t.up}"${i ? '' : ' disabled'}>↑</button><button type="button" class="an-ib" data-an="qdel" data-a="${x.id}" aria-label="${t.del}" title="${t.del}">×</button></span></div>`;
  }).join('') || `<p class="muted">${t.noneYet}</p>`}
    <form class="an-row an-add" data-form="qadd"><input class="an-in" id="nq" data-keep placeholder="${t.newQuestion}" aria-label="${t.newQuestion}"><button class="btn"${V.busy ? ' disabled' : ''}>${t.add}</button></form>
    ${q.documents.length ? `<h3>${t.documents}</h3>${q.documents.map((d) => `<p class="an-doc">${esc(d)}</p>`).join('')}` : ''}</div></div>`;
}
const dateRow = (who, date, open) => { const t = L(); return `<div class="an-row an-when"><div class="an-qwho"><label class="an-lbl" for="qw">${t.who}</label><input class="an-in" id="qw" data-qwho data-keep value="${esc(who)}"></div><div><label class="an-lbl" for="qd">${t.date}</label><input class="an-in" type="date" id="qd" data-qdate data-keep value="${date}"></div></div><label class="an-ck"><input type="checkbox" id="qopen" data-qopen${open ? ' checked' : ''}>${t.dateOpen}</label>`; };

function homeView() {
  const t = L(), rows = [], es = entries(), row = (a, b, c) => rows.push(`<div class="an-wait"><b>${esc(a)}</b><span class="muted">${esc(b)}</span>${c}</div>`);
  if (D.error) return `${head(t.waiting)}${one(`<h3>${t.loadFailed}</h3><p class="an-note bad">${esc(D.error.message)}</p>${btn('reload', '', t.retry, 'primary')}`)}`;
  if (!D.ready) return `${head(t.waiting)}${one(`<p class="muted">${t.loading}</p>`)}`;
  let first = true;
  const go = (e, text) => { const b = btn('conv', e.key, text, first ? 'primary' : ''); first = false; return b; };
  for (const e of es) {
    if (e.state === 'running') row(e.title, t.rowRunning, go(e, t.open));
    else if (e.left.length) row(e.title, t.proposalsN(e.left.length) + (e.rec?.auto ? ` · ${t.rowAuto}` : ''), go(e, t.review));
    else if (!isSaved(e) && e.state !== 'no_audio') row(e.title, e.state === 'draft' && e.rec.live ? t.rowLive : { new: t.rowNew, draft: t.rowDraft }[e.state] || t.status[e.state], go(e, e.state === 'draft' && !e.rec.live ? t.check : t.open));
    else if (['stopped', 'error', 'cut'].includes(e.state) || (e.state === 'saved' && e.rec?.draft)) row(e.title, e.state === 'saved' ? t.rowSaved : t.status[e.state], go(e, t.open));
  }
  const empty = es.length ? '' : `<h3>${t.emptyH}</h3><p class="muted">${t.emptyP}</p><div class="an-row">${btn('upload', '', V.uploading ? t.uploading : t.addRecording, 'primary', V.uploading)}</div>`;
  const list = D.files.find((f) => f.name === D.next);
  row(t.next, list ? `${list.date || t.noDate}, ${t.questionsN(list.open)}` : t.noList, btn('questions', '', list ? t.questions : t.prepare));
  return `${head(t.waiting)}<div class="an-body" data-sc="h"><div class="an-text">${empty}${rows.join('')}</div></div>`;
}

// ---------- page ----------
const head = (name, sub = '') => `<div class="an-hd"><div><h2>${esc(name)}</h2>${sub ? `<span class="sub">${esc(sub)}</span>` : ''}</div><span class="an-m an-go">${btn('sheet', 'agent', L().agent, 'small')}${btn('sheet', 'map', L().map, 'small')}</span></div>`;
function nav() {
  const t = L(), es = entries();
  const item = (name, a, text, sub, n, on) => `<button type="button" class="nav-item" data-an="${name}" data-a="${esc(a)}"${on ? ' aria-current="page"' : ''}><span class="lbl">${esc(text)}${sub ? `<small>${esc(sub)}</small>` : ''}</span>${n ? `<span class="an-cnt">${n}</span>` : ''}</button>`;
  const todo = D.props.filter((p) => !decided.has(p.id)).length + es.filter((e) => !isSaved(e) && !['no_audio', 'transcribing'].includes(e.state)).length + es.filter((e) => e.state === 'saved' && e.rec?.draft).length;
  const inConv = V.mode === 'analysis' && V.view === 'conv', cur = entry();
  const sub = (e) => (isSaved(e) ? (['running', 'stopped', 'error', 'cut'].includes(e.state) ? t.status[e.state] : e.state === 'done' && !e.left.length ? `${day(e.date)}${e.date ? ' · ' : ''}${t.allDone}` : day(e.date)) : e.state === 'draft' && e.rec.live ? t.rowLive : t.status[e.state]);
  const talks = es.filter((e) => !e.other); // proposals of documents are under What is waiting and at the document in the library
  const some = allMeetings || talks.length <= 6 ? talks : talks.filter((e, i) => i < 5 || (inConv && cur?.key === e.key));
  return `${item('home', '', t.waiting, '', todo, V.mode === 'analysis' && V.view === 'home' && !V.full)}<p class="nav-h">${app.T().meetings}</p>${some.map((e) => item('conv', e.key, e.title, sub(e), e.left.length, inConv && cur?.key === e.key)).join('') || `<p class="an-none">${D.ready ? app.T().noMeetings : t.loading}</p>`}${some.length < talks.length ? lnk('allMeetings', '', app.T().allMeetings(talks.length), 'an-all') : ''}
    <div class="an-addrec">${lnk('upload', '', V.uploading ? t.uploading : t.addRecording)}${lnk('questions', '', `${t.questions}${D.files.find((f) => f.name === D.next)?.date ? ` · ${D.files.find((f) => f.name === D.next).date}` : ''}`)}</div>`;
}
function main() {
  const t = L(), e = entry();
  if (V.view === 'home' || D.error || !D.ready) return homeView();
  if (!e) return V.step === 'questions' ? head(t.next, D.q?.date || (D.q ? t.noDate : '')) + questionsView() : homeView();
  const open = !isSaved(e);
  const steps = `<div class="an-steps4">${Object.entries(t.steps).map(([k, name]) => `<button type="button" data-an="step" data-a="${k}"${V.step === k ? ' aria-current="step"' : ''}${(open && (k === 'props' || k === 'debrief')) || (e.loose && k !== 'props') ? ' disabled' : ''}>${name}${k === 'props' && e.left.length ? `<span class="an-cnt">${e.left.length}</span>` : ''}</button>`).join('')}</div>`;
  const body = V.step === 'questions' ? questionsView()
    : V.step === 'talk' ? (fresh(e) ? afterView(e) : editingDraft(e) ? draftView(e) : open ? recordingView(e) : savedView(e))
      : e.state === 'running' ? runView(e) : V.step === 'debrief' ? debriefView(e)
        : listed(e.sid).length || e.state === 'done' ? proposalView(e) : runView(e);
  return head(e.title, [day(e.date), length(e.rec?.seconds)].filter(Boolean).join(' · ')) + steps + body;
}
const editingDraft = (e) => !!e.rec?.draft && e.state === (e.sid ? 'saved' : 'draft') && (!e.sid || V.redo === e.key);
function context() { // the first tab of the panel: what belongs to the open step
  const e = entry();
  if (V.view !== 'conv' || !e || V.step === 'questions') return null;
  if (V.step === 'talk') return editingDraft(e) && !fresh(e) ? 'save' : null;
  return e.sid && (V.step === 'debrief' || openProposal() || D.src[e.sid]) ? 'talk' : null;
}
const tab = () => { const want = V.sheet || V.panel; return want === 'ctx' && !context() ? 'agent' : want === 'map' && V.full === 'map' ? 'agent' : want; };
function around(p) { // which nodes the small map shows for a proposal, or why it shows none
  if (!p) return { text: L().mapNone };
  if (p.item === 'link') return { ids: [p.ends.source.id, p.ends.target.id] };
  if (p.problem) return { ids: [p.problem.id] };
  if (['source', 'solution', 'trial'].includes(p.type)) return { text: L().mapOff };
  return p.links.length || p.change || decided.has(p.id) ? { ids: [p.id] } : { text: L().mapLoose };
}

/** Replace the content of a place on the page without losing what the FDE is typing there. */
export function put(el, html) {
  if (el.was === html) return;
  const typed = new Map([...el.querySelectorAll('[data-keep]')].map((x) => [x.id, x])), focus = document.activeElement, scroll = new Map([...el.querySelectorAll('[data-sc]')].map((x) => [x.dataset.sc, x.scrollTop]));
  const base = (x) => x.dataset.base ?? (x.type === 'checkbox' ? x.defaultChecked : x.tagName === 'SELECT' ? x.options.length : x.defaultValue);
  const read = (x) => (x.isContentEditable ? x.textContent : x.type === 'checkbox' ? x.checked : x.value);
  const old = [...typed].map(([id, x]) => [id, base(x), read(x)]), at = focus && el.contains(focus) && focus.id ? [focus.id, focus.selectionStart, focus.selectionEnd] : null;
  el.innerHTML = html; el.was = html;
  for (const [id, b, v] of old) {
    const x = document.getElementById(id);
    if (!x || base(x) !== b || read(x) === v) continue;
    if (x.isContentEditable) x.textContent = v; else if (x.type === 'checkbox') x.checked = v; else x.value = v;
  }
  el.querySelectorAll('[data-sc]').forEach((x) => { if (scroll.has(x.dataset.sc)) x.scrollTop = scroll.get(x.dataset.sc); });
  if (at) { const x = document.getElementById(at[0]); x?.focus({ preventScroll: true }); if (at[1] != null) try { x.setSelectionRange(at[1], at[2]); } catch { /* not a text field */ } }
}

function draw() {
  const t = L(), on = V.mode === 'analysis', b = document.body;
  b.dataset.mode = V.mode;
  put($('anNav'), nav());
  if (!on) return;
  keep.set('fde-analysis', { mode: V.mode, view: V.view, key: V.key, step: V.step, prop: V.prop });
  const which = tab(), ctx = context(), p = openProposal(), e = entry();
  b.dataset.full = V.full ? 'yes' : 'no';
  b.dataset.panel = (V.full ? V.fullPanel : V.panelOpen) ? 'open' : 'closed';
  b.dataset.sheet = V.sheet ? 'yes' : ctx === 'save' && !V.full ? 'below' : 'no';
  put($('anMain'), main());
  // back from the whole map (or a tab) to the same place
  const here = p ? title(p) : V.view === 'conv' && e ? e.title : V.step === 'questions' && V.view !== 'home' ? t.questions : t.waiting;
  put($('anBack'), V.full ? `${btn('closeFull', '', `‹ ${t.backTo(here)}`, 'small')}<span class="an-m">${btn('sheet', 'agent', t.agent, 'small')}</span>` : '');
  // panel
  const tabs = [...(ctx ? [['ctx', ctx === 'save' ? t.save : t.ctx]] : []), ['agent', t.agent], ...(V.full === 'map' ? [] : [['map', t.map]])];
  put($('anTabs'), `${V.sheet ? `<button type="button" class="btn small" data-an="closeSheet">‹ ${t.back}</button>` : ''}<div role="tablist">${tabs.map(([k, n]) => `<button type="button" role="tab" data-an="panel" data-a="${k}" aria-selected="${which === k}">${n}</button>`).join('')}</div><button type="button" class="live-hide an-d" data-an="fold" title="${t.hidePanel}" aria-label="${t.hidePanel}">⟩</button>`);
  put($('anStrip'), tabs.map(([k, n]) => `<button type="button" data-an="panel" data-a="${k}">${n}</button>`).join(''));
  $('anCtx').hidden = which !== 'ctx'; $('anChat').hidden = which !== 'agent'; $('anMap').hidden = which !== 'map';
  const hit = activeQuote();
  put($('anCtx'), ctx === 'save' ? saveForm(e) : ctx === 'talk' ? `<div class="an-ctx" data-sc="x">${hit && hit.source_id && hit.source_id !== e.sid ? `<p class="an-lbl">${esc(shortName(D.src[hit.source_id]?.name || ''))}</p>` : ''}${transcript(hit?.source_id || e.sid, hit, p ? quotesOf(p).filter((q) => q.source_id === (hit?.source_id || e.sid)) : [])}</div>` : '');
  drawChat(here, p, e);
  drawMap(which, p);
  put($('anOver'), V.dlg ? `<div class="an-dlg" role="dialog" aria-modal="true"><div>${V.dlg()}</div></div>` : '');
  const mark = `${which}|${p?.id}|${hit?.text}|${hit?.source_id}|${!!D.src[hit?.source_id]}|${V.sheet}`;
  if (mark !== lastHit) {
    lastHit = mark;
    const box = document.querySelector('#anCtx .an-ctx'), line = box?.querySelector('.hit');
    if (line) box.scrollTop = line.offsetTop - box.offsetTop - 90;
  }
}

// ---------- the agent chat: the nodes of the Live mode, moved into the panel ----------
function drawChat(here, p, e) {
  const t = L(), S = app.S, list = S.conversations.length ? S.conversations : [{ id: 'main', title: '' }];
  put($('anThreads'), `<select class="an-in" id="anThread" aria-label="${t.chat}">${list.map((c) => `<option value="${esc(c.id)}"${c.id === S.conv ? ' selected' : ''}>${esc(app.displayConvTitle(c))}</option>`).join('')}</select><button type="button" class="an-ib" data-an="newChat" title="${t.newChat}" aria-label="${t.newChat}">+</button>`);
  const off = S.settings && !S.agentBackends.length;
  put($('anSees'), off ? `<span class="an-note bad">${t.noChat}</span>` : (p || (V.view === 'conv' && e)) ? esc(t.sees(here)) : '');
  if (p) $('msg').placeholder = t.askOpen; else if ($('msg').placeholder === t.askOpen) $('msg').placeholder = t.msgPh || $('msg').dataset.ph || '';
}
function moveChat(into) {
  if (into) { $('anThreads').after($('chatScroll')); $('anSees').after($('form')); $('msg').dataset.ph = $('msg').placeholder; } else {
    document.querySelector('.pane-chat').append($('chatScroll')); document.querySelector('section.work').append($('form'));
    if ($('msg').dataset.ph) $('msg').placeholder = $('msg').dataset.ph;
  }
}
/** What is open, for the message being sent: read at the click, checked by the server (POST /api/chat). */
app.hooks.context = (scope) => {
  if (V.mode !== 'analysis' || V.view !== 'conv') return null;
  const e = entry(), p = openProposal();
  if (!e) return null;
  return { scope, source_id: e.sid || null, recording_id: e.sid ? null : e.rec?.id || null, proposal_id: p && !decided.has(p.id) ? p.id : null };
};

// ---------- map ----------
function drawMap(which, p) {
  const t = L(), want = around(p), frame = $('anMapFrame');
  put($('anMapText'), want.ids ? `<span class="muted">${decided.has(p.id) ? '' : p.problem ? t.mapValue : t.mapHint}</span>` : `<p class="muted">${want.text}</p>`);
  put($('anMapGo'), btn('fullMap', '', t.wholeMap, 'small'));
  frame.hidden = !want.ids;
  if (which !== 'map' || !want.ids || !(V.sheet || b4(V))) return;
  const src = `${BASE}/view/index.html?v=${mapVersion}-${want.ids.join('-').slice(0, 80)}#around=${want.ids.join(',')}&${app.mapTheme()}`;
  if (frame.getAttribute('src') !== src) frame.setAttribute('src', src);
}
const b4 = (v) => (v.full ? v.fullPanel : v.panelOpen);
const mapNode = () => { const p = openProposal(); return p ? around(p).ids?.[0] : null; };
function focusMap() { const id = mapNode(); if (V.full === 'map' && id) $('mapFrame').contentWindow.postMessage({ fde: 'focus', id }, '*'); }
$('mapFrame').addEventListener('load', focusMap);
/** The map shows a decision at once; the page with the map is made again a moment later. */
const onMap = (ids, review) => { for (const f of ['mapFrame', 'anMapFrame']) for (const id of ids) $(f)?.contentWindow?.postMessage({ fde: 'review', id, review }, '*'); };

let inside = false; // our own call of app.show
const showPane = (p) => { inside = true; try { app.show(p); } finally { inside = false; } $('form').hidden = false; }; // the chat stays in the panel
function openFull(pane) { V.full = pane; V.fullPanel = false; V.sheet = null; showPane(pane); deselect(pane); draw(); focusMap(); }
function closeFull() { V.full = null; showPane('chat'); deselect(); draw(); }
const deselect = (except) => document.querySelectorAll('.ttab[data-p]').forEach((x) => x.setAttribute('aria-selected', String(x.dataset.p === except)));
window.addEventListener('fde:show', (ev) => {
  if (V.mode !== 'analysis' || inside) return;
  ev.preventDefault();
  const { pane, auto } = ev.detail;
  if (auto) { if (V.full) { if (document.querySelector(`.ttab[data-p="${CSS.escape(V.full)}"]`)) { showPane(V.full); deselect(V.full); } else closeFull(); } return; }
  document.body.classList.remove('nav-open');
  if (pane === 'chat') openPanel('agent'); else openFull(pane);
});

// ---------- moving around ----------
const phone = () => matchMedia('(max-width: 820px)').matches;
function openPanel(which) {
  if (phone()) V.sheet = which; else { V.panel = which; if (V.full) V.fullPanel = true; else V.panelOpen = true; }
  draw();
  if (which === 'agent' && !phone()) $('msg').focus();
}
function goto(changes) {
  if (V.full) closeFull();
  enter();
  Object.assign(V, { form: null, sum: false, hl: null, ed: null, redo: null, sheet: null, dlg: null }, changes);
  document.body.classList.remove('nav-open');
  draw(); refresh();
}
function enter() {
  if (V.mode === 'analysis') return;
  const pane = app.current();
  origin = { scope: app.S.conv, pane, place: app.chatPlace() };
  V.mode = 'analysis'; V.full = null; V.sheet = null;
  document.body.classList.remove('nav-open', 'mobile-trans');
  document.body.dataset.mode = 'analysis';
  moveChat(true); showPane('chat'); deselect(); draw();
  app.toPlace(origin.place);
}
/** The one way back, for the button, Esc on a phone, the left bar and the recording that has just finished. */
async function leave(pane = null) {
  if (V.mode !== 'analysis') return;
  const from = origin || { scope: app.S.conv, pane: 'chat', place: null }, same = from.scope === app.S.conv;
  player.pause();
  V.mode = 'live'; V.full = null; V.sheet = null; origin = null;
  document.body.dataset.mode = 'live';
  moveChat(false);
  keep.set('fde-analysis', { ...keep.get('fde-analysis', {}), mode: 'live' });
  $('msg').placeholder = app.T().msgPh;
  draw(); app.show(pane || from.pane || 'chat');
  if (same) app.toPlace(from.place); else if (!pane) await app.switchConversation(from.scope); // another thread was opened beside the meeting
  window.dispatchEvent(new CustomEvent('fde:left'));
}
window.addEventListener('fde:leave', (e) => leave(e.detail?.back ? null : 'chat'));
/** Open a meeting from the sources, the library or the end of a recording. */
export function openMeeting(item) {
  const key = item.source_id || item.recording_id;
  goto({ view: 'conv', key, step: item.source_id ? 'props' : 'talk', prop: null, panel: 'ctx' });
}
/** The talk that just ended opens on its own: the summary, and the choice between going through it now and later. */
export async function openRecorded(stamp) {
  await refresh();
  const r = D.recs.find((x) => x.id.startsWith(stamp));
  if (!r) return false;
  V.walk = null; goto({ view: 'conv', key: r.source_id || r.id, step: r.source_id ? 'props' : 'talk', prop: null, panel: 'ctx' });
  return true;
}
export const isOpen = () => V.mode === 'analysis';
export const backTo = () => origin;
export const meetings = () => entries().filter((e) => !e.other);
/** How many proposals of a document or a note wait for a decision. */
export const toDecide = (sid) => (sid && D.ready ? waiting(sid).length : 0);
export const openWaiting = () => A.home();

// ---------- edits of the transcript and the questions, one after another ----------
let editing = null;
function editDraft(ops) {
  const id = entry().rec.id;
  editing = (editing || Promise.resolve()).then(async () => {
    try { D.draft[id] = await req(`recordings/${id}/edit`, { rev: D.draft[id].rev, ops }); } catch (e) {
      toast(e.message, 6000);
      if (e.code === 'stale') D.draft[id] = await req(`recordings/${id}`);
    }
  }).catch((e) => toast(e.message)).then(() => { draw(); });
  const mine = editing; mine.then(() => { if (editing === mine) editing = null; });
  return mine;
}
let asking = Promise.resolve();
function editQuestions(ops) {
  asking = asking.then(async () => { D.q = await req(`questions/${encodeURIComponent(D.q.name)}/edit`, { rev: D.q.rev, ops }); })
    .catch(async (e) => { toast(e.message, 6000); await refresh(); }).then(() => draw());
  return asking;
}
const segment = (id) => D.draft[entry().rec.id].segments.find((s) => s.id === id);
const plain = (s) => s.replace(/\s+/g, ' ').trim();
function parseNumber(v) {
  let s = v.replace(/[\s  ]/g, '');
  s = app.S.lang === 'pl' ? (s.includes(',') ? s.replace(/\./g, '').replace(',', '.') : s) : s.replace(/,/g, '');
  return s && Number.isFinite(Number(s)) ? Number(s) : null;
}

// ---------- decisions ----------
function nextAfter(id, e) {
  const all = listed(e.sid), i = all.findIndex((p) => p.id === id), rest = [...all.slice(i + 1), ...all.slice(0, i)].find((p) => !decided.has(p.id) && p.id !== id);
  return rest?.id || null;
}
async function decide(id, decision, extra = {}) {
  const was = V.prop, e = entry(), item = D.props.find((p) => p.id === id);
  const { results } = await settle('proposals/decide', { decisions: [{ id, rev: item.rev, decision, ...extra }] });
  decided.set(id, { item: { ...item, title: extra.changes?.name || item.title, fields: { ...item.fields, ...extra.changes } }, decision, reason: extra.reason });
  for (const other of results[0].also || []) { const p = D.props.find((x) => x.id === other); if (p && !decided.has(other)) decided.set(other, { item: p, decision, reason: decision === 'reject' ? L().withProblem : undefined }); }
  corrected.delete(id); typed.delete(id);
  onMap([id, ...(results[0].also || [])], decision === 'approve' ? 'approved' : 'rejected');
  if (V.prop === was) { V.prop = nextAfter(id, e); V.form = null; V.hl = null; }
  await refresh();
  toast(`${decision === 'approve' ? L().approved : L().rejected}: ${title(item)}`.slice(0, 90), 7000, L().undo, () => A.undo(`d:${results[0].decision_id}`));
}
async function transcribe(confirm) {
  const e = entry(), n = Number($('people')?.value) || null;
  V.dlg = null;
  try {
    await req(`recordings/${e.rec.id}/transcribe`, { speakers: n, confirm });
    delete D.draft[e.rec.id]; V.ed = null;
  } catch (err) {
    if (confirm || !['already_transcribed', 'audio_incomplete'].includes(err.code)) throw err;
    askAgain(err);
  }
  await refresh();
}
function askAgain(err) {
  V.dlg = () => { const t = L(); return err.code === 'audio_incomplete' ? `<h3>${t.incompleteH}</h3><p>${esc(err.message)}</p><div class="an-row">${btn('transcribeGo', '', t.incompleteGo, 'no')}${btn('closeDlg', '', t.cancel, 'primary')}</div>`
    : err.data.reason === 'live' ? `<h3>${t.paidBetter}</h3><p>${t.againWhy.live}</p><div class="an-row"><label class="an-lbl" for="people">${t.people}</label><select class="an-in" id="people" data-keep>${[2, 3, 4, 5, 6, 1].map((n) => `<option>${n}</option>`).join('')}<option value="">${t.unknown}</option></select></div><div class="an-row">${btn('transcribeGo', '', t.transcribe, 'no')}${btn('closeDlg', '', t.keep, 'primary')}</div>`
    : `<h3>${t.againH}</h3><p>${t.againWhy[err.data.reason] || ''}</p><div class="an-row">${btn('transcribeGo', '', t.again, 'no')}${btn('closeDlg', '', t.keep, 'primary')}</div>`; };
}
async function saveTalk(confirmFlags) {
  await editing;
  const t = L(), e = entry(), d = D.draft[e.rec.id], used = new Set(d.segments.filter((s) => !s.removed).map((s) => s.speaker));
  if ([...used].some((id) => !d.speakers[id].name && !d.speakers[id].role)) { toast(t.needNames); $(`n-${[...used].find((id) => !d.speakers[id].name && !d.speakers[id].role)}`)?.focus(); return; }
  if (!$('consent').checked) { toast(t.needConsent); $('consent').focus(); return; }
  V.dlg = null;
  try {
    const r = await req(`recordings/${e.rec.id}/save`, { rev: d.rev, consent: true, confirm_flags: confirmFlags, questions_file: $('used')?.checked ? D.next : undefined });
    delete D.draft[e.rec.id]; delete D.src[r.source_id];
    Object.assign(V, { key: r.source_id, step: 'props', redo: null, ed: null, prop: null });
    toast(t.talkSaved);
  } catch (err) {
    if (err.code !== 'open_flags') throw err;
    V.dlg = () => `<h3>${t.flagsH}</h3><p>${t.flagsP}</p><ul class="an-list">${err.data.flags.map((f) => `<li><span class="an-tm">${clock(f.t0)}</span> <mark class="hint">${esc(f.text)}</mark></li>`).join('')}</ul><div class="an-row">${btn('closeDlg', '', t.flagsBack, 'primary')}${btn('saveFlags', '', t.flagsKeep, 'no')}</div>`;
    return;
  }
  await refresh();
}
async function run(confirm) {
  const e = entry();
  V.dlg = null;
  try { await req('run', { source_id: e.sid, confirm }); V.step = 'props'; V.prop = null; V.stopping = false; } catch (err) {
    if (err.code !== 'already_analysed' || confirm) throw err;
    // stopped or failed: the button already said "again"; a finished run asks first
    if (err.data.last_run !== 'done') return run(true);
    V.dlg = () => { const t = L(), cost = D.run[e.sid]?.cost_usd; return `<h3>${t.twiceH}</h3><p>${t.twiceP}${cost ? ` ${t.cost(cost.toFixed(2))}` : ''}</p><div class="an-row">${btn('runGo', '', t.runAgain, 'no')}${btn('closeDlg', '', t.cancel, 'primary')}</div>`; };
    return undefined;
  }
  return refresh();
}

const A = {
  allMeetings: () => { allMeetings = true; draw(); },
  home: () => goto({ view: 'home', panel: 'ctx' }),
  conv: (key) => { const e = entries().find((x) => x.key === key); goto({ view: 'conv', key, step: e && isSaved(e) ? 'props' : 'talk', prop: null, panel: 'ctx' }); },
  questions: () => goto({ view: entry() ? 'conv' : 'questions', step: 'questions', qfile: null, panel: 'ctx' }),
  step: (step) => { const same = V.prop; goto({ step, panel: 'ctx', prop: same }); },
  reload: () => { D.ready = false; D.error = null; draw(); refresh(); },
  settings: () => app.openSettings(),
  walk: (key) => { V.walk = key; draw(); },
  auto: (rid) => act(async () => { const r = await req(`recordings/${rid}/auto`, {}); delete D.draft[rid]; Object.assign(V, { key: r.source_id, step: 'props', prop: null, ed: null }); toast(L().autoStarted(r.cut)); await refresh(); }),
  removeRec: (a) => {
    if (a !== 'go') { V.askRemove = a !== 'no'; draw(); return; }
    const file = entry().rec.file, stem = file.split('/').pop().replace(/\.[^.]+$/, ''); // the library's name for it (library.py rec_key)
    const ref = `rec:${/^\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?$/.test(stem) ? stem : file.replace(/^raw\//, '')}`;
    V.askRemove = false;
    act(async () => { await app.api('/api/library/remove', { ref }); app.toast(L().removedRec); window.dispatchEvent(new CustomEvent('fde:leave')); app.show('chat'); await refresh(); });
  },
  panel: (k) => { if (V.sheet) { V.sheet = k; draw(); } else openPanel(k); },
  fold: () => { if (V.full) V.fullPanel = false; else V.panelOpen = false; draw(); },
  sheet: (k) => openPanel(k), closeSheet: () => { V.sheet = null; draw(); },
  fullMap: () => openFull('map'), closeFull,
  closeDlg: () => { V.dlg = null; draw(); },
  newChat: () => app.newThread(),
  play: (a) => { const [rid, ms] = a.split(':'), src = `${BASE}/api/analysis/recordings/${rid}/audio`, at = Number(ms) / 1000; if (!player.paused && player.dataset.at === a) { player.pause(); return; } if (!player.src.endsWith(src)) player.src = src; player.dataset.at = a; player.currentTime = at; player.play().catch(() => {}); },
  // recording
  upload: () => $('anFile').click(),
  transcribe: (a) => (a === 'again' || a === 'live' ? (askAgain({ code: 'already_transcribed', data: { reason: a === 'live' ? 'live' : 'transcribed' } }), draw()) : act(() => transcribe(entry().rec.status === 'interrupted'))),
  transcribeGo: () => act(() => transcribe(true)),
  editSeg: (id) => { V.ed = id || null; draw(); $(`es-${id}`)?.focus(); },
  saveSeg: (id) => { const v = plain($(`es-${id}`).value); V.ed = null; if (v !== segment(id).text) editDraft([{ op: 'text', id, text: v }]); else draw(); },
  split: (id) => { const x = $(`es-${id}`), text = plain(x.value), at = plain(x.value.slice(0, x.selectionStart)).length; if (!at || at >= text.length) { toast(L().splitHint); x.focus(); return; } V.ed = null; editDraft([...(text !== segment(id).text ? [{ op: 'text', id, text }] : []), { op: 'split', id, at }]); },
  reset: (id) => { V.ed = null; editDraft([{ op: 'reset', id }]); },
  rm: (id) => editDraft([{ op: segment(id).removed ? 'restore' : 'remove', ids: [id] }]),
  cut: (a) => { const i = a.indexOf('|'); editDraft([{ op: 'cut', id: a.slice(0, i), fragment: a.slice(i + 1) }]); },
  seg: (id) => { const x = $(`seg-${id}`); x?.scrollIntoView({ block: 'center', behavior: 'smooth' }); },
  redo: (key) => { V.redo = key; draw(); refresh(); },
  save: () => act(() => saveTalk(false)), saveFlags: () => act(() => saveTalk(true)),
  // agent run
  run: () => act(() => run(false)), runGo: () => act(() => run(true)),
  stop: () => act(async () => { V.stopping = true; try { await req('run/stop', {}); } catch (e) { V.stopping = false; throw e; } }),
  // proposals
  summary: () => { V.sum = true; V.form = null; draw(); },
  pickOne: (id) => { V.sum = false; V.prop = id; V.form = null; V.hl = null; draw(); sourceOfQuote().then(draw); },
  go: (n) => { const e = entry(), all = listed(e.sid), i = all.indexOf(pick(e)); V.prop = all[(i + Number(n) + all.length) % all.length].id; V.form = null; V.hl = null; draw(); sourceOfQuote().then(draw); },
  form: (k) => { if (!k) typed.delete(openProposal()?.id); V.form = k || null; draw(); document.querySelector('.an-form .an-in')?.focus(); },
  why: (w) => { const x = document.querySelector('[data-why]'); x.value = w; keepTyped(x); x.focus(); },
  recall: (id) => { typed.recall(D.props.find((p) => p.id === id)); V.form = 'fix'; draw(); document.querySelector('.an-form .an-in')?.focus(); },
  dropFix: (id) => { typed.delete(id); draw(); },
  approve: (id) => act(() => decide(id, 'approve')),
  fixGo: (id) => {
    const item = D.props.find((p) => p.id === id), out = {};
    for (const x of document.querySelectorAll('.an-form [data-f]')) {
      const k = x.dataset.f, old = k === 'name' ? item.title : item.fields[k];
      let v = k === 'aliases' ? x.value.split(',').map((s) => s.trim()).filter(Boolean) : typeof old === 'number' || k === 'low' || k === 'high' ? parseNumber(x.value) : x.value.trim();
      if (v === null) { toast(L().badNumber); x.focus(); return; }
      if (v === '' && old == null) v = old;
      if (v === '' && k !== 'name') v = null;
      if (JSON.stringify(v) !== JSON.stringify(old ?? null) && !(v === undefined)) out[k] = v;
    }
    act(() => decide(id, 'approve', { changes: out }));
  },
  reject: (id) => { const x = document.querySelector('.an-form [data-why]'), reason = x.value.trim(); if (!reason) { toast(L().needWhy); x.focus(); return; } act(() => decide(id, 'reject', { reason })); },
  undo: (what) => act(async () => { // 'd:' one decision, 'b:' a group approved together, otherwise the last decision on this element
    const [kind, key] = /^[db]:/.test(what) ? [what[0], what.slice(2)] : ['', what];
    const back = kind ? await settle('proposals/undo', kind === 'd' ? { decision_id: key } : { batch: key }) : (await settle('proposals/decide', { decisions: [{ id: key, decision: 'reopen' }] })).results[0];
    for (const { id } of back.restored) { decided.delete(id); corrected.delete(id); D.props = D.props.filter((p) => p.id !== id); }
    onMap(back.restored.map((x) => x.id), 'proposed');
    const first = back.restored[0].id;
    if (openProposal() || V.step === 'props') { V.prop = first; V.form = null; V.sum = false; }
    toast(back.status_only ? L().undoneStatus : L().undone, back.status_only ? 8000 : 2600);
    await refresh();
    for (const { id, changes } of back.restored) { // what the FDE had corrected is a text to go on with, not something to write again
      const p = changes && D.props.find((x) => x.id === id); if (!p) continue;
      typed.set(p, Object.fromEntries(Object.entries(changes).map(([k, v]) => [k, v ?? '']))); if (openProposal()?.id === id) V.form = 'fix';
    }
    if (V.dlg) await showDecisions();
  }),
  quote: (i) => { V.hl = quotesOf(openProposal())[i]; if (!phone()) { V.panel = 'ctx'; V.panelOpen = true; } draw(); sourceOfQuote().then(draw); },
  inTalk: (i) => { V.hl = quotesOf(openProposal())[i]; openPanel('ctx'); sourceOfQuote().then(draw); },
  linkQuote: (id) => { const all = alike(id).map((l) => l.quote); V.hl = all[(all.indexOf(V.hl) + 1) % all.length]; // again: the next quote
    openPanel('ctx'); sourceOfQuote().then(draw); },
  debQuote: (i) => { const d = D.deb[entry().sid].debrief, x = i === '-1' ? d.worked : i[0] === 'a' ? d.agreed[i.slice(1)] : i[0] === 's' ? d.sales[i.slice(1)] : d.improve[i]; V.hl = { text: x.quote, place: x.place, source_id: entry().sid }; if (!phone()) { V.panel = 'ctx'; V.panelOpen = true; } draw(); },
  debTalk: (i) => { A.debQuote(i); openPanel('ctx'); },
  unlink: (id) => { const l = openProposal().links.find((x) => x.id === id); V.dlg = () => { const t = L(); return `<h3>${t.unlinkH}</h3><p>${esc((l.outgoing ? t.rel : t.relIn)[l.relation] || l.relation)}: <b>${esc(l.other.name)}</b></p>${unlinkQuotes(id)}${whyForm(id)}<div class="an-row">${btn('unlinkGo', id, t.reject, 'no')}${btn('closeDlg', '', t.cancel, 'ghost')}</div>`; }; draw(); document.querySelector('.an-dlg [data-why]').focus(); },
  unlinkGo: (id) => { const x = document.querySelector('.an-dlg [data-why]'), reason = x.value.trim(); if (!reason) { toast(L().needWhy); x.focus(); return; } act(async () => { const done = await settle('proposals/reject-link', { ids: openOf(id).map((l) => l.id), reason }); V.dlg = null; V.hl = null; await refresh(); toast(L().unlinked, 7000, L().undo, () => A.undo(`d:${done.decision_id}`)); }); },
  minor: () => { const e = entry(); V.dlg = () => { const t = L(); return `<h3>${t.minorH}</h3>${waiting(e.sid).filter((p) => p.minor).map((p) => `<label class="an-ck"><input type="checkbox" checked id="mi-${esc(p.id)}" data-minor="${esc(p.id)}" data-keep><span><b>${esc(title(p))}</b><br><span class="muted">${esc(typeName(p.type))}${p.change ? `, ${t.change}` : ''}${p.quotes[0]?.text ? ` · ${quoted(esc(p.quotes[0].text))}` : ''}</span></span></label>`).join('')}<div class="an-row">${btn('minorGo', '', t.minorGo, 'primary')}${btn('closeDlg', '', t.cancel, 'ghost')}</div>`; }; draw(); },
  minorGo: () => { const ids = [...document.querySelectorAll('[data-minor]:checked')].map((x) => x.dataset.minor); if (!ids.length) return; act(async () => {
    const items = ids.map((id) => D.props.find((p) => p.id === id)), { results, batch } = await settle('proposals/decide', { decisions: items.map((p) => ({ id: p.id, rev: p.rev, decision: 'approve' })) });
    results.filter((r) => r.ok).forEach((r) => decided.set(r.id, { item: items.find((p) => p.id === r.id), decision: 'approve' }));
    onMap(results.filter((r) => r.ok).map((r) => r.id), 'approved');
    V.dlg = null; V.prop = null; V.hl = null;
    const bad = results.filter((r) => !r.ok && r.code !== 'decided').length;
    await refresh(); toast(bad ? L().notAll(bad) : L().approvedN(results.length), 7000, ...(bad < results.length ? [L().undo, () => A.undo(batch ? `b:${batch}` : `d:${results[0].decision_id}`)] : []));
  }); },
  decisions: () => act(showDecisions),
  // questions
  qmore: (text) => { if (V.more.has(text)) V.more.delete(text); else V.more.add(text); draw(); },
  qup: (i) => act(() => editQuestions([{ op: 'move', id: D.q.questions[i].id, before: D.q.questions[i - 1].id }])),
  qdel: (id) => act(() => editQuestions([{ op: 'remove', id: Number(id) }])),
  createList: () => act(async () => { const day = $('qopen').checked ? null : $('qd').value || null; const q = await req('questions', { who: $('qw').value, date: day }); V.form = null; V.qfile = q.name; await refresh(); }),
};
async function showDecisions() {
  const { decisions } = await req('decisions'), last = new Map();
  decisions.forEach((d) => { if (!last.has(d.id)) last.set(d.id, d); });
  const items = [...last.values()].filter((d) => d.decision !== 'reopen' && !d.undone);
  V.dlg = () => { const t = L(); return `<h3>${t.lastDecisions}</h3>${items.map((d) => `<div class="an-dec"><span><b>${esc(d.type === 'value' ? d.title.replace(/: (\w+)$/, (m, k) => `: ${t.kinds[k] || k}`) : d.title)}</b><br><span class="muted">${esc(typeName(d.type))} · ${d.decision === 'approve' ? t.approved : `${t.rejected}: ${esc(d.reason || '')}`}</span></span>${d.undo ? `<span class="an-back">${lnk('undo', d.undo === 'full' ? `d:${d.decision_id}` : d.id, t.undo)}${d.undo === 'full' ? '' : `<small class="muted">${t.undoStatus}</small>`}</span>` : ''}</div>`).join('') || `<p class="muted">${t.noDecisions}</p>`}<div class="an-row">${btn('closeDlg', '', t.close)}</div>`; };
}

// ---------- events ----------
document.addEventListener('click', (e) => {
  const x = e.target.closest('[data-an]');
  if (x && !x.disabled) { A[x.dataset.an](x.dataset.a); return; }
  if (e.target.classList?.contains('an-dlg')) A.closeDlg();
});
document.addEventListener('submit', (e) => {
  if (e.target.dataset.form !== 'qadd') return;
  e.preventDefault();
  const v = plain($('nq').value);
  if (v) act(async () => { $('nq').value = ''; await editQuestions([{ op: 'add', part: 'deepen', text: v }]); $('nq')?.focus(); });
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && V.mode === 'analysis') { if (V.dlg) A.closeDlg(); else if (V.sheet) A.closeSheet(); else if (V.ed) A.editSeg(''); else if (V.form) A.form(''); else if (V.sum) { V.sum = false; draw(); } }
  if (e.key === 'Enter' && e.target.dataset?.q) { e.preventDefault(); e.target.blur(); }
  if (e.key === 'Enter' && e.target.matches?.('.an-one [data-why]')) { e.preventDefault(); document.querySelector('[data-an="reject"]').click(); }
});
document.addEventListener('focusout', (e) => {
  const id = e.target.dataset?.q;
  if (!id || !D.q || !e.target.isConnected) return;
  const v = plain(e.target.textContent), old = D.q.questions.find((q) => String(q.id) === id);
  if (old && v && v !== old.text) editQuestions([{ op: 'edit', id: old.id, text: v }]); else if (!v && old) e.target.textContent = old.text;
});
function keepTyped(x) {
  const p = x.closest?.('.an-form') && openProposal();
  if (p) typed.set(p, { ...typed.get(p), [x.dataset.f || 'why']: x.value });
}
document.addEventListener('input', (e) => { if (e.target.matches?.('.an-form [data-f], .an-form [data-why]')) keepTyped(e.target); });
document.addEventListener('change', (e) => {
  const x = e.target, d = x.dataset;
  if (d.assign) editDraft([{ op: 'assign', ids: [d.assign], speaker: x.value }]);
  else if (d.who) editDraft([{ op: 'speaker', id: d.who, name: plain($(`n-${d.who}`).value), role: plain($(`r-${d.who}`).value), me: $(`m-${d.who}`).checked }]);
  else if (d.day !== undefined && x.value) editDraft([{ op: 'date', date: x.value }]);
  else if (d.qwho !== undefined && D.q) editQuestions([{ op: 'who', who: x.value }]);
  else if (d.qdate !== undefined && x.value) { $('qopen').checked = false; if (D.q) setDay(x.value); }
  else if (d.qopen !== undefined) { if (!D.q) return; if (x.checked) setDay(null); else { x.checked = !D.q.date; $('qd').showPicker?.(); $('qd').focus(); } }
  else if (x.id === 'qfile') { V.qfile = x.value; refresh(); }
  else if (x.id === 'anThread') app.switchConversation(x.value);
  else if (x.id === 'anFile' && x.files[0]) { const f = x.files[0]; x.value = ''; upload(f); }
});
const setDay = (date) => act(async () => { await asking; const was = D.q.name, q = await req(`questions/${encodeURIComponent(was)}/date`, { date }); if (V.qfile === was || q.name !== was) V.qfile = q.name; await refresh(); });
async function upload(file) {
  if (file.size > MAX_UPLOAD) { toast(L().errors.too_big, 7000); return; }
  V.uploading = true; draw();
  try { const r = await req(`recordings/upload?name=${encodeURIComponent(file.name)}`, file, true); V.uploading = false; goto({ view: 'conv', key: r.id, step: 'talk', panel: 'ctx' }); } catch (e) { toast(e.message, 7000); } finally { V.uploading = false; draw(); }
}

let soon;
const later = () => { clearTimeout(soon); soon = setTimeout(refresh, 150); };
function listen(es) {
  if (!es) return;
  const on = (name, fn) => es.addEventListener(name, (e) => { try { fn(JSON.parse(e.data)); } catch { fn(null); } });
  ['analysis_changed', 'stage', 'chat_done', 'recording'].forEach((n) => on(n, later));
  on('analysis_run', (r) => { if (!D.ov || !r) return; const was = D.ov.run?.status; D.ov.run = r; D.run[r.source_id] = r; if (r.status !== 'running') V.stopping = false; if (was !== r.status || r.status !== 'running') later(); else draw(); });
  on('map', () => { mapVersion += 1; draw(); later(); });
  on('library', later);
  ['conversations', 'settings', 'agent'].forEach((n) => on(n, () => setTimeout(draw)));
  es.addEventListener('open', () => { D.src = {}; later(); });
}
window.addEventListener('fde:stream', (e) => listen(e.detail));

// ---------- start: the parts of the page this mode needs ----------
function build() {
  const el = (html) => { const x = document.createElement('template'); x.innerHTML = html; return x.content; };
  document.querySelector('section.work').prepend(el('<div class="an-back" id="anBack"></div>'));
  $('mid').append(el('<section class="an-main" id="anMain"></section>'));
  $('live').after(el(`<aside class="an-panel" id="anPanel"><div class="an-strip" id="anStrip"></div><div class="an-tabs" id="anTabs"></div><div class="an-tabc" id="anCtx"></div>
    <div class="an-tabc" id="anChat" hidden><div class="an-threads" id="anThreads"></div><div class="an-sees" id="anSees"></div></div>
    <div class="an-tabc an-mapbox" id="anMap" hidden><iframe id="anMapFrame" title="Map" sandbox="allow-scripts" hidden></iframe><div class="an-mapfoot"><div id="anMapText"></div><div id="anMapGo"></div></div></div></aside>`));
  document.body.append(el(`<div id="anOver"></div><input type="file" id="anFile" accept="${AUDIO}" hidden>`));
}
build();
draw();
listen(app.activeEs);
new MutationObserver(() => { $('msg').dataset.ph = $('msg').placeholder; draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
new MutationObserver(() => draw()).observe($('convList'), { childList: true });
if (saved.mode === 'analysis') { enter(); origin = { scope: app.S.conv, pane: 'chat', place: null }; }
refresh();
