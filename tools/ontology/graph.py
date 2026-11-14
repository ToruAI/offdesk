from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import uuid4

import relate

from .serialize import _properties, _record


class TYPES(StrEnum):
    COMPANY = 'company'
    DEPARTMENT = 'department'
    PERSON = 'person'
    PROCESS = 'process'
    SYSTEM = 'system'
    SERVICE = 'service'
    METRIC = 'metric'
    MONEY_FLOW = 'money_flow'
    PROBLEM = 'problem'
    SOLUTION = 'solution'
    TRIAL = 'trial'
    SOURCE = 'source'


class RELATIONS(StrEnum):
    PART_OF = 'part_of'
    WORKS_IN = 'works_in'
    OWNS = 'owns'
    DECIDES_ON = 'decides_on'
    USES = 'uses'
    FEEDS = 'feeds'
    DELIVERS = 'delivers'
    MEASURES = 'measures'
    FROM = 'from'
    TO = 'to'
    AFFECTS = 'affects'
    CAUSED_BY = 'caused_by'
    ADDRESSES = 'addresses'
    TESTS = 'tests'
    SOURCED_FROM = 'sourced_from'


class Graph:
    def __init__(
        self,
        database: str | Path = ':memory:',
        *,
        read_only: bool = False,
    ):
        path = Path(database)
        new = str(database) == ':memory:' or not path.exists() or (
            path.is_dir() and not any(path.iterdir())
        )

        self._conn = relate.connect(str(database), read_only=read_only)

        try:
            if new and not read_only:
                for type in TYPES:
                    for key in ('name', 'id'):
                        query = (
                            f'CREATE CONSTRAINT fde_{type}_{key} IF NOT EXISTS '
                            f'FOR (n:{type}) REQUIRE n.{key} IS NODE KEY'
                        )
                        self._conn.execute(query).consume()
        except Exception:
            self._conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        """Close the connection and flush durable writes; safe to call twice."""
        self._conn.close()

    def _snapshot(self, query, params=None):
        nodes, errors, ambiguous = {}, [], set()

        for row in self._conn.execute(query, params):
            node = row['n']

            try:
                record = _record(node)
            except ValueError as exc:
                errors.append(f'{node.properties.get("name", "unnamed node")}: {exc}')
                continue

            node_id = record['id']
            if node_id in nodes or node_id in ambiguous:
                errors.append(f'{node_id}: duplicate application id')
                nodes.pop(node_id, None)
                ambiguous.add(node_id)
                continue

            nodes[node_id] = record

        query = """
        MATCH (a)-[r]->(b)
        WHERE a.id IN $ids
        RETURN a.id AS source, type(r) AS relation, properties(r) AS properties,
               b.id AS target
        ORDER BY source, relation, target
        """

        for row in self._conn.execute(query, {'ids': list(nodes)}):
            source, target = row['source'], row['target']
            if not isinstance(target, str) or not target:
                errors.append(f'{source}: relationship target has no application id')
                continue

            relation = row['relation'].lower()
            properties = dict(row['properties'])

            if relation == RELATIONS.SOURCED_FROM:
                nodes[source]['sources'].append({**properties, 'source': target})
            else:
                nodes[source]['links'].append({**properties, 'rel': relation, 'to': target})

        return nodes, errors

    def _get(self, node_id):
        nodes, errors = self._snapshot('MATCH (n {id: $id}) RETURN n', {'id': node_id})
        if errors:
            raise ValueError('; '.join(errors))

        if node_id not in nodes:
            raise ValueError('Node must exist in this store')

        return nodes[node_id]

    def load(self) -> tuple[dict[str, dict[str, Any]], list[str]]:
        return self._snapshot('MATCH (n) RETURN n ORDER BY n.name, labels(n)[0]')

    def add_node(
        self,
        name: str,
        type: TYPES,
        meta: dict[str, Any],
        *,
        source: str | None = None,
        quote: str | None = None,
    ) -> dict[str, Any]:
        type = TYPES(type)

        if 'name' in meta:
            raise ValueError('Pass name as the argument, not inside metadata')

        if 'review' in meta and meta['review'] != 'proposed':
            raise ValueError('New nodes must start with review proposed')

        if (type != TYPES.SOURCE or source is not None or quote is not None) and (
            not isinstance(source, str)
            or not source
            or not isinstance(quote, str)
            or not quote.strip()
        ):
            raise ValueError('Model nodes need a source and quote')

        properties = _properties(meta)
        properties['id'] = uuid4().hex

        if type != TYPES.SOURCE:
            properties['review'] = 'proposed'

        # Match evidence before MERGE: an invalid source creates no node.
        query = 'MATCH (s:source {id: $source}) ' if source is not None else ''
        query += 'MERGE (n:$($type) {name: $name}) ON CREATE SET n += $meta '

        if source is not None:
            query += 'MERGE (n)-[:SOURCED_FROM {quote: $quote}]->(s) '

        params = {
            'name': name,
            'type': type,
            'meta': properties,
            'source': source,
            'quote': quote,
        }
        row = next(iter(self._conn.execute(query + 'RETURN n.id AS id', params)), None)

        if row is None:
            raise ValueError('Evidence source must be an existing source node')

        return self._get(row['id'])

    def link_node(
        self,
        source: str,
        target: str,
        relation: RELATIONS,
        *,
        quote: str | None = None,
    ) -> dict[str, Any]:
        relation = RELATIONS(relation)

        if relation == RELATIONS.SOURCED_FROM and (
            not isinstance(quote, str) or not quote.strip()
        ):
            raise ValueError('Evidence links need a quote')

        evidence_filter = 'AND t:source' if relation == RELATIONS.SOURCED_FROM else ''
        properties = ' {quote: $quote}' if quote is not None else ''
        query = f"""
        MATCH (n {{id: $source}}), (t {{id: $target}})
        WHERE true {evidence_filter}
        MERGE (n)-[r:$($relation){properties}]->(t)
        RETURN n.id AS id;
        """

        params = {
            'source': source,
            'target': target,
            'relation': relation.value.upper(),
            'quote': quote,
        }
        row = next(iter(self._conn.execute(query, params)), None)

        if row is None:
            raise ValueError('Source and target must both exist; evidence target must be a source')

        return self._get(row['id'])

    def find_nodes(
        self,
        *,
        name: str | None = None,
        type: TYPES | None = None,
        relation: RELATIONS | None = None,
        related_to: str | None = None,
    ) -> list[dict[str, Any]]:
        if type is not None:
            type = TYPES(type)

        if relation is not None:
            relation = RELATIONS(relation)

            if not related_to:
                raise ValueError('relation needs related_to')

        params = {
            'name': name,
            'type': type,
            'related_to': related_to,
            'relation': relation.value.upper() if relation is not None else None,
        }
        query = """
        MATCH (n)
        WHERE ($name IS NULL OR n.name = $name)
            AND ($type IS NULL OR $type IN labels(n))
            AND ($related_to IS NULL OR EXISTS {
                MATCH path = (n)-[*1..]->(t {name: $related_to})
                WHERE $relation IS NULL OR all(r IN relationships(path) WHERE type(r) = $relation)
            })
        RETURN n
        ORDER BY n.name, labels(n)[0];
        """
        nodes, errors = self._snapshot(query, params)

        if errors:
            raise ValueError('; '.join(errors))

        return list(nodes.values())

    def update_node(
        self,
        node: str,
        changes: dict[str, Any],
    ) -> dict[str, Any]:
        query = 'MATCH (n {id: $id}) RETURN n'
        row = next(iter(self._conn.execute(query, {'id': node})), None)

        if row is None:
            raise ValueError('Node must exist in this store')

        current = row['n']
        current_type = TYPES(current.labels[0])
        type = TYPES(changes.get('type', current_type))

        if (type == TYPES.SOURCE) != (current_type == TYPES.SOURCE):
            raise ValueError('Cannot change between source and model node types')

        properties = {}
        if 'value' in changes:
            properties = {key: None for key in current.properties if key.startswith('value_')}

        metadata = {key: value for key, value in changes.items() if key != 'type'}
        properties.update(_properties(metadata))

        query = """
        MATCH (n {id: $id})
        REMOVE n:$(labels(n))
        SET n:$($type)
        SET n += $changes
        RETURN n.id AS id;
        """
        self._conn.execute(query, {'id': node, 'type': type, 'changes': properties}).consume()

        return self._get(node)
