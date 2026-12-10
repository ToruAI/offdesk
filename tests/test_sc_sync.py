"""Tests for the unified Steering Center + FDE graph: validation, upsert sync, 1..N STEMS_FROM, CLI and MCP."""
import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.mcp.server import create_server
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph
from tools.ontology.sc import (
    dump_sc_yaml,
    entity_data_sources,
    has_sc_ontology,
    load_sc_yaml,
    parse_sc_document,
    read_sc_from_graph,
    sync_sc_to_graph,
)
from tools.workflow import EngagementWorkflow

SAMPLE_SC_YAML = """
dataSources:
  - kind: table
    name: zamowienia
    description: Zamówienia klientów.
  - kind: table
    name: klienci
    description: Klienci firmy.
  - kind: column
    name: wartosc_netto
    table: zamowienia
    description: Wartość netto zamówienia.
  - kind: join
    name: zamowienia_klienci
    tables: [zamowienia, klienci]
    on: zamowienia.klient_id = klienci.id
  - kind: document
    name: DOC-cennik
    location: Dysk/cennik.pdf
    description: Cennik katalogowy.
entities:
  - kind: thing
    name: Zamówienie
    stemsFrom: zamowienia
    description: Jedno zamówienie klienta.
  - kind: thing
    name: Klient
    stemsFrom: klienci
    description: Firma zamawiająca.
  - kind: thing
    name: Sprzedaż netto
    stemsFrom: wartosc_netto
    description: Suma wartości netto zamówień.
  - kind: thing
    name: Cennik
    stemsFrom: DOC-cennik
    description: Cennik z rabatami.
  - kind: relationship
    name: Zamówienie klienta
    stemsFrom: zamowienia_klienci
    from: Zamówienie
    to: Klient
    description: Każde zamówienie należy do jednego klienta.
"""

UPDATED_SC_YAML = """
dataSources:
  - kind: table
    name: zamowienia
    description: Zamówienia klientów (zaktualizowane).
  - kind: table
    name: faktury
    description: Faktury wystawione.
  - kind: join
    name: zamowienia_faktury
    tables: [zamowienia, faktury]
    on: faktury.zamowienie_id = zamowienia.id
entities:
  - kind: thing
    name: Zamówienie
    stemsFrom: zamowienia
    description: Jedno zamówienie klienta (nowy opis).
  - kind: thing
    name: Faktura
    stemsFrom: faktury
    description: Faktura sprzedażowa.
  - kind: relationship
    name: Faktura do zamówienia
    stemsFrom: zamowienia_faktury
    from: Faktura
    to: Zamówienie
    description: Powiązanie faktury z zamówieniem.
"""


