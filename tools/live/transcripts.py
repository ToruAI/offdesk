"""Recordings of the analysis mode: paid transcription once, a free editable draft, then one graph source.

Everything before the source lives in raw/analysis/<recording>/ (not in git, unless transcript_git.py is on):
response.json is what ElevenLabs returned (written before anything else, so later edits cost nothing),
draft.json holds speakers, corrections, removed fragments and the saved source id, job.json the last run.
"""
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import uuid
from copy import deepcopy
from datetime import date, datetime

from tools import doctor, workspace
from tools.live import audio_chunks
from tools.live.analysis_common import ApiError, graph_writer, now_iso, read_json, write_json
from tools.ontology.enums import TYPES

MODEL = os.environ.get('FDE_SCRIBE_MODEL', 'scribe_v3')
TURN_CHARS = 350  # a long monologue is cut at the next sentence, so one removal does not take five minutes
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,90}$')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
DIGITS = re.compile(r'(?<![\d.,])\+?\d(?:[ \-]?\d){8,}(?![\d.,]?\d)')
SURNAME = re.compile(r'\b([A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+)\s+([A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+)')
SURNAME_END = re.compile(r'(?:sk|ck|dzk)(?:i|a|iego|iej|iemu|im|ą|ich)$|wicz(?:a|owi|em|u)?$|czyk(?:a|owi|iem|u)?$')
# a phone number read aloud: five or more number words in a row
SPOKEN = re.compile(r'(?:\b(?:zero|jede?n\w*|dw[aieó]\w*|trzy\w*|czter\w*|pię[cćt]\w*|sześ[ćc]\w*|sied[em]\w*|osiem\w*|dziewię[ćct]\w*|dziesięć|'
                    r'sto|one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|\w+ty|hundred|oh)\b[\s,.-]*){5,}', re.I)
TEXT = {
    'pl': {'name': 'Rozmowa {date}: {who}', 'people': 'Uczestnicy: {who}', 'removed': '[fragment usunięty przed zapisem]'},
    'en': {'name': 'Conversation {date}: {who}', 'people': 'Participants: {who}', 'removed': '[fragment removed before saving]'},
}


def stamp(ms):
    s = int((ms or 0) / 1000)
    return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60:02d}:{s % 60:02d}'


def scribe(path, key, *, language, speakers=None):
    """One paid ElevenLabs Scribe request with speaker separation; returns the raw answer."""
    boundary = uuid.uuid4().hex
    fields = {'model_id': MODEL, 'diarize': 'true', 'timestamps_granularity': 'word', 'tag_audio_events': 'false'}
    if language:
        fields['language_code'] = language
    if speakers:
        fields['num_speakers'] = str(speakers)
    head = ''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    head += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="recording{path.suffix.lower()}"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n')
    head, tail = head.encode(), f'\r\n--{boundary}--\r\n'.encode()

    def body():
        yield head
        with path.open('rb') as f:
            while chunk := f.read(1 << 20):
                yield chunk
        yield tail
    req = urllib.request.Request('https://api.elevenlabs.io/v1/speech-to-text', data=body(), method='POST', headers={
        'xi-api-key': key, 'User-Agent': 'Mozilla/5.0 (compatible; fde-live/1.0)',
        'Content-Type': f'multipart/form-data; boundary={boundary}',
        'Content-Length': str(len(head) + path.stat().st_size + len(tail))})
    try:
        with urllib.request.urlopen(req, timeout=3600, context=doctor.ssl_context()) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        text = re.sub(r'sk_[A-Za-z0-9]+', 'sk_…', e.read()[:400].decode('utf-8', 'replace'))
        raise RuntimeError(f'ElevenLabs HTTP {e.code}: {text}') from None
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise RuntimeError(f'ElevenLabs unavailable: {e}') from None


