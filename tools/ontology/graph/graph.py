"""Persist ontology nodes and relationships atomically and load facts for domain rules."""

from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import relate

from ..enums import RELATIONS, TYPES
from ..nodes import NODE_CLASSES, Node, ProblemNode, SourceNode, ValueNode
from ..nodes.source import quote_found
from ..relations import (
    RELATION_POLICIES,
    CitationRelation,
    ValueOwnershipRelation,
    relation_errors,
    validate_endpoints,
    validate_evidence,
    validate_first_hand,
)

READ_BATCH = 100


def _node_type(labels):
    kinds = [label for label in labels if label != 'FdeNode']
    if len(kinds) != 1:
        raise ValueError('Nodes must have exactly one ontology type')
    return TYPES(kinds[0])


def _metadata_projection(variable):
    return (
        f'{{labels: labels({variable}), properties: '
        f"{{key IN [key IN keys({variable}) WHERE key <> 'body'] | key: {variable}[key]}}}}"
    )


def _metadata(record):
    properties = dict(record['properties'])
    return {'id': properties['id'], 'type': _node_type(record['labels']).value,
            'name': properties['name'], 'properties': properties}


def node_from_record(record) -> Node:
    """Restore a concrete node without creation defaults or revalidation."""
    node_class = NODE_CLASSES[_node_type(record.labels)]
    node = node_class.__new__(node_class)
    node.properties = dict(record.properties)
    return node


