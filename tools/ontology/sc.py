"""Unified Steering Center ontology sync directly on :FdeNode:Entity and :FdeNode:DataSource.

Implements the Steering Center ontology specification (sda-client-ontology):
- DataSource: table | column | document | join (unique name)
- Entity: thing | relationship (unique name, stemsFrom 1..N DataSources in Relate; primary exported to SC YAML)
- SC relationships: STEMS_FROM, PART_OF (column->table), JOINS (join->tables), FROM, TO

There is NO separate SC layer and NO bridge: SC Entities and DataSources ARE the
unified graph's :FdeNode:Entity and :FdeNode:DataSource nodes. Syncing an updated
SC ontology.yaml upserts nodes by name, preserving their UUID id, FDE category,
and all FDE discovery edges (AFFECTS, OWNS, SOURCED_FROM, etc.).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

SC_DATA_SOURCE_KINDS = ('table', 'column', 'document', 'join')
SC_ENTITY_KINDS = ('thing', 'relationship')
_DS_PRIORITY = {'table': 0, 'join': 1, 'column': 2, 'document': 3}

# Declarative Steering Center <-> FDE boundary contract (mirrors ontology.yaml extensions.custom).
# Steering Center MUST ignore nodes, relationships, and properties flagged fde_only=true when
# reading a unified FDE Relate graph directly.
SC_IGNORE_FLAG = 'fde_only'
SC_CORE_NODE_TYPES = ('Entity', 'DataSource')
FDE_ONLY_NODE_TYPES = ('problem', 'solution', 'trial', 'source', 'value')
SC_CORE_RELATIONS = ('STEMS_FROM', 'JOINS', 'PART_OF', 'FROM', 'TO')
FDE_ONLY_RELATIONS = (
    'WORKS_IN', 'OWNS', 'DECIDES_ON', 'USES', 'FEEDS', 'DELIVERS', 'MEASURES',
    'AFFECTS', 'CAUSED_BY', 'ADDRESSES', 'TESTS', 'SOURCED_FROM', 'HAS_VALUE',
)
FDE_ONLY_NODE_PROPERTIES: dict[str, tuple[str, ...]] = {
    'FdeNode': ('review', 'aliases'),
    'Entity': ('category', 'summary', 'role', 'influence', 'journey_step', 'access', 'definition', 'review', 'aliases'),
    'DataSource': ('review', 'aliases'),
}
FDE_ONLY_RELATION_PROPERTIES: dict[str, tuple[str, ...]] = {
    'PART_OF': ('source_id', 'quote', 'first_hand'),
}


def sc_contract() -> dict[str, Any]:
    """Return the machine-readable contract of FDE-only elements Steering Center ignores."""
    return {
        'ignoreFlag': SC_IGNORE_FLAG,
        'ontologyPath': 'extensions.custom.fde_only',
        'coreNodes': list(SC_CORE_NODE_TYPES),
        'coreRelationships': list(SC_CORE_RELATIONS),
        'ignoreNodes': list(FDE_ONLY_NODE_TYPES),
        'ignoreRelationships': list(FDE_ONLY_RELATIONS),
        'ignoreNodeProperties': {k: list(v) for k, v in FDE_ONLY_NODE_PROPERTIES.items()},
        'ignoreRelationshipProperties': {k: list(v) for k, v in FDE_ONLY_RELATION_PROPERTIES.items()},
    }


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class DataSource:
    kind: str
    name: str
    description: str | None = None
    table: str | None = None
    tables: tuple[str, ...] = ()
    on: str | None = None
    location: str | None = None

    def tables_to_query(self) -> tuple[str, ...]:
        if self.kind == 'table':
            return (self.name,)
        if self.kind == 'column' and self.table:
            return (self.table,)
        if self.kind == 'join':
            return self.tables
        return ()

    def to_record(self) -> dict[str, Any]:
        rec: dict[str, Any] = {'kind': self.kind, 'name': self.name}
        if self.kind == 'column':
            rec['table'] = self.table
        elif self.kind == 'join':
            rec['tables'] = list(self.tables)
            rec['on'] = self.on
        elif self.kind == 'document' and self.location:
            rec['location'] = self.location
        if self.description:
            rec['description'] = self.description
        return rec


@dataclass(frozen=True)
class Entity:
    kind: str
    name: str
    stems_from: str
    description: str
    from_thing: str | None = None
    to_thing: str | None = None

    def to_record(self) -> dict[str, Any]:
        rec: dict[str, Any] = {'kind': self.kind, 'name': self.name, 'stemsFrom': self.stems_from}
        if self.kind == 'relationship':
            rec['from'] = self.from_thing
            rec['to'] = self.to_thing
        rec['description'] = self.description
        return rec


@dataclass(frozen=True)
class ScOntology:
    data_sources: tuple[DataSource, ...]
    entities: tuple[Entity, ...]

    def data_source(self, name: str) -> DataSource | None:
        return next((ds for ds in self.data_sources if ds.name == name), None)

    def entity(self, name: str) -> Entity | None:
        return next((ent for ent in self.entities if ent.name == name), None)

    def is_table(self, name: str) -> bool:
        ds = self.data_source(name)
        return ds is not None and ds.kind == 'table'

    def is_thing(self, name: str) -> bool:
        ent = self.entity(name)
        return ent is not None and ent.kind == 'thing'

    def violations(self) -> list[str]:
        """Collect every broken Steering Center ontology rule as one sentence each."""
        issues: list[str] = []
        issues.extend(_repeated_names('DataSource', self.data_sources))
        issues.extend(_repeated_names('Entity', self.entities))

        for ds in self.data_sources:
            if ds.kind == 'column':
                if not ds.table or not self.is_table(ds.table):
                    issues.append(
                        f'Column DataSource "{ds.name}" refers to table "{ds.table}", which is not a table DataSource.'
                    )
            elif ds.kind == 'join':
                distinct = list(dict.fromkeys(ds.tables))
                if len(distinct) < 2:
                    issues.append(
                        f'Join DataSource "{ds.name}" must connect at least two distinct table DataSources.'
                    )
                for tbl in distinct:
                    if not self.is_table(tbl):
                        issues.append(
                            f'Join DataSource "{ds.name}" refers to table "{tbl}", which is not a table DataSource.'
                        )

        ds_names = {ds.name for ds in self.data_sources}
        for ent in self.entities:
            if ent.stems_from not in ds_names:
                issues.append(
                    f'Entity "{ent.name}" stems from DataSource "{ent.stems_from}", which does not exist.'
                )
            if ent.kind == 'relationship':
                if not ent.from_thing or not self.is_thing(ent.from_thing):
                    issues.append(
                        f'Relationship Entity "{ent.name}" starts at "{ent.from_thing}", which is not a thing Entity.'
                    )
                if not ent.to_thing or not self.is_thing(ent.to_thing):
                    issues.append(
                        f'Relationship Entity "{ent.name}" ends at "{ent.to_thing}", which is not a thing Entity.'
                    )

        grounding = {ent.stems_from for ent in self.entities}
        supporting: set[str] = set()
        for ds in self.data_sources:
            if ds.name in grounding:
                supporting.update(ds.tables_to_query())
        for ds in self.data_sources:
            if ds.name not in grounding and not (ds.kind == 'table' and ds.name in supporting):
                issues.append(
                    f'DataSource "{ds.name}" is not used: no Entity stems from it or depends on it.'
                )
        return issues

    def assert_valid(self, where: str = 'to store') -> ScOntology:
        broken = self.violations()
        if broken:
            raise ValueError(f'The ontology {where} is not valid:\n' + '\n'.join(broken))
        return self

    def to_document(self) -> dict[str, list[dict[str, Any]]]:
        return {
            'dataSources': [ds.to_record() for ds in self.data_sources],
            'entities': [ent.to_record() for ent in self.entities],
        }


def _repeated_names(kind_label: str, items: tuple[Any, ...]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for item in items:
        if item.name in seen and item.name not in repeated:
            repeated.append(item.name)
        seen.add(item.name)
    return [f'{kind_label} name "{name}" is used more than once.' for name in repeated]


def parse_sc_document(document: Any) -> ScOntology:
    """Parse an untyped dict (e.g. loaded from ontology.yaml) into an ScOntology, collecting all errors."""
    problems: list[str] = []
    data_sources: list[DataSource] = []
    entities: list[Entity] = []

    if not isinstance(document, dict):
        raise ValueError('Not an ontology:\ndocument: expected a mapping with dataSources and entities')

    raw_ds = document.get('dataSources')
    if not isinstance(raw_ds, list):
        problems.append('dataSources: expected a list')
    else:
        for idx, item in enumerate(raw_ds):
            where = _where('dataSources', idx, item)
            ds = _parse_data_source(item, where, problems)
            if ds is not None:
                data_sources.append(ds)

    raw_ent = document.get('entities')
    if not isinstance(raw_ent, list):
        problems.append('entities: expected a list')
    else:
        for idx, item in enumerate(raw_ent):
            where = _where('entities', idx, item)
            ent = _parse_entity(item, where, problems)
            if ent is not None:
                entities.append(ent)

    if problems:
        raise ValueError('Not an ontology:\n' + '\n'.join(problems))
    return ScOntology(tuple(data_sources), tuple(entities))


def _where(section: str, idx: int, item: Any) -> str:
    if isinstance(item, dict) and _is_nonempty_str(item.get('name')):
        return f'{section}[{idx}] "{item["name"].strip()}"'
    return f'{section}[{idx}]'


def _parse_data_source(item: Any, where: str, problems: list[str]) -> DataSource | None:
    if not isinstance(item, dict) or item.get('kind') not in SC_DATA_SOURCE_KINDS:
        problems.append(f'{where}: kind must be one of {", ".join(SC_DATA_SOURCE_KINDS)}')
        return None
    kind = item['kind']
    allowed = {'kind', 'name', 'description'}
    if kind == 'column':
        allowed.add('table')
    elif kind == 'join':
        allowed.update({'tables', 'on'})
    elif kind == 'document':
        allowed.add('location')

    extra = sorted(set(item) - allowed)
    for key in extra:
        problems.append(f'{where}: unexpected field "{key}"')

    name = item.get('name')
    if not _is_nonempty_str(name):
        problems.append(f'{where}: name must be a non-empty string')
        return None
    name = name.strip()

    description = item.get('description')
    if description is not None and not isinstance(description, str):
        problems.append(f'{where}: description must be a string')
        return None
    description = description.strip() if isinstance(description, str) and description.strip() else None

    table = None
    tables: tuple[str, ...] = ()
    on = None
    location = None

    if kind == 'column':
        raw_table = item.get('table')
        if not _is_nonempty_str(raw_table):
            problems.append(f'{where}: column DataSource requires a non-empty "table"')
            return None
        table = raw_table.strip()
    elif kind == 'join':
        raw_tables = item.get('tables')
        if not isinstance(raw_tables, list) or not all(_is_nonempty_str(t) for t in raw_tables):
            problems.append(f'{where}: join DataSource requires "tables" as a list of table names')
            return None
        tables = tuple(t.strip() for t in raw_tables)
        raw_on = item.get('on')
        if not _is_nonempty_str(raw_on):
            problems.append(f'{where}: join DataSource requires a non-empty "on" condition')
            return None
        on = raw_on.strip()
    elif kind == 'document':
        raw_loc = item.get('location')
        if raw_loc is not None and not isinstance(raw_loc, str):
            problems.append(f'{where}: location must be a string')
            return None
        location = raw_loc.strip() if isinstance(raw_loc, str) and raw_loc.strip() else None

    if extra:
        return None
    return DataSource(kind=kind, name=name, description=description,
                      table=table, tables=tables, on=on, location=location)


def _parse_entity(item: Any, where: str, problems: list[str]) -> Entity | None:
    if not isinstance(item, dict) or item.get('kind') not in SC_ENTITY_KINDS:
        problems.append(f'{where}: kind must be one of {", ".join(SC_ENTITY_KINDS)}')
        return None
    kind = item['kind']
    allowed = {'kind', 'name', 'stemsFrom', 'description'}
    if kind == 'relationship':
        allowed.update({'from', 'to'})

    extra = sorted(set(item) - allowed)
    for key in extra:
        problems.append(f'{where}: unexpected field "{key}"')

    name = item.get('name')
    if not _is_nonempty_str(name):
        problems.append(f'{where}: name must be a non-empty string')
        return None
    stems_from = item.get('stemsFrom')
    if not _is_nonempty_str(stems_from):
        problems.append(f'{where}: stemsFrom must be a non-empty string')
        return None
    description = item.get('description')
    if not _is_nonempty_str(description):
        problems.append(f'{where}: description must be a non-empty string')
        return None

    from_thing = None
    to_thing = None
    if kind == 'relationship':
        raw_from = item.get('from')
        raw_to = item.get('to')
        if not _is_nonempty_str(raw_from):
            problems.append(f'{where}: relationship Entity requires a non-empty "from"')
            return None
        if not _is_nonempty_str(raw_to):
            problems.append(f'{where}: relationship Entity requires a non-empty "to"')
            return None
        from_thing = raw_from.strip()
        to_thing = raw_to.strip()

    if extra:
        return None
    return Entity(
        kind=kind, name=name.strip(), stems_from=stems_from.strip(),
        description=description.strip(), from_thing=from_thing, to_thing=to_thing,
    )


class _ScLoader(yaml.SafeLoader):
    """YAML 1.2-compatible SafeLoader: keeps unquoted 'on'/'off'/'yes'/'no' as strings."""


for _ch in ('y', 'Y', 'n', 'N', 'o', 'O'):
    if _ch in _ScLoader.yaml_implicit_resolvers:
        _ScLoader.yaml_implicit_resolvers[_ch] = [
            (tag, regexp) for tag, regexp in _ScLoader.yaml_implicit_resolvers[_ch]
            if tag != 'tag:yaml.org,2002:bool'
        ]


def load_sc_yaml(source: str | Path) -> ScOntology:
    """Load and parse a Steering Center ontology.yaml from a file path or YAML string."""
    text = source.read_text(encoding='utf-8') if isinstance(source, Path) else source
    loaded = yaml.load(text, Loader=_ScLoader)
    return parse_sc_document(loaded)


class _ScDumper(yaml.SafeDumper):
    pass


def dump_sc_yaml(ontology: ScOntology) -> str:
    """Serialize a valid ScOntology to Steering Center ontology.yaml format."""
    ontology.assert_valid('to export')
    return yaml.dump(
        ontology.to_document(),
        Dumper=_ScDumper,
        sort_keys=False,
        allow_unicode=True,
        width=120,
    )


@dataclass(frozen=True)
class SyncReport:
    data_sources: int
    entities: int
    updated: int
    created: int
    removed: int
    orphaned_in_sc: tuple[dict[str, str], ...]


def has_sc_ontology(graph) -> bool:
    rows = graph.query('MATCH (:Entity)-[:STEMS_FROM]->(:DataSource) RETURN count(*) AS c')
    return bool(rows and rows[0]['c'] > 0)


def sync_sc_to_graph(graph, ontology: ScOntology) -> SyncReport:
    """Upsert SC DataSources and Entities directly into the unified graph by name.

    Preserves existing node UUIDs, FDE operational categories/properties, all FDE
    relationships (AFFECTS, OWNS, SOURCED_FROM, etc.), and every structural edge
    the sync did not create. Nodes dropped from SC are deleted only when the FDE added
    nothing to them (no edge, no category); otherwise they stay and are reported in
    orphaned_in_sc. An SC Entity name shared by several nodes is an error, never a guess.
    """
    ontology.assert_valid('to store')

    new_ds_names = {ds.name for ds in ontology.data_sources}
    new_ent_names = {ent.name for ent in ontology.entities}

    created = 0
    updated = 0
    removed = 0
    orphaned: list[dict[str, str]] = []

    with graph._transaction():
        # 1. Upsert DataSources
        for ds in ontology.data_sources:
            existing = graph.query('MATCH (d:DataSource {name: $name}) RETURN d.id AS id', {'name': ds.name})
            if existing:
                graph.query(
                    'MATCH (d:DataSource {name: $name}) '
                    'SET d.kind = $kind, d.description = $description, d.location = $location, '
                    'd.`on` = $on, d.review = "approved", d.sc_managed = true',
                    {'name': ds.name, 'kind': ds.kind, 'description': ds.description,
                     'location': ds.location, 'on': ds.on},
                )
                updated += 1
            else:
                props: dict[str, Any] = {
                    'id': str(uuid4()), 'name': ds.name, 'kind': ds.kind,
                    'review': 'approved', 'sc_managed': True,
                }
                if ds.description is not None:
                    props['description'] = ds.description
                if ds.location is not None:
                    props['location'] = ds.location
                if ds.on is not None:
                    props['on'] = ds.on
                graph.query('CREATE (d:FdeNode:DataSource) SET d = $props', {'props': props})
                created += 1

        # 2. Upsert Entities (preserving id, category, and FDE properties)
        entity_ids: dict[str, str] = {}
        for ent in ontology.entities:
            node_id = _matching_entity(graph, ent.name)
            if node_id:
                graph.query(
                    'MATCH (e:Entity {id: $id}) '
                    'SET e.kind = $kind, e.description = $description, '
                    'e.review = "approved", e.sc_managed = true',
                    {'id': node_id, 'kind': ent.kind, 'description': ent.description},
                )
                updated += 1
            else:
                node_id = str(uuid4())
                props = {
                    'id': node_id, 'name': ent.name, 'kind': ent.kind,
                    'description': ent.description, 'review': 'approved', 'sc_managed': True,
                }
                graph.query('CREATE (e:FdeNode:Entity) SET e = $props', {'props': props})
                created += 1
            entity_ids[ent.name] = node_id

        # 3. Refresh SC structural edges (only edges a sync created; FDE-added ones stay)
        graph.query('MATCH (:DataSource)-[r:PART_OF]->(:DataSource) WHERE r.sc_managed = true DELETE r')
        graph.query('MATCH (:DataSource)-[r:JOINS]->(:DataSource) WHERE r.sc_managed = true DELETE r')
        graph.query('MATCH (:Entity)-[r:STEMS_FROM]->(:DataSource) WHERE r.sc_managed = true DELETE r')
        graph.query('MATCH (e:Entity)-[r:FROM]->(:Entity) WHERE e.kind = "relationship" AND r.sc_managed = true DELETE r')
        graph.query('MATCH (e:Entity)-[r:TO]->(:Entity) WHERE e.kind = "relationship" AND r.sc_managed = true DELETE r')

        for ds in ontology.data_sources:
            if ds.kind == 'column' and ds.table:
                graph.query(
                    'MATCH (c:DataSource {name: $col}), (t:DataSource {name: $tbl}) '
                    'MERGE (c)-[r:PART_OF]->(t) SET r.sc_managed = true',
                    {'col': ds.name, 'tbl': ds.table},
                )
            elif ds.kind == 'join':
                for tbl in dict.fromkeys(ds.tables):
                    graph.query(
                        'MATCH (j:DataSource {name: $join}), (t:DataSource {name: $tbl}) '
                        'MERGE (j)-[r:JOINS]->(t) SET r.sc_managed = true',
                        {'join': ds.name, 'tbl': tbl},
                    )

        for ent in ontology.entities:
            graph.query(
                'MATCH (e:Entity {id: $ent}), (d:DataSource {name: $ds}) '
                'MERGE (e)-[r:STEMS_FROM]->(d) SET r.sc_managed = true, r.primary = true',
                {'ent': entity_ids[ent.name], 'ds': ent.stems_from},
            )
            if ent.kind == 'relationship':
                graph.query(
                    'MATCH (e:Entity {id: $ent}), (f:Entity {id: $from}), (t:Entity {id: $to}) '
                    'MERGE (e)-[rf:FROM]->(f) SET rf.sc_managed = true '
                    'MERGE (e)-[rt:TO]->(t) SET rt.sc_managed = true',
                    {'ent': entity_ids[ent.name], 'from': entity_ids[ent.from_thing],
                     'to': entity_ids[ent.to_thing]},
                )

        # 4. Handle previously sc_managed nodes that disappeared from SC
        for label, keep_names in (('Entity', new_ent_names), ('DataSource', new_ds_names)):
            stale = graph.query(
                f'MATCH (n:{label}) WHERE n.sc_managed = true RETURN n.id AS id, n.name AS name'
            )
            for row in stale:
                if row['name'] in keep_names:
                    continue
                # Step 3 removed this node's sync-created edges, so whatever is left is FDE work.
                fde_work = graph.query(
                    f'MATCH (n:{label} {{id: $id}}) '
                    'RETURN n.category IS NOT NULL OR EXISTS { MATCH (n)-[]-() } AS kept',
                    {'id': row['id']},
                )[0]['kept']
                if not fde_work:
                    graph.query(f'MATCH (n:{label} {{id: $id}}) DETACH DELETE n', {'id': row['id']})
                    removed += 1
                else:
                    graph.query(f'MATCH (n:{label} {{id: $id}}) SET n.sc_managed = false', {'id': row['id']})
                    orphaned.append({'id': row['id'], 'label': label, 'name': row['name']})

    return SyncReport(
        data_sources=len(ontology.data_sources),
        entities=len(ontology.entities),
        updated=updated,
        created=created,
        removed=removed,
        orphaned_in_sc=tuple(orphaned),
    )


def _matching_entity(graph, name: str) -> str | None:
    """UUID of the Entity an SC name refers to: the one SC already manages, else the only one so named."""
    rows = graph.query(
        'MATCH (e:Entity {name: $name}) RETURN e.id AS id, e.sc_managed AS managed', {'name': name},
    )
    matches = [row for row in rows if row['managed']] or rows
    if len(matches) > 1:
        raise ValueError(f'Entity name "{name}" matches several nodes ({", ".join(sorted(r["id"] for r in matches))}); '
                         'rename the ones Steering Center does not mean, then import again')
    return matches[0]['id'] if matches else None


def entity_data_sources(graph, entity_name: str) -> list[str]:
    """Return all DataSource names grounding an Entity via STEMS_FROM (1..N supported)."""
    rows = graph.query(
        'MATCH (e:Entity {name: $name})-[r:STEMS_FROM]->(d:DataSource) '
        'RETURN d.name AS name, d.kind AS kind, r.primary AS primary',
        {'name': entity_name},
    )
    rows.sort(key=lambda r: (not bool(r.get('primary')), _DS_PRIORITY.get(r.get('kind', ''), 9), r['name']))
    return [row['name'] for row in rows]


def read_sc_from_graph(graph) -> ScOntology:
    """Read and validate the Steering Center ontology (Entities with STEMS_FROM + their DataSources)."""
    stems_rows = graph.query(
        'MATCH (e:Entity)-[r:STEMS_FROM]->(d:DataSource) '
        'WHERE (e.review IS NULL OR e.review <> "rejected") '
        'AND (d.review IS NULL OR d.review <> "rejected") '
        'RETURN e.id AS ent, d.name AS ds, d.kind AS ds_kind, r.primary AS primary'
    )
    if not stems_rows:
        raise ValueError('No Steering Center ontology is stored in this graph')

    # Pick primary DataSource per Entity (supports 1..N STEMS_FROM in Relate, exports 1 to SC YAML)
    by_ent: dict[str, list[dict[str, Any]]] = {}
    for row in stems_rows:
        by_ent.setdefault(row['ent'], []).append(row)
    stems: dict[str, str] = {}
    for ent_id, candidates in by_ent.items():
        candidates.sort(key=lambda r: (not bool(r.get('primary')), _DS_PRIORITY.get(r.get('ds_kind', ''), 9), r['ds']))
        stems[ent_id] = candidates[0]['ds']

    ds_rows = graph.query(
        'MATCH (d:DataSource) WHERE (d.review IS NULL OR d.review <> "rejected") '
        'RETURN properties(d) AS props ORDER BY d.name'
    )
    ent_rows = graph.query(
        'MATCH (e:Entity) WHERE e.id IN $ids RETURN properties(e) AS props ORDER BY e.name, e.id',
        {'ids': sorted(stems)},
    )

    col_tables = {
        row['col']: row['tbl']
        for row in graph.query(
            'MATCH (c:DataSource)-[:PART_OF]->(t:DataSource) RETURN c.name AS col, t.name AS tbl'
        )
    }
    join_tables: dict[str, list[str]] = {}
    for row in graph.query(
        'MATCH (j:DataSource)-[:JOINS]->(t:DataSource) RETURN j.name AS join, t.name AS tbl ORDER BY t.name'
    ):
        join_tables.setdefault(row['join'], []).append(row['tbl'])

    froms = {
        row['ent']: row['target']
        for row in graph.query('MATCH (e:Entity)-[:FROM]->(t:Entity) WHERE e.kind = "relationship" RETURN e.id AS ent, t.name AS target')
    }
    tos = {
        row['ent']: row['target']
        for row in graph.query('MATCH (e:Entity)-[:TO]->(t:Entity) WHERE e.kind = "relationship" RETURN e.id AS ent, t.name AS target')
    }

    # Include only DataSources used directly by SC Entities or supporting their columns/joins
    ds_by_name = {row['props']['name']: row['props'] for row in ds_rows}
    used_ds = set(stems.values())
    for name in list(used_ds):
        props = ds_by_name.get(name)
        if not props:
            continue
        if props.get('kind') == 'column' and name in col_tables:
            used_ds.add(col_tables[name])
        elif props.get('kind') == 'join':
            used_ds.update(join_tables.get(name, ()))

    data_sources = []
    for row in ds_rows:
        p = row['props']
        name = p['name']
        if name not in used_ds:
            continue
        kind = p['kind']
        data_sources.append(DataSource(
            kind=kind,
            name=name,
            description=p.get('description'),
            table=col_tables.get(name) if kind == 'column' else None,
            tables=tuple(join_tables.get(name, ())) if kind == 'join' else (),
            on=p.get('on') if kind == 'join' else None,
            location=p.get('location') if kind == 'document' else None,
        ))

    entities = []
    for row in ent_rows:
        p = row['props']
        name = p['name']
        kind = p['kind']
        entities.append(Entity(
            kind=kind,
            name=name,
            stems_from=stems[p['id']],
            description=p.get('description') or p.get('summary') or name,
            from_thing=froms.get(p['id']) if kind == 'relationship' else None,
            to_thing=tos.get(p['id']) if kind == 'relationship' else None,
        ))

    ontology = ScOntology(tuple(data_sources), tuple(entities))
    return ontology.assert_valid('stored in this graph')


def read_sc_graph_view(graph) -> dict[str, Any]:
    """Return the Steering Center view of a unified graph plus counts of ignored FDE-only elements.

    Provides both sides of the contract: a valid SC document (when SC entities exist) and an
    explicit breakdown of FDE-only nodes, relationships, and ungrounded FDE entities skipped so
    Steering Center never trips on FDE discovery constraints.
    """
    fde_node_counts: dict[str, int] = {}
    for label in FDE_ONLY_NODE_TYPES:
        rows = graph.query(f'MATCH (n:{label}) RETURN count(n) AS c')
        count = int(rows[0]['c']) if rows else 0
        if count:
            fde_node_counts[label] = count

    fde_rel_counts: dict[str, int] = {}
    for rel in FDE_ONLY_RELATIONS:
        rows = graph.query(f'MATCH ()-[r:{rel}]->() RETURN count(r) AS c')
        count = int(rows[0]['c']) if rows else 0
        if count:
            fde_rel_counts[rel] = count

    ungrounded = graph.query(
        'MATCH (e:Entity) WHERE NOT (e)-[:STEMS_FROM]->(:DataSource) '
        'AND (e.review IS NULL OR e.review <> "rejected") RETURN count(e) AS c'
    )
    ungrounded_entities = int(ungrounded[0]['c']) if ungrounded else 0

    has_sc = has_sc_ontology(graph)
    doc = read_sc_from_graph(graph).to_document() if has_sc else {'dataSources': [], 'entities': []}
    return {
        'has_sc': has_sc,
        'sc_contract': sc_contract(),
        **doc,
        'ignored_fde_only': {
            'nodes': fde_node_counts,
            'relationships': fde_rel_counts,
            'ungrounded_entities': ungrounded_entities,
        },
    }
