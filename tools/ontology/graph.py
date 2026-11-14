from contextlib import contextmanager
from pathlib import Path
from typing import Any

import relate

from .enums import RELATIONS, TYPES
from .node import GraphNode, RELATION_ENDPOINTS, RESERVED, SOURCE_CONTENT, quote_found, validate_properties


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
        return GraphNode.from_record(rows[0]['n'])

    def _evidence(self, source, quote):
        node = self._get(source)
        if node.type != TYPES.SOURCE or not quote_found(node.properties.get('body'), quote):
            raise ValueError('Evidence needs an existing source and a quote found in its body')
        errors = validate_properties(node.type, node.properties)
        if errors:
            raise ValueError('; '.join(errors))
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
                 source: str | None = None, quote: str | None = None) -> GraphNode:
        node = GraphNode(name, type, meta, source=source, quote=quote)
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
        if self._get(problem).type != TYPES.PROBLEM:
            raise ValueError('Value owner must be a problem')
        rows = self.query(
            'MATCH (p:problem {id: $problem})-[:HAS_VALUE]->(v) '
            'WHERE v.kind = $kind AND ($value IS NULL OR v.id <> $value) RETURN v.id AS id',
            {'problem': problem, 'kind': kind, 'value': value},
        )
        if rows:
            raise ValueError('Problem already has this value component')
        if value is not None and self.query(
            'MATCH (p)-[:HAS_VALUE]->(v:value {id: $value}) '
            'WHERE p.id <> $problem RETURN p.id AS id',
            {'value': value, 'problem': problem},
        ):
            raise ValueError('A value component belongs to exactly one problem')

    def add_value(self, problem: str, kind: str, meta: dict[str, Any], *,
                  source: str, quote: str) -> GraphNode:
        if 'kind' in meta:
            raise ValueError('Pass the component kind only as the kind argument')
        node = GraphNode(kind, TYPES.VALUE, {**meta, 'kind': kind}, source=source, quote=quote)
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
                  first_hand: bool = False) -> GraphNode:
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
                   relation: RELATIONS | None = None, related_to: str | None = None) -> list[GraphNode]:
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
        return [GraphNode.from_record(row['n']) for row in rows]

    def _confirm(self, node, properties):
        if properties.get('verdict') != 'confirmed':
            return
        rows = self.query(
            'MATCH (n:value {id: $id})-[r:SOURCED_FROM]->(s:source {id: $source}) '
            'WHERE s.kind = $basis AND r.quote = $quote RETURN s, r.quote AS quote',
            {'id': node, 'basis': properties['basis'], 'source': properties['verification_source'],
             'quote': properties['verification_quote']},
        )
        if not any(quote_found(row['s'].properties.get('body'), row['quote'])
                   and not validate_properties(TYPES.SOURCE, row['s'].properties) for row in rows):
            raise ValueError('Confirmation needs its verification citation with matching document/data basis')

    def update_node(self, node: str, changes: dict[str, Any]) -> GraphNode:
        if (RESERVED - {'name', 'type'}).intersection(changes):
            raise ValueError('Cannot update immutable identity or reserved evidence fields')
        with self._transaction():
            current = self._get(node)
            if current.type == TYPES.VALUE and changes.get('author', current.properties['author']) != current.properties['author']:
                raise ValueError('Value author is immutable')
            type = TYPES(changes.get('type', current.type))
            if type != current.type and {type, current.type}.intersection({TYPES.SOURCE, TYPES.VALUE}):
                raise ValueError('Cannot convert source or value types')
            properties = {**current.properties, **{k: v for k, v in changes.items() if k != 'type'}}
            properties = {k: v for k, v in properties.items() if v is not None}
            errors = validate_properties(type, properties)
            if errors:
                raise ValueError('; '.join(errors))
            if current.type == TYPES.SOURCE and any(
                properties.get(key) != current.properties.get(key) for key in SOURCE_CONTENT
            ):
                cited = self.query(
                    'MATCH (n)-[:SOURCED_FROM]->(s:source {id: $id}) RETURN n.id AS id LIMIT 1',
                    {'id': node},
                ) or self.query(
                    'MATCH ()-[r]->() WHERE r.source_id = $id RETURN r LIMIT 1', {'id': node},
                )
                if cited:
                    raise ValueError('Cited source content and provenance are immutable')
            if type != current.type:
                for row in self.query(
                    'MATCH (a)-[r]->(b) WHERE a.id = $id OR b.id = $id '
                    'RETURN a, b, type(r) AS relation', {'id': node},
                ):
                    a, b = GraphNode.from_record(row['a']), GraphNode.from_record(row['b'])
                    if a.id == node:
                        a.type = type
                    if b.id == node:
                        b.type = type
                    self._endpoints(a, b, RELATIONS(row['relation']))
            if type == TYPES.VALUE:
                owners = self.query(
                    'MATCH (p)-[:HAS_VALUE]->(v:value {id: $id}) RETURN p.id AS id', {'id': node},
                )
                if len(owners) != 1:
                    raise ValueError('A value component must have exactly one owner')
                self._value_slot(owners[0]['id'], properties['kind'], node)
                self._confirm(node, properties)
            rows = self.query(
                'MATCH (n:FdeNode {id: $id}) REMOVE n:$($old_type) '
                'SET n:$($type) SET n = $properties RETURN n',
                {'id': node, 'old_type': current.type, 'type': type, 'properties': properties},
            )
            result = GraphNode.from_record(rows[0]['n'])
        return result
