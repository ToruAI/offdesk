// Live transcription in the browser, adapted from an earlier in-house review-capture prototype:
// the microphone track is tapped by an AudioWorklet, converted to 16 kHz PCM and streamed
// to ElevenLabs Scribe realtime (scribe_v2_realtime) with a single-use token from the local
// server, so the API key never reaches the page. The provider commits on silence (VAD);
// each committed span is placed on the recording timeline from the capture time of the first
// audio sent on its connection. While the connection is down up to 10 s of audio is held and
// sent after reconnecting; older audio is dropped and reported as a gap.

const RATE = 16000;
const CHUNK = 1600; // 100 ms
const HOLD_CHUNKS = 100; // 10 s
const FATAL = new Set(['auth_error', 'quota_exceeded', 'unaccepted_terms']);
const QUIET = 0.01; // RMS below this counts as a pause

const WORKLET = `class FdePcmTap extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor('fde-pcm-tap', FdePcmTap);`;

function base64(pcm) {
  const bytes = new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength);
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

/**
 * @param {{stream: MediaStream, clock: () => number, token: () => Promise<string>,
 *          onSpan: (s: {t0:number,t1:number,text:string}) => void,
 *          onPartial: (text: string) => void, onState: (s: {status:string,error?:string}) => void,
 *          onGap?: (g: {t0:number,t1:number}) => void, language?: string}} o
 */
