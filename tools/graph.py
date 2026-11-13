"""Graph API and JSON CLI: uv run python -m tools.graph --help."""

import argparse
import json
from enum import StrEnum
from pathlib import Path
from typing import Any

import relate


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
    PART_OF = 'PART_OF'
    WORKS_IN = 'WORKS_IN'
    OWNS = 'OWNS'
    DECIDES_ON = 'DECIDES_ON'
    USES = 'USES'
    FEEDS = 'FEEDS'
    DELIVERS = 'DELIVERS'
    MEASURES = 'MEASURES'
    FROM = 'FROM'
    TO = 'TO'
    AFFECTS = 'AFFECTS'
    CAUSED_BY = 'CAUSED_BY'
    ADDRESSES = 'ADDRESSES'
    TESTS = 'TESTS'
    SOURCED_FROM = 'SOURCED_FROM'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, help='Relate store path, not a legacy model folder')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init', help='Create a graph store with name-key constraints if missing')

    add = commands.add_parser('add', help='Create/reuse a node; metadata applies only on creation')
    add.add_argument('type', choices=list(TYPES))
    add.add_argument('name', help='Unique name within the type')
    add.add_argument('--properties', type=_json_object, default={}, help='JSON object of node properties')
    add.add_argument('--source', help='Existing source node ID (required except for source nodes)')
    add.add_argument('--quote', help='Evidence quote')

    link = commands.add_parser('link', help='Link existing node IDs')
    link.add_argument('source', help='Source node ID')
    link.add_argument('relation', choices=list(RELATIONS))
    link.add_argument('target', help='Target node ID')
    link.add_argument('--quote', help='Quote; required for SOURCED_FROM')

    find = commands.add_parser('find', help='Read matching nodes without writing')
    find.add_argument('--name', help='Exact name')
    find.add_argument('--type', choices=list(TYPES), help='Node type')
    find.add_argument('--related-to', help='Name reached by outgoing paths')
    find.add_argument('--relation', choices=list(RELATIONS), help='Relation required on every hop')

    update = commands.add_parser('update', help='Edit a node; review changes require an FDE decision')
    update.add_argument('node', help='Node ID')
    update.add_argument('changes', type=_json_object, help='JSON object; null removes optional properties')

    args = parser.parse_args()

    try:
        with connect(args.database, read_only=args.command == 'find') as conn:
            nodes = {}
            for arg in ('source', 'target', 'node'):
                node_id = getattr(args, arg, None)
                if node_id is not None:
                    query = 'MATCH (n) WHERE elementId(n) = $id RETURN n'
                    row = next(iter(conn.execute(query, {'id': node_id})), None)
                    if row is None:
                        raise ValueError(f'{arg} node does not exist')
                    nodes[arg] = row['n']

            if args.command == 'init':
                result = {'initialized': args.database}
            elif args.command == 'add':
                result = add_node(conn, args.name, args.type, args.properties,
                                  source=nodes.get('source'), quote=args.quote)
            elif args.command == 'link':
                result = link_node(conn, nodes['source'], nodes['target'], args.relation, quote=args.quote)
            elif args.command == 'find':
                result = find_nodes(conn, name=args.name, type=args.type,
                                    relation=args.relation, related_to=args.related_to)
            else:
                result = update_node(conn, nodes['node'], args.changes)

        print(json.dumps(result, ensure_ascii=False,
                         default=lambda n: {**n.properties, 'id': n.element_id, 'type': n.labels[0]}))
    except (ValueError, relate.Error) as exc:
        parser.exit(1, f'{exc}\n')

def connect(
    database: str | Path = ':memory:',
    *,
    read_only: bool = False) -> relate.Connection:
    """Open a store; initialize keys only for a new store or an in-memory database."""
    path = Path(database)
    new = str(database) == ':memory:' or not path.exists() or (path.is_dir() and not any(path.iterdir()))
    conn = relate.connect(str(database), read_only=read_only)

    try:
        if new and not read_only:
            for type in TYPES:
                query = f'CREATE CONSTRAINT fde_{type}_name IF NOT EXISTS FOR (n:{type}) REQUIRE n.name IS NODE KEY'
                conn.execute(query).consume()
    except Exception:
        conn.close()
        raise

    return conn


