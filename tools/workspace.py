"""Read-only access to a client's native Relate directory and visit artifacts."""
import hashlib
import re
from contextlib import contextmanager
from datetime import date
from pathlib import Path

if __package__:
    from .workflow import DATE_RE, EngagementWorkflow
    from .ontology.graph import Graph
else:
    from workflow import DATE_RE, EngagementWorkflow
    from ontology.graph import Graph

QUESTION_RE = re.compile(r'^###\s+\S')
STATUS_RE = re.compile(r'^\s*-\s*(?:\*\*)?status(?:\*\*)?:(?:\*\*)?\s*(.*)$', re.I)
CLOSED_RE = re.compile(r'^(answered|partly|done|odpowiedz|częśc|zamkn)', re.I)
AUDIO = {'.m4a', '.mp3', '.wav', '.webm', '.ogg', '.opus', '.mp4', '.aac', '.flac', '.aiff'}


def graph_path(client):
    return client / 'graph'


def exists(client):
    """An existing but invalid store is not an absent workspace."""
    return graph_path(client).exists()


@contextmanager
def open_graph(client):
    """Open existing data read-only; only an absent store gets a disposable graph."""
    path = graph_path(client)
    if path.exists() and not path.is_dir():
        raise ValueError(f'Expected a Relate directory: {path}')
    with Graph(path, read_only=True) if path.exists() else Graph() as graph:
        yield graph


def revision(client):
    """Durable file metadata, excluding process leases and locks.

    A checkpoint can remove files during traversal; the next poll observes its
    completed state. No database is opened and access times are not included.
    """
    root = graph_path(client)
    files = []
    for path in root.rglob('*'):
        if any(part in {'.relate.lock', '.relate.writer', '.cypherlite.lock', '.cypherlite.writer'}
               or 'lease' in part.lower() or part.lower().endswith('.lock')
               or part.lower() == 'lock' for part in path.relative_to(root).parts):
            continue
        try:
            if path.is_file():
                stat = path.stat()
                files.append((path.relative_to(root).as_posix(), stat.st_mtime_ns, stat.st_size))
        except FileNotFoundError:
            continue
    return (root.exists(), tuple(sorted(files)))


TOOLS = Path(__file__).resolve().parent
MAP_FILES = (TOOLS / 'render.py', TOOLS / 'map' / 'map.css', TOOLS / 'map' / 'map.js', TOOLS / 'map' / 'process.js')
_map_code = {}


def map_code():
    """Fingerprint of what the map page is made of besides the data: it has its scripts and styles inside."""
    key = tuple((f.stat().st_mtime_ns, f.stat().st_size) for f in MAP_FILES)
    if key not in _map_code:
        _map_code.clear()
        _map_code[key] = hashlib.sha256(b''.join(f.read_bytes() for f in MAP_FILES)).hexdigest()[:16]
    return _map_code[key]


def map_is_old(client):
    """True when there is no map page yet or another version of the code made it."""
    try:
        with open(client / 'view' / 'index.html', encoding='utf-8') as f:
            found = re.search(r'<meta name="offdesk-map" content="(\w+)">', f.read(1000))
    except (OSError, UnicodeDecodeError):
        return True
    return not found or found[1] != map_code()


def last_modified(client):
    """Latest durable graph modification time, or zero for an absent store."""
    return max((mtime / 1_000_000_000 for _, mtime, _ in revision(client)[1]), default=0)


def gaps(client):
    with open_graph(client) as graph:
        return EngagementWorkflow(graph).gaps()


def open_questions(text):
    """How many `### ` questions of a question file are not marked answered or partly answered."""
    total = closed = 0
    for line in text.splitlines():
        if QUESTION_RE.match(line):
            total += 1
        elif total and (status := STATUS_RE.match(line)) and CLOSED_RE.match(status.group(1).strip()):
            closed += 1
    return max(0, total - closed)


def visit_files(client):
    """Return recordings and question files as sorted (ISO date, client-relative path) pairs.

    A question file without a date in its name has date None and is returned while it still has an
    open question: the conversation is planned, its day is not. Give it the date once it is known
    (or when the conversation is saved) by renaming it to <date>-<name>.md.

    Recordings are audio in raw/ and live transcripts of the screen (tools/live) in
    raw/live/<date>-<hhmm>.jsonl, unless the audio of the same name is there.
    """
    recordings = []
    raw = client / 'raw'
    if raw.is_dir():
        # raw/library holds material added on the screen: it is never a visit
        files = [f for f in sorted(raw.rglob('*')) if f.is_file() and raw / 'library' not in f.parents]
        audio_stems = {f.stem for f in files if f.suffix.lower() in AUDIO}
        for f in files:
            live = f.parent.name == 'live' and re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?\.jsonl', f.name) and f.stem not in audio_stems
            if f.suffix.lower() in AUDIO or live:
                m = DATE_RE.search(f.name)
                d = m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat()
                recordings.append((d, f.relative_to(client).as_posix()))

    questions = []
    if (client / 'questions').is_dir():
        for f in sorted((client / 'questions').glob('*.md')):
            m = re.match(r'(\d{4}-\d{2}-\d{2})', f.name)
            if m:
                questions.append((m.group(1), f.relative_to(client).as_posix()))
            elif f.name.lower() != 'readme.md' and open_questions(f.read_text(encoding='utf-8', errors='replace')):
                questions.append((None, f.relative_to(client).as_posix()))

    return {'recordings': sorted(recordings), 'questions': sorted(questions, key=lambda row: (row[0] or '', row[1]))}


def stage(client, lang='en'):
    """Inspect the graph and filesystem visit artifacts without creating a store."""
    with open_graph(client) as graph:
        return EngagementWorkflow(graph).stage(lang=lang, **visit_files(client))
