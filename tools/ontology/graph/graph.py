"""Own a Relate connection and persist ontology changes atomically."""

import hashlib
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import relate

from ..enums import RELATIONS, TYPES
from ..nodes import NODE_CLASSES, Node, ProblemNode, SourceNode, ValueNode
from ..nodes.base import REVIEW
from ..nodes.evidence import CitationRelation, validate_evidence
from ..nodes.valuation import ValueOwnershipRelation
from ..relations import (
    RELATION_POLICIES,
    ScStructuralRelation,
    validate_categories,
    validate_endpoints,
    validate_first_hand,
)
from .records import metadata, metadata_projection, node_from_record

READ_BATCH = 100
ONTOLOGY = (Path(__file__).parents[1] / 'ontology.yaml').read_text(encoding='utf-8')
_CANONICAL_ONTOLOGY: str | None = None

# The db.ontology.* procedures are a Relate preview, read when a store opens.
os.environ.setdefault('RELATE_PREVIEW', 'ontology')


def canonical_ontology() -> str:
    """Return Relate's canonical YAML serialization of ONTOLOGY (computed once per process)."""
    global _CANONICAL_ONTOLOGY
    if _CANONICAL_ONTOLOGY is None:
        conn = relate.connect(':memory:')
        try:
            conn.execute('CALL db.ontology.set($ontology)', {'ontology': ONTOLOGY}).consume()
            rows = list(conn.execute("CALL db.ontology.get('yaml')"))
            _CANONICAL_ONTOLOGY = rows[0]['ontology'] if rows else ONTOLOGY
        finally:
            conn.close()
    return _CANONICAL_ONTOLOGY


