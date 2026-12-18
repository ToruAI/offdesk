// The sign-in page and the client list of `offdesk serve`.
import { HOSTED_I18N } from './hosted-i18n.js';
import { pendingRecordings, resumePending } from './audio-buffer.js';

const $ = (id) => document.getElementById(id);
const root = document.documentElement;
root.lang = (navigator.language || 'en').toLowerCase().startsWith('pl') ? 'pl' : 'en';
const T = () => HOSTED_I18N[root.lang];
document.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = T()[el.dataset.i18n]; });
document.title = `offdesk · ${T()[$('loginForm') ? 'signInTitle' : 'clients']}`;

if ($('loginForm')) {
  const { wait, wrong } = root.dataset;
  if (wait || wrong) { $('loginError').textContent = wait ? T().tooMany(Number(wait)) : T().wrongPassword; $('loginError').hidden = false; }
}

if ($('clientList')) {
  let token = root.dataset.token;
  $('logoutToken').value = token;
  $('logoutForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!(await pendingRecordings()).length || window.confirm(T().signOutPending)) e.target.submit();
  });
  const show = (clients) => {
    $('clientList').replaceChildren(...clients.map((c) => {
      const a = document.createElement('a'); a.className = 'btn client-row'; a.href = `/c/${encodeURIComponent(c.slug)}/`;
      const name = document.createElement('span'); name.textContent = c.name; a.append(name);
      if (c.recording) { const r = document.createElement('small'); r.textContent = T().recNow; a.append(r); }
      return a;
    }));
    if (!clients.length) { $('clientNote').textContent = T().noClients; $('clientNote').hidden = false; }
  };
  fetch('/api/clients').then((r) => (r.ok ? r.json() : Promise.reject(r))).then(async ({ clients }) => {
    show(clients);
    const here = new Map(clients.map((c) => [`/c/${c.slug}`, c.client_id]));
    const mine = (rec) => !!rec.client && here.get(rec.base) === rec.client;
    const note = (s) => { $('clientNote').textContent = s; $('clientNote').hidden = false; };
    if ((await pendingRecordings()).some(mine)) {
      note(T().audioPending);
      resumePending(mine, { token: () => token,
        refresh: async () => { const m = (await fetch('/').then((r) => r.text())).match(/data-token="([^"]+)"/); if (m) token = m[1]; },
        onState: (s) => { if (s.status === 'done') note(T().audioSent); else if (s.status === 'refused') note(T().audioRefused(s.error)); else if (s.status !== 'ok') note(T().audioWaiting(s.waiting)); } });
    }
  }).catch((r) => { if (r?.status === 401) location.assign('/login'); else { $('clientNote').textContent = T().loadFailed; $('clientNote').hidden = false; } });
}
