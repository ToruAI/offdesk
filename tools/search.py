"""Rebuildable semantic index beside a client's graph: vectors and locations, never text.

Refresh is its own step, separate from authoring the graph:
    uv run --extra search python -m tools.search CLIENT
"""
import argparse
import hashlib
import json
from pathlib import Path

import relate

from . import workspace
from .ontology.graph.graph import READ_BATCH

MODEL = 'BAAI/bge-m3'
REVISION = '5617a9f61b028005a4858fdac845db406aefb181'
DIMENSIONS = 1024
MAX_TOKENS = 512
# Passage size in tokens; the gap to MAX_TOKENS leaves room for the source name.
WINDOW, STRIDE = 384, 320
TEXT_FIELDS = ('summary', 'symptom', 'description', 'baseline')


class SearchUnavailable(RuntimeError):
    """The index or the embedding model is missing; the graph itself is unaffected."""


def index_path(client):
    """A model change gets a fresh directory, so vectors of two models never mix."""
    return Path(client) / '.search' / f'bge-m3-{REVISION[:12]}'


class Embedder:
    """Pinned local BGE-M3. Only the refresh command may download it."""

    def __init__(self, *, download=False):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as error:
            raise SearchUnavailable('Embedding runtime missing; run: uv sync --extra search') from error
        try:
            # ponytail: CPU only (55 ms per query measured on M4); add a device option when a machine needs it.
            self._model = SentenceTransformer(MODEL, revision=REVISION, device='cpu',
                                              local_files_only=not download)
        except OSError as error:
            if download:
                raise
            raise SearchUnavailable(
                f'{MODEL} is not downloaded; run: uv run --extra search python -m tools.search CLIENT') from error
        self._model.max_seq_length = MAX_TOKENS

    def passages(self, text):
        """Overlapping (start, end) character spans that tile the whole text."""
        offsets = self._model.tokenizer(text, add_special_tokens=False, truncation=False,
                                        return_offsets_mapping=True)['offset_mapping']
        spans = []
        for first in range(0, len(offsets), STRIDE):
            last = min(first + WINDOW, len(offsets))
            spans.append((offsets[first][0], offsets[last - 1][1]))
            if last == len(offsets):
                break
        return spans

    def embed(self, texts):
        longest = max(len(ids) for ids in self._model.tokenizer(texts, truncation=False)['input_ids'])
        if longest > MAX_TOKENS:
            # The model would cut the tail off silently and the passage would stop being findable.
            raise ValueError(f'Embedding input has {longest} tokens; the limit is {MAX_TOKENS}')
        return self._model.encode(texts, batch_size=4, normalize_embeddings=True,
                                  convert_to_numpy=True, show_progress_bar=False).tolist()


def _documents(graph):
    """Yield (node id, is source, name, text to split) for every searchable node."""
    offset = 0
    while True:
        rows = graph.query(
            'MATCH (n:FdeNode) WHERE NOT "value" IN labels(n) '
            'RETURN n.id AS id, "source" IN labels(n) AS source, properties(n) AS properties '
            'ORDER BY n.id SKIP $offset LIMIT $limit',
            {'offset': offset, 'limit': READ_BATCH},
        )
        for row in rows:
            properties = row['properties']
            if row['source']:
                yield row['id'], True, properties['name'], properties['body']
            else:
                parts = [properties['name'], *(properties.get('aliases') or []),
                         *(properties.get(key) for key in TEXT_FIELDS)]
                yield row['id'], False, properties['name'], '\n'.join(str(part) for part in parts if part)
        if len(rows) < READ_BATCH:
            return
        offset += len(rows)


