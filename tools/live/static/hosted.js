// Loaded before app.js, and only by `offdesk serve`. The page of one client lives under
// /c/<folder>/, while app.js asks for /api/… and /view/…: the prefix is added here, in one place,
// so no request can reach another client. Also the way back to the list and lapsed sign-ins.
import { recordingNow } from './audio-buffer.js';
import { HOSTED_I18N } from './hosted-i18n.js';

const BASE = document.documentElement.dataset.base;
const own = (u) => (typeof u === 'string' && /^\/($|api\/|view\/)/.test(u) ? BASE + u : u);
const text = (k) => (HOSTED_I18N[document.documentElement.lang] || HOSTED_I18N.en)[k];

const nav = document.createElement('a');
nav.href = '/'; nav.className = 'nav-item'; nav.id = 'backToClients';
nav.innerHTML = '<span class="ni" aria-hidden="true">←</span><span class="lbl" data-i18n="clients">Clients</span>';
document.getElementById('tabs').before(nav);

function signedOut() {
  if (!recordingNow()) { location.assign('/login'); return; }
  if (document.getElementById('signedOut')) return;
  const bar = document.createElement('a');
  bar.id = 'signedOut'; bar.className = 'setup'; bar.href = '/login'; bar.target = '_blank'; bar.rel = 'noopener';
  bar.textContent = text('signedOutRec');
  document.querySelector('.main').before(bar);
}

const realFetch = window.fetch.bind(window);
window.fetch = async (u, o) => {
  const r = await realFetch(own(u), o);
  if (r.status === 401) signedOut(); else if (r.ok) document.getElementById('signedOut')?.remove();
  return r;
};
window.EventSource = class extends window.EventSource {
  constructor(u, o) {
    super(own(u), o);
    // a refused stream does not say why: ask, and a lapsed sign-in shows up as 401
    this.addEventListener('error', () => { if (this.readyState === 2) window.fetch('/api/settings').catch(() => undefined); });
  }
};
