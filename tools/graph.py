"""Relate persistence for the company model, independent of its callers.

Graph owns a short-lived connection. Its public API uses plain records and
opaque application IDs, never driver objects. Client Markdown remains managed
by workspace.py until the separate data migration.
"""

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import relate

if __package__:
    from . import model
else:
    import model


def _properties(metadata):
    """Encode record properties; amounts stay queryable, evidence stays lossless."""
    properties = {}

    for key, value in metadata.items():
        if key in {'id', 'type', 'sources', 'links', '_path'} or key.startswith('value_'):
            raise ValueError(f'{key!r} is managed by the graph API')

        if key == '_body':
            if 'body' in metadata:
                raise ValueError('Use _body or body, not both')

            properties['body'] = value
            continue

        if key != 'value':
            properties[key] = value
            continue

        if value is None:
            continue

        if not isinstance(value, dict):
            raise ValueError('value must be a mapping or null')

        for name, entry in value.items():
            if name not in model.VALUE_KEYS:
                properties[f'value_{name}'] = entry
                continue

            if entry is None:
                continue

            if not isinstance(entry, dict):
                raise ValueError(f'value.{name} must be a mapping or null')

            for field, item in entry.items():
                if field == 'evidence':
                    if not isinstance(item, list):
                        raise ValueError(f'value.{name}.evidence must be a list')

                    # Request/query evidence is not necessarily a graph node.
                    item = json.dumps(item, ensure_ascii=False, allow_nan=False)

                properties[f'value_{name}_{field}'] = item

    return properties


def _record(node):
    """Decode one node without exposing its engine identity or property layout."""
    properties = dict(node.properties)

    if len(node.labels) != 1 or node.labels[0] not in model.TYPES:
        raise ValueError(f'unknown or ambiguous type {node.labels!r}')

    node_id = properties.get('id')
    if not isinstance(node_id, str) or not node_id:
        raise ValueError('missing application id; migrate the store before loading it')

    record = {
        'id': node_id,
        'type': node.labels[0],
        '_body': properties.pop('body', ''),
        'sources': [],
        'links': [],
    }
    values = {}

    for key, value in properties.items():
        if not key.startswith('value_'):
            if key in {'type', '_body', '_path', 'sources', 'links', 'value'}:
                raise ValueError(f'conflicting stored property {key!r}')

            record[key] = value
            continue

        name = key.removeprefix('value_')
        for number in model.VALUE_KEYS:
            if name.startswith(number + '_'):
                field = name.removeprefix(number + '_')

                if field == 'evidence':
                    try:
                        value = json.loads(value)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f'value.{number}.evidence is not valid JSON') from exc

                    if not isinstance(value, list):
                        raise ValueError(f'value.{number}.evidence must be a list')

                values.setdefault(number, {})[field] = value
                break
        else:
            values[name] = value

    if values:
        record['value'] = values

    return record


class Graph:
    """Open one Relate store; close it with a context manager or close().

    New stores get name and application-ID keys per domain type. Existing
    stores are not migrated or initialized on open. IDs are UUID strings kept
    through renames and type changes. Each mutation commits independently;
    the context manager controls connection lifetime, not a transaction.
    """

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
                for type in model.TYPES:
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

            if relation == model.RELATIONS.SOURCED_FROM:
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
        """Return (records_by_id, load_errors), without approving or verifying.

        Records have type, name, _body, sources, links and optional nested value.
        Malformed nodes are reported and skipped; invalid domain facts remain
        available for model.validate(). Driver/storage failures propagate.
        """
        return self._snapshot('MATCH (n) RETURN n ORDER BY n.name, labels(n)[0]')

    def add_node(
        self,
        name: str,
        type: model.TYPES,
        meta: dict[str, Any],
        *,
        source: str | None = None,
        quote: str | None = None,
    ) -> dict[str, Any]:
        """Create/reuse a named node with evidence; return its plain record.

        source is an existing source record's id. Only source nodes can omit
        evidence. Metadata applies on creation only; replay preserves review
        and existing properties while retaining each distinct evidence quote.
        """
        type = model.TYPES(type)

        if 'name' in meta:
            raise ValueError('Pass name as the argument, not inside metadata')

        if 'review' in meta and meta['review'] != 'proposed':
            raise ValueError('New nodes must start with review proposed')

        if type != model.TYPES.SOURCE or source is not None or quote is not None:
            if not isinstance(source, str) or not source or not isinstance(quote, str) or not quote.strip():
                raise ValueError('Model nodes need a source and quote')

        properties = _properties(meta)
        properties['id'] = uuid4().hex

        if type != model.TYPES.SOURCE:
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
        relation: model.RELATIONS,
        *,
        quote: str | None = None,
    ) -> dict[str, Any]:
        """Link existing record IDs and return the source's updated record.

        SOURCED_FROM requires a source-type target and a nonblank quote.
        Replaying a link preserves it and any existing relationship metadata.
        """
        relation = model.RELATIONS(relation)

        if relation == model.RELATIONS.SOURCED_FROM:
            if not isinstance(quote, str) or not quote.strip():
                raise ValueError('Evidence links need a quote')

        evidence_filter = 'AND t:source' if relation == model.RELATIONS.SOURCED_FROM else ''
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
        type: model.TYPES | None = None,
        relation: model.RELATIONS | None = None,
        related_to: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return plain records, ordered by name/type, matching all filters.

        related_to is an exact target name reached by one or more outgoing
        hops. When supplied, relation must match every hop. Invalid stored
        records raise ValueError; load() instead returns their diagnostics.
        """
        if type is not None:
            type = model.TYPES(type)

        if relation is not None:
            relation = model.RELATIONS(relation).value.upper()

            if not related_to:
                raise ValueError('relation needs related_to')

        params = {'name': name, 'type': type, 'related_to': related_to, 'relation': relation}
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
        """Update an existing ID; null removes optional properties.

        A supplied value mapping replaces the entire previous value block.
        IDs and evidence links survive rename/type changes. Review changes
        are FDE decisions; changing between source and model types is refused.
        """
        query = 'MATCH (n {id: $id}) RETURN n'
        row = next(iter(self._conn.execute(query, {'id': node})), None)

        if row is None:
            raise ValueError('Node must exist in this store')

        current = row['n']
        current_type = model.TYPES(current.labels[0])
        type = model.TYPES(changes.get('type', current_type))

        if (type == model.TYPES.SOURCE) != (current_type == model.TYPES.SOURCE):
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
