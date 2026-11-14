"""Read-only access to a client's native Relate directory and visit artifacts."""
import re
from contextlib import contextmanager
from datetime import date

if __package__:
    from .ontology.qualification import ProblemQualification
    from .workflow import DATE_RE, EngagementWorkflow
    from .ontology.graph import Graph
else:
    from ontology.qualification import ProblemQualification
    from workflow import DATE_RE, EngagementWorkflow
    from ontology.graph import Graph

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
        if any(part in {'.cypherlite.lock', '.cypherlite.writer'}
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


def last_modified(client):
    """Latest durable graph modification time, or zero for an absent store."""
    return max((mtime / 1_000_000_000 for _, mtime, _ in revision(client)[1]), default=0)


def gaps(client):
    with open_graph(client) as graph:
        return ProblemQualification(graph).gaps()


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
                m = DATE_RE.search(f.name)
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
    """Inspect the graph and filesystem visit artifacts without creating a store."""
    with open_graph(client) as graph:
        return EngagementWorkflow(graph).stage(lang=lang, **visit_files(client))
