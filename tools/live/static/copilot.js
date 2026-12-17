// Goal bar, earlier questions and web facts of the live screen (server side: tools/live/copilot.py).
// app.js passes its helpers in, so this file does not depend on the rest of the page.

export const COPILOT_I18N = {
  en: {
    goalLbl: 'Goal', goalPh: 'What do you want from this conversation? Questions and web checks follow it.',
    goalFromChat: 'changed from your chat message', goalFromPlan: 'from the visit plan', goalUndo: 'undo',
    webOn: 'Web checks', webTitle: 'Checks companies, numbers and claims from the call on the web. Only a short search phrase leaves this computer. Off: the chat does not search the web either.',
    webNoClaude: 'Web checks need Claude Code (claude)', webOldClaude: 'Web checks need a newer Claude Code',
    webActive: (n) => `checking ${n}`, webLimit: (v) => `limit $${v} reached`,
    costToday: (v, more) => `today est. $${v}${more ? '+' : ''}`,
    costTitle: (a, r, n) => `Today, estimated by the agent CLI at list prices. Question analysis: $${a}. Web checks and goal: $${r}${n ? ` (plus ${n} stopped calls with unknown cost)` : ''}. Chat is not included.`,
    qMost: 'Ask first', qNone: 'Nothing worth asking right now.', qEarlier: 'Earlier', qPlan: 'Visit plan and gaps', qBack: 'Bring back',
    qState: { earlier: '', later: 'later', asked: 'asked', skipped: 'skipped' },
    factChecked: 'Checked', factConf: { high: 'certain', medium: 'fairly certain', low: 'uncertain' },
    factState: { queued: 'waiting', running: 'checking…', none: 'not found', timeout: 'ran out of time', error: 'failed', stopped: 'stopped' },
    factHide: 'Move to the list', factShow: 'Show above', factMissed: (t) => `Not found on the web: ${t}`,
    checkStarted: (t) => `Checking in the background: ${t}`, checkNotWeb: 'The agent is still answering. Send this again in a moment.',
    setModels: 'Models: questions / spotting / web checks',
  },
  pl: {
    goalLbl: 'Cel', goalPh: 'Co chcesz wynieść z tej rozmowy? Pod to idą pytania i sprawdzanie w internecie.',
    goalFromChat: 'zmieniony po Twojej wiadomości', goalFromPlan: 'z planu wizyty', goalUndo: 'cofnij',
    webOn: 'Sprawdzaj w internecie', webTitle: 'Sprawdza w internecie firmy, liczby i twierdzenia z rozmowy. Z komputera wychodzi tylko krótkie hasło do wyszukiwarki. Po wyłączeniu czat też nie szuka w internecie.',
    webNoClaude: 'Sprawdzanie wymaga Claude Code (claude)', webOldClaude: 'Sprawdzanie wymaga nowszego Claude Code',
    webActive: (n) => `sprawdzam ${n}`, webLimit: (v) => `limit $${v} wyczerpany`,
    costToday: (v, more) => `dziś ok. $${v}${more ? '+' : ''}`,
    costTitle: (a, r, n) => `Koszt dzisiaj według CLI agenta, w cenach cennikowych. Analiza pytań: $${a}. Sprawdzanie i cel: $${r}${n ? ` (plus przerwane wywołania o nieznanym koszcie: ${n})` : ''}. Bez czatu.`,
    qMost: 'Najważniejsze', qNone: 'Teraz nic, o co warto pytać.', qEarlier: 'Wcześniejsze', qPlan: 'Plan wizyty i luki', qBack: 'Przywróć',
    qState: { earlier: '', later: 'na później', asked: 'zadane', skipped: 'pominięte' },
    factChecked: 'Sprawdzone', factConf: { high: 'pewne', medium: 'dość pewne', low: 'niepewne' },
    factState: { queued: 'czeka', running: 'sprawdzam…', none: 'nie znalazłem', timeout: 'zabrakło czasu', error: 'błąd', stopped: 'przerwane' },
    factHide: 'Przenieś na listę', factShow: 'Pokaż wyżej', factMissed: (t) => `Nie znalazłem w internecie: ${t}`,
    checkStarted: (t) => `Sprawdzam w tle: ${t}`, checkNotWeb: 'Agent jeszcze odpowiada. Wyślij to za chwilę jeszcze raz.',
    setModels: 'Modele: pytania / wyłapywanie / sprawdzanie',
  },
};

const MAX_FACTS = 2; // facts above the chat at once; the rest stays in the list

