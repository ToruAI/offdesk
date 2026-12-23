// FDE live screen: chat history sidebar, top view tabs, Settings modal (EN/PL i18n,
// agent CLI backend, live analysis, ElevenLabs key), live transcription (mic / call audio),
// and company map + custom tabs. Plain ES module, no build step.
import { startStt } from './stt.js';
import { COPILOT_I18N, createCopilot } from './copilot.js';
import { startBuffer, resumePending, untilSent, keepAwake, canRecordCalls, audioMime } from './audio-buffer.js';
import { HOSTED_I18N } from './hosted-i18n.js';
import { UX_I18N } from './ux-i18n.js';
import { BASE, CLIENT, clientOf, screen, store } from './storage.js';

let TOKEN = document.querySelector('meta[name="fde-token"]').content;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

// ---------- EN / PL i18n ----------
const I18N = {
  en: {
    appTitle: 'FDE Live',
    tab_chat: 'Agent', tab_map: 'Company map', tab_models: 'Models', tab_trans: 'Transcript', newViewTitle: 'New view',
    audioMic: 'Mic', audioCall: 'Call: mic + PC', audioRaw: 'Mic (no AEC)',
    recStart: 'record', recStop: 'stop', recOther: 'recording elsewhere', recStopping: 'stopping…',
    analyze: 'Analyze', analyzing: 'Analyzing…', settings: 'Settings',
    newConv: 'New conversation', search: 'Search…', conversations: 'Conversations',
    mainConv: 'Main conversation', topic: 'Rename', delConv: 'Delete conversation', clearConv: 'Clear conversation',
    confirmDelConv: 'Delete this conversation and its history?', confirmClearConv: 'Clear all messages in the main conversation?',
    clearTrans: 'Clear transcript', confirmClearTrans: 'Clear the live transcript and start fresh?',
    stop: 'Stop', send: 'Send', save: 'Save', cancel: 'Cancel', copy: 'Copy', copied: 'Copied', showMore: 'Show more', showLess: 'Show less', attach: 'Attach a source', more: 'Attach, web checks',
    convTitlePh: 'Conversation title (optional — auto-set from 1st message)',
    convDescPh: 'Short description / context (optional)',
    welcomeTitle: 'How can I help?',
    welcomeSub: 'Pick a topic from the Relate graph or ask anything below',
    qBarTitle: 'Open questions', qAnswer: 'Answer', qMarkDone: 'Mark answered', liveBadge: 'From call',
    ansTitle: 'Answer question', ansPh: 'Type or dictate the answer…',
    ansMicStart: 'Dictate with mic', ansMicStop: 'Stop dictation', ansMicListening: 'Listening…',
    ansMicNone: 'Speech recognition unavailable — type your answer below.',
    ansJustClose: 'Mark answered only', ansSubmit: 'Save & update graph',
    ansAutoToast: (q) => `✓ Question answered automatically: ${q}`,
    thinkWorking: 'Thinking…', thinkWorkingStep: (name, n) => `${name} (${n})`,
    thinkDone: (n, sec) => {
      const bits = [];
      if (n) bits.push(`${n} ${n === 1 ? 'step' : 'steps'}`);
      if (sec) bits.push(`${sec}s`);
      return bits.length ? `Thought & worked · ${bits.join(' · ')}` : 'Thought process';
    },
    msgPh: 'Message the agent, paste notes, or ask a question…',
    hintIdle: 'Enter sends, Shift+Enter new line', hintBusy: 'Agent is responding…',
    liveTitle: 'Live transcript', liveStrip: 'Transcript',
    liveEmpty: 'Click "Record" to start live transcription here.',
    liveFoot: 'Saved to <code>raw/live/</code> in the client folder. Speaker diarization runs after the meeting via the transcribe skill.',
    newTabH: 'New custom view',
    newTabP: 'Ask the agent in chat what you want to see. It generates a self-contained tab from the client Relate graph in <code>view/tabs/</code>. Every number cites its quote and basis.',
    newTabSugg: ['Show the order path', 'Compare the top 3 problems', 'Show who decides on what', 'Show what we still do not know'],
    palPh: 'Jump to… conversation, map, view', palFoot: '↑↓ navigate · Enter open · Esc close', palNone: 'No matches',
    setLang: 'Interface language', 
    confirmStopRec: 'Stop active recording?',
    setAnalysis: 'Live transcript analysis', setAuto: 'auto every', setMin: 'min',
    setAnthropicKey: 'Anthropic API key (Claude Code)', setAnthropicKeyPh: 'sk-ant-… (optional if signed into claude)',
    setKey: 'ElevenLabs API key (optional STT)', setKeyOk: 'configured', setKeyMissing: 'not set',
    setKeyPh: 'sk_… (leave blank to keep current)',
    setKeyHint: 'Saved locally to ~/.claude/.env (mode 600). Never printed or returned to the browser.',
    setFolder: 'Client workspace folder', saveSettings: 'Save settings', settingsSaved: 'Settings saved.',
    setupHeader: 'Before you start, check setup:',
    unsaved: 'Transcripts are only on this computer.', unsavedRetry: 'Trying again every minute.', transcriptsSaved: 'Transcript saved in the repository.',
    sttReady: 'ready', sttNoKey: 'no ElevenLabs key',
    sttMap: { connecting: 'connecting…', reconnecting: 'reconnecting…', live: 'live', failed: 'unavailable', stopped: 'stopped' },
    stageMap: { start: () => 'start', 'before-visit': (s) => `before visit ${s.visit}`, 'after-visit': (s) => `after visit ${s.visit}`, poc: () => 'POC', questions: () => 'between visits' },
    suggByStage: {
      start: ['start', 'Inspect what we know so far'],
      'before-visit': ['Remind me of the top 3 questions for this visit', 'Show the order path', 'Which gaps matter most?'],
      'after-visit': ['Process the latest recording (after-visit)'],
      poc: ['Which problem is ready for a POC and what is missing?'],
      questions: ['Prepare questions for the next visit'],
    },
    cardKind: { question: 'question', note: 'note' },
    cardState: { asked: 'asked', skippedNote: 'hidden', skipped: 'skipped', later: 'later' },
    btnHide: 'Hide', btnAsked: 'Asked', btnLater: 'Later', btnSkip: 'Skip', btnUndo: 'undo',
    reload: 'Refresh', deleteFile: 'Delete file', editView: 'Edit view',
    sideEmpty: 'Tell the tab agent what to change, e.g. "add a source column" or "show only valued problems".',
    sidePh: 'What should change in this view?', sideHint: 'Enter sends',
    noAgentToast: 'Neither claude nor agy CLI was found in PATH: chat and analysis will not run.',
    consentTitle: 'Did the other person agree to be recorded?', consentText: 'Nothing is recorded until you confirm. The consent is saved with the time.', consentYes: 'Yes, they agreed',
    noSysAudio: 'No computer/tab audio shared — recording microphone only.',
    recSaved: (s) => `Recording saved: raw/${s}.webm, transcript raw/live/${s}.md`,
    costLabel: (c) => `est. $${Number(c).toFixed(3)}`,
    suggTitle: 'Suggested questions', suggSub: 'From visit plan & Relate graph', suggAskHint: 'Ask agent ↗',
    suggPromptPrepared: (q) => `Give me graph context and follow-up phrasing for this question: "${q}"`,
    suggPromptGap: (q) => `Draft a concrete client question to close this graph gap: ${q}`,
    palKinds: { conv: 'conversation', work: 'workspace', view: 'view' },
  },
  pl: {
    appTitle: 'FDE na żywo',
    tab_chat: 'Agent', tab_map: 'Mapa firmy', tab_models: 'Modele', tab_trans: 'Transkrypcja', newViewTitle: 'Nowy widok',
    audioMic: 'Mikrofon', audioCall: 'Call: mikr. + PC', audioRaw: 'Mikrofon (bez echa)',
    recStart: 'nagrywaj', recStop: 'stop', recOther: 'nagrywa inne okno', recStopping: 'kończę…',
    analyze: 'Analizuj', analyzing: 'Analizuję…', settings: 'Ustawienia',
    newConv: 'Nowa rozmowa', search: 'Szukaj…', conversations: 'Rozmowy',
    mainConv: 'Rozmowa główna', topic: 'Zmień nazwę', delConv: 'Usuń rozmowę', clearConv: 'Wyczyść rozmowę',
    confirmDelConv: 'Usunąć tę rozmowę i jej historię?', confirmClearConv: 'Wyczyścić wszystkie wiadomości z rozmowy głównej?',
    clearTrans: 'Wyczyść transkrypcję', confirmClearTrans: 'Wyczyścić transkrypcję na żywo i zacząć od nowa?',
    stop: 'Zatrzymaj', send: 'Wyślij', save: 'Zapisz', cancel: 'Anuluj', copy: 'Kopiuj', copied: 'Skopiowano', showMore: 'Pokaż więcej', showLess: 'Zwiń', attach: 'Dołącz źródło', more: 'Dołącz źródło, internet',
    convTitlePh: 'Nazwa rozmowy (opcjonalnie — domyślnie z 1. wiadomości)',
    convDescPh: 'Krótki opis / kontekst rozmowy (opcjonalnie)',
    welcomeTitle: 'W czym pomóc?',
    welcomeSub: 'Wybierz temat z grafu Relate albo napisz poniżej',
    qBarTitle: 'Do zapytania', qAnswer: 'Odpowiedz', qMarkDone: 'Oznacz jako odpowiedziane', liveBadge: 'Z rozmowy',
    ansTitle: 'Odpowiedz na pytanie', ansPh: 'Wpisz lub podyktuj odpowiedź…',
    ansMicStart: 'Podyktuj mikrofonem', ansMicStop: 'Zatrzymaj dyktowanie', ansMicListening: 'Słucham…',
    ansMicNone: 'Brak transkrypcji mikrofonu — wpisz odpowiedź ręcznie.',
    ansJustClose: 'Tylko oznacz', ansSubmit: 'Zapisz i zaktualizuj graf',
    ansAutoToast: (q) => `✓ Pytanie zamknięte automatycznie: ${q}`,
    thinkWorking: 'Myśli…', thinkWorkingStep: (name, n) => `${name} (${n})`,
    thinkDone: (n, sec) => {
      const bits = [];
      if (n) bits.push(`${n} ${n === 1 ? 'krok' : n < 5 ? 'kroki' : 'kroków'}`);
      if (sec) bits.push(`${sec}s`);
      return bits.length ? `Przeanalizowano · ${bits.join(' · ')}` : 'Tok myślenia';
    },
    msgPh: 'Napisz do agenta, wklej notatkę albo zadaj pytanie…',
    hintIdle: 'Enter wysyła, Shift+Enter nowa linia', hintBusy: 'Agent odpowiada…',
    liveTitle: 'Transkrypcja na żywo', liveStrip: 'Transkrypcja',
    liveEmpty: 'Kliknij „Nagrywaj”, aby uruchomić transkrypcję na żywo.',
    liveFoot: 'Zapis idzie do <code>raw/live/</code> w folderze klienta. Podział na mówców zrobi skill transcribe po spotkaniu.',
    newTabH: 'Nowy widok',
    newTabP: 'Napisz w czacie, co chcesz zobaczyć. Agent wygeneruje zakładkę z danych w grafie Relate (<code>view/tabs/</code>). Każda liczba ma cytat i źródło.',
    newTabSugg: ['Pokaż ścieżkę zamówienia', 'Porównaj trzy największe problemy', 'Pokaż, kto decyduje o czym', 'Pokaż, czego jeszcze nie wiemy'],
    palPh: 'Przejdź do… rozmowa, mapa, widok', palFoot: '↑↓ wybór · Enter otwiera · Esc zamyka', palNone: 'Nic nie pasuje',
    setLang: 'Język interfejsu', 
    confirmStopRec: 'Zatrzymać aktywne nagrywanie?',
    setAnalysis: 'Analiza transkrypcji na żywo', setAuto: 'automatycznie co', setMin: 'min',
    setAnthropicKey: 'Klucz API Anthropic (Claude Code)', setAnthropicKeyPh: 'sk-ant-… (opcjonalnie, jeśli zalogowany w claude)',
    setKey: 'Klucz API ElevenLabs (opcjonalne STT)', setKeyOk: 'ustawiony', setKeyMissing: 'brak',
    setKeyPh: 'sk_… (zostaw puste, żeby zachować obecny)',
    setKeyHint: 'Zapisywany lokalnie w ~/.claude/.env (chmod 600). Nigdy nie jest wypisywany ani zwracany do przeglądarki.',
    setFolder: 'Folder roboczy klienta', saveSettings: 'Zapisz ustawienia', settingsSaved: 'Zapisano ustawienia.',
    setupHeader: 'Zanim zaczniesz, popraw instalację:',
    unsaved: 'Transkrypcje są tylko na tym komputerze.', unsavedRetry: 'Próbuję ponownie co minutę.', transcriptsSaved: 'Transkrypcja zapisana w repozytorium.',
    sttReady: 'gotowa', sttNoKey: 'brak klucza ElevenLabs',
    sttMap: { connecting: 'łączę…', reconnecting: 'łączę ponownie…', live: 'na żywo', failed: 'niedostępna', stopped: 'zatrzymana' },
    stageMap: { start: () => 'start', 'before-visit': (s) => `przed wizytą ${s.visit}`, 'after-visit': (s) => `po wizycie ${s.visit}`, poc: () => 'POC', questions: () => 'między wizytami' },
    suggByStage: {
      start: ['zaczynamy'],
      'before-visit': ['Przypomnij trzy najważniejsze pytania na tę wizytę', 'Pokaż ścieżkę zamówienia', 'Które luki są najważniejsze?'],
      'after-visit': ['Zróbmy after-visit z ostatniego nagrania'],
      poc: ['Który problem nadaje się na POC i czego jeszcze brakuje?'],
      questions: ['Przygotuj pytania na następną wizytę'],
    },
    cardKind: { question: 'pytanie', note: 'uwaga' },
    cardState: { asked: 'zadane', skippedNote: 'ukryte', skipped: 'pominięte', later: 'na później' },
    btnHide: 'Ukryj', btnAsked: 'Zadane', btnLater: 'Później', btnSkip: 'Pomiń', btnUndo: 'cofnij',
    reload: 'Odśwież', deleteFile: 'Usuń plik', editView: 'Zmień widok',
    sideEmpty: 'Napisz, co zmienić w tym widoku, np. „dodaj kolumnę ze źródłem” albo „pokaż tylko problemy z wyceną”.',
    sidePh: 'Co zmienić w tym widoku?', sideHint: 'Enter wysyła',
    noAgentToast: 'Nie znaleziono polecenia claude ani agy w PATH: czat i analiza nie zadziałają.',
    consentTitle: 'Czy rozmówca zgodził się na nagranie?', consentText: 'Nic się nie nagrywa, dopóki nie potwierdzisz. Zgoda zapisze się razem z godziną.', consentYes: 'Tak, jest zgoda',
    noSysAudio: 'Nie udostępniono dźwięku komputera/karty — nagrywam sam mikrofon.',
    recSaved: (s) => `Nagranie zapisane: raw/${s}.webm, transkrypt raw/live/${s}.md`,
    costLabel: (c) => `koszt ok. $${Number(c).toFixed(3)}`,
    suggTitle: 'Proponowane pytania', suggSub: 'Z planu wizyty i luk w grafie Relate', suggAskHint: 'Zapytaj agenta ↗',
    suggPromptPrepared: (q) => `Przygotuj kontekst z grafu i dopytania do tego pytania: „${q}”`,
    suggPromptGap: (q) => `Zaproponuj konkretne pytanie do klienta, które zamknie tę lukę w grafie: ${q}`,
    palKinds: { conv: 'rozmowa', work: 'widok główny', view: 'widok' },
  },
};