def _fingerprint(document):
    payload = json.dumps([MODEL, REVISION, WINDOW, STRIDE, *document[1:]], ensure_ascii=False)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def sync(client, embedder):
    """Embed new or changed nodes and drop entries of changed or deleted ones. The only index writer."""
    client = Path(client)
    if not workspace.exists(client):
        raise ValueError(f'No graph to index in {client}')
    with workspace.open_graph(client) as graph:
        documents = list(_documents(graph))
    current = {document[0]: _fingerprint(document) for document in documents}
    path = index_path(client)
    path.mkdir(parents=True, exist_ok=True)
    # Vectors are derived from client text: keep them out of git without editing the client's .gitignore.
    (client / '.search' / '.gitignore').write_text('*\n')
    index = relate.connect(str(path))
    try:
        # DDL takes no parameters; the labels and DIMENSIONS are module constants, not input.
        for label in ('Node', 'Passage'):
            index.execute(
                f'CREATE VECTOR INDEX {label.lower()}_embedding IF NOT EXISTS FOR (e:{label}) ON (e.embedding) '
                f'OPTIONS {{indexConfig: {{`vector.dimensions`: {DIMENSIONS}, '
                '`vector.similarity_function`: "cosine"}}')
        index.execute('CREATE INDEX entry_node IF NOT EXISTS FOR (e:Entry) ON (e.node_id)')
        indexed = {row['id']: row['fingerprint'] for row in index.execute(
            'MATCH (e:Entry) RETURN DISTINCT e.node_id AS id, e.fingerprint AS fingerprint')}
        stale = [node for node, fingerprint in indexed.items() if current.get(node) != fingerprint]
        index.execute('MATCH (e:Entry) WHERE e.node_id IN $ids DELETE e', {'ids': stale})
        embedded = 0
        for node, source, name, text in documents:
            if indexed.get(node) == current[node]:
                continue
            spans = embedder.passages(text)
            vectors = embedder.embed([f'{name}\n{text[start:end]}' if source else text[start:end]
                                      for start, end in spans])
            if any(len(vector) != DIMENSIONS for vector in vectors):
                # Relate stores a wrong-sized vector but leaves it out of the index without an error.
                raise ValueError(f'Embedder must return {DIMENSIONS}-dimensional vectors')
            # One statement per node: a crash leaves the node unindexed, never half-indexed.
            index.execute(
                f'UNWIND $entries AS entry CREATE (:Entry:{"Passage" if source else "Node"} '
                '{node_id: $node, fingerprint: $fingerprint, start: entry.start, end: entry.end, '
                'embedding: entry.embedding})',
                {'node': node, 'fingerprint': current[node], 'entries': [
                    {'start': start, 'end': end, 'embedding': vector}
                    for (start, end), vector in zip(spans, vectors)]},
            )
            embedded += 1
    finally:
        index.close()
    return {'nodes': len(documents), 'embedded': embedded,
            'deleted': sum(node not in current for node in indexed)}


def _index(client):
    path = index_path(client)
    if not path.is_dir():
        raise SearchUnavailable(
            f'No search index; run: uv run --extra search python -m tools.search {client}')
    return path


def search(client, embedder, query, nodes=5, passages=5):
    """Return {'nodes': [{id, score}], 'passages': [{id, start, end, score}]}, each best first.

    These are candidates, not facts. Nodes and source passages are ranked separately: in one
    list, passages of long sources crowd the nodes out. `score` is Relate's rebounded cosine in
    [0, 1]; 0.5 is orthogonal. Every query returns neighbors, so a hit alone does not show that
    relevant evidence exists. `start`/`end` locate a passage in its source body as of the last
    refresh; read the text from the graph.
    """
    path = _index(client)
    vector = embedder.embed([query])[0]
    index = relate.connect(str(path), read_only=True)
    try:
        def top(name, k):
            return [row.data() for row in index.execute(
                'CALL db.index.vector.queryNodes($index, $k, $vector) YIELD node, score '
                'RETURN node.node_id AS id, node.start AS start, node.end AS end, score ORDER BY score DESC',
                {'index': name, 'k': k, 'vector': vector})]

        best = {}
        # ponytail: 2x over-fetch covers node texts split into two entries; longer ones can return fewer nodes.
        for row in top('node_embedding', nodes * 2):
            best.setdefault(row['id'], {'id': row['id'], 'score': row['score']})
        return {'nodes': list(best.values())[:nodes], 'passages': top('passage_embedding', passages)}
    finally:
        index.close()


def searcher(client, embedder=Embedder):
    """Return `query -> hits` for read paths: a missing index or model is reported, never raised.

    The result is {'status': 'ok', 'nodes': [...], 'passages': [...]} or
    {'status': 'unavailable', 'reason': str}. The model loads on the first query that finds
    an index and stays loaded (about 2 GiB), so a workspace without an index never pays for it.
    """
    loaded = []

    def run(query):
        try:
            _index(client)
            if not loaded:
                loaded.append(embedder())
            return {'status': 'ok', **search(client, loaded[0], query)}
        except (SearchUnavailable, ValueError) as error:  # ValueError: query over the token limit
            return {'status': 'unavailable', 'reason': str(error)}
    return run


def main():
    parser = argparse.ArgumentParser(
        description="Refresh a client's semantic search index. The first run downloads the pinned model (about 2.3 GB).")
    parser.add_argument('client', type=Path, help='Existing client workspace directory')
    args = parser.parse_args()
    print(json.dumps(sync(args.client, Embedder(download=True))))


if __name__ == '__main__':
    main()
