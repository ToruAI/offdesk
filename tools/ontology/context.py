"""Select connected evidence and stream byte-bounded pages over a borrowed graph."""

import json
from uuid import uuid4

from .enums import RELATIONS, TYPES
from .graph import Graph
from .graph.graph import READ_BATCH
from .graph.records import metadata, metadata_projection, node_type
from .nodes.evidence import normalize_quote

MAX_CURSORS = 128
CONTEXT_CHARS = 4000
SOURCE_CHARS = 16000


class AgentContext:
    """Own read selection, Cypher projections, pagination, and continuation state."""

    def __init__(self, graph: Graph, *, max_bytes=65536, cursor_prefix='', response_size=None,
                 semantic=None):
        """`semantic(query)` returns search candidates (see tools.search.searcher); None means literal matching only."""
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError('max_bytes must be a positive integer')
        if not isinstance(cursor_prefix, str):
            raise ValueError('cursor_prefix must be a string')
        if response_size is not None and not callable(response_size):
            raise ValueError('response_size must be callable')
        self.graph = graph
        self.max_bytes = max_bytes
        self._prefix = cursor_prefix
        self._response_size = response_size or self._json_size
        self._cursors = {}
        self._semantic = semantic

    @property
    def has_pending(self):
        return bool(self._cursors)

    def search_nodes(self, *, name=None, type=None, limit=50, offset=0):
        """Return compact identities, with no bodies or full property maps."""
        self._page(limit, offset)
        if name is not None and not isinstance(name, str):
            raise ValueError('name must be a string or null')
        if type is not None:
            type = TYPES(type)
        rows = self._search_nodes(name.lower() if name is not None else None,
                                  type, limit + 1, offset)
        result = {'nodes': rows[:limit],
                  'next_offset': offset + limit if len(rows) > limit else None}
        while not self._fits(result):
            if len(result['nodes']) <= 1:
                raise ValueError('Node metadata exceeds response byte budget')
            result['nodes'].pop()
            result['next_offset'] = offset + len(result['nodes'])
        return result

    def get_context(self, *, query=None, nodes=None, cursor=None):
        """Stream a two-domain-hop selection, or an exhaustive workspace overview."""
        if cursor is not None:
            if query is not None or nodes is not None:
                raise ValueError('cursor cannot be combined with initial selectors')
            state = self._resume(cursor, 'context')
        else:
            if query is not None and nodes is not None:
                raise ValueError('query and nodes are mutually exclusive')
            if query is not None and (not isinstance(query, str) or not query.strip()):
                raise ValueError('query must be a nonempty string')
            ids = []
            if nodes is not None:
                ids = [node['id'] for node in self.graph.read_nodes(nodes)]
            selection = 'query' if query is not None else 'nodes' if nodes is not None else 'overview'
            state = {'method': 'context', 'selection': selection,
                     'query': query.lower() if query is not None else None, 'ids': ids,
                     'phase': 'nodes', 'offset': 0, 'page': 0}
            if selection == 'query' and self._semantic is not None:
                state['semantic'] = self._semantic(query)
            if selection != 'overview':
                state.update(self._resolve_context(state))
        return self._context_page(state, cursor)

    def get_sources(self, *, nodes=None, cursor=None):
        """Stream full source text, in Unicode character ranges on this snapshot."""
        if cursor is not None:
            if nodes is not None:
                raise ValueError('cursor cannot be combined with nodes')
            state = self._resume(cursor, 'sources')
        else:
            records = self.graph.read_nodes(nodes)
            if any(record['type'] != TYPES.SOURCE for record in records):
                raise ValueError('All nodes must be sources')
            state = self._source_state([record['id'] for record in records])
        token = self._token()
        rows = self._read_sources(
            state['ids'][state['index']:], state['offset'], min(SOURCE_CHARS, self.max_bytes),
        )
        result = self._envelope(state, token)
        next_state = dict(state)
        for record in rows:
            source = self._project(record)
            result['sources'].append(source)
            try:
                self._fit_source(result, source)
            except ValueError:
                result['sources'].pop()
                if not result['sources']:
                    raise
                break
            end = source['offset'] + len(source['body'])
            if end < source['length']:
                next_state['offset'] = end
                break
            next_state['index'] += 1
            next_state['offset'] = 0
        done = next_state['index'] == len(state['ids'])
        result['next_cursor'] = None if done else token
        result['coverage']['continuation'] = None if done else 'next_cursor'
        self._coverage(result, done=done)
        self._require_fit(result)
        self._commit(cursor, {} if done else {token: next_state})
        return result

    def _context_page(self, state, consumed):
        state = dict(state)
        token, source_token = self._token(), self._token()
        result = self._envelope(state, token)
        extra = {}
        while state['phase'] != 'done':
            if state['phase'] == 'sources':
                rows = self._read_context_sources(
                    state, state['offset'], READ_BATCH + 1, min(CONTEXT_CHARS, self.max_bytes),
                )
                for record, seed in rows[:READ_BATCH]:
                    source = self._project(record)
                    result['sources'].append(source)
                    old_seeds = result['coverage']['seed_ids']
                    if seed and source['id'] not in old_seeds:
                        result['coverage']['seed_ids'] = [*old_seeds, source['id']]
                    self._coverage(result)
                    try:
                        if not source['complete'] or not self._fits(result):
                            result['coverage']['sources_cursor'] = source_token
                            self._fit_source(result, source)
                    except ValueError:
                        result['sources'].pop()
                        result['coverage']['seed_ids'] = old_seeds
                        result['coverage']['sources_cursor'] = source_token if extra else None
                        if not any(result[key] for key in ('nodes', 'relationships', 'sources')):
                            raise
                        return self._finish_context(result, state, consumed, token, extra)
                    incomplete = result['coverage']['incomplete_source_ids']
                    if incomplete:
                        extra[source_token] = self._source_state(list(incomplete))
                        result['coverage']['sources_cursor'] = source_token
                    else:
                        result['coverage']['sources_cursor'] = None
                    state['offset'] += 1
                if len(rows) <= READ_BATCH:
                    state['phase'] = 'done'
                break
            phase = state['phase']
            rows = (self._read_context_nodes(state, state['offset'], READ_BATCH)
                    if phase == 'nodes' else
                    self._read_context_relationships(state, state['offset'], READ_BATCH))
            if not rows:
                state['phase'] = 'relationships' if phase == 'nodes' else 'sources'
                state['offset'] = 0
                continue
            for row in rows:
                record, seed = row if phase == 'nodes' else (row, False)
                record = self._project(record) if phase == 'nodes' else record
                result[phase].append(record)
                old_seeds = result['coverage']['seed_ids']
                if seed and record['id'] not in old_seeds:
                    result['coverage']['seed_ids'] = [*old_seeds, record['id']]
                self._coverage(result)
                if not self._fits(result):
                    result[phase].pop()
                    result['coverage']['seed_ids'] = old_seeds
                    self._coverage(result)
                    if not result['nodes'] and not result['relationships']:
                        raise ValueError('Node or relationship metadata exceeds response byte budget')
                    return self._finish_context(result, state, consumed, token, extra)
                state['offset'] += 1
        return self._finish_context(result, state, consumed, token, extra)

    def _finish_context(self, result, state, consumed, token, extra):
        done = state['phase'] == 'done'
        result['next_cursor'] = None if done else token
        result['coverage']['continuation'] = None if done else 'next_cursor'
        self._coverage(result, done=done)
        self._require_fit(result)
        if not done:
            extra[token] = state
        self._commit(consumed, extra)
        return result

    def _envelope(self, state, token):
        return {
            'nodes': [], 'relationships': [], 'sources': [],
            'coverage': {
                'selection': state['selection'], 'query': state.get('query'),
                'semantic': state.get('semantic'),
                'seed_ids': list(state['ids']), 'domain_hops': 2,
                'page': state['page'], 'expansion_complete': False,
                'continuation': 'next_cursor',
                'incomplete_source_ids': [], 'sources_cursor': None,
                'referenced_node_ids': [], 'referenced_source_ids': [],
            },
            'next_cursor': token,
        }

    def _fit_source(self, result, source):
        body = source['body']
        low, high = 0, len(body)
        while low < high:
            middle = (low + high + 1) // 2
            source['body'] = body[:middle]
            source['complete'] = source['offset'] == 0 and middle == source['length']
            self._coverage(result)
            if self._fits(result):
                low = middle
            else:
                high = middle - 1
        source['body'] = body[:low]
        source['complete'] = source['offset'] == 0 and low == source['length']
        self._coverage(result)
        if not self._fits(result) or (not low and source['offset'] < source['length']):
            raise ValueError('Source metadata or one character exceeds response byte budget')

    @staticmethod
    def _coverage(result, *, done=False):
        coverage = result['coverage']
        coverage['expansion_complete'] = done
        coverage['incomplete_source_ids'] = [
            source['id'] for source in result['sources'] if not source['complete']
        ]
        nodes = {node['id'] for node in result['nodes']}
        sources = {source['id'] for source in result['sources']}
        endpoints, evidence = set(), set()
        for relation in result['relationships']:
            endpoints.add(relation['source'])
            if relation['type'] == 'SOURCED_FROM':
                evidence.add(relation['target'])
            else:
                endpoints.add(relation['target'])
            source_id = relation['properties'].get('source_id')
            if source_id is not None:
                evidence.add(source_id)
        coverage['referenced_node_ids'] = sorted(endpoints - nodes)
        coverage['referenced_source_ids'] = sorted(evidence - sources)

    def _resume(self, token, method):
        if not isinstance(token, str) or token not in self._cursors:
            raise ValueError('Unknown, expired, or already consumed cursor')
        state = self._cursors[token]
        if state['method'] != method:
            raise ValueError('Cursor belongs to a different read method')
        return {**state, 'page': state['page'] + 1}

    def _commit(self, consumed, additions):
        if len(self._cursors) - (consumed is not None) + len(additions) > MAX_CURSORS:
            raise ValueError('Too many pending cursors; consume source continuations first')
        if consumed is not None:
            del self._cursors[consumed]
        self._cursors.update(additions)

    def _token(self):
        return self._prefix + str(uuid4())

    def _fits(self, result):
        return self._response_size(result) <= self.max_bytes

    def _require_fit(self, result):
        if not self._fits(result):
            raise ValueError('Response metadata exceeds response byte budget')

    @staticmethod
    def _source_state(ids):
        return {'method': 'sources', 'selection': 'sources', 'ids': ids,
                'index': 0, 'offset': 0, 'page': 0}

    @staticmethod
    def _project(record):
        return {**record, 'properties': {
            key: value for key, value in record['properties'].items()
            if key not in ('id', 'name', 'body')
        }}

    @staticmethod
    def _json_size(result):
        return len(json.dumps(result, ensure_ascii=False).encode('utf-8'))

    @staticmethod
    def _page(limit, offset):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= READ_BATCH:
            raise ValueError(f'limit must be an integer between 1 and {READ_BATCH}')
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError('offset must be a nonnegative integer')

    def _search_nodes(self, name, kind, limit, offset):
        rows = self.graph.query(
            'MATCH (n:FdeNode) '
            'WHERE ($name IS NULL OR toLower(n.name) CONTAINS $name '
            f'OR {self._alias_match("n", "$name")}) '
            'AND ($kind IS NULL OR $kind IN labels(n)) '
            'RETURN n.id AS id, labels(n) AS labels, n.name AS name, '
            'coalesce(n.aliases, []) AS aliases, n.review AS review '
            'ORDER BY toLower(n.name), n.id SKIP $offset LIMIT $limit',
            {'name': name, 'kind': kind, 'limit': limit, 'offset': offset},
        )
        return [{'id': row['id'], 'type': node_type(row['labels']).value, 'name': row['name'],
                 'aliases': [row['aliases']] if isinstance(row['aliases'], str) else row['aliases'],
                 'review': row['review']} for row in rows]

    def _resolve_context(self, selection):
        semantic = selection.get('semantic') or {}
        direct = ('n.id IN $ids' if selection['selection'] == 'nodes'
                  else f'({self._lexical("n")} OR n.id IN $hits)')
        seeds, sources = set(), set()
        for row in self._read_batches(
            f'MATCH (n:FdeNode) WHERE {direct} '
            'RETURN n.id AS id, "source" IN labels(n) AS source ORDER BY n.id',
            {**selection, 'hits': [hit['id'] for hit in semantic.get('nodes', [])]},
        ):
            (sources if row['source'] else seeds).add(row['id'])
        source_ids = sorted(sources)
        for start in range(0, len(source_ids), READ_BATCH):
            for row in self._read_batches(
                'MATCH (a:FdeNode)-[r]->(b:FdeNode) '
                'WHERE (type(r) = $citation AND b.id IN $ids) OR r.source_id IN $ids '
                'RETURN a.id AS source, b.id AS target, '
                '"source" IN labels(a) AS source_is_evidence, '
                '"source" IN labels(b) AS target_is_evidence ORDER BY elementId(r)',
                {'ids': source_ids[start:start + READ_BATCH], 'citation': RELATIONS.SOURCED_FROM},
            ):
                for endpoint in ('source', 'target'):
                    if not row[f'{endpoint}_is_evidence']:
                        seeds.add(row[endpoint])

        # A literal source match seeds every node citing it; a similar passage only the nodes quoting it.
        cited, excerpts = self._follow_passages(semantic.get('passages', []))
        seeds.update(cited)
        sources.update(excerpts)
        members, frontier = set(seeds), sorted(seeds)
        for _ in range(2):
            neighbors = set()
            for start in range(0, len(frontier), READ_BATCH):
                for row in self._read_batches(
                    'UNWIND $ids AS id MATCH (a:FdeNode {id: id})-[r]-(b:FdeNode) '
                    'WHERE type(r) <> $citation AND NOT "source" IN labels(b) '
                    'RETURN DISTINCT b.id AS id ORDER BY id',
                    {'ids': frontier[start:start + READ_BATCH], 'citation': RELATIONS.SOURCED_FROM},
                ):
                    neighbors.add(row['id'])
            frontier = sorted(neighbors - members)
            members.update(frontier)
            if not frontier:
                break

        # ponytail: retain selection UUIDs per snapshot; page frontier state if they outgrow memory.
        resolved = {'node_ids': sorted(members), 'seed_ids': sorted(seeds)}
        if members:
            for row in self._read_batches(
                f'MATCH (a:FdeNode)-[r]->(b:FdeNode) WHERE {self._context_edge(selection)} '
                'AND (type(r) = $citation OR r.source_id IS NOT NULL) '
                'RETURN DISTINCT CASE WHEN type(r) = $citation THEN b.id '
                'ELSE r.source_id END AS id ORDER BY id',
                {**selection, **resolved, 'citation': RELATIONS.SOURCED_FROM},
            ):
                sources.add(row['id'])
        return {**resolved, 'source_ids': sorted(sources), 'excerpts': excerpts}

    def _follow_passages(self, passages):
        """Return nodes whose evidence quote lies inside a hit passage, and each hit source's best start.

        Citing the source is not enough: one long source backs many unrelated nodes. Offsets come
        from an index that may be older than this snapshot; ones past the body are dropped.
        """
        texts = {}
        for row in self.graph.query(
            'UNWIND $passages AS hit MATCH (n:FdeNode:source {id: hit.id}) WHERE hit.start < size(n.body) '
            'RETURN hit.id AS id, substring(n.body, hit.start, hit.end - hit.start) AS text',
            {'passages': passages},
        ):
            texts.setdefault(row['id'], []).append(normalize_quote(row['text']))
        excerpts = {}
        for hit in passages:  # best first
            if hit['id'] in texts:
                excerpts.setdefault(hit['id'], hit['start'])
        cited = set()
        if texts:
            # ponytail: a quote longer than the passage overlap that straddles two passages is missed;
            # match on character ranges if that shows up.
            for row in self._read_batches(
                'MATCH (a:FdeNode)-[r]->(b:FdeNode) '
                'WHERE (type(r) = $citation AND b.id IN $ids) OR r.source_id IN $ids '
                'RETURN a.id AS source, b.id AS target, type(r) = $citation AS citation, '
                'CASE WHEN type(r) = $citation THEN b.id ELSE r.source_id END AS evidence, '
                'r.quote AS quote ORDER BY elementId(r)',
                {'ids': sorted(texts), 'citation': RELATIONS.SOURCED_FROM},
            ):
                quote = normalize_quote(row['quote'] or '')
                if quote and any(quote in text for text in texts[row['evidence']]):
                    cited.add(row['source'])
                    if not row['citation']:
                        cited.add(row['target'])
        return cited, excerpts

    def _read_batches(self, statement, params):
        offset = 0
        while True:
            rows = self.graph.query(statement + ' SKIP $offset LIMIT $limit',
                                    {**params, 'offset': offset, 'limit': READ_BATCH})
            yield from rows
            if len(rows) < READ_BATCH:
                return
            offset += len(rows)

    def _read_context_nodes(self, selection, offset, limit):
        seed = 'true' if selection['selection'] == 'overview' else 'n.id IN $seed_ids'
        rows = self.graph.query(
            f'MATCH (n:FdeNode) WHERE {self._context_member("n", selection)} '
            f'RETURN {metadata_projection("n")} AS node, {seed} AS seed '
            'ORDER BY n.id SKIP $offset LIMIT $limit',
            {**selection, 'offset': offset, 'limit': limit},
        )
        return [(metadata(row['node']), row['seed']) for row in rows]

    def _read_context_relationships(self, selection, offset, limit):
        rows = self.graph.query(
            f'MATCH (a:FdeNode)-[r]->(b:FdeNode) WHERE {self._context_edge(selection)} '
            'RETURN elementId(r) AS id, a.id AS source, b.id AS target, '
            'type(r) AS type, properties(r) AS properties '
            'ORDER BY elementId(r) SKIP $offset LIMIT $limit',
            {**selection, 'offset': offset, 'limit': limit},
        )
        return [dict(row) for row in rows]

    def _read_context_sources(self, selection, offset, limit, chars):
        selected = 'true' if selection['selection'] == 'overview' else 'n.id IN $source_ids'
        ids = [row['id'] for row in self.graph.query(
            f'MATCH (n:FdeNode:source) WHERE {selected} '
            'RETURN n.id AS id ORDER BY n.id SKIP $offset LIMIT $limit',
            {**selection, 'offset': offset, 'limit': limit},
        )]
        if not ids:
            return []
        quotes = {row['id']: row['quote'] for row in self.graph.query(
            f'MATCH (a:FdeNode)-[r]->(b:FdeNode) WHERE {self._context_edge(selection)} '
            'WITH CASE WHEN type(r) = $citation THEN b.id ELSE r.source_id END AS id, r.quote AS quote '
            'WHERE id IN $page_ids RETURN id, min(quote) AS quote',
            {**selection, 'citation': RELATIONS.SOURCED_FROM, 'page_ids': ids},
        )}
        starts = selection.get('excerpts') or {}
        seed = ('true' if selection['selection'] == 'overview' else
                'n.id IN $ids' if selection['selection'] == 'nodes' else
                f'({self._lexical("n")} OR hit IS NOT NULL)')
        rows = self.graph.query(
            'UNWIND $sources AS selected MATCH (n:FdeNode:source {id: selected.id}) '
            'WITH n, selected.quote AS quote, selected.start AS hit '
            # A literal match is exact, a similar passage is a candidate, the first quote is the fallback.
            'WITH n, hit, CASE WHEN $query IS NOT NULL AND toLower(n.body) CONTAINS $query '
            'THEN $query WHEN hit IS NULL AND quote IS NOT NULL AND toLower(n.body) CONTAINS toLower(quote) '
            "THEN toLower(quote) ELSE '' END AS needle "
            "WITH n, hit, CASE WHEN needle <> '' THEN size(split(toLower(n.body), needle)[0]) - 160 "
            'ELSE coalesce(hit, 0) END AS position '
            'WITH n, hit, CASE WHEN size(n.body) <= $chars OR position < 0 THEN 0 ELSE position END AS start '
            f'RETURN {metadata_projection("n")} AS node, '
            'substring(n.body, start, $chars) AS body, start AS offset, '
            f'size(n.body) AS length, {seed} AS seed ORDER BY n.id',
            {**selection, 'sources': [{'id': identity, 'quote': quotes.get(identity),
                                       'start': starts.get(identity)} for identity in ids],
             'chars': chars},
        )
        return [(self._source_record(row), row['seed']) for row in rows]

    def _read_sources(self, ids, offset, chars):
        rows = self.graph.query(
            'UNWIND range(0, size($ids) - 1) AS position '
            'MATCH (n:FdeNode:source) WHERE n.id = $ids[position] '
            'WITH n, position, CASE WHEN position = 0 THEN $offset ELSE 0 END AS start '
            f'RETURN {metadata_projection("n")} AS node, '
            'substring(n.body, start, $chars) AS body, start AS offset, size(n.body) AS length '
            'ORDER BY position LIMIT $limit',
            {'ids': ids, 'offset': offset, 'chars': chars, 'limit': len(ids)},
        )
        if len(rows) != len(ids):
            raise ValueError('Source must exist in this store')
        return [self._source_record(row) for row in rows]

    @staticmethod
    def _source_record(row):
        return {**metadata(row['node']), 'body': row['body'], 'offset': row['offset'],
                'length': row['length'],
                'complete': row['offset'] == 0 and len(row['body']) == row['length']}

    @staticmethod
    def _alias_match(variable, param):
        return (
            f'CASE WHEN {variable}.aliases IS :: STRING '
            f'THEN toLower({variable}.aliases) CONTAINS {param} '
            f'ELSE any(alias IN coalesce({variable}.aliases, []) WHERE toLower(alias) CONTAINS {param}) END'
        )

    @classmethod
    def _lexical(cls, variable):
        return (
            f'(toLower({variable}.name) CONTAINS $query '
            f'OR {cls._alias_match(variable, "$query")} '
            f'OR toLower({variable}.body) CONTAINS $query)'
        )

    @staticmethod
    def _context_member(variable, selection):
        if selection['selection'] == 'overview':
            return f'NOT "source" IN labels({variable})'
        return f'{variable}.id IN $node_ids'

    @classmethod
    def _context_edge(cls, selection):
        return (
            f'({cls._context_member("a", selection)} AND '
            f'((type(r) = "SOURCED_FROM" AND "source" IN labels(b)) OR '
            f'(type(r) <> "SOURCED_FROM" AND {cls._context_member("b", selection)})))'
        )
