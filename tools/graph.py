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
    relation: RELATIONS,
    meta: dict[str, Any],
    target: str = "",
    target_type: TYPES | None = None) -> relate.Node:
    """Return the node with this name and type, creating it if missing, and link it to target.

    A node is unique by (name, type); a link is unique by (node, relation, target).
    """

    if type not in TYPES:
        raise ValueError(f"Unknown node type: {type}")

    if relation not in RELATIONS:
        raise ValueError(f"Unknown relation type: {relation}")

    params = {'name': name, 'type': type, 'relation': relation, 'meta': meta}
    if target:
        targets = find_nodes(conn, name=target, type=target_type)
        if len(targets) != 1:
            found = [t['type'] for t in targets]
            raise ValueError(f"Target {target!r} must match exactly one node, matched {found}; pass target_type")
        params['target_id'] = targets[0].element_id
        query = """
            MATCH (t) WHERE elementId(t) = $target_id
            MERGE (n:$($type) {name: $name, type: $type})
            MERGE (n)-[r:$($relation)]->(t)
            SET r += $meta
            RETURN n;
            """
    else:
        query = "MERGE (n:$($type) {name: $name, type: $type}) RETURN n;"

    return conn.execute(query, params).single()['n']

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
