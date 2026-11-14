from uuid import UUID

from ..enums import RELATIONS, TYPES
from .graph import Graph


class GraphReader:
    def __init__(self, graph: Graph):
        self.graph = graph

    def search_nodes(self, *, name: str | None = None, type: TYPES | None = None,
                     limit: int = 50, offset: int = 0) -> dict:
        """Page case-insensitive name/alias substring matches, without source bodies."""
        self._page(limit, offset)
        if name is not None and not isinstance(name, str):
            raise ValueError('name must be a string or null')
        if type is not None:
            type = TYPES(type)
        rows = self.graph.query(
            'MATCH (n:FdeNode) '
            'WHERE ($name IS NULL OR toLower(n.name) CONTAINS $name '
            'OR any(alias IN coalesce(n.aliases, []) WHERE toLower(alias) CONTAINS $name)) '
            'AND ($type IS NULL OR $type IN labels(n)) '
            f'RETURN {self._summary_projection("n")} AS node '
            'ORDER BY toLower(n.name), n.id SKIP $offset LIMIT $limit',
            {'name': name.lower() if name is not None else None, 'type': type,
             'offset': offset, 'limit': limit + 1},
        )
        return {'nodes': [self._summary(row['node']) for row in rows[:limit]],
                'next_offset': offset + limit if len(rows) > limit else None}

    def get_node(self, node: str, *, limit: int = 50, offset: int = 0) -> dict:
        """Page incident edges; endpoints and evidence carry metadata, never source bodies."""
        self._page(limit, offset)
        node = self._node_id(node)
        summary = self._node_summary(node)
        rows = self.graph.query(
            'MATCH (n:FdeNode {id: $id})-[r]-(other:FdeNode) '
            f'RETURN DISTINCT r, id(n) AS local_id, other.id AS other_id, '
            f'{self._summary_projection("other")} AS other '
            'ORDER BY type(r), other_id, r.source_id, r.quote, elementId(r) '
            'SKIP $offset LIMIT $limit',
            {'id': node, 'offset': offset, 'limit': limit + 1},
        )
        relationships, sources = [], {}
        for row in rows[:limit]:
            relation = row['r']
            other = self._summary(row['other'])
            outgoing = relation.start_node == row['local_id']
            start, end = (summary, other) if outgoing else (other, summary)
            properties = dict(relation.properties)
            evidence = None
            if relation.type == RELATIONS.SOURCED_FROM:
                evidence = {'source': end, 'quote': properties.get('quote')}
            elif properties.get('source_id') is not None:
                source = properties['source_id']
                if source not in sources:
                    sources[source] = self._node_summary(source)
                evidence = {'source': sources[source], 'quote': properties.get('quote')}
            relationships.append({
                'type': relation.type, 'direction': 'outgoing' if outgoing else 'incoming',
                'source': start, 'target': end, 'properties': properties, 'evidence': evidence,
            })
        return {'node': summary, 'relationships': relationships,
                'next_offset': offset + limit if len(rows) > limit else None}

    def get_source(self, node: str, *, offset: int = 0, limit: int = 4000) -> dict:
        """Read a source body by Unicode character range (at most 16000 characters)."""
        self._page(limit, offset, 16000)
        node = self._node_id(node)
        summary = self._node_summary(node)
        if summary['type'] != TYPES.SOURCE:
            raise ValueError('Node must be a source')
        row = self.graph.query(
            'MATCH (n:FdeNode:source {id: $id}) '
            'RETURN substring(n.body, $offset, $limit) AS body, size(n.body) AS length LIMIT 1',
            {'id': node, 'offset': offset, 'limit': limit},
        )[0]
        return {'node': summary, 'body': row['body'], 'offset': offset,
                'next_offset': offset + limit if offset + limit < row['length'] else None}

    @staticmethod
    def _page(limit, offset, maximum=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= maximum:
            raise ValueError(f'limit must be an integer between 1 and {maximum}')
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError('offset must be a nonnegative integer')

    @staticmethod
    def _node_id(node):
        if not isinstance(node, str):
            raise ValueError('node must be a UUID string')
        try:
            return str(UUID(node))
        except ValueError:
            raise ValueError('node must be a UUID string') from None

    @staticmethod
    def _summary_projection(variable):
        # Project metadata in Cypher so even a single large source stays out of the response.
        return (
            f'{{labels: labels({variable}), properties: '
            f"{{key IN [key IN keys({variable}) WHERE key <> 'body'] | key: {variable}[key]}}}}"
        )

    @staticmethod
    def _summary(record):
        labels = [label for label in record['labels'] if label != 'FdeNode']
        if len(labels) != 1:
            raise ValueError('Nodes must have exactly one ontology type')
        properties = record['properties']
        return {'id': properties['id'], 'type': TYPES(labels[0]).value,
                'name': properties['name'], 'properties': properties}

    def _node_summary(self, node):
        rows = self.graph.query(
            'MATCH (n:FdeNode {id: $id}) '
            f'RETURN {self._summary_projection("n")} AS node LIMIT 1',
            {'id': node},
        )
        if not rows:
            raise ValueError('Node must exist in this store')
        return self._summary(rows[0]['node'])