for (const l of Object.keys(I18N)) Object.assign(I18N[l], COPILOT_I18N[l], HOSTED_I18N[l], UX_I18N[l]);

const S = {
  lang: 'en', settings: null, stage: null, suggestions: [], prompts: [], qIdx: 0, qFilter: 'all', cards: new Map(), tabs: [],
  recording: null, transcriptStamp: null, busy: false, seenTabs: new Set(),
  conversations: [], conv: store.get('fde-active-conv', 'main'),
  agentBackend: 'claude', agentBackends: [], sttOk: false,
};
const T = () => I18N[S.lang] || I18N.en;
let pending = null;
// What the other parts of the page add to a message at the moment of sending: the attached sources of a thread (ux-library.js)
// and the open meeting and proposal (analysis.js). Both are read synchronously, with the text.
const hooks = { sources: () => undefined, context: () => null };
const isChatScope = (sc) => sc === 'main' || String(sc || '').startsWith('conv-');

/** offdesk was started again on this address for another client: nothing from this page may reach it. */
let strange = false, lateSpans = store.get('fde-spans', []);
/** Lines of the transcript wait in the browser until the server has them, so a page closed without a connection loses none. */
function keepSpan(stamp, span) { store.set('fde-spans', [...store.get('fde-spans', []), { stamp, span }]); }
function dropSpan(id) { store.set('fde-spans', store.get('fde-spans', []).filter((x) => x.span.id !== id)); }
async function sendLateSpans() {
  const list = lateSpans; lateSpans = []; // what an earlier page left; the lines of this page are sent as they come
  for (const { stamp, span } of list) {
    try { await untilSent(() => api('/api/recording/transcript', { stamp, spans: [span], late: true })); } catch (e) { if (e.status !== 400) continue; } // 400: there is no such recording any more
    dropSpan(span.id);
  }
}
function otherClient() {
  if (strange) return;
  strange = true;
  try { activeEs?.close(); } catch {}
  saveDraft();
  if (!local) { location.reload(); return; }
  toast(T().otherClient, 600000); // the recording stays in this browser and goes out when its client is open again
}
async function refreshToken() {
  const html = await fetch('/', { cache: 'no-store' }).then((r) => (r.ok ? r.text() : ''));
  const m = html.match(/name="fde-token"\s+content="([^"]+)"/), now = clientOf(html);
  if (now && now !== CLIENT) { otherClient(); return false; }
  if (now && strange) { strange = false; $('toast').hidden = true; setTimeout(() => { connect(true); load().catch(() => {}); }); } // its own client is back
  if (m && m[1]) {
    TOKEN = m[1];
    const meta = document.querySelector('meta[name="fde-token"]');
    if (meta) meta.content = TOKEN;
    return true;
  }
  return false;
}

let activeEs = null;
async function api(path, body, method = 'POST', _retried = false) {
  const r = await fetch(path, {
    method, headers: { 'Content-Type': 'application/json', 'X-FDE-Token': TOKEN, 'X-FDE-Client': CLIENT },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (r.status === 403 && !_retried && await refreshToken()) {
    connect(true);
    return api(path, body, method, true);
  }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(T().errors[d.code] || d.error || `HTTP ${r.status}`), { status: r.status, code: d.code });
  return d;
}
/** A file as the request body; the same way back as api(). */
async function upload(path, file) {
  const send = () => fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-FDE-Token': TOKEN }, body: file });
  let r = await send();
  if (r.status === 403 && await refreshToken()) r = await send();
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(T().errors[d.code] || d.error || `HTTP ${r.status}`), { status: r.status, code: d.code });
  return d;
}

let toastTimer;
function toast(text, ms = 4000, label = '', action = null) {
  const t = $('toast'); t.textContent = text; t.hidden = false;
  if (label) { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.addEventListener('click', () => { t.hidden = true; action(); }); t.append(b); }
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, ms);
}
const hhmm = (iso) => (iso ? String(iso).slice(11, 16) : '');
const mmss = (ms) => {
  const s = Math.floor((ms || 0) / 1000), p = (n) => String(n).padStart(2, '0');
  return s >= 3600 ? `${p(Math.floor(s / 3600))}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}` : `${p(Math.floor(s / 60))}:${p(s % 60)}`;
};

const copilot = createCopilot({ $, T, S, esc, api, toast });

function applyLang() {
  const L = T();
  copilot.render();
  document.documentElement.lang = S.lang;
  document.title = `${L.appTitle} · ${$('client').textContent || ''}`;
  document.querySelectorAll('[data-i18n]').forEach((el2) => { const k = el2.dataset.i18n; if (L[k]) el2.textContent = L[k]; });
  const modes = { mic: L.audioMic, call: L.audioCall, 'mic-raw': L.audioRaw };
  for (const o of $('audioMode').options) o.textContent = modes[o.value];
  $('analyzeLbl').textContent = L.analyze;
  $('newConvLbl').textContent = L.newConv;
  $('searchLbl').textContent = L.search;
  $('histLbl').textContent = L.conversations;
  $('openSettings').title = L.settings;
  $('openSettings').setAttribute('aria-label', L.settings);
  $('quickLang').textContent = S.lang.toUpperCase();
  $('qBarTitle').textContent = L.qBarTitle;
  $('ansTitle').textContent = L.ansTitle;
  $('ansText').placeholder = L.ansPh;
  $('ansJustClose').textContent = L.ansJustClose;
  $('cancelAnswer').textContent = L.cancel;
  for (const k of ['consentTitle', 'consentText', 'consentYes']) $(k).textContent = L[k];
  $('consentNo').textContent = L.cancel;
  $('submitAnswer').textContent = L.ansSubmit;
  if (!ansDict) $('ansMicLbl').textContent = L.ansMicStart;
  $('welcomeTitle').textContent = L.welcomeTitle;
  $('welcomeSub').textContent = L.welcomeSub;
  $('msg').placeholder = L.msgPh;
  for (const [id, k] of [['stop', 'stop'], ['send', 'send'], ['attachBtn', 'more']]) { $(id).title = L[k]; $(id).setAttribute('aria-label', L[k]); }
  $('plusAttach').textContent = L.attach;
  $('liveTitle').textContent = L.liveTitle;
  $('liveStripLbl').textContent = L.liveStrip;
  $('clearTranscript').title = L.clearTrans;
  $('clearTranscript').setAttribute('aria-label', L.clearTrans);
  $('liveFoot').innerHTML = L.liveFoot;
  $('audioPick').title = L.audioPick; $('audioPick').setAttribute('aria-label', L.audioPick);
  $('palInput').placeholder = L.palPh;
  $('palFoot').textContent = L.palFoot;
  $('setTitle').textContent = L.settings;
  $('setLangLbl').textContent = L.setLang;
  $('setAnalysisLbl').textContent = L.setAnalysis;
  $('setAutoLbl').textContent = L.setAuto;
  $('setMinLbl').textContent = L.setMin;
  $('setAnthropicLbl').firstChild.textContent = `${L.setAnthropicKey} `;
  $('setAnthropicKey').placeholder = L.setAnthropicKeyPh;
  $('setKeyLbl').firstChild.textContent = `${L.setKey} `;
  $('setElevenKey').placeholder = L.setKeyPh;
  $('setKeyHint').textContent = L.setKeyHint;
  $('setFolderLbl').textContent = L.setFolder;
  $('cancelSettings').textContent = L.cancel;
  $('saveSettings').textContent = L.saveSettings;
  setBusy(S.busy);
  setRecUi();
  if (!local && !S.recording) {
    $('sttStatus').textContent = S.sttOk ? L.sttReady : L.sttNoKey;
    $('sttStatus').className = S.sttOk ? '' : 'bad';
  }
  if (S.stage) renderStage(S.stage);
  renderPrompts(S.prompts);
  renderLiveQuestions();
  renderConversations();
  if (!$('lines').querySelector('.line')) emptyTranscript();
}

