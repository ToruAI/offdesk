"""Steering Center ontology layer (DataSource, Entity) and FDE <-> SC bridge in Relate.

Implements the exact Steering Center ontology specification (sda-client-ontology):
- DataSource: table | column | document | join (keyed by name)
- Entity: thing | relationship (keyed by name, stemsFrom exactly one DataSource)
- SC relationships: STEMS_FROM, PART_OF, JOINS, FROM, TO
- Bridge: (:FdeNode)-[:MAPS_TO]->(:Entity | :DataSource)

SC nodes live alongside :FdeNode in the same Relate store without colliding with
FDE discovery nodes, values, or evidence. Importing a new SC ontology replaces only
the SC layer while preserving all :FdeNode records and valid MAPS_TO bridges.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

SC_DATA_SOURCE_KINDS = ('table', 'column', 'document', 'join')
SC_ENTITY_KINDS = ('thing', 'relationship')
SC_LABELS = ('DataSource', 'Entity')
BRIDGE_FORBIDDEN_FDE_TYPES = {'source', 'value'}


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


# Remove YAML 1.1 bool implicit resolvers for yes/no/on/off so `on:` stays a string key.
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
    preserved_bridges: int
    dropped_bridges: tuple[dict[str, str], ...]


def has_sc_ontology(graph) -> bool:
    rows = graph.query('MATCH (n) WHERE "DataSource" IN labels(n) OR "Entity" IN labels(n) RETURN count(n) AS c')
    return bool(rows and rows[0]['c'] > 0)


def sync_sc_to_graph(graph, ontology: ScOntology) -> SyncReport:
    """Atomically replace the SC layer in a Relate Graph while preserving all FDE nodes and valid bridges."""
    ontology.assert_valid('to store')

    existing_bridges = graph.query(
        'MATCH (f:FdeNode)-[r:MAPS_TO]->(sc) '
        'WHERE "Entity" IN labels(sc) OR "DataSource" IN labels(sc) '
        'RETURN f.id AS fde_id, labels(sc) AS sc_labels, sc.name AS sc_name, r.note AS note'
    )

    new_ds_names = {ds.name for ds in ontology.data_sources}
    new_ent_names = {ent.name for ent in ontology.entities}

    preserved = 0
    dropped: list[dict[str, str]] = []

    with graph._transaction():
        # Clear SC layer only (never touches :FdeNode or FDE relationships)
        graph.query('MATCH (n:Entity) DETACH DELETE n')
        graph.query('MATCH (n:DataSource) DETACH DELETE n')

        for ds in ontology.data_sources:
            props: dict[str, Any] = {'name': ds.name, 'kind': ds.kind}
            if ds.description is not None:
                props['description'] = ds.description
            if ds.location is not None:
                props['location'] = ds.location
            if ds.on is not None:
                props['on'] = ds.on
            graph.query('CREATE (d:DataSource) SET d = $props', {'props': props})

        for ds in ontology.data_sources:
            if ds.kind == 'column' and ds.table:
                graph.query(
                    'MATCH (c:DataSource {name: $col}), (t:DataSource {name: $tbl}) '
                    'CREATE (c)-[:PART_OF]->(t)',
                    {'col': ds.name, 'tbl': ds.table},
                )
            elif ds.kind == 'join':
                for tbl in dict.fromkeys(ds.tables):
                    graph.query(
                        'MATCH (j:DataSource {name: $join}), (t:DataSource {name: $tbl}) '
                        'CREATE (j)-[:JOINS]->(t)',
                        {'join': ds.name, 'tbl': tbl},
                    )

        for ent in ontology.entities:
            props = {'name': ent.name, 'kind': ent.kind, 'description': ent.description}
            graph.query('CREATE (e:Entity) SET e = $props', {'props': props})

        for ent in ontology.entities:
            graph.query(
                'MATCH (e:Entity {name: $ent}), (d:DataSource {name: $ds}) '
                'CREATE (e)-[:STEMS_FROM]->(d)',
                {'ent': ent.name, 'ds': ent.stems_from},
            )
            if ent.kind == 'relationship':
                graph.query(
                    'MATCH (e:Entity {name: $ent}), (f:Entity {name: $from}), (t:Entity {name: $to}) '
                    'CREATE (e)-[:FROM]->(f), (e)-[:TO]->(t)',
                    {'ent': ent.name, 'from': ent.from_thing, 'to': ent.to_thing},
                )

        # Re-attach FDE <-> SC bridges whose target still exists
        for row in existing_bridges:
            sc_label = 'Entity' if 'Entity' in row['sc_labels'] else 'DataSource'
            target_set = new_ent_names if sc_label == 'Entity' else new_ds_names
            if row['sc_name'] in target_set:
                graph.query(
                    f'MATCH (f:FdeNode {{id: $fde_id}}), (sc:{sc_label} {{name: $sc_name}}) '
                    'MERGE (f)-[r:MAPS_TO]->(sc) SET r.note = $note',
                    {'fde_id': row['fde_id'], 'sc_name': row['sc_name'], 'note': row.get('note') or ''},
                )
                preserved += 1
            else:
                dropped.append({
                    'fde_id': row['fde_id'],
                    'sc_label': sc_label,
                    'sc_name': row['sc_name'],
                    'note': row.get('note') or '',
                })

    return SyncReport(
        data_sources=len(ontology.data_sources),
        entities=len(ontology.entities),
        preserved_bridges=preserved,
        dropped_bridges=tuple(dropped),
    )


def read_sc_from_graph(graph) -> ScOntology:
    """Read and validate the Steering Center ontology layer stored in a Relate Graph."""
    ds_rows = graph.query('MATCH (d:DataSource) RETURN properties(d) AS props ORDER BY d.name')
    ent_rows = graph.query('MATCH (e:Entity) RETURN properties(e) AS props ORDER BY e.name')
    if not ds_rows and not ent_rows:
        raise ValueError('No Steering Center ontology is stored in this graph')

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

    stems = {
        row['ent']: row['ds']
        for row in graph.query(
            'MATCH (e:Entity)-[:STEMS_FROM]->(d:DataSource) RETURN e.name AS ent, d.name AS ds'
        )
    }
    froms = {
        row['ent']: row['target']
        for row in graph.query('MATCH (e:Entity)-[:FROM]->(t:Entity) RETURN e.name AS ent, t.name AS target')
    }
    tos = {
        row['ent']: row['target']
        for row in graph.query('MATCH (e:Entity)-[:TO]->(t:Entity) RETURN e.name AS ent, t.name AS target')
    }

    data_sources = []
    for row in ds_rows:
        p = row['props']
        name = p['name']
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
            stems_from=stems.get(name, ''),
            description=p.get('description', ''),
            from_thing=froms.get(name) if kind == 'relationship' else None,
            to_thing=tos.get(name) if kind == 'relationship' else None,
        ))

    ontology = ScOntology(tuple(data_sources), tuple(entities))
    return ontology.assert_valid('stored in this graph')


def link_fde_to_sc(graph, fde_node_id: str, sc_label: str, sc_name: str, *, note: str = '') -> dict[str, Any]:
    """Create or update a MAPS_TO bridge from an FDE node to a Steering Center Entity or DataSource."""
    if sc_label not in SC_LABELS:
        raise ValueError(f'sc_label must be one of {", ".join(SC_LABELS)}')
    if not _is_nonempty_str(sc_name):
        raise ValueError('sc_name must be a non-empty string')
    if not isinstance(note, str):
        raise ValueError('note must be a string')

    with graph._transaction():
        fde_node = graph._get(fde_node_id)
        if str(fde_node.type) in BRIDGE_FORBIDDEN_FDE_TYPES:
            raise ValueError(f'Cannot map {fde_node.type} node to Steering Center ontology')
        sc_rows = graph.query(f'MATCH (sc:{sc_label} {{name: $name}}) RETURN sc.name AS name', {'name': sc_name.strip()})
        if not sc_rows:
            raise ValueError(f'Steering Center {sc_label} "{sc_name}" does not exist in this graph')
        graph.query(
            f'MATCH (f:FdeNode {{id: $fde_id}}), (sc:{sc_label} {{name: $sc_name}}) '
            'MERGE (f)-[r:MAPS_TO]->(sc) SET r.note = $note',
            {'fde_id': fde_node.id, 'sc_name': sc_name.strip(), 'note': note.strip()},
        )
    return {'fde_id': fde_node.id, 'fde_name': fde_node.name, 'fde_type': str(fde_node.type),
            'sc_label': sc_label, 'sc_name': sc_name.strip(), 'note': note.strip()}


def unlink_fde_from_sc(graph, fde_node_id: str, sc_label: str, sc_name: str) -> bool:
    """Remove a MAPS_TO bridge between an FDE node and a Steering Center node."""
    if sc_label not in SC_LABELS:
        raise ValueError(f'sc_label must be one of {", ".join(SC_LABELS)}')
    with graph._transaction():
        rows = graph.query(
            f'MATCH (f:FdeNode {{id: $fde_id}})-[r:MAPS_TO]->(sc:{sc_label} {{name: $sc_name}}) '
            'DELETE r RETURN count(r) AS deleted',
            {'fde_id': fde_node_id, 'sc_name': sc_name},
        )
    return bool(rows and rows[0]['deleted'] > 0)


def list_sc_bridges(graph, *, fde_node_id: str | None = None, sc_name: str | None = None) -> list[dict[str, Any]]:
    """List MAPS_TO bridges between FDE nodes and Steering Center nodes."""
    rows = graph.query(
        'MATCH (f:FdeNode)-[r:MAPS_TO]->(sc) '
        'WHERE ("Entity" IN labels(sc) OR "DataSource" IN labels(sc)) '
        'AND ($fde_id IS NULL OR f.id = $fde_id) '
        'AND ($sc_name IS NULL OR sc.name = $sc_name) '
        'RETURN f.id AS fde_id, f.name AS fde_name, labels(f) AS fde_labels, '
        'labels(sc) AS sc_labels, sc.name AS sc_name, sc.kind AS sc_kind, r.note AS note '
        'ORDER BY f.name, sc.name',
        {'fde_id': fde_node_id, 'sc_name': sc_name},
    )
    return [
        {
            'fde_id': row['fde_id'],
            'fde_name': row['fde_name'],
            'fde_type': next((l for l in row['fde_labels'] if l != 'FdeNode'), 'unknown'),
            'sc_label': 'Entity' if 'Entity' in row['sc_labels'] else 'DataSource',
            'sc_name': row['sc_name'],
            'sc_kind': row['sc_kind'],
            'note': row.get('note') or '',
        }
        for row in rows
    ]