class Graph:
    """Own a Relate connection; domain objects decide validity, Graph coordinates writes."""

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

    def read_nodes(self, ids: list[str]) -> list[dict]:
        """Read validated UUID metadata without loading source bodies."""
        ids = self._read_ids(ids)
        rows = self.query(
            'MATCH (n:FdeNode) WHERE n.id IN $ids '
            f'RETURN {_metadata_projection("n")} AS node LIMIT $limit',
            {'ids': ids, 'limit': len(ids)},
        )
        records = {row['node']['properties']['id']: _metadata(row['node']) for row in rows}
        if any(node not in records for node in ids):
            raise ValueError('Node must exist in this store')
        return [records[node] for node in ids]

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
                  first_hand: bool = False) -> Node:
        relation = RELATIONS(relation)
        policy = RELATION_POLICIES[relation]
        validate_first_hand(first_hand)
        with self._transaction():
            node, destination = self._get(source), self._get(target)
            validate_endpoints(node, destination, relation)
            evidence_id = policy.evidence_id(target, source_id, quote, first_hand)
            if policy is ValueOwnershipRelation:
                self._value_slot(source, destination.properties['kind'], target)
                self.query(
                    'MATCH (p:problem {id: $source}), (v:value {id: $target}) '
                    'MERGE (p)-[:HAS_VALUE]->(v)', {'source': source, 'target': target},
                )
            else:
                self._evidence(evidence_id, quote)
                if policy is CitationRelation:
                    self._citation(source, target, quote)
                else:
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

    def update_node(self, node: str, changes: dict[str, Any]) -> Node:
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
                    validate_endpoints(updated if a.id == node else a,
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

    def validate(self):
        """Audit all stored records, including rejected and malformed raw writes."""
        errors, warnings = [], []
        sourced = set()
        citations = defaultdict(list)
        for row in self.query('''MATCH (n)-[r:SOURCED_FROM]->(s:source)
                RETURN n.id AS id, labels(n) AS labels, properties(s) AS source, r.quote AS quote'''):
            # Raw IDs may be unhashable; retain citations while reporting invalid identity.
            key = repr(row['id'])
            sourced.add(key)
            if TYPES.VALUE in row['labels']:
                citations[key].append((row['source'], row['quote']))
        for row in self.query('MATCH (n) RETURN labels(n) AS labels, properties(n) AS properties'):
            props, labels = row['properties'], row['labels']
            nid = props.get('id', '<missing id>')
            kinds = [label for label in labels if label != 'FdeNode']
            if 'FdeNode' not in labels:
                errors.append(f'{nid}: missing FdeNode identity label')
            if len(kinds) != 1 or kinds[0] not in TYPES:
                errors.append(f'{nid}: unknown or ambiguous node type {kinds!r}')
                continue
            node_class = NODE_CLASSES[TYPES(kinds[0])]
            errors.extend(f'{nid}: {error}' for error in node_class.validate_properties(props))
            facts = {'has_source': repr(nid) in sourced, 'citations': citations.get(repr(nid), ())}
            errors.extend(f'{nid}: {error}' for error in node_class.integrity_errors(props, facts))
        for row in self.query('MATCH (n) WITH n.id AS id, count(*) AS total WHERE total > 1 RETURN id, total'):
            errors.append(f'{row["id"]}: duplicate identity ({row["total"]} nodes)')
        for row in self.query('''MATCH (a)-[r]->(b)
                OPTIONAL MATCH (s:source) WHERE s.id = r.source_id
                RETURN a.id AS id, labels(a) AS start, labels(b) AS end,
                    type(r) AS relation, properties(r) AS properties, b.body AS body,
                    b.id AS target, s.id AS source, s.body AS source_body'''):
            errors.extend(f'{row["id"]}: {error}' for error in relation_errors(row))
        # Label-based scans also inspect ambiguous ontology types.
        for row in self.query('''MATCH (p:problem)-[:HAS_VALUE]->(v:value)
                WITH p.id AS id, v.kind AS kind, count(*) AS total RETURN id, kind, total'''):
            facts = {'components': [(row['kind'], row['total'])]}
            errors.extend(f'{row["id"]}: {error}' for error in ProblemNode.integrity_errors({}, facts))
        for row in self.query('''MATCH (v:value) OPTIONAL MATCH (p:problem)-[r:HAS_VALUE]->(v)
                WITH v.id AS id, count(r) AS total RETURN id, total'''):
            facts = {'owner_count': row['total']}
            errors.extend(f'{row["id"]}: {error}' for error in ValueNode.integrity_errors({}, facts))
        return errors, warnings

    def confirmation_valid(self, value_properties):
        """Check selected verification evidence, including rejected records."""
        return ValueNode.confirmation_valid(
            value_properties,
            ((row['source'], row['quote']) for row in self._confirmation_citations(value_properties)),
        )

    def confirmation_eligible(self, value_properties):
        """Require valid confirmation with no rejected value, citation, or source."""
        return ValueNode.confirmation_eligible(value_properties, self._confirmation_citations(value_properties))

    def stage_nodes(self):
        """Return active company and source records for engagement stage selection."""
        return self.query('''MATCH (n) WHERE ($company IN labels(n) OR $source IN labels(n))
            AND (n.review IS NULL OR n.review <> $rejected)
            RETURN properties(n) AS properties, labels(n) AS labels ORDER BY n.name, n.id''',
            {'company': TYPES.COMPANY, 'source': TYPES.SOURCE, 'rejected': 'rejected'})

    def discovery_facts(self):
        """Gather active cross-company facts without deciding what to investigate."""
        steps = self._active_query(
            f'MATCH (p:process) WHERE {self._active("p")} AND p.journey_step IS NOT NULL RETURN count(p) AS total',
        )[0]['total']
        touched = self._active_query(
            f'MATCH (p:problem)-[r:AFFECTS]->(n) WHERE {self._active("p", "r", "n")} RETURN count(DISTINCT n) AS total',
        )[0]['total']
        return {
            'company': self._exists('(n:company)', ('n',)),
            'journey_steps': steps,
            'money_flows': self._exists('(n:money_flow)', ('n',)),
            'problems': self._exists('(n:problem)', ('n',)),
            'affected_places': touched,
        }

    def qualification_facts(self, kind):
        """Return active node properties and the facts their qualification rules need."""
        rows = self._active_query(
            f'MATCH (n) WHERE $kind IN labels(n) AND {self._active("n")} '
            'RETURN properties(n) AS properties ORDER BY n.name, n.id',
            kind=TYPES(kind),
        )
        return [(row['properties'], self._qualification_facts(row['properties'], kind)) for row in rows]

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
        validate_evidence(node, quote)

    def _create(self, node):
        self.query('CREATE (n:FdeNode:$($type)) SET n = $properties',
                   {'type': node.type, 'properties': node.properties})

    def _citation(self, node, source, quote):
        self.query(
            'MATCH (n:FdeNode {id: $node}), (s:source {id: $source}) '
            'MERGE (n)-[:SOURCED_FROM {quote: $quote}]->(s)',
            {'node': node, 'source': source, 'quote': quote},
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

    def _confirmation_citations(self, value):
        if not ValueNode.is_confirmed(value):
            return []
        return self.query(
            'MATCH (v:value {id: $id})-[r:SOURCED_FROM]->(s:source) '
            'WHERE s.kind = $basis AND s.id = $source AND r.quote = $quote '
            'RETURN properties(s) AS source, r.quote AS quote, r.review AS review',
            {'id': value['id'], 'basis': value['basis'],
             'source': value['verification_source'], 'quote': value['verification_quote']},
        )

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
            (row['source'], row['quote']) for row in self._confirmation_citations(node.properties)
        )

    def _active_query(self, statement, **params):
        return self.query(statement, {'rejected': 'rejected', **params})

    @staticmethod
    def _active(*names):
        return ' AND '.join(f'({name}.review IS NULL OR {name}.review <> $rejected)' for name in names)

    def _exists(self, pattern, names, **params):
        return bool(self._active_query(
            f'MATCH {pattern} WHERE {self._active(*names)} RETURN 1 AS found LIMIT 1', **params,
        ))

    def _qualification_facts(self, properties, kind):
        nid = properties['id']
        if kind == TYPES.DEPARTMENT:
            direct = self._exists(
                '(p:problem)-[r:AFFECTS]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid,
            )
            indirect = self._exists(
                '(p:problem)-[r:AFFECTS]->(n)-[part:PART_OF]->(d:department {id: $id})',
                ('p', 'r', 'n', 'part', 'd'), id=nid,
            )
            return {
                'processes': self._exists('(p:process)-[r:PART_OF]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid),
                'people': self._exists('(p:person)-[r:WORKS_IN]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid),
                'problems': direct or indirect,
            }
        if kind == TYPES.PROCESS:
            return {'owner': self._responsible(nid, RELATIONS.OWNS)}
        if kind == TYPES.SERVICE:
            return {'delivered': self._exists('(n)-[r:DELIVERS]->(s:service {id: $id})', ('n', 'r', 's'), id=nid)}
        if kind == TYPES.PROBLEM:
            values = self._values(nid)
            confirmed = {key: self.confirmation_eligible(value) for key, value in values.items()}
            direct = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(s:system)
                WHERE {self._active('p', 'r', 's')} RETURN s.access AS access''', id=nid)
            indirect = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(n)-[u:USES]->(s:system)
                WHERE {self._active('p', 'r', 'n', 'u', 's')} RETURN s.access AS access''', id=nid)
            return {
                'values': values,
                'confirmed': confirmed,
                'affects': self._exists('(p:problem {id: $id})-[r:AFFECTS]->(n)', ('p', 'r', 'n'), id=nid),
                'owner': self._responsible(nid, RELATIONS.OWNS),
                'decider': self._responsible(nid, RELATIONS.DECIDES_ON),
                'data_access': any(row['access'] for row in direct + indirect),
            }
        return {}

    def _values(self, problem):
        rows = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:HAS_VALUE]->(v:value)
            WHERE {self._active('p', 'r', 'v')} RETURN properties(v) AS value''', id=problem)
        return ValueNode.current_components(row['value'] for row in rows)

    def _responsible(self, node, relation):
        rows = self._active_query(f'''MATCH (p:person)-[r]->(n {{id: $id}}), (s:source)
            WHERE type(r) = $relation AND r.first_hand = $first_hand AND s.id = r.source_id
            AND {self._active('p', 'r', 'n', 's')} RETURN s.body AS body, r.quote AS quote''',
            id=node, relation=relation, first_hand=True)
        return any(quote_found(row['body'], row['quote']) for row in rows)