class Graph:
    """Own connection lifetime, stored-node reads, and atomic validated writes."""

    def __init__(self, database: str | Path = ':memory:', *, read_only: bool = False):
        self._conn = relate.connect(str(database), read_only=read_only)
        self._read_only = read_only
        self._depth = 0
        try:
            if not read_only:
                if self.ontology() != canonical_ontology():
                    self.query('CALL db.ontology.set($ontology)', {'ontology': ONTOLOGY})
                    if str(database) != ':memory:':
                        # Relate 1.0.1 and 1.1.0: the WAL record db.ontology.set writes cannot be
                        # replayed ("WAL commit timestamp N must advance past N"), so readers beside
                        # this writer fail and a crash leaves the store unopenable. Closing
                        # checkpoints it away. Drop the reopen once Relate fixes the record.
                        self._conn.close()
                        self._conn = relate.connect(str(database))
                self.query(
                    'CREATE CONSTRAINT fde_node_id IF NOT EXISTS '
                    'FOR (n:FdeNode) REQUIRE n.id IS NODE KEY'
                )
                self.query(
                    'CREATE CONSTRAINT sc_datasource_name IF NOT EXISTS '
                    'FOR (n:DataSource) REQUIRE n.name IS NODE KEY'
                )
                # Entity names may repeat (two people called Ada); tools.ontology.sc checks SC names.
                self.query('DROP CONSTRAINT sc_entity_name IF EXISTS')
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

    def ontology(self, format: str = 'yaml') -> str | None:
        """The Ontology Graph Spec document stored with this graph; None before a writer stored one."""
        return self.query('CALL db.ontology.get($format)', {'format': format})[0]['ontology']

    def read_nodes(self, ids: list[str]) -> list[dict]:
        """Read validated UUID metadata without loading source bodies."""
        ids = self._read_ids(ids)
        rows = self.query(
            'MATCH (n:FdeNode) WHERE n.id IN $ids '
            f'RETURN {metadata_projection("n")} AS node LIMIT $limit',
            {'ids': ids, 'limit': len(ids)},
        )
        records = {row['node']['properties']['id']: metadata(row['node']) for row in rows}
        if any(node not in records for node in ids):
            raise ValueError('Node must exist in this store')
        return [records[node] for node in ids]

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

    def verification_citations(self, value_properties):
        """Read the selected verification citation, retaining source and edge review."""
        if not ValueNode.is_confirmed(value_properties):
            return []
        return self.query(
            'MATCH (v:value {id: $id})-[r:SOURCED_FROM]->(s:source) '
            'WHERE s.kind = $basis AND s.id = $source AND r.quote = $quote '
            'RETURN properties(s) AS source, r.quote AS quote, r.review AS review',
            {'id': value_properties['id'], 'basis': value_properties['basis'],
             'source': value_properties['verification_source'], 'quote': value_properties['verification_quote']},
        )

    def add_node(self, name: str, type: TYPES, meta: dict[str, Any], *,
                 source: str | None = None, quote: str | None = None) -> Node:
        node = NODE_CLASSES[TYPES(type)].create(name, meta, source=source, quote=quote)
        with self._transaction():
            if source is not None:
                self._evidence(source, quote)
            self._create(node)
            if source is not None:
                self._citation(node.id, source, quote)
        return node

    def add_value(self, problem: str, kind: str, meta: dict[str, Any], *,
                  source: str, quote: str) -> ValueNode:
        with self._transaction():
            owner = self._get(problem)
            node = ValueNode.create(kind, meta, owner=owner, source=source, quote=quote)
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

    def link_node(self, source: str, target: str, relation: RELATIONS, *,
                  quote: str | None = None, source_id: str | None = None,
                  first_hand: bool = False, review: str | None = None) -> Node:
        """`review` marks a newly created cited link, e.g. 'proposed' until review_link decides it."""
        relation = RELATIONS(relation)
        self._link_review(review)
        policy = RELATION_POLICIES[relation]
        validate_first_hand(first_hand)
        with self._transaction():
            node, destination = self._get(source), self._get(target)
            validate_endpoints(node, destination, relation)
            validate_categories(node, destination, relation)
            evidence_id = policy.evidence_id(target, source_id, quote, first_hand)
            if policy is ValueOwnershipRelation:
                self._value_slot(source, destination.properties['kind'], target)
                self.query(
                    'MATCH (p:problem {id: $source}), (v:value {id: $target}) '
                    'MERGE (p)-[:HAS_VALUE]->(v)', {'source': source, 'target': target},
                )
            elif policy is ScStructuralRelation and evidence_id is None:
                self.query(
                    'MATCH (n:FdeNode {id: $source}), (t:FdeNode {id: $target}) '
                    'MERGE (n)-[:$($relation)]->(t)',
                    {'source': source, 'target': target, 'relation': relation},
                )
            else:
                self._evidence(evidence_id, quote)
                if policy is CitationRelation:
                    self._citation(source, target, quote, review)
                else:
                    self.query(
                        'MATCH (n:FdeNode {id: $source}), (t:FdeNode {id: $target}) '
                        'MERGE (n)-[r:$($relation) {source_id: $source_id, quote: $quote}]->(t) '
                        'ON CREATE SET r.review = $review SET r.first_hand = $first_hand',
                        {'source': source, 'target': target, 'relation': relation, 'review': review,
                         'source_id': source_id, 'quote': quote, 'first_hand': first_hand},
                    )
        return node

    def review_link(self, source: str, target: str, relation: RELATIONS, review: str, *,
                    quote: str, source_id: str | None = None, note: str | None = None) -> None:
        """Record the FDE's decision on one cited link, selected by its endpoints and evidence."""
        relation = RELATIONS(relation)
        if review is None:
            raise ValueError('Link review must be proposed, approved or rejected')
        self._link_review(review)
        with self._transaction():
            rows = self.query(
                'MATCH (n:FdeNode {id: $source})-[r]->(t:FdeNode {id: $target}) '
                'WHERE type(r) = $relation AND r.quote = $quote '
                'AND ($source_id IS NULL OR r.source_id = $source_id) '
                'SET r.review = $review, r.note = coalesce($note, r.note) RETURN 1 AS found',
                {'source': source, 'target': target, 'relation': relation, 'quote': quote,
                 'source_id': source_id, 'review': review, 'note': note},
            )
            if not rows:
                raise ValueError('Link must exist in this store')

    def update_node(self, node: str, changes: dict[str, Any]) -> Node:
        with self._transaction():
            current = self._get(node)
            updated = current.updated(changes)
            if isinstance(current, SourceNode):
                self._source_update(current, updated)
            if (updated.type, updated.properties.get('category')) != (current.type, current.properties.get('category')):
                for row in self.query(
                    'MATCH (a)-[r]->(b) WHERE a.id = $id OR b.id = $id '
                    'RETURN a, b, type(r) AS relation', {'id': node},
                ):
                    a, b = node_from_record(row['a']), node_from_record(row['b'])
                    ends = (updated if a.id == node else a, updated if b.id == node else b)
                    validate_endpoints(*ends, RELATIONS(row['relation']))
                    validate_categories(*ends, RELATIONS(row['relation']))
            if isinstance(updated, ValueNode):
                self._value_update(updated)
            rows = self.query(
                'MATCH (n:FdeNode {id: $id}) REMOVE n:$($old_type) '
                'SET n:$($type) SET n = $properties RETURN n',
                {'id': node, 'old_type': current.type, 'type': updated.type, 'properties': updated.properties},
            )
            result = node_from_record(rows[0]['n'])
        return result


    def state(self, nodes: list[str]) -> tuple[dict, dict]:
        """Everything stored about these nodes and their links, to compare or to bring back with restore().

        Nodes: id -> type and properties, with the body of a source as a digest. Links: (source, target, relation,
        source_id, quote) -> properties.
        """
        found = {}
        for row in self.query('MATCH (n:FdeNode) WHERE n.id IN $ids RETURN n', {'ids': nodes}):
            node = node_from_record(row['n'])
            body = node.properties.get('body')
            found[node.id] = {**node.properties, 'type': str(node.type),
                              **({'body': hashlib.sha256(body.encode()).hexdigest()} if isinstance(body, str) else {})}
        links = {}
        for row in self.query('MATCH (a:FdeNode)-[r]->(b:FdeNode) WHERE a.id IN $ids OR b.id IN $ids '
                              'RETURN a.id AS source, b.id AS target, type(r) AS relation, properties(r) AS properties', {'ids': nodes}):
            properties = dict(row['properties'])
            links[(row['source'], row['target'], row['relation'], properties.get('source_id'), properties.get('quote'))] = properties
        return found, links

    def restore(self, nodes: dict[str, dict], links: list[tuple[tuple, dict]]) -> None:
        """Give back earlier properties (None removes one). Only for values that state() read from this store."""
        with self._transaction():
            for node, changes in nodes.items():
                if 'body' in changes:
                    raise ValueError('The body of a source is not restored')
                current = self._get(node)
                new_type = TYPES(changes.get('type', current.type))
                self.query('MATCH (n:FdeNode {id: $id}) REMOVE n:$($old_type) SET n:$($type) SET n += $properties',
                           {'id': node, 'old_type': current.type, 'type': new_type,
                            'properties': {key: value for key, value in changes.items() if key != 'type'}})
            for (source, target, relation, source_id, quote), changes in links:
                rows = self.query('MATCH (a:FdeNode {id: $source})-[r]->(b:FdeNode {id: $target}) WHERE type(r) = $relation '
                                  "AND coalesce(r.source_id, '') = coalesce($source_id, '') AND coalesce(r.quote, '') = coalesce($quote, '') "
                                  'SET r += $properties RETURN 1 AS found',
                                  {'source': source, 'target': target, 'relation': relation, 'source_id': source_id,
                                   'quote': quote, 'properties': changes})
                if not rows:
                    raise ValueError('Link must exist in this store')
            for node in nodes:  # what was valid before may depend on something decided since
                restored = self._get(node)
                errors = restored.validate_properties(restored.properties)
                if errors:
                    raise ValueError('; '.join(errors))
                if isinstance(restored, ValueNode):
                    self._value_update(restored)

    @staticmethod
    def _link_review(review):
        if review is not None and review not in REVIEW:
            raise ValueError('Link review must be proposed, approved or rejected')

    @staticmethod
    def _read_ids(ids):
        if not isinstance(ids, list) or not 1 <= len(ids) <= READ_BATCH:
            raise ValueError(f'nodes must be a nonempty UUID list of at most {READ_BATCH} entries')
        result = []
        for node in ids:
            if not isinstance(node, str):
                raise ValueError('node must be a UUID string')
            try:
                node = str(UUID(node))
            except ValueError:
                raise ValueError('node must be a UUID string') from None
            if node not in result:
                result.append(node)
        return result

    @contextmanager
    def _transaction(self):
        """Commit on leaving the outermost block; a write inside another transaction joins it."""
        if self._read_only:
            raise relate.OperationalError('Graph is read-only')
        if self._depth:
            yield
            return
        self._conn.autocommit = False
        self._depth = 1
        try:
            yield
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        finally:
            self._depth = 0
            self._conn.autocommit = True

    def transaction(self):
        """Several writes as one: all of them are stored, or none."""
        return self._transaction()

    def _get(self, node):
        rows = self.query('MATCH (n:FdeNode {id: $id}) RETURN n', {'id': node})
        if not rows:
            raise ValueError('Node must exist in this store')
        return node_from_record(rows[0]['n'])

    def _evidence(self, source, quote):
        node = self._get(source)
        validate_evidence(node, quote)

    def _create(self, node):
        self.query('CREATE (n:FdeNode:$($type)) SET n = $properties',
                   {'type': node.type, 'properties': node.properties})

    def _citation(self, node, source, quote, review=None):
        self.query(
            'MATCH (n:FdeNode {id: $node}), (s:source {id: $source}) '
            'MERGE (n)-[r:SOURCED_FROM {quote: $quote}]->(s) ON CREATE SET r.review = $review',
            {'node': node, 'source': source, 'quote': quote, 'review': review},
        )

    def _value_slot(self, problem, kind, value=None):
        ProblemNode.validate_value_owner(self._get(problem))
        rows = self.query(
            'MATCH (p:problem {id: $problem})-[:HAS_VALUE]->(v) '
            'WHERE v.kind = $kind AND ($value IS NULL OR v.id <> $value) RETURN v.id AS id',
            {'problem': problem, 'kind': kind, 'value': value},
        )
        ProblemNode.validate_value_attachment(len(rows) + 1)
        other_owners = value is not None and self.query(
            'MATCH (p)-[:HAS_VALUE]->(v:value {id: $value}) '
            'WHERE p.id <> $problem RETURN p.id AS id',
            {'value': value, 'problem': problem},
        )
        ValueNode.validate_owners(len(other_owners) + 1 if other_owners else 1)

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
        node.validate_owners(len(owners))
        self._value_slot(owners[0]['id'], node.properties['kind'], node.id)
        node.validate_confirmation(
            (row['source'], row['quote']) for row in self.verification_citations(node.properties)
        )
