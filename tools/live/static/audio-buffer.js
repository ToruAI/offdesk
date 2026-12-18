// Recorded audio survives a lost connection. Every piece goes to IndexedDB first and is sent with
// its byte offset; the server ignores repeats and says where it stopped. Pieces are deleted only
// after the server confirms the whole recording, so a crash on either side loses nothing. After a
// reload or a new sign-in resumePending() sends what is left and closes the recording.

const DB = 'offdesk-audio';
const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
const active = new Map(); // id -> pump running in this page

const req = (r) => new Promise((ok, no) => { r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
let dbPromise;
function db() {
  dbPromise ||= new Promise((ok, no) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => { r.result.createObjectStore('recs', { keyPath: 'id' }); r.result.createObjectStore('chunks', { keyPath: ['id', 'offset'] }); };
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
  });
  return dbPromise;
}
async function write(stores, fn) {
  const tx = (await db()).transaction(stores, 'readwrite');
  const done = new Promise((ok, no) => { tx.oncomplete = ok; tx.onabort = tx.onerror = () => no(tx.error); });
  fn(tx); return done;
}
const range = (id) => IDBKeyRange.bound([id, 0], [id, Infinity]);
async function offsetsOf(id) { return (await req((await db()).transaction('chunks').objectStore('chunks').getAllKeys(range(id)))).map((k) => k[1]); }
async function chunkAt(id, offset) { return (await req((await db()).transaction('chunks').objectStore('chunks').get([id, offset])))?.data; }
const forget = (id) => write(['recs', 'chunks'], (tx) => { tx.objectStore('recs').delete(id); tx.objectStore('chunks').delete(range(id)); });

export const recordingNow = () => [...active.values()].some((p) => p.live);
export async function pendingRecordings() { try { return await req((await db()).transaction('recs').objectStore('recs').getAll()); } catch { return []; } }

/** One recording on its way to the server. rec = {id, base, client, stamp, type, bytes, ended} */
class Pump {
  constructor(rec, o, offsets) {
    Object.assign(this, { rec, o, offsets, live: !rec.ended, mem: new Map(), sent: 0, saving: Promise.resolve(), wake: () => {} });
    this.done = new Promise((ok) => { this.settle = ok; });
    this.online = () => this.wake();
    window.addEventListener('online', this.online);
    document.addEventListener('visibilitychange', this.online); // back from the sign-in tab or a locked phone
    active.set(rec.id, this);
    this.run();
  }

  add(blob) {
    const offset = this.rec.bytes;
    this.rec.bytes += blob.size;
    this.saving = this.saving.then(async () => {
      const data = await blob.arrayBuffer();
      this.mem.set(offset, data);
      this.offsets.push(offset);
      try {
        await write(['recs', 'chunks'], (tx) => { tx.objectStore('recs').put({ ...this.rec, updated: Date.now() }); tx.objectStore('chunks').put({ id: this.rec.id, offset, data }); });
      } catch { this.unsaved = true; } // private mode or a full disk: the piece stays in memory until the end
      this.wake();
    });
  }

  /** No more audio. Resolves true when the server has it all, false after `ms` (sending goes on). */
  async finish(ms) {
    await this.saving;
    this.rec.ended = true; this.live = false;
    await write(['recs'], (tx) => tx.objectStore('recs').put({ ...this.rec, updated: Date.now() })).catch(() => undefined);
    this.wake();
    return Promise.race([this.done, wait(ms).then(() => false)]);
  }

  waiting() { return this.rec.bytes - this.sent; }

  headers(type) {
    const headers = { 'X-FDE-Token': this.o.token(), 'Content-Type': type };
    if (this.rec.base) headers['X-FDE-Client'] = this.rec.client; // hosted uploads only, never send a legacy local path
    return headers;
  }

  async step() {
    const { rec } = this;
    const q = `stamp=${encodeURIComponent(rec.stamp)}&offset=`;
    const next = this.offsets.filter((x) => x <= this.sent).pop();
    if (next !== undefined && this.sent < rec.bytes) {
      const data = this.mem.get(next) || await chunkAt(rec.id, next);
      if (data && next + data.byteLength > this.sent) {
        const r = await fetch(`${rec.base}/api/recording/audio?${q}${next}&type=${rec.type}`, { method: 'POST', headers: this.headers('application/octet-stream'), body: data, signal: AbortSignal.timeout(45000) });
        if (r.ok && !this.unsaved) this.mem.delete(next);
        return r;
      }
    }
    if (!rec.ended) { await new Promise((ok) => { this.wake = ok; setTimeout(ok, 5000); }); return null; }
    // `sent` is everything, unless a piece was lost with a closed private window: then close what there is
    return fetch(`${rec.base}/api/recording/stop`, { method: 'POST', headers: this.headers('application/json'), body: JSON.stringify({ stamp: rec.stamp, bytes: this.sent }), signal: AbortSignal.timeout(45000) })
      .then((r) => { if (r.ok) this.closed = true; return r; });
  }

  async run() {
    let fails = 0;
    for (;;) {
      let r = null, down = false;
      try { r = await this.step(); } catch { down = true; }
      if (this.closed) break;
      const d = r ? await r.json().catch(() => ({})) : {};
      if (r && (r.ok || r.status === 409) && Number.isInteger(d.size)) {
        const same = r.status === 409 && d.size === this.sent;
        this.sent = d.size; fails = same ? fails + 1 : 0;
        if (!same) { this.o.onState?.({ status: 'ok', waiting: this.waiting() }); continue; }
      } else if (r && (r.status === 400 || r.status === 404)) { // the server will never take it: keep it here and say so
        this.o.onState?.({ status: 'refused', error: d.error, waiting: this.waiting() });
        fails = 5;
      } else if (r || down) {
        fails += 1;
        if (r?.status === 403) { // signed in again: the page token is new, so ask for it and go on at once
          const old = this.o.token();
          await this.o.refresh?.().catch(() => undefined);
          if (this.o.token() !== old) { fails = 0; continue; }
        }
        this.o.onState?.({ status: r?.status === 401 ? 'signed-out' : 'offline', waiting: this.waiting() });
      }
      if (fails) await Promise.race([wait(Math.min(10000, 500 * 2 ** fails)), new Promise((ok) => { this.wake = ok; })]);
    }
    await forget(this.rec.id).catch(() => undefined);
    window.removeEventListener('online', this.online);
    document.removeEventListener('visibilitychange', this.online);
    active.delete(this.rec.id);
    this.release?.();
    this.o.onState?.({ status: 'done', waiting: 0 });
    this.settle(true);
  }
}

/** Held while a page owns a recording, so a second tab does not close it as abandoned. */
function own(id, fn) {
  if (!navigator.locks) return fn(() => undefined);
  return navigator.locks.request(`offdesk-audio:${id}`, { ifAvailable: true }, (lock) => (lock ? new Promise((release) => { fn(release); }) : undefined));
}

export function startBuffer(o) { // {base, client, stamp, type, token(), refresh(), onState(s)}
  navigator.storage?.persist?.().catch(() => undefined);
  const rec = { id: `${o.client}|${o.stamp}`, base: o.base, client: o.client, stamp: o.stamp, type: o.type, bytes: 0, ended: false };
  const pump = new Pump(rec, o, []);
  own(rec.id, (release) => { pump.release = release; });
  return pump;
}

/** Send recordings left by an earlier page. `match` picks the ones this page may send. */
export async function resumePending(match, o) {
  for (const rec of await pendingRecordings()) {
    if (active.has(rec.id) || !match(rec)) continue;
    if (!navigator.locks && !rec.ended && Date.now() - rec.updated < 60000) continue; // may still be recording elsewhere
    own(rec.id, async (release) => {
      if (active.has(rec.id)) return release();
      const pump = new Pump({ ...rec, ended: true }, o, await offsetsOf(rec.id));
      pump.release = release;
    });
  }
}

/** Repeat a small request until it gets through (a lost connection or a lapsed sign-in). */
export async function untilSent(fn) {
  for (let n = 0; ; n += 1) {
    try { return await fn(); } catch (e) { if (e.status && e.status !== 401 && e.status !== 403) throw e; }
    await wait(Math.min(15000, 1000 * 2 ** n));
  }
}

/** Keep the phone's screen on: a locked phone stops the recording. Returns a function that lets go. */
export function keepAwake() {
  let lock = null, on = true;
  const take = () => { if (on && document.visibilityState === 'visible') navigator.wakeLock?.request('screen').then((l) => { if (on) lock = l; else l.release(); }).catch(() => undefined); };
  document.addEventListener('visibilitychange', take); take();
  return () => { on = false; document.removeEventListener('visibilitychange', take); lock?.release().catch(() => undefined); };
}

/** Phones cannot share the sound of a call, so only computers get that mode. */
export const canRecordCalls = () => !!navigator.mediaDevices?.getDisplayMedia
  && !(navigator.userAgentData?.mobile ?? /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent))
  && !(/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1); // iPad says it is a Mac

export const audioMime = () => ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find((m) => window.MediaRecorder && MediaRecorder.isTypeSupported(m));
