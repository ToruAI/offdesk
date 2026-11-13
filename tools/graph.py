from enum import StrEnum
from typing import Any

import relate


class TYPES(StrEnum):
    ENTITY = 'entity'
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
    MONEY_FLOW = 'MONEY_FLOW'
    AFFECTS = 'AFFECTS'
    CAUSED_BY = 'CAUSED_BY'
    ADRESSES = 'ADRESSES'
    TESTS = 'TESTS'

def add_node(
    conn: relate.Connection,
    name: str,
    type: TYPES,
    meta: dict[str, Any]) -> relate.Node:
    if type not in TYPES:
        raise ValueError(f"Unknown node type: {type}")

    params = {'name': name, 'type': type, 'meta': meta}
    query = "MERGE (n:$($type) {name: $name, type: $type}) RETURN n;"

    return conn.execute(query, params).single()['n']

def link_node(
    conn: relate.Connection,
    source: relate.Node,
    target: relate.Node,
    relation: RELATIONS,
) -> relate.Node:
    """Create or reuse source -relation-> target in this store; return source.

    Both nodes must still exist; otherwise raise ValueError without writing.
    """
    if relation not in RELATIONS:
        raise ValueError(f"Unknown relation type: {relation}")

    query = """
    MATCH (n), (t)
    WHERE elementId(n) = $id_source AND elementId(t) = $id_target
    MERGE (n)-[r:$($relation)]->(t)
    RETURN n;
    """

    params = {'id_source': source.element_id, 'id_target': target.element_id, 'relation': relation}

    row = next(iter(conn.execute(query, params)), None)

    if row is None:
        raise ValueError('Source and target must both exist in this store')

    return row['n']

def find_nodes(
    conn: relate.Connection,
    *,
    name: str | None = None,
    type: TYPES | None = None,
    relation: RELATIONS | None = None,
    related_to: str | None = None) -> list[relate.Node]:

    if relation and not related_to:
        raise ValueError('relation needs related_to')

    params = {'name': name, 'type': type, 'related_to': related_to, 'relation': relation}
    query = """
    MATCH (n)
    WHERE ($name IS NULL OR n.name = $name)
        AND ($type IS NULL OR n.type = $type)
        AND ($related_to IS NULL OR EXISTS {
        MATCH path = (n)-[*1..]->(t {name: $related_to})
        WHERE $relation IS NULL OR all(r IN relationships(path) WHERE type(r) = $relation)
        })
    RETURN n
    ORDER BY n.name;
    """

    rows = conn.execute(query, params)

    return [row['n'] for row in rows]

def update_node(
    conn: relate.Connection,
    node: relate.Node,
    changes: dict[str, Any]) -> relate.Node:
    if 'type' in changes and changes['type'] not in TYPES:
        raise ValueError(f'Unknown node type: {changes["type"]}')

    name, type = changes.get('name', node['name']), changes.get('type', node['type'])
    if any(n.element_id != node.element_id for n in find_nodes(conn, name=name, type=type)):
        raise ValueError(f'A {type} named {name!r} already exists')

    query = """
    MATCH (n) WHERE elementId(n) = $id
    SET n += $changes
    REMOVE n:$(labels(n))
    SET n:$(n.type)
    RETURN n;
    """

    return conn.execute(query, {'id': node.element_id, 'changes': changes}).single()['n']