// ---------- markdown ----------
function inline(s) {
  // links: [text](https://…) and a bare https://… become short clickable links instead of a wall of address; never inside `code`
  const link = (url, text) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
  const prose = (t) => esc(t).replace(/\[([^\]\n]+)\]\(((?:file|vscode):\/\/[^\s)]+)\)/g, '<span class="file-ref" title="$2">$1</span>') // a local file: its name, the path on hover (a browser will not open file:// from a page)
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g,
    (m, text, url, pre, bare) => (url ? link(url, text) : `${pre}${link(bare, bare.replace(/^https?:\/\/(www\.)?/, '').replace(/^([^/]+)\/.{24,}$/, '$1/…'))}`))
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>');
  const codes = []; // code is set aside first, so **bold with `code` inside** still works and nothing inside code is touched
  const held = String(s).replace(/`([^`]+)`/g, (m, c) => `\u0001${codes.push(c) - 1}\u0001`);
  return prose(held).replace(/\u0001(\d+)\u0001/g, (m, n) => `<code>${esc(codes[n])}</code>`);
}
function md(src) {
  const lines = String(src || '').split('\n'), out = [], block = /^(```|#{1,4} |\s*[-*] |\s*\d+[.)] |\||\s*(?:-{3,}|\*{3,}|_{3,})\s*$)/;
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith('```')) {
      const buf = []; i += 1; while (i < lines.length && !lines[i].startsWith('```')) buf.push(lines[i++]); i += 1;
      const L = T(), long = buf.length > 12; // a long block starts folded, like a pasted one in Claude
      out.push(`<div class="code${long ? ' long' : ''}"><button type="button" class="code-copy">${esc(L.copy)}</button><pre>${esc(buf.join('\n'))}</pre>${long ? `<button type="button" class="code-more">${esc(L.showMore)}</button>` : ''}</div>`);
    } else if (/^\s*[-*] /.test(l)) {
      const items = []; while (i < lines.length && /^\s*[-*] /.test(lines[i])) items.push(`<li>${inline(lines[i++].replace(/^\s*[-*] /, ''))}</li>`);
      out.push(`<ul>${items.join('')}</ul>`);
    } else if (/^\s*\d+[.)] /.test(l)) {
      const first = parseInt(l, 10) || 1; // "3." after a bullet list goes on from 3, not from 1
      const items = []; while (i < lines.length && /^\s*\d+[.)] /.test(lines[i])) items.push(`<li>${inline(lines[i++].replace(/^\s*\d+[.)] /, ''))}</li>`);
      out.push(`<ol${first > 1 ? ` start="${first}"` : ''}>${items.join('')}</ol>`);
    } else if (/^#{1,4} /.test(l)) { out.push(`<h4>${inline(l.replace(/^#+ /, ''))}</h4>`); i += 1;
    } else if (l.startsWith('|')) {
      const rows = []; while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++]);
      const parseRow = (r) => r.replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim()));
      const isSep = (r) => /^\|?[\s:|-]+\|?$/.test(r) && /-/.test(r);
      const sepIdx = rows.findIndex(isSep);
      if (sepIdx === 1 && rows.length >= 2) {
        const head = parseRow(rows[0]);
        const body = rows.slice(2).filter((r) => !isSep(r)).map(parseRow);
        const ths = head.map((c) => `<th>${c}</th>`).join('');
        const trs = body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('');
        out.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`);
      } else {
        const body = rows.filter((r) => !isSep(r)).map(parseRow);
        const trs = body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('');
        out.push(`<div class="md-table-wrap"><table class="md-table"><tbody>${trs}</tbody></table></div>`);
      }
    } else if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(l)) { out.push('<hr>'); i += 1;
    } else if (!l.trim()) { i += 1; } else {
      const para = []; while (i < lines.length && lines[i].trim() && !block.test(lines[i])) para.push(inline(lines[i++]));
      out.push(`<p>${para.join('<br>')}</p>`);
    }
  }
  return out.join('');
}
const visibleText = (t) => String(t || '').replace(/```fde-question\s*\n([\s\S]*?)```/g, (block, json) => {
  const qWrap = (t) => (S.lang === 'en' ? `“${t}”` : `„${t}”`);
  try { return [].concat(JSON.parse(json)).map((q) => `\n\n**${qWrap(q.text)}**\n\n`).join(''); } catch { return block; }
}).replace(/```fde-answered\s*\n([\s\S]*?)```/g, '').replace(/```fde-(?:question|answered)(?![\s\S]*```)[\s\S]*$/, '').trim();

// ---------- sidebar view navigation ----------
function show(p, auto = false) { // the analysis mode may answer instead: it keeps its own view in the middle
  if (!window.dispatchEvent(new CustomEvent('fde:show', { cancelable: true, detail: { pane: p, auto } }))) return;
  if (!auto) document.body.classList.remove('mobile-trans');
  const was = current();
  if (was === 'chat' && p !== 'chat') S.chatAt = { scope: S.conv, place: chatPlace() };
  document.querySelectorAll('.ttab[data-p]').forEach((t) => t.setAttribute('aria-selected', String(t.dataset.p === p)));
  document.querySelectorAll('.pane[data-pane]').forEach((x) => { x.hidden = x.dataset.pane !== p; });
  $('form').hidden = p !== 'chat';
  document.querySelector(`.ttab[data-p="${CSS.escape(p)}"]`)?.classList.remove('fresh');
  // A background tab refresh can finish after the user opened the menu.
  if (!auto) {
    document.body.classList.remove('nav-open');
    $('navBurger')?.setAttribute('aria-expanded', 'false');
  }
  if (p === 'map' && $('mapFrame').src === 'about:blank') reloadMap();
  syncLive();
  if (p === 'chat' && was !== 'chat') toPlace(S.chatAt?.scope === S.conv ? S.chatAt.place : null);
  window.dispatchEvent(new CustomEvent('fde:shown'));
}
$('tabs').addEventListener('click', (e) => {
  const x = e.target.closest('.x'), t = e.target.closest('.ttab[data-p]');
  if (x && t) { e.stopPropagation(); closeTab(t.dataset.p.slice(2)); return; }
  if (t) { if (t.dataset.p === 'chat') leaveMeeting(); show(t.dataset.p); }
});
/** Back from the analysis of a meeting to the thread; analysis.js answers. */
function leaveMeeting() { window.dispatchEvent(new CustomEvent('fde:leave')); }
$('mobileTransBtn')?.addEventListener('click', () => {
  document.body.classList.toggle('mobile-trans');
  document.body.classList.remove('nav-open');
});
function current() { return document.querySelector('.ttab[aria-selected="true"]')?.dataset.p || 'chat'; }

function hiddenTabs() { return store.get('fde-hidden-tabs', {}); }
function closeTab(name) {
  const tab = S.tabs.find((t) => t.name === name), h = hiddenTabs();
  h[name] = tab ? tab.mtime : 0; store.set('fde-hidden-tabs', h);
  if (current() === `t:${name}`) show('chat');
  renderTabs(S.tabs, false);
}
async function deleteTab(name) {
  if (!confirm(`Delete view/tabs/${name}?`)) return;
  try { await api(`/api/tabs/${encodeURIComponent(name)}`, undefined, 'DELETE'); if (current() === `t:${name}`) show('chat'); }
  catch (e) { toast(e.message); }
}
function reopenTab(name) {
  const h = hiddenTabs();
  if (name in h) { delete h[name]; store.set('fde-hidden-tabs', h); renderTabs(S.tabs, false); }
  show(`t:${name}`);
}

// ---------- sidebar collapse, mobile menu, ⌘K palette ----------
if (screen.get('fde-nav-collapsed', false)) document.body.classList.add('nav-collapsed');
$('navCollapse').addEventListener('click', () => {
  const on = !document.body.classList.contains('nav-collapsed');
  document.body.classList.toggle('nav-collapsed', on); screen.set('fde-nav-collapsed', on);
  $('navCollapse').textContent = on ? '»' : '«';
});
$('navCollapse').textContent = document.body.classList.contains('nav-collapsed') ? '»' : '«';
$('navBurger').addEventListener('click', () => {
  const on = !document.body.classList.contains('nav-open');
  document.body.classList.toggle('nav-open', on); $('navBurger').setAttribute('aria-expanded', String(on));
});
document.addEventListener('click', (e) => {
  if (document.body.classList.contains('nav-open') && !e.target.closest('#sidebar, #navBurger')) {
    document.body.classList.remove('nav-open'); $('navBurger').setAttribute('aria-expanded', 'false');
  }
});

let palItems = [], palSel = 0;
const fold = (x) => String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l');
const palMore = []; // functions that add meetings and sources (ux-shell.js): {p, t, k, go}
function palRender() {
  const L = T(), q = fold($('palInput').value.trim());
  const all = [
    ...S.conversations.map((c) => ({ p: `c:${c.id}`, t: displayConvTitle(c), k: L.palKinds.conv })),
    ...palMore.flatMap((f) => f()),
    { p: 'map', t: L.tab_map, k: L.palKinds.work },
    ...S.tabs.map((t) => ({ p: `t:${t.name}`, t: t.title, k: L.palKinds.view })),
  ];
  palItems = q ? all.filter((x) => q.split(/\s+/).every((w) => fold(x.t).includes(w))) : all;
  palSel = Math.min(palSel, Math.max(0, palItems.length - 1));
  $('palList').innerHTML = palItems.length
    ? palItems.map((x, i) => `<li role="option" data-i="${i}" aria-selected="${i === palSel}"><span>${esc(x.t)}</span><small>${esc(x.k)}</small></li>`).join('')
    : `<li class="none">${esc(L.palNone)}</li>`;
  $('palList').querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
}
function palOpen() { $('palette').hidden = false; $('palInput').value = ''; palSel = 0; palRender(); $('palInput').focus(); }
function palClose() { $('palette').hidden = true; }
function palGo(i) {
  const x = palItems[i]; if (!x) return; palClose();
  if (x.go) x.go();
  else if (x.p.startsWith('c:')) { leaveMeeting(); show('chat'); switchConversation(x.p.slice(2)); }
  else if (x.p.startsWith('t:')) reopenTab(x.p.slice(2));
  else show(x.p);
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
  if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === 'k' && !document.querySelector('dialog[open]')) { e.preventDefault(); if ($('palette').hidden) palOpen(); else palClose(); }
  if (e.key === 'Escape' && current() === 'map' && !document.querySelector('dialog[open], .modal:not([hidden])')) $('mapFrame').contentWindow?.postMessage({ fde: 'escape' }, '*');
  if (e.key === 'Escape' && !$('consentModal').hidden) closeConsent();
  if (e.key === 'Escape' && !$('answerModal').hidden) closeAnswerModal();
  if (e.key === 'Escape' && !$('settingsModal').hidden) closeSettings();
});

// ---------- custom agent tabs ----------
const side = new Map();
const scopeOf = (pane) => (pane === 'map' ? 'map' : pane.startsWith('t:') ? `tab-${pane.slice(2).replace(/\.html$/, '')}` : 'main');
function renderTabs(tabs, announce) {
  const L = T(), fresh = tabs.filter((t) => !S.seenTabs.has(`${t.name}:${t.mtime}`));
  S.tabs = tabs;
  const h = hiddenTabs(), shown = tabs.filter((t) => !(t.name in h) || t.mtime > h[t.name]);
  const bar = $('agentTabs'), panes = $('agentPanes'), sel = current();
  const freshNames = new Set(fresh.map((t) => t.name));
  const wasFresh = new Set([...bar.querySelectorAll('.ttab.fresh')].map((b) => b.dataset.p.slice(2)));
  bar.innerHTML = shown.map((t) => `<button class="nav-item ttab${(announce && freshNames.has(t.name)) || wasFresh.has(t.name) ? ' fresh' : ''}" role="tab" data-p="t:${esc(t.name)}" aria-selected="false" title="${esc(t.title)}"><span class="ni" aria-hidden="true">▦</span><span class="lbl">${esc(t.title)}</span><span class="dot"></span><span class="x" role="button" aria-label="Close">×</span></button>`).join('');
  const keep = new Set(shown.map((t) => `t:${t.name}`));
  panes.querySelectorAll('.pane').forEach((p) => { if (!keep.has(p.dataset.pane)) { side.delete(scopeOf(p.dataset.pane)); p.remove(); } });
  for (const t of shown) {
    let pane = panes.querySelector(`.pane[data-pane="t:${CSS.escape(t.name)}"]`);
    if (!pane) {
      pane = document.createElement('div'); pane.className = 'pane pane-frame'; pane.dataset.pane = `t:${t.name}`; pane.hidden = true;
      pane.innerHTML = `<div class="framehead"><h3></h3><span class="meta"></span><span class="acts"><button class="btn small" data-act="reload" type="button">${esc(L.reload)}</button><button class="btn small" data-act="delete" type="button">${esc(L.deleteFile)}</button></span></div><div class="frame-wrap"><iframe sandbox="allow-scripts" title=""></iframe></div>`;
      pane.querySelector('[data-act="reload"]').addEventListener('click', () => { pane.querySelector('iframe').src = `${BASE}/view/tabs/${encodeURIComponent(t.name)}?v=${Date.now()}`; });
      pane.querySelector('[data-act="delete"]').addEventListener('click', () => deleteTab(t.name));
      panes.appendChild(pane);
      const sc = scopeOf(`t:${t.name}`);
      if (!side.has(sc)) side.set(sc, new SideChat(sc, pane, t.title));
    }
    pane.querySelector('h3').textContent = t.title;
    pane.querySelector('.meta').textContent = `view/tabs/${t.name}`;
    const frame = pane.querySelector('iframe'); frame.title = t.title;
    if (frame.dataset.v !== String(t.mtime)) { frame.dataset.v = String(t.mtime); frame.src = `${BASE}/view/tabs/${encodeURIComponent(t.name)}?v=${t.mtime}`; }
  }
  tabs.forEach((t) => S.seenTabs.add(`${t.name}:${t.mtime}`));
  if (announce && fresh.length) { const t = fresh[fresh.length - 1]; show(`t:${t.name}`, true); toast(`${t.title}`); }
  else show(document.querySelector(`.ttab[data-p="${CSS.escape(sel)}"]`) ? sel : 'chat', true);
}

class SideChat {
  constructor(scope, pane, label) {
    const L = T();
    this.scope = scope; this.pending = null; this.loaded = false; this.busy = false;
    pane.classList.add('has-side');
    const open = store.get(`fde-side-${scope}`, false);
    pane.classList.toggle('side-open', open);
    const box = document.createElement('aside'); box.className = 'side';
    box.innerHTML = `<header class="side-head"><span class="dot"></span><div class="who"><strong>${esc(L.editView)}</strong><small></small></div><button class="btn ghost small" data-act="hide" type="button">⟩</button></header>
      <div class="side-log"><p class="side-empty">${esc(L.sideEmpty)}</p></div>
      <form class="side-form"><textarea rows="2" placeholder="${esc(L.sidePh)}"></textarea><div class="side-row"><span class="hint">${esc(L.sideHint)}</span><button class="btn small" data-act="stop" type="button" hidden>${esc(L.stop)}</button><button class="btn primary small" type="submit">${esc(L.send)}</button></div></form>`;
    box.querySelector('small').textContent = label;
    pane.appendChild(box);
    const toggle = document.createElement('button'); toggle.type = 'button'; toggle.className = 'btn small agent-toggle';
    toggle.innerHTML = `<span class="dot"></span>${esc(L.editView)}`;
    pane.querySelector('.framehead .acts').prepend(toggle);
    this.pane = pane; this.box = box; this.log = box.querySelector('.side-log'); this.ta = box.querySelector('textarea'); this.toggleBtn = toggle;
    const setOpen = (v) => { pane.classList.toggle('side-open', v); store.set(`fde-side-${scope}`, v); if (v) { this.load(); this.ta.focus(); } };
    toggle.addEventListener('click', () => setOpen(!pane.classList.contains('side-open')));
    box.querySelector('[data-act="hide"]').addEventListener('click', () => setOpen(false));
    box.querySelector('[data-act="stop"]').addEventListener('click', () => api('/api/chat/stop', { scope }).catch((e) => toast(e.message)));
    box.querySelector('form').addEventListener('submit', (e) => {
      e.preventDefault(); const v = this.ta.value.trim(); if (!v || this.busy) return;
      const message = { text: v, scope, msg_id: crypto.randomUUID() };
      this.ta.value = ''; this.setBusy(true);
      this.load().then(() => api('/api/chat', message)).catch((err) => { this.setBusy(false); this.ta.value = [v, this.ta.value].filter(Boolean).join('\n'); toast(err.message); });
    });
    this.ta.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); box.querySelector('form').requestSubmit(); } });
    if (open) this.load();
  }
  async load() {
    if (this.loaded) return; this.loaded = true;
    try { const d = await fetch(`/api/chat?scope=${encodeURIComponent(this.scope)}`).then((r) => r.json()); (d.chat || []).forEach((m) => (m.role === 'user' ? this.user(m) : this.agent(m))); if (d.busy) this.start(); }
    catch (e) { this.loaded = false; toast(e.message); }
  }
  add(node) { this.log.querySelector('.side-empty')?.remove(); this.log.appendChild(node); this.log.scrollTop = this.log.scrollHeight; return node; }
  user(m) { const d = el('msg me', '<div class="bubble"></div>'); d.querySelector('.bubble').textContent = m.text; return this.add(d); }
  agent(m) { const d = el('msg agent', '<div class="text"></div>'); d.querySelector('.text').innerHTML = md(m.text); if (m.error) d.appendChild(el('err', esc(m.error))); if (m.cost != null) d.appendChild(el('foot', esc(`${hhmm(m.at)} · ${T().costLabel(m.cost)}`))); return this.add(d); }
  start() { if (!this.pending) this.pending = { el: this.add(el('msg agent', '<div class="text"></div><div class="trace"><span class="run">…</span></div>')), text: '' }; this.setBusy(true); }
  setBusy(b) { this.busy = b; this.box.querySelector('[data-act="stop"]').hidden = !b; this.box.querySelector('[type="submit"]').disabled = b; this.toggleBtn.classList.toggle('working', b); this.box.classList.toggle('working', b); }
  onUser(m) { if (!this.loaded) { this.setBusy(true); return; } this.user(m); this.start(); }
  onDelta(d) { if (!this.loaded) return; this.start(); this.pending.text += d.text; this.pending.el.querySelector('.text').innerHTML = md(visibleText(this.pending.text)); this.log.scrollTop = this.log.scrollHeight; }
  onTool(t) { if (!this.loaded) return; this.start(); const tr = this.pending.el.querySelector('.trace'); tr.querySelector('.run')?.classList.remove('run'); const ln = document.createElement('span'); ln.className = 'run'; ln.textContent = `${t.name}${t.detail ? ` · ${t.detail}` : ''}`; tr.appendChild(ln); while (tr.children.length > 3) tr.firstChild.remove(); }
  onDone(m) { if (this.pending) this.pending.el.remove(); this.pending = null; if (this.loaded) this.agent(m); this.setBusy(false); }
}
function sideFor(scope) { return side.get(scope); }

// ---------- map iframe messages (including Ask agent from Gaps tab!) ----------
window.addEventListener('message', async (ev) => {
  const d = ev.data;
  if (ev.source !== $('mapFrame').contentWindow || !d || typeof d !== 'object') return;
  if (d.fde === 'place') { mapPlace = d; return; }
  if (d.fde === 'ask' && d.text) {
    show('chat');
    $('msg').value = [$('msg').value.trimEnd(), String(d.text)].filter(Boolean).join('\n'); // what was being written stays
    saveDraft(); $('msg').focus();
    return;
  }
  if (d.fde === 'link') {
    const reply = (r) => { try { ev.source.postMessage({ fde: 'link-result', id: d.id, ...r }, '*'); } catch {} };
    try { await api('/api/links', { op: d.op, from: d.from, rel: d.rel, to: d.to }); reply({ ok: true }); }
    catch (e) { reply({ ok: false, error: e.message }); toast(e.message); }
  }
});
const mapTheme = () => (document.documentElement.dataset.theme ? `theme=${document.documentElement.dataset.theme}` : '');
let mapPlace = null; // what the map shows now, so a map made again after a change opens at the same place
function reloadMap() {
  const { view: v, id } = mapPlace || {}, at = [v?.x, v?.y, v?.k].every(Number.isFinite) ? `&at=${v.x},${v.y},${v.k}` : '';
  $('mapFrame').src = `${BASE}/view/index.html?v=${Date.now()}#${mapTheme()}${at}${id ? `&sel=${encodeURIComponent(id)}` : ''}`;
}

// ---------- conversations sidebar ----------
function activeConvObj() {
  return S.conversations.find((c) => c.id === S.conv) || S.conversations[0] || { id: 'main', title: T().mainConv, description: '' };
}
function displayConvTitle(c) {
  const L = T();
  if (c.id === 'main' && (c.title === 'Main conversation' || c.title === 'Rozmowa główna')) return L.mainConv;
  return c.auto_title ? L.newConv : c.title;
}
function renderConversations() {
  const L = T();
  const list = S.conversations.length ? S.conversations : [{ id: 'main', title: L.mainConv, description: '' }];
  if (!list.some((c) => c.id === S.conv)) { S.conv = 'main'; store.set('fde-active-conv', 'main'); }
  const ordered = [list[0], ...list.slice(1).reverse()];
  const trashSvg = '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v3" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  $('convList').innerHTML = ordered.map((c) => {
    const title = displayConvTitle(c);
    const delLbl = c.id === 'main' ? L.clearConv : L.delConv;
    return `<div class="conv-item" role="option" data-cid="${esc(c.id)}" aria-selected="${c.id === S.conv}" title="${esc(title)}">
      <span class="c-txt"><span class="c-title">${esc(title)}</span></span>
      <span class="c-acts">
        <button type="button" class="c-act" data-edit="${esc(c.id)}" title="${esc(L.topic)}" aria-label="${esc(L.topic)}">✎</button>
        <button type="button" class="c-act del" data-del="${esc(c.id)}" title="${esc(delLbl)}" aria-label="${esc(delLbl)}">${trashSvg}</button>
      </span>
    </div>`;
  }).join('');
}
function startInlineRename(cid) {
  const row = $('convList').querySelector(`.conv-item[data-cid="${CSS.escape(cid)}"]`);
  const conv = S.conversations.find((c) => c.id === cid) || { id: cid, title: '' };
  if (!row) return;
  const txt = row.querySelector('.c-txt');
  const orig = displayConvTitle(conv);
  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'c-inline';
  input.maxLength = 120;
  input.value = conv.auto_title ? '' : orig;
  input.placeholder = T().newConv;
  txt.innerHTML = '';
  txt.appendChild(input);
  const acts = row.querySelector('.c-acts');
  if (acts) acts.style.display = 'none';
  input.focus();
  input.select();
  let settled = false;
  const finish = async (save) => {
    if (settled) return;
    settled = true;
    const val = input.value.trim();
    if (save && val && val !== orig) {
      try {
        const updated = await api(`/api/conversations/${encodeURIComponent(cid)}`, { title: val });
        S.conversations = S.conversations.map((c) => (c.id === updated.id ? updated : c));
      } catch (err) { toast(err.message); }
    }
    renderConversations();
  };
  input.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); finish(true); }
    else if (ev.key === 'Escape') { ev.preventDefault(); finish(false); }
  });
  input.addEventListener('blur', () => finish(true));
  input.addEventListener('click', (ev) => ev.stopPropagation());
}
$('convList').addEventListener('click', async (e) => {
  const edit = e.target.closest('[data-edit]');
  if (edit) { e.stopPropagation(); startInlineRename(edit.dataset.edit); return; }
  const del = e.target.closest('[data-del]');
  if (del) {
    e.stopPropagation();
    const cid = del.dataset.del;
    const msg = cid === 'main' ? T().confirmClearConv : T().confirmDelConv;
    if (!confirm(msg)) return;
    try {
      const res = await api(`/api/conversations/${encodeURIComponent(cid)}/delete`, {});
      if (res.conversations) S.conversations = res.conversations;
      if (cid === S.conv) {
        if (cid === 'main') renderMainChat([], false);
        else await switchConversation('main');
      }
      renderConversations();
    } catch (err) { toast(err.message); }
    return;
  }
  const item = e.target.closest('[data-cid]');
  if (item && !item.querySelector('.c-inline')) { leaveMeeting(); show('chat'); await switchConversation(item.dataset.cid); }
});
$('convList').addEventListener('dblclick', (e) => {
  const item = e.target.closest('[data-cid]');
  if (item && !e.target.closest('.c-acts') && !item.querySelector('.c-inline')) startInlineRename(item.dataset.cid);
});
// ---------- a message being written belongs to its thread ----------
const drafts = store.get('fde-drafts', {});
function setDraft(scope, text) {
  if (text) drafts[scope] = text; else delete drafts[scope];
  store.set('fde-drafts', drafts);
}
function growMsg() { const t = $('msg'); t.style.height = 'auto'; t.style.height = `${Math.min(t.scrollHeight + 2, 220)}px`; } // the box grows with the text, like Claude's
function saveDraft() { setDraft(S.conv, $('msg').value); growMsg(); }
$('msg').addEventListener('input', saveDraft);