def build_segments(response):
    """Turns of one speaker, with times in ms, from the word list of the answer."""
    out, current = [], None
    for word in response.get('words') or []:
        text = word.get('text') or ''
        if word.get('type') == 'spacing':
            if current:
                current['text'] += text
            continue
        speaker = word.get('speaker_id') or (current['speaker'] if current else 'speaker_0')
        full = current and len(current['text']) > TURN_CHARS and current['text'].rstrip()[-1:] in '.?!…'
        if not current or current['speaker'] != speaker or full:
            current = {'speaker': speaker, 't0': int((word.get('start') or 0) * 1000), 't1': 0, 'text': ''}
            out.append(current)
        current['text'] += text
        current['t1'] = int((word.get('end') or word.get('start') or 0) * 1000)
    if not out and (response.get('text') or '').strip():
        out = [{'speaker': 'speaker_0', 't0': 0, 't1': 0, 'text': response['text']}]
    out = [{**s, 'text': re.sub(r'\s+', ' ', s['text']).strip()} for s in out]
    return [{'id': f's{i}', **s, 'original': s['text'], 'removed': False}
            for i, s in enumerate((s for s in out if s['text']), 1)]


def find_flags(segments, speakers):
    """Fragments that usually must not enter a source (emails, long numbers, surnames). Hints, not a verdict."""
    names = {s['name'].casefold() for s in speakers.values() if s.get('name')}
    out = []
    for seg in segments:
        if seg['removed']:
            continue
        found = [('email', m.group(0)) for m in EMAIL.finditer(seg['text'])]
        found += [('number', m.group(0).strip()) for m in DIGITS.finditer(seg['text'])]
        found += [('number', m.group(0).strip(' ,.-')) for m in SPOKEN.finditer(seg['text'])]
        found += [('surname', m.group(0)) for m in SURNAME.finditer(seg['text'])
                  if m.group(1).casefold() in names and m.group(2).casefold() not in names or SURNAME_END.search(m.group(2))]
        out += [{'segment': seg['id'], 't0': seg['t0'], 'kind': kind, 'text': text} for kind, text in found]
    return out


