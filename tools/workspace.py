"""Read the client folder: Markdown model records, request files, and visit artifacts.

This is the storage adapter around the pure company model (tools/model.py).
load(client) returns (nodes_by_id, load_errors); records are dictionaries with
stable client-relative IDs and full `_body` text. exists(), revision(), and
last_modified() describe availability and changes. request_refs() and
visit_files() list the files that validation and stage selection need, so the
model never touches the filesystem. Everything here is read-only.
"""
import json
import re
from datetime import date

if __package__:
    from . import model
    from .ontology.graph import TYPES
else:
    import model
    from ontology.graph import TYPES

MODEL_DIRS = ['model', 'evidence']
AUDIO = {'.m4a', '.mp3', '.wav', '.webm', '.ogg', '.opus', '.mp4', '.aac', '.flac', '.aiff'}


def exists(client):
    """Return whether the client has a model store, even if it is empty."""
    return (client / 'model').is_dir()


def revision(client):
    """Return an opaque comparable token for model and evidence changes."""
    files = []
    for directory in MODEL_DIRS:
        for path in (client / directory).rglob('*.md'):
            if path.is_file():
                stat = path.stat()
                files.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(sorted(files))


def last_modified(client):
    """Return the latest model/evidence modification time, or zero if empty."""
    return max((path.stat().st_mtime for directory in MODEL_DIRS
                for path in (client / directory).rglob('*.md')), default=0)


def read_node(path):
    text = path.read_text(encoding='utf-8')
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return None, 'no front block (first line must be ---)'
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == '---')
    except StopIteration:
        return None, 'front block not closed with ---'
    try:
        meta = json.loads('\n'.join(lines[1:end]))
    except json.JSONDecodeError as exc:
        return None, f'front block is not valid JSON: {exc.msg} (line {exc.lineno})'
    if not isinstance(meta, dict):
        return None, 'front block must be a JSON object'
    meta['_body'] = '\n'.join(lines[end + 1:]).strip()
    return meta, None


def load(client):
    """Return records keyed by client-relative ID and any parsing/type errors."""
    nodes, errors = {}, []
    for d in MODEL_DIRS:
        for path in sorted((client / d).rglob('*.md')):
            if path.name.lower() in ('readme.md', 'index.md'):
                continue
            meta, err = read_node(path)
            rel = path.relative_to(client)
            if err:
                errors.append(f'{rel}: {err}')
                continue
            nid = str(rel.with_suffix('')).replace('\\', '/')
            meta['id'] = nid
            if meta.get('type') not in TYPES:
                errors.append(f'{rel}: unknown type {meta.get("type")!r}; allowed: {", ".join(TYPES)}')
                continue
            nodes[nid] = meta
    return nodes, errors


def request_refs(client):
    """Return client-relative paths of the existing request files, e.g. 'requests/analysis.md'."""
    return {
        path.relative_to(client).as_posix()
        for path in (client / 'requests').rglob('*')
        if path.is_file()
    }


def visit_files(client):
    """Return recordings and question files as sorted (ISO date, client-relative path) pairs.

    Recordings are audio in raw/ and live transcripts of the screen (tools/live) in
    raw/live/<date>-<hhmm>.jsonl, unless the audio of the same name is there.
    """
    recordings = []
    raw = client / 'raw'
    if raw.is_dir():
        files = [f for f in sorted(raw.rglob('*')) if f.is_file()]
        audio_stems = {f.stem for f in files if f.suffix.lower() in AUDIO}
        for f in files:
            live = f.parent.name == 'live' and re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?\.jsonl', f.name) and f.stem not in audio_stems
            if f.suffix.lower() in AUDIO or live:
                m = model.DATE_RE.search(f.name)
                d = m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat()
                recordings.append((d, f.relative_to(client).as_posix()))

    questions = []
    if (client / 'questions').is_dir():
        for f in sorted((client / 'questions').glob('*.md')):
            m = re.match(r'(\d{4}-\d{2}-\d{2})', f.name)
            if m:
                questions.append((m.group(1), f.relative_to(client).as_posix()))

    return {'recordings': sorted(recordings), 'questions': sorted(questions)}


def stage(client, lang='pl'):
    """Load the client folder and return model.stage() for it; a missing model/ is an empty model."""
    nodes, errors = load(client) if exists(client) else ({}, [])
    _, _, edges = model.validate(nodes, requests=request_refs(client))

    return model.stage(nodes, edges, load_errors=errors, lang=lang, **visit_files(client))