async function switchConversation(id) {
  if (!id) return;
  if (id !== S.conv) {
    saveDraft(); places.set(S.conv, chatPlace());
    S.conv = id; store.set('fde-active-conv', id);
    $('msg').value = drafts[id] || ''; growMsg();
    chat.querySelectorAll('.msg, .card, .sys').forEach((x) => x.remove()); // never the old thread under the new name
    pending = null; setBusy(outbox.has(id)); syncWelcome();
  }
  renderConversations();
  window.dispatchEvent(new CustomEvent('fde:thread'));
  try {
    const d = await fetch(`/api/chat?scope=${encodeURIComponent(id)}`).then((r) => r.json());
    if (S.conv === id) renderMainChat(d.chat || [], d.busy, places.get(id)); // a slow answer about a thread left in the meantime
  } catch (e) { toast(e.message); }
}
async function newThread() {
  try {
    const created = await api('/api/conversations', {});
    if (!S.conversations.some((c) => c.id === created.id)) S.conversations.push(created);
    await switchConversation(created.id);
    $('msg').focus();
  } catch (err) { toast(err.message); }
}
$('newConvBtn').addEventListener('click', () => { leaveMeeting(); show('chat'); newThread(); });

// ---------- Settings modal ----------
let modalLang = 'en';
function syncSettingsUi(st) {
  if (!st) return;
  S.settings = st;
  S.lang = st.language === 'pl' ? 'pl' : 'en';
  S.agentBackend = st.agent_backend || 'claude';
  S.agentBackends = st.agent_backends || [];
  S.sttOk = !!st.has_elevenlabs_key;
  $('auto').checked = !!st.analysis_auto;
  $('interval').value = String(st.analysis_interval || 3);
  if (!S.sttOk) { $('sttStatus').textContent = T().sttNoKey; $('sttStatus').className = 'bad'; }
  else if ($('sttStatus').className === 'bad') { $('sttStatus').textContent = T().sttReady; $('sttStatus').className = ''; }
  applyLang();
  window.dispatchEvent(new CustomEvent('fde:settings', { detail: st }));
}
function openSettings() {
  const st = S.settings || { language: S.lang, analysis_auto: true, analysis_interval: 3, agent_backend: S.agentBackend, agent_backends: S.agentBackends, model: '', has_elevenlabs_key: S.sttOk, client_folder: '' };
  modalLang = st.language || S.lang;
  $('setLangSeg').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lang === modalLang)));
  $('anthropicRow').hidden = !st.has_anthropic_key && !(S.setup || []).some((r) => r.id === 'claude-login');
  $('auto').checked = !!st.analysis_auto;
  $('interval').value = String(st.analysis_interval || 3);
  $('setAnthropicKey').value = '';
  const aks = $('anthropicKeyStatus');
  aks.textContent = st.has_anthropic_key ? T().setKeyOk : T().setKeyMissing;
  aks.className = `key-pill${st.has_anthropic_key ? ' ok' : ''}`;
  $('setElevenKey').value = '';
  const ks = $('keyStatus');
  ks.textContent = st.has_elevenlabs_key ? T().setKeyOk : T().setKeyMissing;
  ks.className = `key-pill${st.has_elevenlabs_key ? ' ok' : ''}`;
  $('setFolder').textContent = st.client_folder || '';
  $('settingsModal').hidden = false;
}
function closeSettings() { $('settingsModal').hidden = true; }
$('openSettings').addEventListener('click', openSettings);
$('closeSettings').addEventListener('click', closeSettings);
$('cancelSettings').addEventListener('click', closeSettings);
$('settingsModal').addEventListener('click', (e) => { if (e.target === $('settingsModal')) closeSettings(); });
$('setLangSeg').addEventListener('click', (e) => {
  const b = e.target.closest('[data-lang]'); if (!b) return;
  modalLang = b.dataset.lang;
  $('setLangSeg').querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.lang === modalLang)));
});
$('quickLang').addEventListener('click', async () => {
  const next = S.lang === 'en' ? 'pl' : 'en';
  try { const updated = await api('/api/settings', { language: next }); syncSettingsUi(updated); }
  catch (e) { toast(e.message); }
});
$('settingsForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    language: modalLang,
    analysis_auto: $('auto').checked,
    analysis_interval: Number($('interval').value),
  };
  const akey = $('setAnthropicKey').value.trim();
  if (akey) payload.anthropic_key = akey;
  const key = $('setElevenKey').value.trim();
  if (key) payload.elevenlabs_key = key;
  try {
    const updated = await api('/api/settings', payload);
    syncSettingsUi(updated);
    closeSettings();
    toast(T().settingsSaved);
  } catch (err) { toast(err.message); }
});

// ---------- stage & chat ----------
function renderStage(st) {
  S.stage = st;
  renderPrompts(S.prompts);
}

// ---------- AI starter prompts (empty chat) & live client questions (right transcript panel) ----------
function hasChatItems() {
  return !!chat.querySelector('.msg, .card, .sys');
}
function syncWelcome() {
  $('welcome').hidden = hasChatItems();
}
function renderPrompts(list) {
  S.prompts = Array.isArray(list) ? list.slice(0, 3) : [];
  $('welcomePrompts').innerHTML = S.prompts.map((p, i) => `
    <button type="button" class="prompt-card" data-pi="${i}" title="${esc(p.prompt)}">
      <span class="pc-top"><span class="pc-title">${esc(p.title)}</span><span class="pc-arr" aria-hidden="true">↗</span></span>
      ${p.desc ? `<span class="pc-desc">${esc(p.desc)}</span>` : ''}
    </button>`).join('');
  syncWelcome();
}
$('welcomePrompts').addEventListener('click', (e) => {
  const b = e.target.closest('[data-pi]'); if (!b) return;
  const item = S.prompts[Number(b.dataset.pi)]; if (!item) return;
  sendChat(item.prompt);
});

// ---------- permanent 3-card question carousel at top of chat + answer popup with live mic dictation ----------
let qQueue = [];
let qVisible = [];
let activeAnswerQ = null;
let ansDict = null;

// While recording the questions are open; otherwise they wait on one line with their number. Each is remembered apart.
const inCall = () => copilot.live().length > 0 || !!S.recording;
const talking = () => !!S.recording || !!local;
function foldQuestions() {
  const v = talking() ? screen.get('fde-qbar-collapsed', false) : !screen.get('fde-plan-open', false);
  $('qBar').classList.toggle('collapsed', v);
  $('qToggle').setAttribute('aria-expanded', String(!v));
}
$('qChip').addEventListener('click', () => { $('qToggle').click(); $('qChip').setAttribute('aria-expanded', String(!$('qBar').classList.contains('collapsed'))); });
{ // the + by the message box: attach a source, web checks
  const pop = $('plusPop'), btn = $('attachBtn'), open = (v) => { pop.hidden = !v; btn.setAttribute('aria-expanded', String(v)); };
  btn.addEventListener('click', (e) => { e.stopPropagation(); open(pop.hidden); });
  document.addEventListener('click', (e) => { if (!pop.hidden && (!e.target.closest('#plusPop') || e.target.closest('#plusAttach'))) open(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !pop.hidden) { open(false); btn.focus(); } });
}
$('qToggle').addEventListener('click', () => {
  const folded = $('qBar').classList.contains('collapsed');
  if (talking()) screen.set('fde-qbar-collapsed', !folded); else screen.set('fde-plan-open', folded);
  foldQuestions();
});