class Recordings:
    def __init__(self, app, convert=scribe):
        self.app, self.client, self.convert = app, app.client, convert
        self.raw = self.client / 'raw'
        self.dir = self.raw / 'analysis'
        self.lock = threading.RLock()
        self.running = set()
        self._durations = {}

    # ---------- files ----------
    @property
    def language(self):
        """Language of the conversation: the client's, not the one chosen for the screen."""
        return (getattr(self.app, 'cfg', None) or {}).get('language') or self.app.lang

    def _files(self):
        """id -> file for every recording in raw/: audio, or a live transcript whose audio is missing."""
        if not self.raw.is_dir():
            return {}
        active = (getattr(self.app, 'recording', None) or {}).get('stamp')
        links = getattr(self.app, 'follow_links', True)
        files = [f for f in sorted(self.raw.rglob('*')) if f.is_file() and self.dir not in f.parents and self.raw / 'library' not in f.parents and '.tmp.' not in f.name
                 and (links or not f.is_symlink())]
        audio = [f for f in files if f.suffix.lower() in workspace.AUDIO]
        stems = {f.stem for f in audio}
        live = [f for f in files if f.parent.name == 'live' and f.stem not in stems
                and re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?\.jsonl', f.name)]
        out = {}
        for f in audio + live:
            if f.stem == active:
                continue
            rel = f.relative_to(self.client).as_posix()
            slug = re.sub(r'[^a-z0-9]+', '-', f.stem.lower()).strip('-')[:60] or 'audio'
            out[f'{slug}-{hashlib.sha1(rel.encode()).hexdigest()[:6]}'] = f
        return out

    def file(self, rid):
        f = self._files().get(rid) if ID_RE.match(rid or '') else None
        if f is None:
            raise ApiError(404, 'no_recording', 'This recording does not exist.')
        return f

    def remove(self, rid):
        """Take a recording nobody built on out of sight: its audio, transcript, notes and analysis go to
        raw/library/removed-recordings/, which no list reads. Nothing is erased, so a mistake can be put back by hand."""
        with self.lock:
            f = self.file(rid)
            if rid in self.running or (read_json(self.dir / rid / 'job.json', {}) or {}).get('status') == 'running':
                raise ApiError(409, 'recording_busy', 'This recording is being transcribed. Try again when it is done.')
            stem = f.stem
            found = {p for folder in {f.parent, self.raw / 'live'} if folder.is_dir() for p in folder.iterdir()
                     if p.is_file() and (p.name.startswith(f'{stem}.') or p.name.startswith(f'{stem}-TRANSKRYPCJA'))}
            box = self.raw / 'library' / 'removed-recordings' / f'{datetime.now():%Y%m%d-%H%M%S}-{rid}'
            for p in sorted(found | {f}):
                to = box / p.relative_to(self.raw)
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(to))
            if (self.dir / rid).is_dir():
                (box / 'analysis').mkdir(parents=True, exist_ok=True)
                shutil.move(str(self.dir / rid), str(box / 'analysis' / rid))
            return self.rel(box)

    def audio(self, rid):
        f = self.file(rid)
        if f.suffix == '.jsonl':
            raise ApiError(404, 'no_audio', 'This recording has no audio file.')
        return f

    def rel(self, f):
        return f.relative_to(self.client).as_posix()

    def duration(self, f):
        """Seconds through ffprobe, None when unknown; remembered per file version."""
        st = f.stat()
        key = (str(f), st.st_mtime_ns, st.st_size)
        if key not in self._durations:
            value = None
            if shutil.which('ffprobe'):
                try:
                    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of',
                                          'default=noprint_wrappers=1:nokey=1', str(f)], capture_output=True, text=True, timeout=20)
                    value = round(float(out.stdout.strip()), 1)
                except (OSError, subprocess.SubprocessError, ValueError):
                    pass
            self._durations[key] = value
        return self._durations[key]

    @staticmethod
    def sha(f):
        with f.open('rb') as fh:
            return hashlib.file_digest(fh, 'sha256').hexdigest()

    @staticmethod
    def _sidecar(f):
        """The answer the `transcribe` skill saved next to the recording: already paid for."""
        path = f.with_name(f'{f.stem}-TRANSKRYPCJA.txt.json')
        return path if path.is_file() else None

    def live_consent(self, stamp):
        """The first line of a live recording: when the consent was noted, by whom, and in which thread."""
        path = self.raw / 'live' / f'{stamp}.jsonl'
        try:
            first = json.loads(path.read_text(encoding='utf-8').splitlines()[0])
        except (OSError, IndexError, json.JSONDecodeError):
            return None
        return first if first.get('type') == 'consent' else None

    def _live_consent(self, f):
        first = self.live_consent(f.stem)
        return {'at': first.get('at'), 'who': first.get('who')} if first else None

    def _sources(self):
        with workspace.open_graph(self.client) as graph:
            return [dict(row) for row in graph.query(
                'MATCH (s:source) WHERE s.review <> "rejected" AND s.kind IN ["interview", "fde_note"] '
                'AND s.purpose IS NULL RETURN s.id AS id, s.name AS name, s.kind AS kind, s.date AS date, '
                's.provenance AS provenance ORDER BY s.date DESC, s.name')]

    def from_live(self, rid, f):
        """The transcript made during the call becomes the draft, so nobody pays to transcribe the same talk twice.
        With two tracks the sides are already apart: the microphone is the FDE, the computer the other side."""
        try:
            lines = [json.loads(x) for x in (self.raw / 'live' / f'{f.stem}.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        except (OSError, json.JSONDecodeError):
            return False
        sides, out = {'Mikrofon': 'speaker_0', 'Komputer': 'speaker_1'}, []
        spans = sorted((x for x in lines if x.get('type') == 'span' and str(x.get('text') or '').strip()), key=lambda x: x.get('t0') or 0)
        folder = self.dir / rid
        old = read_json(folder / 'draft.json')
        # the last lines of a talk can arrive after it stopped: a draft nobody touched yet takes them in
        if (folder / 'job.json').is_file() or (old and not (old.get('live') and old.get('rev') == 1 and old.get('live_spans') != len(spans))):
            return False
        for span in spans:
            who, _, said = span['text'].partition(': ')
            speaker, text = (sides[who], said) if who in sides and said.strip() else ('speaker_0', span['text'])
            text = re.sub(r'\s+', ' ', text).strip()
            if out and out[-1]['speaker'] == speaker and len(out[-1]['text']) <= TURN_CHARS:
                out[-1].update(text=f"{out[-1]['text']} {text}", t1=int(span.get('t1') or 0))
            else:
                out.append({'speaker': speaker, 't0': int(span.get('t0') or 0), 't1': int(span.get('t1') or 0), 'text': text})
        if not out:
            return False
        segments = [{'id': f's{i}', **s, 'original': s['text'], 'removed': False} for i, s in enumerate(out, 1)]
        two = {s['speaker'] for s in segments} == set(sides.values()) or any(s['speaker'] == 'speaker_1' for s in segments)
        other = 'Rozmówca' if self.language == 'pl' else 'Other side'
        roles = {'speaker_0': {'name': '', 'role': 'FDE' if two else '', 'me': two}, 'speaker_1': {'name': '', 'role': other, 'me': False}}
        m = workspace.DATE_RE.search(f.name)
        with self.lock:
            write_json(folder / 'draft.json', {
                'id': rid, 'file': self.rel(f), 'sha256': '', 'model': 'live', 'live': True, 'live_spans': len(spans), 'language': self.language, 'created': now_iso(), 'rev': 1,
                'date': m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat(),
                'speakers': {k: v for k, v in roles.items() if any(s['speaker'] == k for s in segments)}, 'segments': segments,
                'next': len(segments) + 1, 'consent_live': self._live_consent(f), 'source_id': None})
        return True

    # ---------- read ----------
    def list(self):
        for rid, f in self._files().items():  # a talk recorded here already has its words: no second, paid transcription by default
            if rid not in self.running:
                self.from_live(rid, f)
        sources = self._sources()
        known = {s['id'] for s in sources}
        out = []
        for rid, f in self._files().items():
            rel, job, draft = self.rel(f), read_json(self.dir / rid / 'job.json', {}), read_json(self.dir / rid / 'draft.json')
            m = workspace.DATE_RE.search(f.name)
            day = (draft or {}).get('date') or (m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat())
            source = next((s for s in sources if rel in (s['provenance'] or '')), None)
            saved = (draft or {}).get('source_id') in known and draft['source_id'] or (source and source['id'])
            if rid in self.running:
                status = 'transcribing'
            elif saved:
                status = 'saved'
            elif draft:
                status = 'draft'
            elif job.get('status') == 'running':
                status = 'interrupted'  # the server stopped while waiting; the request may have been billed
            elif job.get('status') == 'error':
                status = 'failed'
            else:
                status = 'new' if f.suffix != '.jsonl' else 'no_audio'
            out.append({
                'id': rid, 'file': rel, 'date': day, 'date_known': bool(m or draft), 'bytes': f.stat().st_size,
                'seconds': self.duration(f) if f.suffix != '.jsonl' else None, 'status': status,
                'error': job.get('error') if status == 'failed' else None, 'draft': bool(draft),
                'source_id': saved or None, 'consent_live': self._live_consent(f),
                'auto': bool((draft or {}).get('auto')), 'live': bool((draft or {}).get('live')),
                'summary': str(read_json(self.raw / 'live' / f'{f.stem}.analysis.json', {}).get('summary') or ''),
                'already_paid': bool(self._sidecar(f)), 'audio_complete': audio_chunks.complete(self.app, f.stem),
                'same_day_source': next(({'id': s['id'], 'name': s['name']} for s in sources
                                         if s['date'] == day and s['kind'] == 'interview' and not saved), None),
            })
        return sorted(out, key=lambda r: (r['date'], r['file']), reverse=True)

    def draft(self, rid):
        data = read_json(self.dir / rid / 'draft.json') if ID_RE.match(rid or '') else None
        if data is None:
            self.file(rid)
            raise ApiError(404, 'no_draft', 'This recording has no transcript yet.')
        return {**data, 'flags': find_flags(data['segments'], data['speakers']),
                'changed': sum(s['text'] != s['original'] for s in data['segments']),
                'removed': sum(s['removed'] for s in data['segments'])}

    # ---------- transcription ----------
    def _paid_before(self, rid, digest):
        """Why a new request would pay again for the same recording, or None."""
        if (self.dir / rid / 'response.json').is_file():
            return {'reason': 'transcribed', 'recording': rid}
        if (read_json(self.dir / rid / 'job.json', {}) or {}).get('status') == 'running':
            return {'reason': 'interrupted', 'recording': rid}
        for job in self.dir.glob('*/job.json'):
            if job.parent.name != rid and (read_json(job, {}) or {}).get('sha256') == digest and (job.parent / 'response.json').is_file():
                return {'reason': 'same_file', 'recording': job.parent.name}
        rel = self.rel(self.file(rid))
        source = next((s for s in self._sources() if rel in (s['provenance'] or '')), None)
        return {'reason': 'in_graph', 'source_id': source['id']} if source else None

    def transcribe(self, rid, *, speakers=None, language=None, confirm=False, wait=False):
        """Start one transcription. A repeated one needs confirm=True, because every request costs money."""
        f = self.audio(rid)
        if speakers is not None and (not isinstance(speakers, int) or isinstance(speakers, bool) or not 1 <= speakers <= 32):
            raise ApiError(400, 'speakers', 'Number of speakers must be between 1 and 32.')
        language = language or self.language
        if not re.fullmatch(r'[a-z]{2,3}', language):
            raise ApiError(400, 'language', 'Language must be an ISO code, for example pl.')
        if not audio_chunks.complete(self.app, f.stem) and confirm is not True:
            raise ApiError(409, 'audio_incomplete', 'The end of this recording is still on the device that recorded it. '
                           'Open the client there to send it, or confirm to transcribe what has arrived.')
        digest = self.sha(f)
        with self.lock:
            if rid in self.running:
                raise ApiError(409, 'transcribing', 'This recording is being transcribed.')
            before = self._paid_before(rid, digest)
            if before and confirm is not True:
                raise ApiError(409, 'already_transcribed',
                               'This recording was already sent for transcription. A second one costs again: confirm to repeat it.', **before)
            sidecar = None if before else self._sidecar(f)
            job = {'status': 'running', 'started': now_iso(), 'sha256': digest, 'language': language, 'speakers': speakers,
                   'model': None if sidecar else MODEL, 'seconds': self.duration(f)}
            if sidecar:
                self._finish(rid, f, job, read_json(sidecar, {}))
                return {'ok': True, 'status': 'draft', 'paid': False}
            key = doctor.load_key()
            if not key:
                raise ApiError(503, 'no_key', 'ELEVENLABS_API_KEY is not set. Add it in Settings.')
            write_json(self.dir / rid / 'job.json', job)
            self.running.add(rid)
        self.notify()
        worker = threading.Thread(target=self._transcribe, args=(rid, f, job, key), daemon=True)
        worker.start()
        if wait:
            worker.join()
        return {'ok': True, 'status': 'transcribing', 'paid': True}

    def _transcribe(self, rid, f, job, key):
        try:
            self._finish(rid, f, job, self.convert(f, key, language=job['language'], speakers=job['speakers']))
        except Exception as exc:
            write_json(self.dir / rid / 'job.json', {**job, 'status': 'error', 'finished': now_iso(), 'error': str(exc)[:400]})
        finally:
            with self.lock:
                self.running.discard(rid)
            self.notify()

    def _finish(self, rid, f, job, response):
        folder = self.dir / rid
        old = folder / 'response.json'
        if old.is_file():
            n = len(list(folder.glob('response-*.json'))) + 1
            old.replace(folder / f'response-{n}.json')
        write_json(old, response)
        segments = build_segments(response)
        if not segments:
            raise RuntimeError('No speech was found in this recording.')
        previous = read_json(folder / 'draft.json', {})
        m = workspace.DATE_RE.search(f.name)
        speakers = {s['speaker']: {'name': '', 'role': '', 'me': False} for s in segments}
        with self.lock:
            write_json(folder / 'draft.json', {
                'id': rid, 'file': self.rel(f), 'sha256': job['sha256'], 'model': job['model'] or 'ElevenLabs Scribe',
                'language': response.get('language_code') or job['language'], 'created': now_iso(), 'rev': previous.get('rev', 0) + 1,
                'date': previous.get('date') or (m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat()),
                'speakers': speakers, 'segments': segments, 'next': len(segments) + 1,
                'consent_live': self._live_consent(f), 'source_id': previous.get('source_id')})
            write_json(folder / 'job.json', {**job, 'status': 'done', 'finished': now_iso()})

    # ---------- edit ----------
    def edit(self, rid, rev, ops):
        """Apply all operations or none; `rev` must be the one the page showed."""
        if not isinstance(ops, list) or not ops:
            raise ApiError(400, 'ops', 'Give a list of changes.')
        with self.lock:
            draft = read_json(self.dir / rid / 'draft.json') if ID_RE.match(rid or '') else None
            if draft is None:
                raise ApiError(404, 'no_draft', 'This recording has no transcript yet.')
            if rev != draft['rev']:
                raise ApiError(409, 'stale', 'The transcript changed in the meantime. Reload it.', rev=draft['rev'])
            draft = deepcopy(draft)
            for op in ops:
                self._apply(draft, op if isinstance(op, dict) else {})
            draft['rev'] += 1
            write_json(self.dir / rid / 'draft.json', draft)
        self.notify()
        return self.draft(rid)

    @staticmethod
    def _apply(draft, op):
        kind = op.get('op')
        segments = draft['segments']

        def seg(sid):
            found = next((s for s in segments if s['id'] == sid), None)
            if not found:
                raise ApiError(400, 'segment', f'Unknown fragment: {sid}')
            return found

        def text(key):
            value = re.sub(r'\s+', ' ', str(op.get(key) or '')).strip()
            if not value:
                raise ApiError(400, 'empty', 'The text cannot be empty. Remove the fragment instead.')
            return value
        if kind == 'speaker':
            if op.get('id') not in draft['speakers']:
                raise ApiError(400, 'speaker', 'Unknown speaker.')
            name, role = (re.sub(r'\s+', ' ', str(op.get(k) or '')).strip()[:80] for k in ('name', 'role'))
            if ' ' in name or '@' in name:
                raise ApiError(400, 'first_name_only', 'Give the first name only; the surname does not go into the graph.')
            draft['speakers'][op['id']] = {'name': name, 'role': role, 'me': op.get('me') is True}
        elif kind == 'assign':
            speaker = op.get('speaker')
            if speaker == 'new':
                speaker = f'speaker_{1 + max(int(re.sub(r"\D", "", s) or 0) for s in draft["speakers"])}'
                draft['speakers'][speaker] = {'name': '', 'role': '', 'me': False}
            if speaker not in draft['speakers']:
                raise ApiError(400, 'speaker', 'Unknown speaker.')
            for sid in op.get('ids') or []:
                seg(sid)['speaker'] = speaker
        elif kind == 'text':
            seg(op.get('id'))['text'] = text('text')
        elif kind == 'cut':
            s, fragment = seg(op.get('id')), str(op.get('fragment') or '')
            if not fragment.strip() or fragment not in s['text']:
                raise ApiError(400, 'fragment', 'This text is not in the fragment.')
            s['text'] = s['text'].replace(fragment, '[…]')
        elif kind == 'split':
            s, at = seg(op.get('id')), op.get('at')
            parts = (s['text'][:at].strip(), s['text'][at:].strip()) if isinstance(at, int) else ('', '')
            if not all(parts):
                raise ApiError(400, 'split', 'Choose a place inside the fragment.')
            middle = int(s['t0'] + (s['t1'] - s['t0']) * at / len(s['text']))
            new = {**s, 'id': f's{draft["next"]}', 't0': middle, 'text': parts[1], 'original': parts[1]}
            s.update(t1=middle, text=parts[0], original=parts[0])
            segments.insert(segments.index(s) + 1, new)
            draft['next'] += 1
        elif kind in ('remove', 'restore'):
            for sid in op.get('ids') or []:
                seg(sid)['removed'] = kind == 'remove'
        elif kind == 'reset':
            s = seg(op.get('id'))
            s['text'] = s['original']
        elif kind == 'date':
            draft['date'] = iso_date(op.get('date'))
        else:
            raise ApiError(400, 'op', f'Unknown change: {kind}')

    # ---------- source ----------
    @staticmethod
    def _label(speaker):
        return speaker['name'] or speaker['role']

    def body(self, draft):
        """The text of the source: participants, then `[mm:ss] Name: words` lines."""
        words = TEXT.get(self.language, TEXT['en'])
        used = {s['speaker'] for s in draft['segments'] if not s['removed']}
        people = [f'{p["name"]} ({p["role"]})' if p['name'] and p['role'] else self._label(p)
                  for key, p in draft['speakers'].items() if key in used]
        lines = [words['people'].format(who=', '.join(dict.fromkeys(people))), '']
        for s in draft['segments']:
            if s['removed']:
                if not lines[-1].endswith(words['removed']):
                    lines.append(f'[{stamp(s["t0"])}] {words["removed"]}')
            else:
                lines.append(f'[{stamp(s["t0"])}] {self._label(draft["speakers"][s["speaker"]])}: {s["text"]}')
        return '\n'.join(lines) + '\n'

    def save(self, rid, rev, *, consent, name=None, confirm_flags=False):
        """Create the interview source (or replace it while nothing cites it yet).

        The FDE read the transcript and pressed save, so the source itself is approved here;
        everything the agent later derives from it starts as proposed.
        """
        if consent is not True:
            raise ApiError(400, 'consent', 'Without consent to the recording this conversation cannot enter the graph.')
        with self.lock:
            draft = self.draft(rid)
            if rev != draft['rev']:
                raise ApiError(409, 'stale', 'The transcript changed in the meantime. Reload it.', rev=draft['rev'])
            used = {s['speaker'] for s in draft['segments'] if not s['removed']}
            if not used:
                raise ApiError(400, 'empty', 'Every fragment is removed: there is nothing to save.')
            nameless = sorted(k for k in used if not self._label(draft['speakers'][k]))
            if nameless:
                raise ApiError(400, 'speakers_unnamed', 'Give every speaker a first name or a role.', speakers=nameless)
            if draft['flags'] and confirm_flags is not True:
                raise ApiError(409, 'open_flags', 'Some fragments look like personal data. Remove them or confirm they can stay.',
                               flags=draft['flags'])
            who = ', '.join(dict.fromkeys(self._label(p) for k, p in draft['speakers'].items() if k in used and not p['me'])) \
                or self._label(draft['speakers'][min(used)])
            title = re.sub(r'\s+', ' ', str(name or '')).strip()[:120] \
                or TEXT.get(self.language, TEXT['en'])['name'].format(date=draft['date'], who=who)
            meta = {'body': self.body(draft), 'date': draft['date'], 'consent': True, 'provenance': (
                f'Recording {draft["file"]} (sha256 {draft["sha256"][:12]}), transcribed with {draft["model"]}, speakers separated. '
                f'Before saving the FDE named the speakers, corrected {draft["changed"]} and removed {draft["removed"]} fragments.')}
            with graph_writer(self.client) as graph:
                current = draft['source_id'] and graph.query('MATCH (s:source {id: $id}) RETURN s.id AS id', {'id': draft['source_id']})
                if current:
                    try:
                        graph.update_node(draft['source_id'], {**meta, 'name': title, 'review': 'approved'})
                    except ValueError as exc:
                        if 'immutable' in str(exc):
                            raise ApiError(409, 'source_cited', 'Proposals already quote this transcript, so it can no longer change.',
                                           source_id=draft['source_id']) from exc
                        raise
                    source = draft['source_id']
                else:
                    source = graph.add_node(title, TYPES.SOURCE, {'kind': 'interview', **meta}).id
                    graph.update_node(source, {'review': 'approved'})
            stored = read_json(self.dir / rid / 'draft.json')
            stored.update(source_id=source, saved=now_iso(), rev=stored['rev'] + 1)
            write_json(self.dir / rid / 'draft.json', stored)
        self.notify()
        return {'ok': True, 'source_id': source, 'name': title, 'date': draft['date']}

    def auto(self, rid):
        """Save a talk recorded here without the FDE reading it first, for a day with one meeting after another.

        Only with the consent noted when the recording started, and with every fragment that looks like personal
        data cut out. Nothing is approved beyond the source itself: what the agent derives from it waits for a decision.
        """
        f = self.file(rid)
        if not self._live_consent(f):
            raise ApiError(400, 'consent', 'This recording has no consent noted at its start: read it and save it yourself.')
        draft = self.draft(rid)
        if draft.get('source_id'):
            return {'ok': True, 'source_id': draft['source_id'], 'date': draft['date'], 'cut': 0}
        cuts = list({(x['segment'], x['text']): {'op': 'cut', 'id': x['segment'], 'fragment': x['text']} for x in draft['flags']}.values())
        for op in cuts:  # one by one: a fragment cut with another one is no longer there
            try:
                draft = self.edit(rid, draft['rev'], [op])
            except ApiError as exc:
                if exc.code != 'fragment':
                    raise
        saved = self.save(rid, draft['rev'], consent=True, confirm_flags=True)
        with self.lock:
            stored = read_json(self.dir / rid / 'draft.json')
            stored['auto'] = now_iso()
            write_json(self.dir / rid / 'draft.json', stored)
        return {**saved, 'cut': len(cuts)}

    # ---------- upload ----------
    def upload(self, filename, data):
        """Put a recording made elsewhere (a phone) into raw/; an existing file is never replaced."""
        stem, dot, ext = str(filename or '').replace('\\', '/').rsplit('/', 1)[-1].rpartition('.')
        if f'.{ext.lower()}' not in workspace.AUDIO or not stem:
            raise ApiError(400, 'format', 'Unsupported recording format.', formats=sorted(workspace.AUDIO))
        if not data:
            raise ApiError(400, 'empty', 'The file is empty.')
        stem = re.sub(r'[^\w-]+', '-', stem).strip('-') or 'recording'
        self.raw.mkdir(parents=True, exist_ok=True)
        target, n = self.raw / f'{stem}.{ext.lower()}', 2
        while target.exists():
            target, n = self.raw / f'{stem}-{n}.{ext.lower()}', n + 1
        target.write_bytes(data)
        self.notify()
        return {'ok': True, 'id': next(k for k, f in self._files().items() if f == target)}

    def notify(self):
        self.app.hub.send('analysis_changed', {'what': 'recordings', 'at': now_iso()})


def iso_date(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except (TypeError, ValueError):
        pass
    raise ApiError(400, 'date', 'The date must be YYYY-MM-DD.')
