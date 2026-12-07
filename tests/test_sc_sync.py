"""Tests for Steering Center ontology alignment, validation, two-layer Relate sync, CLI and MCP."""
import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.mcp.server import create_server
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph
from tools.ontology.sc import (
    dump_sc_yaml,
    has_sc_ontology,
    link_fde_to_sc,
    list_sc_bridges,
    load_sc_yaml,
    parse_sc_document,
    read_sc_from_graph,
    sync_sc_to_graph,
    unlink_fde_from_sc,
)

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
    description: Jedno zamówienie klienta.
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


class ScOntologyTests(unittest.TestCase):
    def test_valid_sc_yaml_round_trip_and_supporting_table_rule(self):
        # Table `klienci` is only used via join (no direct Entity stemsFrom it) -> still valid!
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
                {'kind': 'table', 'name': 't1'},  # duplicate
                {'kind': 'table', 'name': 'unused_tbl'},  # unused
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
        issues = ont.violations()
        joined = '\n'.join(issues)
        self.assertIn('DataSource name "t1" is used more than once.', joined)
        self.assertIn('Entity name "E1" is used more than once.', joined)
        self.assertIn('unused_tbl', joined)
        self.assertIn('bad_col', joined)
        self.assertIn('bad_join', joined)
        self.assertIn('missing_ds', joined)
        self.assertIn('NotAThing', joined)
        with self.assertRaises(ValueError):
            ont.assert_valid('in test')

    def test_two_layer_sync_preserves_fde_nodes_and_tracks_bridges(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = Path(tmp)
            with Graph(workspace.graph_path(client)) as graph:
                src = graph.add_node('Wywiad', TYPES.SOURCE, {
                    'kind': 'fde_note', 'date': '2026-12-07',
                    'provenance': 'Notatka FDE', 'body': 'ERP trzyma zamówienia i klientów. Problem z opóźnieniami.',
                })
                sys_node = graph.add_node('ERP', TYPES.SYSTEM, {}, source=src.id, quote='ERP trzyma zamówienia')
                prob = graph.add_node('Opóźnienia', TYPES.PROBLEM, {}, source=src.id, quote='Problem z opóźnieniami.')

                self.assertFalse(has_sc_ontology(graph))
                ont1 = load_sc_yaml(SAMPLE_SC_YAML)
                r1 = sync_sc_to_graph(graph, ont1)
                self.assertEqual((r1.data_sources, r1.entities, r1.preserved_bridges), (5, 5, 0))
                self.assertTrue(has_sc_ontology(graph))

                # Read back from Relate and verify exact match
                stored = read_sc_from_graph(graph)
                self.assertEqual(len(stored.data_sources), 5)
                self.assertEqual(len(stored.entities), 5)

                # Bridge FDE nodes to SC Entity and DataSource
                link_fde_to_sc(graph, sys_node.id, 'Entity', 'Zamówienie', note='ERP zapisuje zamówienia')
                link_fde_to_sc(graph, sys_node.id, 'Entity', 'Klient', note='ERP ma klientów')
                link_fde_to_sc(graph, prob.id, 'DataSource', 'zamowienia', note='widać w tabeli')
                self.assertEqual(len(list_sc_bridges(graph)), 3)

                # Cannot bridge source or value nodes
                with self.assertRaises(ValueError):
                    link_fde_to_sc(graph, src.id, 'Entity', 'Zamówienie')

                # Sync updated SC ontology where Klient is removed and Faktura is added
                ont2 = load_sc_yaml(UPDATED_SC_YAML)
                r2 = sync_sc_to_graph(graph, ont2)
                self.assertEqual((r2.data_sources, r2.entities), (3, 3))
                self.assertEqual(r2.preserved_bridges, 2)  # Zamówienie + zamowienia preserved
                self.assertEqual(len(r2.dropped_bridges), 1)  # Klient dropped and reported
                self.assertEqual(r2.dropped_bridges[0]['sc_name'], 'Klient')

                # FDE nodes untouched!
                self.assertEqual(len(graph.find_nodes(type=TYPES.SYSTEM)), 1)
                self.assertEqual(len(graph.find_nodes(type=TYPES.PROBLEM)), 1)
                self.assertEqual(len(graph.find_nodes(type=TYPES.SOURCE)), 1)

                # Unlink works
                self.assertTrue(unlink_fde_from_sc(graph, prob.id, 'DataSource', 'zamowienia'))
                self.assertEqual(len(list_sc_bridges(graph)), 1)

    def test_cli_and_mcp_sc_sync(self):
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
            self.assertIn('Synced SC layer: 5 dataSources, 5 entities', run_cli('import', str(sc_file)))
            run_cli('export', '--out', str(out_file))
            exported = load_sc_yaml(out_file)
            self.assertEqual(len(exported.data_sources), 5)
            self.assertEqual(len(exported.entities), 5)
            status = json.loads(run_cli('status'))
            self.assertTrue(status['has_sc'])
            self.assertEqual(status['entities'], 5)

            # MCP read + bridge
            with Graph(workspace.graph_path(client)) as graph:
                src = graph.add_node('Note', TYPES.SOURCE, {
                    'kind': 'fde_note', 'date': '2026-12-07',
                    'provenance': 'Test', 'body': 'System ERP.',
                })
                erp = graph.add_node('ERP', TYPES.SYSTEM, {}, source=src.id, quote='System ERP.')

            srv = create_server(client)

            async def call():
                res1 = await srv.call_tool('link_to_sc', {
                    'node': erp.id, 'sc_label': 'Entity', 'sc_name': 'Zamówienie', 'note': 'via MCP',
                })
                res2 = await srv.call_tool('get_sc_ontology', {})
                return res1, res2

            _, sc_res = asyncio.run(call())
            payload = json.loads(sc_res[0].text) if isinstance(sc_res, list) else json.loads(sc_res[0][0].text)
            self.assertTrue(payload['has_sc'])
            self.assertEqual(len(payload['bridges']), 1)
            self.assertEqual(payload['bridges'][0]['sc_name'], 'Zamówienie')


if __name__ == '__main__':
    unittest.main()