function renderLiveQuestions(list) {
  if (Array.isArray(list)) S.suggestions = list;
  const L = T();
  const liveQs = copilot.live(), during = inCall();
  foldQuestions();
  // during a call only the current questions are shown; the visit plan waits in the folded list
  const recording = talking();
  qQueue = recording ? liveQs.slice(0, 1) : during ? liveQs : [...S.suggestions]; // while recording: one thing to ask
  const bar = $('qBar');
  const pageSize = 2;
  const maxStart = Math.max(0, qQueue.length - 1);
  if (S.qIdx > maxStart) S.qIdx = 0;
  const page = qQueue.slice(S.qIdx, S.qIdx + pageSize);
  qVisible = page;
  copilot.renderMore(during ? page : S.suggestions);
  bar.hidden = !qQueue.length && !S.recording && !$('qMore').children.length;
  const chip = $('qChip'); // outside a call the questions wait as one small tag in the header, not as a bar of their own
  chip.hidden = bar.hidden || recording; chip.textContent = `${L.qBarTitle} · ${qQueue.length}`;
  chip.setAttribute('aria-expanded', String(!bar.classList.contains('collapsed')));
  if (bar.hidden) return;
  bar.classList.toggle('talk', recording);

  $('qBarCnt').textContent = String(qQueue.length);
  $('qPrev').hidden = $('qNext').hidden = qQueue.length <= pageSize;
  $('qGrid').className = `q-grid ${page.length > 1 ? 'two' : 'one'}`;
  const put = (html) => { if ($('qGrid').was !== html) { $('qGrid').innerHTML = html; $('qGrid').was = html; } }; // the same question stays untouched: focus, animation
  if (!page.length) { put(`<p class="q-none">${esc(L.qNone)}</p>`); return; }
  if (recording) {
    const q = page[0], at = q.quote ? saidAt(q.quote, q.cardId) : null;
    put(`<div class="q-main" data-id="${esc(q.cardId)}">
      <h3>${esc(q.text)}</h3>
      ${q.why ? `<p class="q-main-why">${esc(q.why)}</p>` : ''}
      <div class="q-main-foot">
        ${q.quote ? `<button type="button" class="q-from" data-said="${esc(q.quote)}" data-card="${esc(q.cardId)}" title="${esc(L.saidWhere)}"><q lang="${S.lang}">${esc(q.quote)}</q>${at ? `<time>${esc(at.t)}</time>` : ''}</button>` : ''}
        <span class="q-main-acts"><button type="button" class="btn small" data-qa="0">${esc(L.qAnswer)}</button><button type="button" class="btn small" data-qd="0">✓ ${esc(L.qDone)}</button><button type="button" class="btn small" data-qx="0">${esc(L.qSkip)}</button></span>
      </div></div>`);
    return;
  }

  put(page.map((q, i) => `
    <div class="q-card${q.source === 'live' ? ` current${i === 0 ? ' top' : ''}` : ''}" data-qi="${i}" title="${esc(q.text)}${q.why ? `\n— ${q.why}` : ''}">
      ${q.source === 'live' && i === 0 ? `<div class="q-most">${esc(L.qMost)}</div>` : ''}
      <div class="q-card-text">${esc(q.text)}</div>
      ${q.why ? `<div class="q-card-why">${esc(q.why)}</div>` : ''}
      <div class="q-card-foot">
        ${q.quote ? `<span class="q-quote" title="${esc(L.liveBadge)}"><q lang="${S.lang}">${esc(q.quote)}</q></span>` : ''}
        <span class="q-card-acts">
          <button type="button" class="q-ans-btn" data-qa="${i}">${esc(L.qAnswer)}</button>
          <button type="button" class="q-done-btn" data-qd="${i}" title="${esc(L.qMarkDone)}">✓</button>
          ${q.source === 'live' ? `<button type="button" class="q-done-btn" data-qx="${i}" title="${esc(L.btnSkip)}">×</button>` : ''}
        </span>
      </div>
    </div>`).join(''));
}
// ---------- from a question to the words it comes from ----------
const bare = (text) => String(text || '').toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/ł/g, 'l').match(/[\p{L}\p{N}]+/gu) || [];
const saidCache = new Map(); // a question keeps its place, also when the same words are said again later
/** The line of the transcript a quote comes from: {el, t}. The server accepts only quotes said inside one line. */
function saidAt(quote, key) {
  const rows = [...$('lines').querySelectorAll('.line:not(.partial)')];
  const found = (el) => ({ el, t: el.querySelector('time').textContent });
  const known = key && saidCache.get(key), same = known && rows.find((r) => r.dataset.t0 === known);
  if (same) return found(same);
  const want = bare(quote); if (!want.length) return null;
  let best = null, score = 0;
  for (const el of rows) {
    const line = bare(el.querySelector('span').textContent);
    for (let i = 0; i < line.length; i++) for (let j = 0; j < want.length; j++) {
      let n = 0; while (i + n < line.length && j + n < want.length && line[i + n] === want[j + n]) n += 1;
      if (n && n >= score) { score = n; best = el; }
    }
  }
  if (!best || score < Math.max(Math.min(3, want.length), Math.round(want.length * 0.6))) return null;
  if (key) saidCache.set(key, best.dataset.t0);
  return found(best);
}
function jumpTo(quote, key) {
  window.dispatchEvent(new CustomEvent('fde:side', { detail: 'text' }));
  if (matchMedia('(max-width: 820px)').matches) document.body.classList.add('mobile-trans');
  const at = saidAt(quote, key);
  S.picked = at ? at.el.dataset.t0 : null; markPicked();
  if (!at) { toast(T().saidGone); return; }
  at.el.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  at.el.focus({ preventScroll: true });
}
function markPicked() { for (const el of $('lines').querySelectorAll('.line')) el.classList.toggle('pick', !!S.picked && el.dataset.t0 === S.picked); }
$('focus').addEventListener('click', (e) => { const b = e.target.closest('[data-said]'); if (b) jumpTo(b.dataset.said, b.dataset.card); });
$('qPrev').addEventListener('click', () => {
  if (qQueue.length <= 2) return;
  S.qIdx = S.qIdx - 2 < 0 ? Math.floor((qQueue.length - 1) / 2) * 2 : S.qIdx - 2;
  renderLiveQuestions();
});
$('qNext').addEventListener('click', () => {
  if (qQueue.length <= 2) return;
  S.qIdx = S.qIdx + 2 >= qQueue.length ? 0 : S.qIdx + 2;
  renderLiveQuestions();
});

function openAnswerModal(item) {
  const cur = item || qVisible[0];
  if (!cur) return;
  activeAnswerQ = cur;
  $('ansQuestion').textContent = cur.text;
  $('ansWhy').textContent = cur.why || '';
  $('ansWhy').hidden = !cur.why;
  $('ansText').value = '';
  $('ansMicStatus').textContent = '';
  $('ansMicLbl').textContent = T().ansMicStart;
  $('ansMic').classList.remove('on');
  $('answerModal').hidden = false;
  $('ansText').focus();
}
async function stopAnsDictation() {
  if (!ansDict) return;
  const d = ansDict; ansDict = null;
  $('ansMic').classList.remove('on');
  $('ansMicLbl').textContent = T().ansMicStart;
  $('ansMicStatus').textContent = '';
  if (d.kind === 'eleven') {
    try { await d.stt.stop(); } catch {}
    d.tracks.forEach((t) => t.stop());
  } else if (d.kind === 'web') {
    try { d.rec.stop(); } catch {}
  }
}
async function startAnsDictation() {
  if (ansDict) { await stopAnsDictation(); return; }
  const L = T();
  let baseText = $('ansText').value.trim();
  const commit = (chunk) => {
    chunk = String(chunk || '').trim();
    if (!chunk) return;
    baseText = baseText ? `${baseText} ${chunk}` : chunk;
    $('ansText').value = baseText;
  };
  const showInterim = (part) => {
    const p = String(part || '').trim();
    $('ansText').value = p ? (baseText ? `${baseText} ${p}` : p) : baseText;
  };
  if (S.sttOk && navigator.mediaDevices?.getUserMedia) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
      const t0 = performance.now();
      $('ansMic').classList.add('on');
      $('ansMicLbl').textContent = L.ansMicStop;
      $('ansMicStatus').textContent = L.ansMicListening;
      const stt = startStt({
        stream, clock: () => performance.now() - t0, language: S.lang,
        token: () => api('/api/stt-token', {}).then((d) => d.token),
        onSpan: (s) => commit(s.text),
        onPartial: showInterim,
        onState: (st) => {
          $('ansMicStatus').textContent = L.sttMap[st.status] || st.status;
          if (st.status === 'failed') { toast(st.error || L.ansMicNone); stopAnsDictation(); }
        },
      });
      ansDict = { kind: 'eleven', stt, tracks: stream.getTracks() };
      return;
    } catch (e) { toast(e.message); return; }
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { toast(L.ansMicNone); return; }
  const rec = new SR();
  rec.lang = S.lang === 'pl' ? 'pl-PL' : 'en-US';
  rec.continuous = true; rec.interimResults = true;
  rec.onresult = (ev) => {
    let interim = '';
    for (let i = ev.resultIndex; i < ev.results.length; i += 1) {
      const t = ev.results[i][0].transcript;
      if (ev.results[i].isFinal) commit(t); else interim += t;
    }
    showInterim(interim);
  };
  rec.onerror = (ev) => { toast(ev.error || L.ansMicNone); stopAnsDictation(); };
  rec.onend = () => { if (ansDict?.rec === rec) stopAnsDictation(); };
  rec.start();
  $('ansMic').classList.add('on');
  $('ansMicLbl').textContent = L.ansMicStop;
  $('ansMicStatus').textContent = L.ansMicListening;
  ansDict = { kind: 'web', rec };
}
function closeAnswerModal() {
  stopAnsDictation();
  $('answerModal').hidden = true;
  activeAnswerQ = null;
}
$('qGrid').addEventListener('click', async (e) => {
  const done = e.target.closest('[data-qd]');
  if (done) {
    e.stopPropagation();
    const cur = qVisible[Number(done.dataset.qd)]; if (!cur) return;
    try { await api('/api/questions/answer', { question: cur.text, answer: '', card_id: cur.cardId || null, send_to_chat: false }); }
    catch (err) { toast(err.message); }
    return;
  }
  const skip = e.target.closest('[data-qx]');
  if (skip) {
    e.stopPropagation();
    const id = qVisible[Number(skip.dataset.qx)].cardId;
    api(`/api/cards/${id}`, { state: 'skipped' })
      .then(() => toast(T().qSkipped, 6000, T().undoLabel, () => api(`/api/cards/${id}`, { state: 'open' }).catch((err) => toast(err.message))))
      .catch((err) => toast(err.message));
    return;
  }
  const ans = e.target.closest('[data-qa]');
  if (ans) { e.stopPropagation(); openAnswerModal(qVisible[Number(ans.dataset.qa)]); return; }
  const card = e.target.closest('[data-qi]');
  if (card) openAnswerModal(qVisible[Number(card.dataset.qi)]);
});
$('ansMic').addEventListener('click', startAnsDictation);
$('closeAnswer').addEventListener('click', closeAnswerModal);
$('cancelAnswer').addEventListener('click', closeAnswerModal);
$('answerModal').addEventListener('click', (e) => { if (e.target === $('answerModal')) closeAnswerModal(); });
$('ansJustClose').addEventListener('click', async () => {
  const cur = activeAnswerQ; if (!cur) return;
  await stopAnsDictation();
  closeAnswerModal();
  try { await api('/api/questions/answer', { question: cur.text, answer: '', card_id: cur.cardId || null, send_to_chat: false }); }
  catch (e) { toast(e.message); }
});
$('answerForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const cur = activeAnswerQ; if (!cur || $('submitAnswer').disabled) return;
  const message = compose(''); // the thread and its sources now, not after the dictation ends
  $('submitAnswer').disabled = true;
  await stopAnsDictation();
  const answer = $('ansText').value.trim();
  closeAnswerModal();
  $('submitAnswer').disabled = false;
  try {
    await api('/api/questions/answer', { ...message, text: undefined, question: cur.text, answer, card_id: cur.cardId || null, send_to_chat: !!answer });
  } catch (err) { if (answer) giveBack(message.scope, `${cur.text}\n${answer}`); toast(err.message, 6000); }
});

const chat = $('chat');
function scrollChat() { const p = $('chatScroll'); p.scrollTop = p.scrollHeight; }
/** Run a change of the chat and follow it only when the reader was at the bottom already. */
function follow(fn) {
  const p = $('chatScroll'), stuck = p.scrollHeight - p.scrollTop - p.clientHeight < 48, out = fn();
  if (stuck) scrollChat();
  return out;
}
function add(node) { return follow(() => { chat.appendChild(node); syncWelcome(); return node; }); }
// Where the reader is: the first visible message and how far into it. It survives another width (the analysis panel) and a redraw.
const places = new Map();
function chatPlace() {
  const p = $('chatScroll');
  if (p.scrollHeight - p.scrollTop - p.clientHeight < 48) return null;
  const top = p.getBoundingClientRect().top, items = [...chat.querySelectorAll('.msg, .card')], i = items.findIndex((x) => x.getBoundingClientRect().bottom > top);
  if (i < 0) return null;
  const r = items[i].getBoundingClientRect();
  return { i, part: (top - r.top) / Math.max(1, r.height) };
}
function toPlace(place) {
  const item = place && chat.querySelectorAll('.msg, .card')[place.i];
  if (!item) { scrollChat(); return; }
  const p = $('chatScroll'), r = item.getBoundingClientRect();
  p.scrollTop += r.top - p.getBoundingClientRect().top + place.part * r.height;
}
function el(cls, html) { const d = document.createElement('div'); d.className = cls; d.innerHTML = html; return d; }