export function createCopilot({ $, T, S, esc, api, toast }) {
  let goal = { text: '', source: '' };
  let research = { enabled: true, unavailable: '', items: [], cost: {}, active: 0 };
  const fail = (e) => toast(e.message);

  $('goalBar').innerHTML = `
    <label class="goal-lbl" for="goalText"></label>
    <input id="goalText" type="text" maxlength="400" autocomplete="off">
    <span class="goal-src" id="goalSrc" hidden><span></span> <button type="button" id="goalUndo"></button></span>
    <span class="web-info" id="webInfo"></span>
    <label class="web-switch" id="webSwitch"><input type="checkbox" id="webOn"><span></span></label>`;
  const input = $('goalText');

  const saveGoal = () => {
    const text = input.value.trim();
    if (text === (goal.text || '')) return;
    api('/api/goal', { text }).then(setGoal).catch(fail);
  };
  input.addEventListener('change', saveGoal);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); input.blur(); }
    if (e.key === 'Escape') { input.value = goal.text || ''; input.blur(); }
  });
  input.addEventListener('blur', () => setTimeout(renderGoal, 0));
  $('goalUndo').addEventListener('click', () => api('/api/goal', { undo: true }).then(setGoal).catch(fail));
  $('webOn').addEventListener('change', () => api('/api/settings', { research: $('webOn').checked }).catch((e) => { renderResearch(); fail(e); }));

  function renderGoal() {
    const L = T();
    $('goalBar').querySelector('.goal-lbl').textContent = L.goalLbl;
    input.placeholder = L.goalPh;
    if (document.activeElement !== input) input.value = goal.text || ''; // never overwrite what is being typed
    input.title = goal.text || '';
    const src = { chat: L.goalFromChat, plan: L.goalFromPlan }[goal.source];
    $('goalSrc').hidden = !src || !goal.text;
    $('goalSrc').firstElementChild.textContent = src || '';
    $('goalUndo').textContent = L.goalUndo;
    $('goalUndo').hidden = goal.source !== 'chat';
  }

  const link = (x) => (/^https?:\/\//i.test(x.url || '') ? `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.source || x.url)}</a>` : '');
  const conf = (x) => `<span class="conf ${esc(x.confidence)}">${esc(T().factConf[x.confidence] || '')}</span>`;

  function renderResearch() {
    const L = T(), c = research.cost || {}, items = [...(research.items || [])].reverse();
    const why = { claude: L.webNoClaude, version: L.webOldClaude }[research.unavailable];
    $('webOn').checked = research.enabled && !why;
    $('webOn').disabled = !!why;
    $('webSwitch').lastElementChild.textContent = L.webOn;
    $('webSwitch').title = why || L.webTitle;
    const total = (c.analysis || 0) + (c.research || 0);
    $('webInfo').textContent = [
      research.active ? L.webActive(research.active) : (research.enabled && c.over ? L.webLimit(c.limit) : ''),
      total || c.unknown ? L.costToday(total.toFixed(2), c.unknown) : '',
    ].filter(Boolean).join(' · ');
    $('webInfo').title = L.costTitle((c.analysis || 0).toFixed(3), (c.research || 0).toFixed(3), c.unknown || 0);

    // while recording: the most important one; otherwise only what the FDE asked to check, the rest waits in the list
    const main = items.filter((x) => x.status === 'done' && x.main && (S.recording || x.origin === 'chat')).slice(0, S.recording ? 1 : MAX_FACTS);
    const rest = items.filter((x) => !main.includes(x));
    const box = $('factBar'), open = box.querySelector('details')?.open;
    box.hidden = !items.length;
    const html = main.map((x) => `
      <div class="fact" data-id="${esc(x.id)}">
        <div class="fact-txt">${esc(x.fact)}</div>
        ${x.why ? `<div class="fact-why">${esc(x.why)}</div>` : ''}
        <div class="fact-foot">${link(x)} ${conf(x)}<button type="button" class="fact-btn" data-main="0" title="${esc(L.factHide)}" aria-label="${esc(L.factHide)}">×</button></div>
      </div>`).join('') + (rest.length ? `
      <details class="more"${open ? ' open' : ''}><summary>${esc(L.factChecked)} <span class="q-bar-cnt">${rest.length}</span></summary><ul>${rest.map((x) => `
        <li data-id="${esc(x.id)}">${x.status === 'done'
    ? `<span>${esc(x.fact)} ${link(x)} ${conf(x)}</span><button type="button" class="fact-btn" data-main="1">${esc(L.factShow)}</button>`
    : `<span class="dim">${esc(x.term)}</span><span class="dim">${esc(L.factState[x.status] || x.status)}</span>`}</li>`).join('')}</ul></details>` : '');
    draw(box, html);
  }
  $('factBar').addEventListener('click', (e) => {
    const b = e.target.closest('[data-main]'); if (!b) return;
    api(`/api/research/${b.closest('[data-id]').dataset.id}`, { main: b.dataset.main === '1' }).catch(fail);
  });

  // ---------- questions ----------
  const questions = () => [...S.cards.values()].filter((c) => c.kind === 'question').reverse();
  function live() {
    return questions().filter((c) => c.state === 'open').sort((a, b) => (a.rank || 0) - (b.rank || 0)).slice(0, 2)
      .map((c) => ({ text: c.text, why: c.why || '', quote: c.quote || '', source: 'live', cardId: c.id }));
  }
  function renderMore(shown) {
    const L = T(), box = $('qMore');
    const isOpen = (k) => (box.querySelector(`[data-k="${k}"]`)?.open ? ' open' : '');
    const on = new Set(shown.map((q) => q.text));
    const earlier = questions().filter((c) => !on.has(c.text));
    const plan = S.suggestions.filter((q) => !on.has(q.text));
    const list = (k, title, rows) => (rows.length ? `<details class="more" data-k="${k}"${isOpen(k)}><summary>${esc(title)} <span class="q-bar-cnt">${rows.length}</span></summary><ul>${rows.join('')}</ul></details>` : '');
    draw(box, list('earlier', L.qEarlier, earlier.map((c) => `<li data-cid="${esc(c.id)}"><span>${esc(c.text)}${L.qState[c.state] ? ` <small>${esc(L.qState[c.state])}</small>` : ''}</span>${c.quote && S.recording ? `<button type="button" class="fact-btn" data-said="${esc(c.quote)}" data-card="${esc(c.id)}">${esc(L.liveBadge)}</button>` : ''}<button type="button" class="fact-btn" data-back>${esc(L.qBack)}</button></li>`))
      + list('plan', L.qPlan, plan.map((q) => `<li title="${esc(q.why || '')}"><span>${esc(q.text)}</span></li>`)));
  }
  $('qMore').addEventListener('click', (e) => {
    const b = e.target.closest('[data-back]'); if (!b) return;
    api(`/api/cards/${b.closest('[data-cid]').dataset.cid}`, { state: 'open' }).catch(fail);
  });

  /** Nothing new: the list keeps its scroll, focus and what is open. */
  function draw(box, html) {
    const bare = html.replaceAll(' open>', '>'); if (box.was === bare) return;
    const at = [...box.querySelectorAll('ul')].map((u) => u.scrollTop);
    box.innerHTML = html; box.was = bare;
    box.querySelectorAll('ul').forEach((u, i) => { u.scrollTop = at[i] || 0; });
  }
  function setGoal(g) { goal = g || goal; renderGoal(); }
  function setResearch(r) {
    const was = new Map((research.items || []).map((x) => [x.id, x.status]));
    research = r || research;
    for (const x of research.items || []) { // only what the FDE asked for is worth interrupting
      if (x.origin === 'chat' && ['none', 'timeout', 'error'].includes(x.status) && ['queued', 'running'].includes(was.get(x.id))) toast(T().factMissed(x.term), 6000);
    }
    renderResearch();
  }
  return {
    live, renderMore, setGoal, setResearch,
    load(st) { if (st) { goal = st.goal || goal; research = st.research || research; } this.render(); },
    render() { renderGoal(); renderResearch(); },
    // "check X" while the agent is still answering: runs beside it
    async checkNow(text) {
      const r = await api('/api/research', { text });
      toast(r.terms?.length ? T().checkStarted(r.terms.join(', ')) : T().checkNotWeb, 5000);
      return !!r.terms?.length;
    },
    isCheck: (text) => research.enabled && !research.unavailable && /^\s*(sprawd[zź](cie|my)?|zweryfikuj|check|verify|look up)[\s:,–-]/i.test(text),
    fillSettings(st) {
      $('setModelsLbl').textContent = T().setModels;
      for (const [id, key] of [['setAnalysisModel', 'analysis_model'], ['setSpotModel', 'spot_model'], ['setResearchModel', 'research_model']]) $(id).value = st[key] || '';
    },
    settings: () => ({ analysis_model: $('setAnalysisModel').value.trim(), spot_model: $('setSpotModel').value.trim(), research_model: $('setResearchModel').value.trim() }),
  };
}