def add_node(
    conn: relate.Connection,
    name: str,
    type: TYPES,
    meta: dict[str, Any],
    *,
    source: relate.Node | None = None,
    quote: str | None = None) -> relate.Node:
    type = TYPES(type)
    if 'review' in meta and meta['review'] != 'proposed':
        raise ValueError('New nodes must start with review proposed')

    if (type != TYPES.SOURCE or source is not None or quote is not None) and (
        source is None or not quote or not quote.strip()
    ):
        raise ValueError('Model nodes need a source and quote')

    properties = dict(meta)
    if type != TYPES.SOURCE:
        properties['review'] = 'proposed'

    # Match evidence before MERGE: a missing/wrong-type source creates no node.
    query = 'MATCH (s:source) WHERE elementId(s) = $source ' if source is not None else ''
    query += 'MERGE (n:$($type) {name: $name}) ON CREATE SET n += $meta '
    if source is not None:
        query += 'MERGE (n)-[:SOURCED_FROM {quote: $quote}]->(s) '

    params = {'name': name, 'type': type, 'meta': properties,
              'source': source.element_id if source is not None else None, 'quote': quote}
    row = next(iter(conn.execute(query + 'RETURN n', params)), None)

    if row is None:
        raise ValueError('Evidence source must be an existing source node')

    return row['n']


def link_node(
    conn: relate.Connection,
    source: relate.Node,
    target: relate.Node,
    relation: RELATIONS,
    *,
    quote: str | None = None) -> relate.Node:
    relation = RELATIONS(relation)

    if relation == RELATIONS.SOURCED_FROM and (not quote or not quote.strip()):
        raise ValueError('Evidence links need a quote')

    evidence_filter = 'AND t:source' if relation == RELATIONS.SOURCED_FROM else ''
    properties = ' {quote: $quote}' if quote is not None else ''
    query = f"""
    MATCH (n), (t)
    WHERE elementId(n) = $source AND elementId(t) = $target {evidence_filter}
    MERGE (n)-[r:$($relation){properties}]->(t)
    RETURN n;
    """

    params = {'source': source.element_id, 'target': target.element_id, 'relation': relation, 'quote': quote}
    row = next(iter(conn.execute(query, params)), None)

    if row is None:
        raise ValueError('Source and target must both exist; evidence target must be a source')

    return row['n']


def find_nodes(
    conn: relate.Connection,
    *,
    name: str | None = None,
    type: TYPES | None = None,
    relation: RELATIONS | None = None,
    related_to: str | None = None) -> list[relate.Node]:
    if type is not None:
        type = TYPES(type)

    if relation is not None:
        relation = RELATIONS(relation)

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

    return [row['n'] for row in conn.execute(query, params)]


def update_node(
    conn: relate.Connection,
    node: relate.Node,
    changes: dict[str, Any]) -> relate.Node:
    """Update a node; null removes optional properties. Review changes are FDE decisions."""

    properties = {k: v for k, v in changes.items() if k != 'type'}

    query = 'MATCH (n) WHERE elementId(n) = $id RETURN n'
    row = next(iter(conn.execute(query, {'id': node.element_id})), None)
    if row is None:
        raise ValueError('Node must exist in this store')

    current_type = TYPES(row['n'].labels[0])
    type = TYPES(changes.get('type', current_type))

    if (type == TYPES.SOURCE) != (current_type == TYPES.SOURCE):
        raise ValueError('Cannot change between source and model node types')

    query = """
    MATCH (n) WHERE elementId(n) = $id
    REMOVE n:$(labels(n))
    SET n:$($type)
    SET n += $changes
    RETURN n;
    """

    return conn.execute(query, {'id': node.element_id, 'type': type, 'changes': properties}).single()['n']


def _json_object(text):
    try:
        value = json.loads(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc

    if not isinstance(value, dict):
        raise argparse.ArgumentTypeError('Expected a JSON object')

    return value


if __name__ == '__main__':
    main()