function prettyToolName(name) {
  const s = String(name || '');
  if (s.startsWith('mcp__offdesk__')) return `Relate · ${s.slice(14)}`;
  return s;
}
function buildThinkEl({ live = false, steps = [], thinking = '', seconds = null, open = false } = {}) {
  const L = T();
  const det = document.createElement('details');
  det.className = `think${live ? ' working' : ''}`; // not "live": that class is the transcript panel, with a border and a shadow
  if (open) det.open = true;
  const summaryLabel = live
    ? (steps.length ? L.thinkWorkingStep(prettyToolName(steps[steps.length - 1].name), steps.length) : L.thinkWorking)
    : L.thinkDone(steps.length, seconds);
  det.innerHTML = `<summary>${live ? '<span class="think-dots" aria-hidden="true"><i></i><i></i><i></i></span>' : '<span class="think-done-ic" aria-hidden="true">✦</span>'}<span class="think-lbl">${esc(summaryLabel)}</span><span class="think-time"></span><span class="think-chev" aria-hidden="true">›</span></summary><div class="think-body"><div class="think-text"></div><div class="think-steps"></div></div>`;
  const txt = det.querySelector('.think-text');
  txt.textContent = thinking || '';
  txt.hidden = !thinking;
  const stBox = det.querySelector('.think-steps');
  stBox.innerHTML = steps.map((s, idx) => `<div class="think-step${live && idx === steps.length - 1 ? ' active' : ''}"><span class="st-dot"></span><span class="st-name">${esc(prettyToolName(s.name))}</span>${s.detail ? `<span class="st-det">${esc(s.detail)}</span>` : ''}</div>`).join('');
  stBox.hidden = !steps.length;
  return det;
}

// questions from the analysis live only above the chat; the stream keeps notes
const inStream = (c) => c.source !== 'chat' && c.kind === 'note';
function renderMainChat(messages, busy, place = null) {
  chat.querySelectorAll('.msg, .card, .sys').forEach((x) => x.remove());
  const items = [...messages.map((m) => ({ at: m.at, m }))];
  if (S.conv === 'main') for (const c of S.cards.values()) if (inStream(c)) items.push({ at: c.at, c });
  items.sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
  for (const it of items) { if (it.c) add(cardEl(it.c)); else if (it.m.role === 'user') userMsg(it.m); else agentMsg(it.m); }
  pending = null; setBusy(false);
  const waiting = outbox.get(S.conv); // sent, but the server has not answered yet
  if (waiting && !messages.some((m) => m.msg_id === waiting.msg_id)) { userMsg(waiting); startPending(waiting.msg_id); } else if (busy || waiting) startPending();
  syncWelcome(); toPlace(place);
  window.dispatchEvent(new CustomEvent('fde:chat'));
}
function userMsg(entry) { const d = el('msg me', '<div class="bubble"></div>'); if (entry.msg_id) d.dataset.mid = entry.msg_id; d.querySelector('.bubble').textContent = entry.text; return add(d); }
function agentMsg(entry, keepOpen = false) {
  const parts = entry.parts || [{ text: entry.text }, ...(entry.cards || []).map((card) => ({ card }))];
  const hasTrace = (entry.steps && entry.steps.length) || entry.thinking;
  let last = null, tracePlaced = false;
  const said = parts.filter((p) => !p.card && p.text).map((p) => p.text).join('\n\n').trim();
  for (const p of parts) {
    if (p.card) { if (S.cards.has(p.card)) { add(cardEl(S.cards.get(p.card))); last = null; } }
    else {
      last = add(el('msg agent', '<div class="text"></div>'));
      if (hasTrace && !tracePlaced) {
        last.prepend(buildThinkEl({ live: false, steps: entry.steps || [], thinking: entry.thinking || '', seconds: entry.seconds, open: keepOpen }));
        tracePlaced = true;
      }
      last.querySelector('.text').innerHTML = md(p.text);
    }
  }
  if (!entry.error && entry.cost == null && !entry.backend && !(hasTrace && !tracePlaced)) return;
  last = last || add(el('msg agent', ''));
  if (hasTrace && !tracePlaced) last.prepend(buildThinkEl({ live: false, steps: entry.steps || [], thinking: entry.thinking || '', seconds: entry.seconds, open: keepOpen }));
  if (entry.error) last.appendChild(el('err', esc(entry.error)));
  const bits = [hhmm(entry.at), entry.model && entry.model !== 'default' ? entry.model : entry.backend || '', entry.cost != null ? T().costLabel(entry.cost) : ''].filter(Boolean);
  if (bits.length && (entry.cost != null || entry.backend === 'agy')) {
    const foot = last.appendChild(el('foot', `<span>${esc(bits.join(' · '))}</span>`));
    if (said) { // icons before the time, like Claude's row under an answer
      const b = foot.insertBefore(document.createElement('button'), foot.firstChild); b.type = 'button'; b.className = 'msg-copy';
      b.title = T().copy; b.setAttribute('aria-label', T().copy); b.innerHTML = ICON_COPY; b.copyText = said;
    }
  }
}
const ICON_COPY = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8"/></svg>';
const ICON_DONE = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {
    const t = Object.assign(document.createElement('textarea'), { value: text }); t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.append(t); t.select(); const ok = document.execCommand('copy'); t.remove(); return ok;
  }
}
document.addEventListener('click', async (e) => { // copy and unfold in any agent answer, main chat or a side thread
  const b = e.target.closest('.code-copy, .msg-copy, .code-more'); if (!b) return;
  const L = T();
  if (b.classList.contains('code-more')) { const open = b.closest('.code').classList.toggle('open'); b.textContent = open ? L.showLess : L.showMore; return; }
  const text = b.copyText ?? b.closest('.code').querySelector('pre').textContent;
  if (!(await copyText(text))) return;
  const icon = b.classList.contains('msg-copy'), show = (done) => { if (icon) { b.innerHTML = done ? ICON_DONE : ICON_COPY; b.title = done ? L.copied : L.copy; } else b.textContent = done ? L.copied : L.copy; b.classList.toggle('done', done); };
  show(true); clearTimeout(b.reset); b.reset = setTimeout(() => show(false), 1600);
});
function cardEl(c) { const d = el(`card ${c.kind}`, ''); d.dataset.id = c.id; fillCard(d, c); return d; }
function fillCard(d, c) {
  const L = T(), meta = [c.rule, c.t].filter(Boolean).join(' · ') || (L.cardKind[c.kind] || c.kind);
  const done = c.state === 'asked' || c.state === 'skipped';
  d.classList.toggle('done', done);
  d.classList.toggle('earlier', c.state === 'earlier');
  const label = c.state === 'skipped' ? (c.kind === 'note' ? L.cardState.skippedNote : L.cardState.skipped) : L.cardState[c.state];
  const acts = c.state === 'earlier' ? `<span class="acts"><button class="card-act" data-s="open" type="button">${esc(L.qBack)}</button></span>` : done
    ? `<span class="state">${esc(label)} <button class="card-act" data-s="open" type="button">${esc(L.btnUndo)}</button></span>`
    : (c.kind === 'note'
      ? `<span class="acts"><button class="card-act" data-s="skipped" type="button">${esc(L.btnHide)}</button></span>`
      : `<span class="acts">${c.state === 'later' ? `<span class="state">${esc(label)}</span>` : ''}<button class="card-act ok" data-s="asked" type="button">✓ ${esc(L.btnAsked)}</button><button class="card-act" data-s="later" type="button">${esc(L.btnLater)}</button><button class="card-act dim" data-s="skipped" type="button" title="${esc(L.btnSkip)}">×</button></span>`);
  const qTxt = c.kind === 'question' ? (S.lang === 'en' ? `“${esc(c.text)}”` : `„${esc(c.text)}”`) : esc(c.text);
  d.innerHTML = `<div class="card-top"><span class="kind"><i class="kdot"></i>${esc(meta)}</span>${acts}</div><div class="q">${qTxt}</div>${c.why ? `<div class="why">${esc(c.why)}</div>` : ''}`;
}
chat.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-s]'); if (!b) return;
  try { await api(`/api/cards/${b.closest('.card').dataset.id}`, { state: b.dataset.s }); } catch (err) { toast(err.message); }
});
function upsertCard(c) {
  S.cards.set(c.id, c);
  const existing = chat.querySelectorAll(`.card[data-id="${CSS.escape(c.id)}"]`);
  existing.forEach((d) => fillCard(d, c));
  if (!existing.length && inStream(c) && S.conv === 'main') add(cardEl(c));
  renderLiveQuestions();
}
function startPending(mid = null) {
  const d = add(el('msg agent', '<div class="text"></div>'));
  const thinkEl = buildThinkEl({ live: true, steps: [], thinking: '', open: false });
  const t0 = Date.now(), tick = setInterval(() => { // how long it has been working, like Claude's "Running a command 50s"
    if (!thinkEl.isConnected) return clearInterval(tick);
    const sec = Math.round((Date.now() - t0) / 1000); thinkEl.querySelector('.think-time').textContent = sec >= 3 ? `${sec}s` : '';
  }, 1000);
  d.prepend(thinkEl);
  pending = { el: d, thinkEl, text: '', thinking: '', steps: [], mid };
  setBusy(true);
}
function updatePendingThink() {
  if (!pending) return;
  const L = T(), det = pending.thinkEl;
  const lbl = det.querySelector('.think-lbl');
  if (lbl) lbl.textContent = pending.steps.length
    ? L.thinkWorkingStep(prettyToolName(pending.steps[pending.steps.length - 1].name), pending.steps.length)
    : L.thinkWorking;
  const txt = det.querySelector('.think-text');
  if (txt) { txt.textContent = pending.thinking || ''; txt.hidden = !pending.thinking; }
  const stBox = det.querySelector('.think-steps');
  if (stBox) {
    stBox.innerHTML = pending.steps.map((s, idx) => `<div class="think-step${idx === pending.steps.length - 1 ? ' active' : ''}"><span class="st-dot"></span><span class="st-name">${esc(prettyToolName(s.name))}</span>${s.detail ? `<span class="st-det">${esc(s.detail)}</span>` : ''}</div>`).join('');
    stBox.hidden = !pending.steps.length;
  }
}
function setBusy(b) { S.busy = b; $('send').disabled = b; $('send').hidden = b; $('stop').hidden = !b; $('hint').textContent = b ? T().hintBusy : ''; }
const outbox = new Map(); // scope -> the message on its way; one thread sends one message at a time
/** Everything one message carries, read once at the click. Nothing that happens later on the screen can change it. */
function compose(text) {
  const scope = S.conv;
  return Object.freeze({ text, scope, sources: hooks.sources(scope), context: hooks.context(scope) || undefined, msg_id: crypto.randomUUID() });
}
/** A message that did not go out returns to its own thread, also when another one is open now. */
function giveBack(scope, text) {
  const rest = scope === S.conv ? $('msg').value : drafts[scope] || '', all = [text, rest.trim() ? rest : ''].filter(Boolean).join('\n');
  setDraft(scope, all);
  if (scope === S.conv) $('msg').value = all;
}
async function sendChat(text, auto = false) {
  text = String(text || '').trim(); if (!text || S.busy || outbox.has(S.conv)) return false;
  const message = compose(text);
  outbox.set(message.scope, message);
  if (!inMeeting()) show('chat');
  ensureEvents();
  userMsg(message); startPending(message.msg_id); scrollChat();
  if (!auto) { const pane = $('chatScroll').parentElement; pane.scrollTop = pane.scrollHeight; } // on a phone the chat is below the questions
  const drop = () => {
    if (S.conv !== message.scope || pending?.mid !== message.msg_id) return;
    chat.querySelector(`[data-mid="${message.msg_id}"]`)?.remove();
    pending.el.remove(); pending = null; setBusy(false); syncWelcome();
  };
  try {
    const res = await api('/api/chat', { ...message, auto });
    outbox.delete(message.scope);
    if (res && res.started === false && !res.duplicate) drop();
  } catch (e) {
    outbox.delete(message.scope);
    drop();
    if (!auto) giveBack(message.scope, text);
    const elsewhere = message.scope !== S.conv && S.conversations.find((c) => c.id === message.scope);
    if (elsewhere) toast(`${T().notSent(displayConvTitle(elsewhere))} ${e.message}`, 9000, T().openThread, () => { leaveMeeting(); show('chat'); switchConversation(message.scope); });
    else toast(e.message, 7000);
  }
  return true;
}
const inMeeting = () => document.body.dataset.mode === 'analysis';
$('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const v = $('msg').value; if (!v.trim()) return;
  if (S.busy) { // "check X" does not wait for the agent
    if (copilot.isCheck(v) && await copilot.checkNow(v).catch((err) => toast(err.message)) && $('msg').value === v) { $('msg').value = ''; saveDraft(); }
    return;
  }
  if (outbox.has(S.conv)) return;
  $('msg').value = ''; saveDraft(); sendChat(v);
});
$('msg').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('form').requestSubmit(); } });
$('stop').addEventListener('click', () => api('/api/chat/stop', { scope: S.conv }).catch((e) => toast(e.message)));

