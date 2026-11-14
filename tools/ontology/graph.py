from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import relate

from .enums import RELATIONS, TYPES
from .nodes import NODE_CLASSES, Node, ProblemNode, SourceNode, ValueNode
from .relations import RELATION_ENDPOINTS


def node_from_record(record) -> Node:
    labels = [label for label in record.labels if label != 'FdeNode']
    if len(labels) != 1:
        raise ValueError('Nodes must have exactly one ontology type')
    node_class = NODE_CLASSES[TYPES(labels[0])]
    node = node_class.__new__(node_class)
    node.properties = dict(record.properties)
    return node


class Graph:
    def __init__(self, database: str | Path = ':memory:', *, read_only: bool = False):
        self._conn = relate.connect(str(database), read_only=read_only)
        self._read_only = read_only
        try:
            if not read_only:
                self.query(
                    'CREATE CONSTRAINT fde_node_id IF NOT EXISTS '
                    'FOR (n:FdeNode) REQUIRE n.id IS NODE KEY'
                )
        except Exception:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self._conn.close()

    def query(self, statement: str, params: dict[str, Any] | None = None) -> list:
        """Execute native Cypher eagerly; raw writes bypass application validation."""
        return list(self._conn.execute(statement, params or {}))

    @contextmanager
    def _transaction(self):
        if self._read_only:
            raise relate.OperationalError('Graph is read-only')
        self._conn.autocommit = False
        try:
            yield
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        finally:
            self._conn.autocommit = True

    def _get(self, node):
        rows = self.query('MATCH (n:FdeNode {id: $id}) RETURN n', {'id': node})
        if not rows:
            raise ValueError('Node must exist in this store')
        return node_from_record(rows[0]['n'])

    def _evidence(self, source, quote):
        node = self._get(source)
        if not isinstance(node, SourceNode):
            raise ValueError('Evidence needs an existing source and a quote found in its body')
        node.validate_evidence(quote)
        return node

    def _create(self, node):
        self.query('CREATE (n:FdeNode:$($type)) SET n = $properties',
                   {'type': node.type, 'properties': node.properties})

    def _citation(self, node, source, quote):
        self.query(
            'MATCH (n:FdeNode {id: $node}), (s:source {id: $source}) '
            'MERGE (n)-[:SOURCED_FROM {quote: $quote}]->(s)',
            {'node': node, 'source': source, 'quote': quote},
        )

    def add_node(self, name: str, type: TYPES, meta: dict[str, Any], *,
                 source: str | None = None, quote: str | None = None) -> Node:
        node = NODE_CLASSES[TYPES(type)](name, meta, source=source, quote=quote)
        if node.type == TYPES.VALUE:
            raise ValueError('Create value components with add_value')
        with self._transaction():
            if source is not None:
                self._evidence(source, quote)
            self._create(node)
            if source is not None:
                self._citation(node.id, source, quote)
        return node

    def _value_slot(self, problem, kind, value=None):
        ProblemNode.validate_value_owner(self._get(problem))
        rows = self.query(
            'MATCH (p:problem {id: $problem})-[:HAS_VALUE]->(v) '
            'WHERE v.kind = $kind AND ($value IS NULL OR v.id <> $value) RETURN v.id AS id',
            {'problem': problem, 'kind': kind, 'value': value},
        )
        ProblemNode.validate_value_attachment(duplicate=bool(rows))
        other_owners = value is not None and self.query(
            'MATCH (p)-[:HAS_VALUE]->(v:value {id: $value}) '
            'WHERE p.id <> $problem RETURN p.id AS id',
            {'value': value, 'problem': problem},
        )
        ProblemNode.validate_value_attachment(other_owner=bool(other_owners))

    def add_value(self, problem: str, kind: str, meta: dict[str, Any], *,
                  source: str, quote: str) -> ValueNode:
        if 'kind' in meta:
            raise ValueError('Pass the component kind only as the kind argument')
        node = ValueNode(kind, {**meta, 'kind': kind}, source=source, quote=quote)
        with self._transaction():
            self._value_slot(problem, kind)
            self._evidence(source, quote)
            self._create(node)
            self._citation(node.id, source, quote)
            self.query(
                'MATCH (p:problem {id: $problem}), (v:value {id: $value}) '
                'CREATE (p)-[:HAS_VALUE]->(v)',
                {'problem': problem, 'value': node.id},
            )
        return node

    @staticmethod
    def _endpoints(source, target, relation):
        starts, ends = RELATION_ENDPOINTS[relation]
        if source.type not in starts or target.type not in ends:
            raise ValueError(f'Invalid endpoints for {relation}: {source.type} -> {target.type}')

    def link_node(self, source: str, target: str, relation: RELATIONS, *,
                  quote: str | None = None, source_id: str | None = None,
                  first_hand: bool = False) -> Node:
        relation = RELATIONS(relation)
        if not isinstance(first_hand, bool):
            raise ValueError('first_hand must be a boolean')
        with self._transaction():
            node, destination = self._get(source), self._get(target)
            self._endpoints(node, destination, relation)
            if relation == RELATIONS.SOURCED_FROM:
                if source_id is not None or first_hand:
                    raise ValueError('Citation evidence is its target; first_hand belongs to domain links')
                self._evidence(target, quote)
                self._citation(source, target, quote)
            elif relation == RELATIONS.HAS_VALUE:
                if source_id is not None or quote is not None or first_hand:
                    raise ValueError('HAS_VALUE is structural; cite the value itself')
                self._value_slot(source, destination.properties['kind'], target)
                self.query(
                    'MATCH (p:problem {id: $source}), (v:value {id: $target}) '
                    'MERGE (p)-[:HAS_VALUE]->(v)', {'source': source, 'target': target},
                )
            else:
                self._evidence(source_id, quote)
                self.query(
                    'MATCH (n:FdeNode {id: $source}), (t:FdeNode {id: $target}) '
                    'MERGE (n)-[r:$($relation) {source_id: $source_id, quote: $quote}]->(t) '
                    'SET r.first_hand = $first_hand',
                    {'source': source, 'target': target, 'relation': relation,
                     'source_id': source_id, 'quote': quote, 'first_hand': first_hand},
                )
        return node

    def find_nodes(self, *, name: str | None = None, type: TYPES | None = None,
                   relation: RELATIONS | None = None, related_to: str | None = None) -> list[Node]:
        if type is not None:
            type = TYPES(type)
        if relation is not None:
            relation = RELATIONS(relation)
            if not related_to:
                raise ValueError('relation needs related_to')
        rows = self.query(
            'MATCH (n:FdeNode) '
            'WHERE ($name IS NULL OR n.name = $name) '
            'AND ($type IS NULL OR $type IN labels(n)) '
            'AND ($related_to IS NULL OR EXISTS { '
            'MATCH path = (n)-[*1..]->(t {id: $related_to}) '
            'WHERE $relation IS NULL OR all(r IN relationships(path) WHERE type(r) = $relation) '
            '}) RETURN n ORDER BY n.name, n.id',
            {'name': name, 'type': type, 'related_to': related_to, 'relation': relation},
        )
        return [node_from_record(row['n']) for row in rows]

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
        rows = self.query(
            'MATCH (n:FdeNode {id: $id}) '
            f'RETURN {self._summary_projection("n")} AS node LIMIT 1',
            {'id': node},
        )
        if not rows:
            raise ValueError('Node must exist in this store')
        return self._summary(rows[0]['node'])

    def search_nodes(self, *, name: str | None = None, type: TYPES | None = None,
                     limit: int = 50, offset: int = 0) -> dict:
        """Page case-insensitive name/alias substring matches, without source bodies."""
        self._page(limit, offset)
        if name is not None and not isinstance(name, str):
            raise ValueError('name must be a string or null')
        if type is not None:
            type = TYPES(type)
        rows = self.query(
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
        rows = self.query(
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
        row = self.query(
            'MATCH (n:FdeNode:source {id: $id}) '
            'RETURN substring(n.body, $offset, $limit) AS body, size(n.body) AS length LIMIT 1',
            {'id': node, 'offset': offset, 'limit': limit},
        )[0]
        return {'node': summary, 'body': row['body'], 'offset': offset,
                'next_offset': offset + limit if offset + limit < row['length'] else None}

    def _confirm(self, node):
        if not node.is_confirmed(node.properties):
            return
        rows = self.query(
            'MATCH (n:value {id: $id})-[r:SOURCED_FROM]->(s:source) '
            'RETURN properties(s) AS source, r.quote AS quote',
            {'id': node.id},
        )
        node.validate_confirmation((row['source'], row['quote']) for row in rows)

    def _source_update(self, current, updated):
        if not current.content_changed(updated.properties):
            return
        cited = self.query(
            'MATCH (n)-[:SOURCED_FROM]->(s:source {id: $id}) RETURN n.id AS id LIMIT 1',
            {'id': current.id},
        ) or self.query(
            'MATCH ()-[r]->() WHERE r.source_id = $id RETURN r LIMIT 1', {'id': current.id},
        )
        current.validate_content_change(updated.properties, cited=bool(cited))

    def _value_update(self, node):
        owners = self.query(
            'MATCH (p)-[:HAS_VALUE]->(v:value {id: $id}) RETURN p.id AS id', {'id': node.id},
        )
        node.validate_owners(owners)
        self._value_slot(owners[0]['id'], node.properties['kind'], node.id)
        self._confirm(node)

    def update_node(self, node: str, changes: dict[str, Any]) -> Node:
        Node.validate_changes(changes)
        with self._transaction():
            current = self._get(node)
            updated = current.updated(changes)
            if isinstance(current, SourceNode):
                self._source_update(current, updated)
            if updated.type != current.type:
                for row in self.query(
                    'MATCH (a)-[r]->(b) WHERE a.id = $id OR b.id = $id '
                    'RETURN a, b, type(r) AS relation', {'id': node},
                ):
                    a, b = node_from_record(row['a']), node_from_record(row['b'])
                    self._endpoints(updated if a.id == node else a,
                                    updated if b.id == node else b, RELATIONS(row['relation']))
            if isinstance(updated, ValueNode):
                self._value_update(updated)
            rows = self.query(
                'MATCH (n:FdeNode {id: $id}) REMOVE n:$($old_type) '
                'SET n:$($type) SET n = $properties RETURN n',
                {'id': node, 'old_type': current.type, 'type': updated.type, 'properties': updated.properties},
            )
            result = node_from_record(rows[0]['n'])
        return result