class UnifiedScOntologyTests(unittest.TestCase):
    def test_valid_sc_yaml_round_trip_and_supporting_table_rule(self):
        yaml_text = """
dataSources:
  - kind: table
    name: zamowienia
  - kind: table
    name: klienci
  - kind: join
    name: zamowienia_klienci
    tables: [zamowienia, klienci]
    on: zamowienia.klient_id = klienci.id
entities:
  - kind: thing
    name: Zamówienie
    stemsFrom: zamowienia
    description: Zamówienie.
  - kind: thing
    name: Klient z zamówienia
    stemsFrom: zamowienia_klienci
    description: Klient przez join.
"""
        ont = load_sc_yaml(yaml_text)
        self.assertEqual(ont.violations(), [])
        reparsed = load_sc_yaml(dump_sc_yaml(ont))
        self.assertEqual(reparsed.to_document(), ont.to_document())

    def test_violations_collects_all_broken_rules_at_once(self):
        doc = {
            'dataSources': [
                {'kind': 'table', 'name': 't1'},
                {'kind': 'table', 'name': 't1'},
                {'kind': 'table', 'name': 'unused_tbl'},
                {'kind': 'column', 'name': 'bad_col', 'table': 'missing_tbl'},
                {'kind': 'join', 'name': 'bad_join', 'tables': ['t1'], 'on': '1=1'},
            ],
            'entities': [
                {'kind': 'thing', 'name': 'E1', 'stemsFrom': 't1', 'description': 'ok'},
                {'kind': 'thing', 'name': 'E1', 'stemsFrom': 'missing_ds', 'description': 'dup'},
                {'kind': 'relationship', 'name': 'R1', 'stemsFrom': 'bad_join',
                 'from': 'E1', 'to': 'NotAThing', 'description': 'bad end'},
            ],
        }
        ont = parse_sc_document(doc)
        joined = '\n'.join(ont.violations())
        for needle in ('DataSource name "t1" is used more than once.',
                       'Entity name "E1" is used more than once.',
                       'unused_tbl', 'bad_col', 'bad_join', 'missing_ds', 'NotAThing'):
            self.assertIn(needle, joined)

    def test_unified_upsert_preserves_uuid_category_fde_edges_and_multi_stems_from(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp)
            with Graph(workspace.graph_path(client)) as graph:
                self.assertFalse(has_sc_ontology(graph))
                r1 = sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
                self.assertEqual((r1.data_sources, r1.entities, r1.created, r1.updated), (5, 5, 10, 0))
                self.assertTrue(has_sc_ontology(graph))

                # Uncategorized SC entities produce NO false FDE per-node gaps
                gaps_before = EngagementWorkflow(graph).gaps()
                self.assertEqual(gaps_before, ['No company node yet: start with guidelines/start.md.'])

                # Attach FDE evidence, category, extra STEMS_FROM, and a problem directly to SC Entities
                zam = graph.find_nodes(name='Zamówienie', type=TYPES.ENTITY)[0]
                klient = graph.find_nodes(name='Klient', type=TYPES.ENTITY)[0]
                cennik_ds = graph.find_nodes(name='DOC-cennik', type=TYPES.DATA_SOURCE)[0]

                src = graph.add_node('Wywiad', TYPES.SOURCE, {
                    'kind': 'fde_note', 'date': '2026-12-07',
                    'provenance': 'Notatka FDE', 'body': 'Opóźnienia w zamówieniach i problemy u klientów.',
                })
                graph.update_node(zam.id, {'category': 'process'})
                # Add a second STEMS_FROM DataSource to Zamówienie (1..N supported!)
                graph.link_node(zam.id, cennik_ds.id, RELATIONS.STEMS_FROM)
                self.assertEqual(entity_data_sources(graph, 'Zamówienie'), ['zamowienia', 'DOC-cennik'])

                prob = graph.add_node('Opóźnienia', TYPES.PROBLEM, {}, source=src.id, quote='Opóźnienia w zamówieniach')
                graph.link_node(prob.id, zam.id, RELATIONS.AFFECTS, source_id=src.id, quote='Opóźnienia w zamówieniach')
                graph.link_node(prob.id, klient.id, RELATIONS.AFFECTS, source_id=src.id, quote='problemy u klientów')

                # Now sync updated SC ontology: Zamówienie updated, Klient removed from SC (has FDE link!), Cennik removed (no FDE link)
                r2 = sync_sc_to_graph(graph, load_sc_yaml(UPDATED_SC_YAML))
                self.assertEqual((r2.data_sources, r2.entities), (3, 3))

                # Zamówienie kept its exact UUID, category, updated SC description, and problem edge!
                zam_after = graph.find_nodes(name='Zamówienie', type=TYPES.ENTITY)[0]
                self.assertEqual(zam_after.id, zam.id)
                self.assertEqual(zam_after.properties['category'], 'process')
                self.assertEqual(zam_after.properties['description'], 'Jedno zamówienie klienta (nowy opis).')

                # Klient had FDE problem edge -> NOT deleted, reported as orphaned_in_sc!
                orphaned_names = {o['name'] for o in r2.orphaned_in_sc}
                self.assertIn('Klient', orphaned_names)
                self.assertEqual(len(graph.find_nodes(name='Klient', type=TYPES.ENTITY)), 1)

                # Cennik (Entity) had NO FDE edges -> cleanly removed!
                self.assertEqual(graph.find_nodes(name='Cennik', type=TYPES.ENTITY), [])

                # Problem still directly affects Zamówienie in the unified graph
                affected = graph.query(
                    'MATCH (p:problem {id: $pid})-[:AFFECTS]->(e:Entity) RETURN e.name AS name ORDER BY name',
                    {'pid': prob.id},
                )
                self.assertEqual([r['name'] for r in affected], ['Klient', 'Zamówienie'])

                # Export produces valid SC YAML (ignoring orphaned Klient without STEMS_FROM)
                exported = read_sc_from_graph(graph)
                self.assertEqual({e.name for e in exported.entities}, {'Zamówienie', 'Faktura', 'Faktura do zamówienia'})

    def test_import_keeps_fde_structure_and_nodes_with_any_fde_work(self):
        with Graph() as graph:
            sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
            note = 'Arkusz ma kolumnę rabat. Cennik jest częścią oferty.'
            src = graph.add_node('Notatka', TYPES.SOURCE, {
                'kind': 'fde_note', 'date': '2026-12-07', 'provenance': 'FDE', 'body': note})
            evidence = {'source': src.id, 'quote': 'Arkusz ma kolumnę rabat.'}
            table = graph.add_node('arkusz', TYPES.DATA_SOURCE, {'kind': 'table'}, **evidence)
            column = graph.add_node('rabat', TYPES.DATA_SOURCE, {'kind': 'column'}, **evidence)
            graph.link_node(column.id, table.id, RELATIONS.PART_OF, source_id=src.id, quote=evidence['quote'])
            order = graph.find_nodes(name='Zamówienie', type=TYPES.ENTITY)[0]
            doc = graph.find_nodes(name='DOC-cennik', type=TYPES.DATA_SOURCE)[0]
            graph.link_node(order.id, doc.id, RELATIONS.STEMS_FROM)
            price_list = graph.find_nodes(name='Cennik', type=TYPES.ENTITY)[0]
            graph.link_node(price_list.id, order.id, RELATIONS.PART_OF,
                            source_id=src.id, quote='Cennik jest częścią oferty.')
            sales = graph.find_nodes(name='Sprzedaż netto', type=TYPES.ENTITY)[0]
            graph.update_node(sales.id, {'category': 'metric'})

            report = sync_sc_to_graph(graph, load_sc_yaml(UPDATED_SC_YAML))

            self.assertEqual({o['name'] for o in report.orphaned_in_sc}, {'DOC-cennik', 'Cennik', 'Sprzedaż netto'})
            self.assertEqual(entity_data_sources(graph, 'Zamówienie'), ['zamowienia', 'DOC-cennik'])
            kept = graph.query('MATCH (a)-[:PART_OF]->(b) RETURN a.name AS a, b.name AS b ORDER BY a')
            self.assertEqual([(row['a'], row['b']) for row in kept], [('Cennik', 'Zamówienie'), ('rabat', 'arkusz')])
            self.assertEqual({e.name for e in read_sc_from_graph(graph).entities},
                             {'Zamówienie', 'Faktura', 'Faktura do zamówienia'})

    def test_repeated_entity_names_are_never_merged_by_import(self):
        with Graph() as graph:
            src = graph.add_node('Notatka', TYPES.SOURCE, {
                'kind': 'fde_note', 'date': '2026-12-07', 'provenance': 'FDE', 'body': 'Klient'})

            def add():
                return graph.add_node('Klient', TYPES.ENTITY, {}, source=src.id, quote='Klient')

            first, second = add(), add()
            with self.assertRaisesRegex(ValueError, 'matches several nodes'):
                sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
            self.assertFalse(has_sc_ontology(graph))  # the failed import left nothing behind
            self.assertEqual(graph.find_nodes(type=TYPES.DATA_SOURCE), [])

            graph.update_node(second.id, {'name': 'Klient detaliczny'})
            sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
            third = add()  # later namesake: SC keeps meaning the node it already manages
            sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
            nodes = {n.id: n for n in graph.find_nodes(name='Klient', type=TYPES.ENTITY)}
            self.assertEqual(set(nodes), {first.id, third.id})
            self.assertTrue(nodes[first.id].properties['sc_managed'])
            self.assertNotIn('sc_managed', nodes[third.id].properties)
            self.assertEqual(len(read_sc_from_graph(graph).entities), 5)

    def test_cli_and_mcp_unified_sc_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp) / 'client'
            client.mkdir()
            sc_file = Path(tmp) / 'sc.yaml'
            sc_file.write_text(SAMPLE_SC_YAML, encoding='utf-8')
            out_file = Path(tmp) / 'exported.yaml'
            root = Path(__file__).resolve().parents[1]

            def run_cli(*args):
                res = subprocess.run([sys.executable, '-m', 'tools.sc_sync', str(client), *args],
                                     cwd=root, capture_output=True, text=True, timeout=30)
                self.assertEqual(res.returncode, 0, (args, res.stdout, res.stderr))
                return res.stdout

            self.assertIn('OK: 5 dataSources, 5 entities', run_cli('check', str(sc_file)))
            self.assertIn('Synced SC ontology: 5 dataSources, 5 entities', run_cli('import', str(sc_file)))
            run_cli('export', '--out', str(out_file))
            exported = load_sc_yaml(out_file)
            self.assertEqual(len(exported.data_sources), 5)
            self.assertEqual(len(exported.entities), 5)
            status = json.loads(run_cli('status'))
            self.assertTrue(status['has_sc'])
            self.assertEqual(status['entities'], 5)

            srv = create_server(client)

            async def call():
                return await srv.call_tool('get_sc_ontology', {})

            sc_res = asyncio.run(call())
            payload = json.loads(sc_res[0].text) if isinstance(sc_res, list) else json.loads(sc_res[0][0].text)
            self.assertTrue(payload['has_sc'])
            self.assertEqual(payload['entityDataSources']['Zamówienie'], ['zamowienia'])
            self.assertEqual(payload['scContract']['ignoreFlag'], 'fde_only')

            contract = json.loads(run_cli('contract'))
            self.assertEqual(contract['ignoreFlag'], 'fde_only')
            self.assertIn('problem', contract['ignoreNodes'])
            self.assertIn('AFFECTS', contract['ignoreRelationships'])
            json_view = json.loads(run_cli('export', '--json-view', '--out', '-'))
            self.assertTrue(json_view['has_sc'])
            self.assertEqual(len(json_view['entities']), 5)
            self.assertIn('ignored_fde_only', json_view)

    def test_ontology_and_sc_contract_mark_fde_only_elements(self):
        from tools.ontology.sc import (
            FDE_ONLY_NODE_TYPES,
            FDE_ONLY_RELATIONS,
            SC_CORE_NODE_TYPES,
            SC_CORE_RELATIONS,
            read_sc_graph_view,
            sc_contract,
        )
        with Graph() as graph:
            doc = json.loads(graph.ontology('json'))
            self.assertEqual(doc['extensions']['custom']['sc_ignore_flag'], 'fde_only')
            for label in FDE_ONLY_NODE_TYPES:
                self.assertTrue(doc['nodes'][label]['extensions']['custom']['fde_only'], label)
            for label in SC_CORE_NODE_TYPES:
                self.assertFalse(doc['nodes'][label]['extensions']['custom']['fde_only'], label)
            for rel in FDE_ONLY_RELATIONS:
                self.assertTrue(doc['relationships'][rel]['extensions']['custom']['fde_only'], rel)
            for rel in SC_CORE_RELATIONS:
                self.assertFalse(doc['relationships'][rel]['extensions']['custom']['fde_only'], rel)
            self.assertTrue(doc['nodes']['Entity']['properties']['category']['extensions']['custom']['fde_only'])
            self.assertTrue(doc['nodes']['Entity']['properties']['journey_step']['extensions']['custom']['fde_only'])

            sync_sc_to_graph(graph, load_sc_yaml(SAMPLE_SC_YAML))
            src = graph.add_node('Note', TYPES.SOURCE, {
                'kind': 'fde_note', 'date': '2026-12-09', 'provenance': 'FDE', 'body': 'Delayed order.',
            })
            prob = graph.add_node('Delay', TYPES.PROBLEM, {}, source=src.id, quote='Delayed order.')
            zam = graph.find_nodes(name='Zamówienie', type=TYPES.ENTITY)[0]
            graph.link_node(prob.id, zam.id, RELATIONS.AFFECTS, source_id=src.id, quote='Delayed order.')
            person = graph.add_node('Jan', TYPES.ENTITY, {'category': 'person'}, source=src.id, quote='Delayed order.')
            self.assertIsNotNone(person.id)
            view = read_sc_graph_view(graph)
            self.assertTrue(view['has_sc'])
            self.assertEqual(view['sc_contract'], sc_contract())
            self.assertEqual(view['ignored_fde_only']['nodes']['problem'], 1)
            self.assertEqual(view['ignored_fde_only']['nodes']['source'], 1)
            self.assertEqual(view['ignored_fde_only']['relationships']['AFFECTS'], 1)
            self.assertEqual(view['ignored_fde_only']['ungrounded_entities'], 1)


if __name__ == '__main__':
    unittest.main()