// ---------- transcript & recording ----------
function lineEl(t, text, partial, t0) {
  const d = document.createElement('div'), who = /^(Mikrofon|Komputer):\s*/.exec(partial ? '' : text);
  d.className = `line${partial ? ' partial' : ''}`;
  if (t0 !== undefined) { d.dataset.t0 = t0; d.tabIndex = -1; }
  d.innerHTML = `${who ? `<b class="${who[1] === 'Mikrofon' ? 'mic' : ''}">${esc(T().sides[who[1] === 'Mikrofon' ? 0 : 1])}</b>` : ''}<time>${esc(t)}</time><span>${esc(who ? text.slice(who[0].length) : text)}</span>`;
  return d;
}
function syncClearTranscriptBtn() {
  const btn = $('clearTranscript');
  if (!btn) return;
  const hasLines = !!$('lines').querySelector('.line:not(.partial)');
  btn.hidden = !hasLines && !S.transcriptStamp;
  btn.disabled = !!local || !!S.recording;
}
const atTail = (box) => box.scrollHeight - box.scrollTop - box.clientHeight < 40; // only then new lines move the list
function addSpans(spans) {
  const box = $('lines');
  const tail = atTail(box);
  box.querySelector('.empty')?.remove();
  const partial = box.querySelector('.line.partial');
  for (const s of spans) { // two tracks arrive apart: a line takes its place by time, the rest is not touched
    let next = partial, prev = partial ? partial.previousElementSibling : box.lastElementChild;
    while (prev && Number(prev.dataset.t0) > s.t0) { next = prev; prev = prev.previousElementSibling; }
    box.insertBefore(lineEl(mmss(s.t0), s.text, false, s.t0), next);
  }
  if (S.picked) markPicked();
  if (tail) box.scrollTop = box.scrollHeight; else onTail();
  syncClearTranscriptBtn();
}
function showPartial(text) {
  const box = $('lines'), tail = atTail(box);
  let p = box.querySelector('.line.partial');
  if (!text) { p?.remove(); return; }
  if (!p) { p = lineEl('…', '', true); box.appendChild(p); }
  p.querySelector('span').textContent = text; if (tail) box.scrollTop = box.scrollHeight;
}
function onTail() { $('toLive').hidden = !S.recording || atTail($('lines')); } // somebody reads further up: new lines wait below
$('lines').addEventListener('scroll', onTail, { passive: true });
$('toLive').addEventListener('click', () => { S.picked = null; markPicked(); $('lines').scrollTop = $('lines').scrollHeight; onTail(); });
function emptyTranscript() {
  $('lines').innerHTML = `<p class="empty">${esc(T().liveEmpty)}</p>`;
  syncClearTranscriptBtn();
}
$('clearTranscript').addEventListener('click', async () => {
  if (local || S.recording) return;
  try {
    await api('/api/transcript/clear', {});
    toast(T().transHidden, 7000, T().undoLabel, () => api('/api/transcript/clear', { undo: true }).catch((e) => toast(e.message)));
  } catch (err) { toast(err.message); }
});
function showTranscript(t) { // nothing is deleted: the server keeps the file, the screen shows it or not
  S.transcriptStamp = t?.stamp || null;
  $('clock').textContent = '00:00:00';
  $('lines').innerHTML = '';
  if (t?.spans?.length) addSpans(t.spans); else emptyTranscript();
}
function sttState(s) {
  const el2 = $('sttStatus'); el2.textContent = T().sttMap[s.status] || s.status;
  el2.className = s.status === 'live' ? 'live-on' : s.status === 'failed' ? 'bad' : '';
  el2.title = s.error || ''; if (s.status === 'failed' && s.error) toast(s.error, 8000);
}

let local = null, recScope = 'main';
function setLive(hidden) { document.body.classList.toggle('live-hidden', hidden); screen.set('fde-live-hidden', hidden); }
function syncLive() { document.body.classList.toggle('live-hidden', screen.get('fde-live-hidden', false) || (current() === 'map' && !local && !S.recording)); }
syncLive();
$('liveHide').addEventListener('click', () => { if (document.body.classList.contains('mobile-trans')) document.body.classList.remove('mobile-trans'); else setLive(true); });
$('liveShow').addEventListener('click', () => setLive(false));
if (!canRecordCalls()) $('audioMode').querySelector('[value="call"]').remove();
$('audioMode').value = store.get('fde-audio-mode', 'call');
if (!$('audioMode').value) $('audioMode').value = 'mic';
$('audioMode').addEventListener('change', () => store.set('fde-audio-mode', $('audioMode').value));
{ // the arrow by Record: a menu that grows from it (toruai-ux 7) with what to record
  const menu = $('audioMenu'), mode = $('audioMode'), close = () => menu.hidePopover();
  menu.addEventListener('beforetoggle', (e) => {
    if (e.newState !== 'open') return removeEventListener('scroll', close);
    menu.innerHTML = `<p class="om-h">${esc(T().audioPick)}</p>${[...mode.options].map((o) => `<button type="button" role="menuitemradio" aria-checked="${o.value === mode.value}" data-v="${esc(o.value)}"><span class="om-chk" aria-hidden="true">${o.value === mode.value ? '✓' : ''}</span>${esc(o.textContent)}</button>`).join('')}`;
    const r = $('audioPick').getBoundingClientRect();
    Object.assign(menu.style, { left: 'auto', right: `${document.documentElement.clientWidth - r.right}px`, top: `${r.bottom + 6}px`, transformOrigin: `calc(100% - ${r.width / 2}px) 0` });
    addEventListener('scroll', close, { once: true, passive: true });
  });
  menu.addEventListener('click', (e) => { const b = e.target.closest('[data-v]'); if (!b) return; mode.value = b.dataset.v; mode.dispatchEvent(new Event('change')); close(); });
}
{ // while recording the bars in the button follow the real level (toruai-ux 24): flat bars = the microphone hears nothing
  const bars = [...$('rec').querySelectorAll('.rec-bars i')], weight = [0.5, 0.8, 1, 0.75, 0.45], calm = matchMedia('(prefers-reduced-motion: reduce)');
  let level = 0;
  const loop = (t) => {
    const raw = local?.stt ? Math.min(1, Math.sqrt(Math.max(0, local.stt.level())) * 2.2) : 0;
    level += (raw - level) * 0.3;
    bars.forEach((b, i) => b.style.setProperty('--l', (calm.matches ? Math.round(level * 2) / 2 : level * weight[i] * (0.75 + 0.25 * Math.sin(t / 90 + i * 1.7))).toFixed(3)));
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}

function setRecUi() {
  const L = T(), on = !!local, elsewhere = !local && !!S.recording;
  if (on) syncLive();
  $('liveShow').classList.toggle('rec', !!local || !!S.recording);
  $('rec').classList.toggle('off', !on); $('rec').setAttribute('aria-pressed', String(on));
  $('recLabel').textContent = on ? L.recStop : elsewhere ? L.recOther : L.recStart;
  $('rec').disabled = false;
  $('audioMode').disabled = on;
  syncClearTranscriptBtn();
  if (S.stage) renderStage(S.stage);
  renderLiveQuestions(); copilot.render();
  window.dispatchEvent(new CustomEvent('fde:rec'));
}
$('rec').addEventListener('click', () => {
  if (local) return stopRec();
  if (S.recording) { if (confirm(T().confirmStopRec)) api('/api/recording/stop', { stamp: S.recording.stamp }).catch((e) => toast(e.message)); return; }
  recScope = S.conv; // the meeting will belong to the thread it is started from
  const pl = S.lang === 'pl';
  $('consentPrivacy').textContent = [
    S.sttOk && (pl ? 'Dźwięk do transkrypcji trafi do ElevenLabs.' : 'Audio goes to ElevenLabs for transcription.'),
    pl ? 'Agent AI może przetwarzać treść rozmowy.' : 'The AI agent may process the conversation.',
    $('webOn').checked && (pl ? 'Wyszukiwanie włączone. Krótkie hasła z rozmowy trafią do wyszukiwarki.' : 'Web checks are on. Short phrases from the call go to the search provider.'),
  ].filter(Boolean).join(' ');
  consentAsked = performance.now();
  $('consentModal').hidden = false; $('consentBox').focus();
});

// The only way to start a recording. The click on "yes" is also the gesture the browser needs for sound and for the share dialog.
let consentAsked = 0;
function closeConsent() { $('consentModal').hidden = true; $('rec').focus(); }
$('consentNo').addEventListener('click', closeConsent);
$('consentYes').addEventListener('click', () => {
  if (performance.now() - consentAsked < 400) return; // the second half of a double click on "record" is not an answer
  closeConsent();
  if (!local && !S.recording) startRec(true);
});

function noCallAudio(micStream, why) {
  micStream.getTracks().forEach((t) => t.stop());
  const msg = 'NIE nagrywam: brak dźwięku rozmowy.\n\nPowód: ' + why + '\n\nKliknij nagrywaj jeszcze raz, wybierz „Chrome tab” → kartę z rozmową i zostaw włączone „Share with tab audio”.';
  alert(msg); throw new Error(msg);
}
async function captureAudioStream(mode) {
  const rawTracks = []; let mixCtx = null;
  const micConstraints = mode === 'mic'
    ? { echoCancellation: true, noiseSuppression: true, channelCount: 1 }
    : { echoCancellation: true, noiseSuppression: true, channelCount: 1 };
  let micStream = await navigator.mediaDevices.getUserMedia({ audio: micConstraints });
  const inputs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput');
  const builtIn = inputs.find((d) => /MacBook.*Microphone/i.test(d.label) && !['default', 'communications'].includes(d.deviceId));
  if (builtIn) { // never the virtual (silent) input Chrome may prefer
    micStream.getTracks().forEach((t) => t.stop());
    micStream = await navigator.mediaDevices.getUserMedia({ audio: { ...micConstraints, deviceId: { exact: builtIn.deviceId } } });
  }
  rawTracks.push(...micStream.getTracks());
  if (mode !== 'call') return { stream: micStream, rawTracks, mixCtx };
  let sysStream = null;
  // BlackHole carries everything the Mac plays (output: Multi-Output Device), so no share dialog is needed
  const loop = inputs.find((d) => /BlackHole/i.test(d.label) && !['default', 'communications'].includes(d.deviceId));
  if (loop) sysStream = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: { exact: loop.deviceId }, echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
  else {
  try { sysStream = await navigator.mediaDevices.getDisplayMedia({ video: { displaySurface: 'browser', width: 1, height: 1, frameRate: 1 }, audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false }, systemAudio: 'include', windowAudio: 'system', selfBrowserSurface: 'exclude', monitorTypeSurfaces: 'include' }); }
  catch (e) { noCallAudio(micStream, `okno wyboru zamknięte albo zablokowane (${e.name}: ${e.message})`); }
  }
  const surface = { browser: 'karta', window: 'okno', monitor: 'cały ekran' }[sysStream.getVideoTracks()[0]?.getSettings().displaySurface] || 'nieznane';
  sysStream.getVideoTracks().forEach((t) => t.stop());
  const sysAudio = sysStream.getAudioTracks();
  if (!sysAudio.length) noCallAudio(micStream, `udostępniono bez dźwięku (wybrano: ${surface})`);
  rawTracks.push(...sysAudio);
  mixCtx = new AudioContext();
  if (mixCtx.state === 'suspended') await mixCtx.resume().catch(() => {});
  const dest = mixCtx.createMediaStreamDestination();
  // microphone = left channel, call = right channel; each side also gets its own transcription
  const callStream = new MediaStream(sysAudio);
  const mono = (s) => { const g = mixCtx.createGain(); g.channelCount = 1; g.channelCountMode = 'explicit'; mixCtx.createMediaStreamSource(s).connect(g); return g; };
  const merger = mixCtx.createChannelMerger(2);
  mono(micStream).connect(merger, 0, 0);
  mono(callStream).connect(merger, 0, 1);
  dest.channelCount = 2;
  merger.connect(dest);
  return { stream: dest.stream, rawTracks, mixCtx, sides: [{ who: 'Mikrofon', stream: micStream }, { who: 'Komputer', stream: callStream }] };
}

function audioState(s) {
  const L = T(), el2 = $('liveFoot');
  const note = { offline: L.audioWaiting(s.waiting), 'signed-out': L.audioWaiting(s.waiting), refused: L.audioRefused(s.error) }[s.status];
  el2.classList.toggle('warn', !!note);
  if (note) el2.textContent = note; else el2.innerHTML = L.liveFoot;
}
const audioLink = (onState) => ({ token: () => TOKEN, refresh: refreshToken, onState });
function sendLeftAudio() {
  const folder = S.settings?.client_folder; // recordings kept by an earlier version know only their folder
  resumePending((rec) => rec.base === BASE && (rec.client === CLIENT || (!BASE && !!folder && rec.client === folder)),
    audioLink((s) => { audioState(s); if (s.status === 'done') toast(T().audioSent); })).catch(() => undefined);
}

