"""Recorded audio arriving in pieces over a connection that can break.

The page keeps every piece until the server confirms the whole recording and sends each one with
its byte offset. The file on disk is the only record of progress: a repeated piece changes
nothing, a half-written one is completed, and a piece from the future is answered with the size
we have, so the page goes back to it.
"""
import json

TYPES = {'webm': '.webm', 'mp4': '.m4a'}  # Safari on older iPhones records MP4 only


def _marker(app, stamp):
    return app.live / f'{stamp}.audio.json'


def _read(app, stamp):
    try:
        return json.loads(_marker(app, stamp).read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return None


def taken(app, stamp):
    """Clearing the transcript keeps the audio, so a new recording in the same minute must not
    get the old name: its audio would count as already received."""
    return any(p.exists() for p in (app.live / f'{stamp}.jsonl', _marker(app, stamp),
                                    *(app.client / 'raw' / f'{stamp}{ext}' for ext in TYPES.values())))


def append(app, stamp, offset, kind, data):
    """Return (HTTP status, reply). The caller has checked the stamp format."""
    if not (offset.isascii() and offset.isdigit()) or kind not in TYPES:
        raise ValueError('bad audio piece')
    offset = int(offset)
    with app.lock:
        mark = _read(app, stamp)
        # the transcript file opens with the consent line, so without it there was no consent
        if mark is None and not (app.live / f'{stamp}.jsonl').exists():
            raise ValueError('unknown recording')
        if mark and mark.get('type') != kind:
            raise ValueError('the recording has another audio type')
        if mark and mark.get('bytes') is not None:  # finished; the file may be remuxed already
            if offset + len(data) <= mark['bytes']:
                return 200, {'ok': True, 'size': mark['bytes']}
            raise ValueError('the recording is closed')
        path = app.client / 'raw' / f'{stamp}{TYPES[kind]}'
        if mark is None:
            _marker(app, stamp).write_text(json.dumps({'type': kind, 'bytes': None}), encoding='utf-8')
            note = app.live / f'{stamp}.md'
            if kind != 'webm' and note.exists():
                note.write_text(note.read_text(encoding='utf-8').replace(f'raw/{stamp}.webm', f'raw/{path.name}', 1), encoding='utf-8')
        size = path.stat().st_size if path.exists() else 0
        if offset > size:
            return 409, {'error': 'missing earlier audio', 'size': size}
        rest = data[size - offset:]
        if rest:
            with path.open('ab') as f:
                f.write(rest)
            size += len(rest)
        return 200, {'ok': True, 'size': size}


def finish(app, stamp, total):
    """The recording device says how long the audio is. Return (status, reply) when pieces are
    missing, None when the recording can be closed. `total` is None when another device stops it."""
    if total is None:
        return None
    with app.lock:
        mark = _read(app, stamp)
        if mark is None or mark.get('bytes') is not None:
            return None
        path = app.client / 'raw' / f'{stamp}{TYPES[mark["type"]]}'
        size = path.stat().st_size if path.exists() else 0
        if size != total:
            return 409, {'error': 'missing audio', 'size': size}
        _marker(app, stamp).write_text(json.dumps({**mark, 'bytes': total}), encoding='utf-8')
    return None


def complete(app, stamp):
    """False while a device still has pieces to send: rewriting the file now would break offsets."""
    mark = _read(app, stamp)
    return mark is None or mark.get('bytes') is not None


def new_spans(app, stamp, spans):
    """Drop transcript lines already received (the page repeats a line when the reply got lost)."""
    with app.lock:
        seen = app.__dict__.setdefault('span_ids', {}).setdefault(stamp, set())
        out = []
        for s in spans:
            sid = s.get('id')
            if sid and sid in seen:
                continue
            if sid:
                seen.add(sid)
            out.append(s)
        return out
