"""Shared pieces of the analysis mode: errors with a code, JSON state files, graph writes."""
import json
import threading
from contextlib import contextmanager
from datetime import datetime

import relate

from tools import workspace
from tools.ontology.graph import Graph

_WRITE = threading.Lock()


class ApiError(Exception):
    """An answer the page can act on: HTTP status, stable code, English message, details."""

    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status, self.code, self.details = status, code, details

    def payload(self):
        return {'error': str(self), 'code': self.code, **self.details}


def now_iso():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, data):
    """Replace the file in one step, so a crash never leaves half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(path)


@contextmanager
def graph_writer(client):
    """One short-lived writer at a time; a writer in another process is reported, not waited for."""
    with _WRITE:
        try:
            graph = Graph(workspace.graph_path(client))
        except relate.OperationalError as exc:
            if 'locked' in str(exc):
                raise ApiError(409, 'graph_busy', 'Another process is writing to the graph. Try again in a moment.') from exc
            raise
        with graph:
            yield graph