async function startRec(consent) {
  $('rec').disabled = true;
  let captured;
  try { captured = await captureAudioStream($('audioMode').value || 'mic'); }
  catch (e) { toast(e.message); setRecUi(); return; }
  const { stream, rawTracks, mixCtx, sides = [{ who: '', stream }] } = captured;
  const curConv = S.conversations.find((c) => c.id === recScope) || activeConvObj();
  const who = recScope !== 'main' ? curConv.title : (curConv.description || '');
  let rec;
  try { rec = await api('/api/recording/start', { consent, who, scope: recScope }); }
  catch (e) { rawTracks.forEach((t) => t.stop()); if (mixCtx) mixCtx.close().catch(() => {}); toast(e.message); setRecUi(); return; }
  const t0 = performance.now();
  const L = { stamp: rec.stamp, stream, rawTracks, mixCtx, t0, lastAnalysis: Date.now() };
  local = L; S.recording = rec;
  if (S.transcriptStamp !== rec.stamp) { S.transcriptStamp = rec.stamp; $('lines').innerHTML = ''; }
  L.awake = keepAwake();
  rawTracks[0].addEventListener('ended', () => { if (local === L) toast(T().micEnded, 15000); });
  const mime = audioMime();
  if (!mime) toast(T().noRecorder, 8000);
  if (mime) {
    L.audio = startBuffer({ base: BASE, client: CLIENT, stamp: L.stamp, type: mime.includes('mp4') ? 'mp4' : 'webm', ...audioLink(audioState) });
    L.mr = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 64000 });
    L.mr.ondataavailable = (e) => { if (e.data.size) L.audio.add(e.data); };
    L.mr.start(5000);
  }
  const partials = sides.map(() => ''), states = sides.map(() => ({ status: 'connecting' }));
  const label = (i, text) => (sides[i].who ? `${sides[i].who}: ${text}` : text);
  // speakers leak the call into the microphone: drop a microphone line that repeats what the call just said
  const words = (x) => x.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  const callHeard = [], chains = sides.map(() => Promise.resolve()), sending = sides.map(() => Promise.resolve());
  // returns the microphone text without runs of 3+ words the call said at about the same time
  const stripEcho = (s) => {
    const said = callHeard.filter((c) => c.t1 > s.t0 - 5000 && c.t0 < s.t1 + 5000).map((c) => c.text).concat(partials[1] || '').map(words);
    const runs = new Set(said.flatMap((w) => w.slice(2).map((_, k) => w.slice(k, k + 3).join(' '))));
    const toks = s.text.split(/\s+/).filter((x) => words(x).length), w = toks.map((x) => words(x).join(''));
    const drop = new Set();
    for (let k = 0; k + 2 < w.length; k += 1) if (runs.has(w.slice(k, k + 3).join(' '))) { drop.add(k); drop.add(k + 1); drop.add(k + 2); }
    return drop.size ? toks.filter((_, k) => !drop.has(k)).join(' ') : s.text;
  };
  const worst = ['failed', 'reconnecting', 'connecting', 'live', 'stopped'];
  const stts = sides.map((side, i) => startStt({
    stream: side.stream, clock: () => performance.now() - t0, language: S.lang,
    token: () => api('/api/stt-token', {}).then((d) => d.token),
    onSpan: (s) => { if (i === 1) callHeard.push(s); const prev = chains[i]; chains[i] = prev.then(async () => {
      if (sides.length === 2 && i === 0) { await new Promise((ok) => setTimeout(ok, 1500)); const own = stripEcho(s); if (!words(own).length) return null; s = { ...s, text: own }; }
      const span = { ...s, text: label(i, s.text), id: crypto.randomUUID() };
      keepSpan(L.stamp, span); // at once, also while an earlier line is still waiting for the connection
      sending[i] = sending[i].then(() => untilSent(() => api('/api/recording/transcript', { stamp: L.stamp, spans: [span] }))).then(() => dropSpan(span.id)).catch((e) => toast(e.message)); }).catch((e) => toast(e.message)); },
    onPartial: (text) => { partials[i] = text; showPartial(partials.map((p, k) => (p ? label(k, p) : '')).filter(Boolean).join('  |  ')); },
    onState: (st) => { states[i] = st; sttState([...states].sort((a, b) => worst.indexOf(a.status) - worst.indexOf(b.status))[0]); if (sides.length === 2 && states.every((x) => x.status === 'live')) $('sttStatus').textContent = T().twoTracks; },
  }));
  L.stt = { level: () => Math.max(...stts.map((x) => x.level())), stop: async () => { await Promise.all(stts.map((x) => x.stop())); await Promise.all(chains); await Promise.all(sending); } };
  let heardCall = false;
  L.clock = setInterval(() => {
    if (sides.length === 2 && states.every((x) => x.status === 'live')) {
      if (stts[1].level() > 0.002) heardCall = true;
      $('sttStatus').textContent = heardCall ? T().twoTracks : T().callSilent;
    } $('clock').textContent = mmss(performance.now() - t0).padStart(8, '00:'); }, 500);
  setRecUi();
}

async function stopRec() {
  const L = local; if (!L || L.stopping) return;
  L.stopping = true;
  $('rec').disabled = true; $('recLabel').textContent = T().recStopping;
  // Stop capture in the click handler. Final transcript and upload can take seconds.
  const recorded = new Promise((resolve) => {
    if (!L.mr || L.mr.state === 'inactive') return resolve();
    L.mr.addEventListener('stop', () => resolve(), { once: true });
    L.mr.stop();
  });
  (L.rawTracks || L.stream.getTracks()).forEach((t) => t.stop());
  L.awake();
  clearInterval(L.clock);
  try { await Promise.race([L.stt.stop(), new Promise((ok) => setTimeout(ok, 8000))]); } catch {}
  await recorded; // final dataavailable precedes stop
  const sent = L.audio ? await L.audio.finish(10000) : null;
  if (L.mixCtx) await L.mixCtx.close().catch(() => {});
  local = null;
  if (sent === null) { try { await api('/api/recording/stop', { stamp: L.stamp }); } catch (e) { toast(e.message); } }
  showPartial(''); setRecUi();
  window.dispatchEvent(new CustomEvent('fde:recorded', { detail: { stamp: L.stamp, scope: recScope, waiting: sent === false ? L.audio.waiting() : 0 } }));
  if (strange) location.reload(); // the sound and the lines wait in this browser for their client
}
window.addEventListener('beforeunload', (e) => { if (local) { e.preventDefault(); e.returnValue = ''; } });

async function analyse(auto) {
  if ($('analyze').disabled) return;
  $('analyze').disabled = true; $('analyzeLbl').textContent = T().analyzing;
  if (local) local.lastAnalysis = Date.now();
  try {
    const r = await api('/api/analyze', { auto });
    if (!auto || (r.cards && r.cards.length)) toast(r.message || 'Done.');
    if (!auto && r.cards && r.cards.length) show('chat');
  } catch (e) { toast(e.message); }
  $('analyze').disabled = false; $('analyzeLbl').textContent = T().analyze;
}
$('analyze').addEventListener('click', () => analyse(false));
setInterval(() => {
  if (!local || !$('auto').checked) return;
  if (Date.now() - local.lastAnalysis >= Number($('interval').value) * 60000) analyse(true);
}, 10000);

function renderSetup(all) {
  S.setup = all;
  const list = all.filter((r) => r.level === 'error'), box = $('setup');
  box.replaceChildren(); box.hidden = !list.length;
  if (!list.length) return;
  const h = document.createElement('strong'); h.textContent = T().setupHeader; box.appendChild(h);
  const ul = document.createElement('ul');
  for (const r of list) {
    const li = document.createElement('li'); li.className = r.level;
    const b = document.createElement('b'); b.textContent = r.label;
    li.append(b, document.createTextNode(` — ${r.fix}`)); ul.appendChild(li);
  }
  box.appendChild(ul);
}

function renderUnsaved(d) {
  const box = $('unsaved'), bad = d?.state === 'error';
  S.unsaved = d;
  box.replaceChildren(); box.hidden = !bad;
  if (!bad) return;
  const b = document.createElement('strong'); b.textContent = T().unsaved;
  box.append(b, ` ${T().unsavedRetry} ${d.error}`);
}

// ---------- bootstrap & SSE ----------
async function load() {
  const st = await fetch('/api/state').then((r) => r.json());
  $('client').textContent = st.client;
  if ($('clientMobile')) $('clientMobile').textContent = st.client;
  S.recording = st.recording;
  S.conversations = st.conversations || [{ id: 'main', title: 'Rozmowa główna', description: '' }];
  S.suggestions = st.suggested_questions || [];
  S.prompts = st.suggested_prompts || [];
  S.cards = new Map(st.cards.map((c) => [c.id, c]));
  copilot.load(st.copilot);
  syncSettingsUi(st.settings || {
    language: st.language || 'en', analysis_auto: true, analysis_interval: 3,
    agent_backend: st.agent_backend, agent_backends: st.agent_backends || [],
    model: '', has_elevenlabs_key: st.stt, client_folder: st.folder,
  });
  renderStage(st.stage);
  renderPrompts(S.prompts);
  renderLiveQuestions(S.suggestions);
  renderSetup(st.setup || []);
  renderUnsaved(st.transcripts_git);
  const first = !S.loaded, place = first ? null : chatPlace(); // a lost connection that came back must not move the reader
  S.loaded = true;
  if (first && drafts[S.conv] && !$('msg').value) { $('msg').value = drafts[S.conv]; growMsg(); }
  if (S.conv !== 'main') { places.set(S.conv, place); await switchConversation(S.conv); } else renderMainChat(st.chat || [], st.busy, place);
  if (first || st.transcript.stamp !== S.transcriptStamp || $('lines').querySelectorAll('.line:not(.partial)').length !== st.transcript.spans.length) {
    const box = $('lines'), at = !first && st.transcript.stamp === S.transcriptStamp && !atTail(box) ? box.scrollTop : null, clock = $('clock').textContent;
    showTranscript(st.transcript);
    if (at !== null) box.scrollTop = at;
    if (local) $('clock').textContent = clock;
  }
  if (!st.claude && !st.agy) toast(T().noAgentToast, 8000);
  st.tabs.forEach((t) => S.seenTabs.add(`${t.name}:${t.mtime}`));
  renderTabs(st.tabs, false);
  if ($('mapFrame').src !== 'about:blank' || st.map) reloadMap();
  for (const sc of st.busy_scopes || []) if (!isChatScope(sc)) sideFor(sc)?.start();
  setRecUi();
  sendLeftAudio(); sendLateSpans();
  if (first && document.fonts) document.fonts.ready.then(() => follow(() => undefined));
  return st;
}

function ensureEvents() {
  if (!strange && (!activeEs || activeEs.readyState === EventSource.CLOSED)) connect(true);
}
function connect(skipInitialLoad = false) {
  if (activeEs) { try { activeEs.close(); } catch {} }
  const es = new EventSource('/api/events');
  activeEs = es;
  window.dispatchEvent(new CustomEvent('fde:stream', { detail: es }));
  let broken = false, first = !skipInitialLoad;
  es.addEventListener('open', () => {
    if (es !== activeEs) return;
    if (first) {
      first = false;
      load().then((st) => {
        if (st.fresh && st.stage.stage === 'start' && S.conv === 'main' && !st.chat.length && !st.busy && (st.claude || st.agy)) {
          sendChat(S.lang === 'en' ? 'start' : 'zaczynamy', true);
        }
      }).catch((e) => toast(e.message, 10000));
    } else if (broken) { broken = false; refreshToken().catch(() => {}).finally(() => { if (!strange) load().catch(() => {}); }); }
  });
  es.addEventListener('error', () => {
    if (es !== activeEs) return;
    broken = true;
    if (es.readyState === EventSource.CLOSED) {
      setTimeout(() => { if (activeEs === es) connect(); }, 1500);
    }
  });
  const on = (name, fn) => es.addEventListener(name, (e) => { if (es === activeEs) fn(JSON.parse(e.data)); });
  const routed = (fn) => (d) => {
    const sc = d.scope || 'main';
    if (!isChatScope(sc)) { const c = sideFor(sc); if (c) fn.side(c, d); return; }
    if (sc !== S.conv) return;
    fn.main(d);
  };
  on('chat_user', routed({
    side: (c, m) => c.onUser(m),
    main: (m) => {
      if (m.msg_id && chat.querySelector(`[data-mid="${CSS.escape(m.msg_id)}"]`)) { if (!pending) startPending(m.msg_id); return; } // already drawn here
      userMsg(m);
      startPending(m.msg_id);
    },
  }));
  on('chat_delta', routed({ side: (c, d) => c.onDelta(d), main: (d) => { if (!pending) startPending(); pending.text += d.text; follow(() => { pending.el.querySelector('.text').innerHTML = md(visibleText(pending.text)); }); } }));
  on('chat_thinking', routed({ side: () => {}, main: (d) => {
    if (!pending) startPending();
    pending.thinking += d.text || '';
    follow(updatePendingThink);
  } }));
  on('chat_tool', routed({ side: (c, t) => c.onTool(t), main: (t) => {
    if (!pending) startPending();
    pending.steps.push({ name: t.name, detail: t.detail || '' });
    follow(updatePendingThink);
  } }));
  on('chat_done', routed({ side: (c, m) => c.onDone(m), main: (m) => {
    const keepOpen = !!pending?.thinkEl?.open;
    follow(() => { if (pending) { pending.el.remove(); pending = null; } agentMsg(m, keepOpen); setBusy(false); });
    window.dispatchEvent(new CustomEvent('fde:chat', { detail: m }));
  } }));
  on('card', upsertCard);
  on('goal', copilot.setGoal);
  on('research', copilot.setResearch);
  on('conversations', (list) => { S.conversations = list || []; renderConversations(); });
  on('chat_cleared', (d) => {
    if (d && d.scope === S.conv) {
      if (d.scope === 'main') renderMainChat([], false);
      else switchConversation('main');
    }
  });
  on('transcript_cleared', showTranscript);
  on('transcript_shown', showTranscript);
  on('settings', syncSettingsUi);
  on('agent', (a) => { if (S.settings) syncSettingsUi({ ...S.settings, agent_backend: a.backend, agent_backends: a.available }); });
  on('tabs', (tabs) => renderTabs(tabs, true));
  on('map', () => reloadMap());
  on('stage', renderStage);
  on('suggestions', renderLiveQuestions);
  on('question_answered', (item) => {
    renderLiveQuestions();
    if (item && item.source !== 'manual' && item.question) toast(T().ansAutoToast(item.question.slice(0, 72)), 5000);
  });
  on('prompts', renderPrompts);
  on('setup', (d) => { renderSetup(d); renderUnsaved(S.unsaved); });
  on('transcripts_git', (d) => { renderUnsaved(d); if (d.sent) toast(T().transcriptsSaved, 5000); });
  on('transcript', (d) => { if (d.stamp !== S.transcriptStamp) { S.transcriptStamp = d.stamp; $('lines').innerHTML = ''; } addSpans(d.spans); });
  on('recording', (r) => { S.recording = r; setRecUi(); });
  on('analysis', (a) => { if (!a.running) { $('analyze').disabled = false; $('analyzeLbl').textContent = T().analyze; } });
}
connect();

// for analysis.js, which adds the analysis mode to this page
export { S, $, T, esc, store, hooks, palMore, api, upload, toast, show, current, refreshToken, openSettings, closeSettings, switchConversation, newThread, leaveMeeting, displayConvTitle, scrollChat, chatPlace, toPlace, sendChat, setLive, syncLive, reloadMap, mapTheme, mmss, atTail, activeEs };
export const isLocalRecording = () => !!local;
export const recordingScope = () => (local ? recScope : S.recording?.scope || null);