export function startStt(o) {
  let stopped = false;
  let ws = null;
  let ctx = null;
  let conn = null; // { offset, ready, sinceCommitMs, unanswered }
  let attempts = 0;
  let status = 'connecting';
  let lastError = null;
  const held = [];
  let buf = new Int16Array(CHUNK);
  let fill = 0;
  let level = 0;
  const set = (s, error) => { status = s; if (error !== undefined) lastError = error; o.onState({ status, error: lastError }); };

  const send = (c) => {
    if (!ws || !conn || !conn.ready || ws.readyState !== WebSocket.OPEN) return false;
    if (conn.offset === null) conn.offset = c.t;
    conn.sinceCommitMs += 100;
    conn.unanswered = true;
    // VAD commits on silence; in a dense conversation it may not, so after 15 s commit at a quiet
    // moment (low level), and after 30 s anyway: lines stay short enough to follow and to analyse
    conn.quietMs = c.level < QUIET ? (conn.quietMs || 0) + 100 : 0;
    const commit = conn.sinceCommitMs >= 30000 || (conn.sinceCommitMs >= 15000 && conn.quietMs >= 300);
    if (commit) conn.sinceCommitMs = 0;
    ws.send(JSON.stringify({ message_type: 'input_audio_chunk', audio_base_64: base64(c.pcm), commit, sample_rate: RATE }));
    return true;
  };

  const push = (pcm) => {
    if (stopped) return;
    let sum = 0;
    for (let i = 0; i < pcm.length; i += 1) sum += (pcm[i] / 32768) ** 2;
    const c = { pcm, t: Math.max(0, o.clock() - 100), level: Math.sqrt(sum / pcm.length) };
    if (held.length === 0 && send(c)) return;
    held.push(c);
    if (held.length > HOLD_CHUNKS) {
      const dropped = held.shift();
      o.onGap && o.onGap({ t0: dropped.t, t1: dropped.t + 100 });
    }
  };

  const retry = () => {
    if (stopped) return;
    attempts += 1;
    const fatal = status === 'failed';
    if (!fatal) set('reconnecting');
    setTimeout(connect, fatal ? 30000 : Math.min(15000, 1000 * 2 ** Math.min(attempts - 1, 4)));
  };

  async function connect() {
    if (stopped) return;
    set(attempts ? 'reconnecting' : 'connecting');
    let tok;
    try {
      tok = await o.token();
    } catch (e) {
      lastError = `token: ${e.message}`;
      return retry();
    }
    if (stopped) return;
    const lang = o.language || 'pl';
    const url = `wss://api.elevenlabs.io/v1/speech-to-text/realtime?model_id=scribe_v2_realtime&token=${encodeURIComponent(tok)}&audio_format=pcm_16000&commit_strategy=vad&language_code=${lang}&include_timestamps=true`;
    const socket = new WebSocket(url);
    ws = socket;
    const c = { offset: null, ready: false, sinceCommitMs: 0, unanswered: false };
    conn = c;
    socket.onmessage = (e) => {
      let m;
      try { m = JSON.parse(String(e.data)); } catch { return; }
      if (m.message_type === 'session_started') {
        c.ready = true;
        attempts = 0;
        while (held.length && send(held[0])) held.shift();
        set('live', null);
      } else if (m.message_type === 'partial_transcript') {
        o.onPartial(m.text || '');
      } else if (m.message_type === 'committed_transcript_with_timestamps') {
        // with include_timestamps the provider also sends a plain committed_transcript of the same span: ignored
        c.sinceCommitMs = 0;
        c.unanswered = false;
        const words = (m.words || []).filter((w) => w.type === 'word');
        const text = (m.text || '').trim();
        const at = (s) => Math.round((c.offset || 0) + s * 1000);
        if (text) {
          o.onSpan({ text, t0: at(words[0] ? words[0].start : 0), t1: at(words.length ? words[words.length - 1].end : 0) });
        }
        o.onPartial('');
        if (c.waiter) { c.waiter(); c.waiter = null; }
      } else if (FATAL.has(m.message_type)) {
        set('failed', m.error || m.message_type);
      } else if (String(m.message_type).endsWith('error') || m.message_type === 'commit_throttled' || m.message_type === 'rate_limited') {
        lastError = m.error || m.message_type;
        o.onState({ status, error: lastError });
      }
    };
    socket.onclose = () => {
      if (ws === socket) ws = null;
      c.ready = false;
      if (c.waiter) { c.waiter(); c.waiter = null; }
      if (!stopped) {
        lastError = lastError || 'połączenie z transkrypcją przerwane';
        retry();
      }
    };
  }

  const start = async () => {
    ctx = new AudioContext({ sampleRate: RATE });
    const url = URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' }));
    await ctx.audioWorklet.addModule(url);
    URL.revokeObjectURL(url);
    const source = ctx.createMediaStreamSource(o.stream);
    const tap = new AudioWorkletNode(ctx, 'fde-pcm-tap');
    tap.port.onmessage = (e) => {
      const f32 = e.data;
      let sum = 0;
      for (let i = 0; i < f32.length; i += 1) sum += f32[i] * f32[i];
      level = f32.length ? Math.sqrt(sum / f32.length) : 0;
      for (let i = 0; i < f32.length; i += 1) {
        const v = Math.max(-1, Math.min(1, f32[i]));
        buf[fill++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (fill === CHUNK) {
          push(buf);
          buf = new Int16Array(CHUNK);
          fill = 0;
        }
      }
    };
    // the tap writes no output; connecting it keeps the graph pulling audio through it
    source.connect(tap);
    tap.connect(ctx.destination);
    await connect();
  };
  start().catch((e) => set('failed', `mikrofon: ${e.message}`));

  return {
    level: () => (stopped ? 0 : level),
    // commit what was heard before closing (the provider needs >= 0.3 s of uncommitted audio)
    async stop() {
      if (ws && conn && conn.ready && conn.unanswered && conn.sinceCommitMs >= 400) {
        const c = conn;
        ws.send(JSON.stringify({ message_type: 'input_audio_chunk', audio_base_64: base64(new Int16Array(CHUNK)), commit: true, sample_rate: RATE }));
        await new Promise((resolve) => { c.waiter = resolve; setTimeout(resolve, 2500); });
      }
      stopped = true;
      held.length = 0;
      try { ws && ws.close(); } catch { /* closed */ }
      if (ctx) await ctx.close().catch(() => undefined);
      set('stopped', null);
    },
  };
}
