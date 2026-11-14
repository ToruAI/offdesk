from pathlib import Path
from typing import Any

import relate

from .enums import RELATIONS, TYPES
from .node import GraphNode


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
        self._conn.close()

    def add_node(
        self,
        name: str,
        type: TYPES,
        meta: dict[str, Any],
        *,
        source: str | None = None,
        quote: str | None = None,
    ) -> GraphNode:
        node = GraphNode(name, type, meta, source=source, quote=quote)

        # Match evidence before MERGE: an invalid source creates no node.
        query = 'MATCH (s:source {id: $source}) ' if source is not None else ''
        query += 'MERGE (n:$($type) {name: $name}) ON CREATE SET n += $meta '

        if source is not None:
            query += 'MERGE (n)-[:SOURCED_FROM {quote: $quote}]->(s) '

        params = {
            'name': name,
            'type': node.type,
            'meta': node.properties,
            'source': source,
            'quote': quote,
        }
        row = next(iter(self._conn.execute(query + 'RETURN n', params)), None)

        if row is None:
            raise ValueError('Evidence source must be an existing source node')

        return GraphNode.from_record(row['n'])

    def link_node(
        self,
        source: str,
        target: str,
        relation: RELATIONS,
        *,
        quote: str | None = None,
    ) -> GraphNode:
        relation = RELATIONS(relation)

        if relation == RELATIONS.SOURCED_FROM and (not quote or not quote.strip()):
            raise ValueError('Evidence links need a quote')

        evidence_filter = 'AND t:source' if relation == RELATIONS.SOURCED_FROM else ''
        properties = ' {quote: $quote}' if quote is not None else ''
        query = f"""
        MATCH (n {{id: $source}}), (t {{id: $target}})
        WHERE true {evidence_filter}
        MERGE (n)-[r:$($relation){properties}]->(t)
        RETURN n;
        """

        params = {
            'source': source,
            'target': target,
            'relation': relation,
            'quote': quote,
        }
        row = next(iter(self._conn.execute(query, params)), None)

        if row is None:
            raise ValueError('Source and target must both exist; evidence target must be a source')

        return GraphNode.from_record(row['n'])

    def find_nodes(
        self,
        *,
        name: str | None = None,
        type: TYPES | None = None,
        relation: RELATIONS | None = None,
        related_to: str | None = None,
    ) -> list[GraphNode]:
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
            'relation': relation,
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
        return [
            GraphNode.from_record(row['n'])
            for row in self._conn.execute(query, params)
        ]

    def update_node(
        self,
        node: str,
        changes: dict[str, Any],
    ) -> GraphNode:
        query = 'MATCH (n {id: $id}) RETURN n'
        row = next(iter(self._conn.execute(query, {'id': node})), None)

        if row is None:
            raise ValueError('Node must exist in this store')

        current_type = TYPES(row['n'].labels[0])
        type = TYPES(changes.get('type', current_type))

        if (type == TYPES.SOURCE) != (current_type == TYPES.SOURCE):
            raise ValueError('Cannot change between source and model node types')

        properties = {key: value for key, value in changes.items() if key != 'type'}

        query = """
        MATCH (n {id: $id})
        REMOVE n:$(labels(n))
        SET n:$($type)
        SET n += $changes
        RETURN n;
        """
        row = self._conn.execute(
            query, {'id': node, 'type': type, 'changes': properties},
        ).single()

        return GraphNode.from_record(row['n'])
