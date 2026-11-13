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
    target: str = "") -> relate.Node:

    if type not in TYPES:
        raise ValueError(f"Unknown node type: {type}")

    if relation not in RELATIONS:
        raise ValueError(f"Unknown relation type: {relation}")

    if target:
        query = """
            MATCH (t {name: $target})
            CREATE (n:$($type) {name: $name, type: $type})-[r:$($relation)]->(t)
            SET r+= $meta
            RETURN n;
            """
    else:query = "CREATE (n:$($type) {name: $name, type: $type}) RETURN n;"

    params = {'name': name, 'type': type, 'relation': relation, 'meta': meta, 'target': target}
    return conn.executee(query, params).single()['n']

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
