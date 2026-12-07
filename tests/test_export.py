"""One-way YAML export of a client graph: uv run python -m unittest tests.test_export."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from tools import workspace
from tools.export import export
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph

ROOT = Path(__file__).resolve().parents[1]
BODY = 'Zażółć gęślą jaźń: koszt # 12 wizyt.\nDruga linia.'
QUOTE = 'koszt # 12 wizyt.'


class ExportContract(unittest.TestCase):
    def setUp(self):
        self.client = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Wizyta', TYPES.SOURCE, {
                'kind': 'interview', 'body': BODY, 'date': '2026-11-14',
                'provenance': 'Nagranie wizyty 1', 'consent': True,
            })
            department = graph.add_node('Serwis', TYPES.ENTITY, {'category': 'department'}, source=source.id, quote=QUOTE)
            problem = graph.add_node('Powroty', TYPES.PROBLEM, {}, source=source.id, quote='Druga linia.')
            graph.link_node(problem.id, department.id, RELATIONS.AFFECTS,
                            source_id=source.id, quote=QUOTE, first_hand=True)
            value = graph.add_value(problem.id, 'frequency', {
                'low': 12, 'high': 12, 'unit': 'visits/year', 'basis': 'stated', 'author': 'fde-agent',
            }, source=source.id, quote=QUOTE)
        self.ids = {'source': source.id, 'department': department.id,
                    'problem': problem.id, 'value': value.id}

    def run_cli(self, client):
        return subprocess.run([sys.executable, '-m', 'tools.export', str(client)],
                              cwd=ROOT, capture_output=True, text=True, timeout=30)

    def test_cli_writes_every_node_and_relationship(self):
        result = self.run_cli(self.client)
        self.assertEqual(result.returncode, 0, result.stderr)
        path = self.client / 'graph.yaml'
        text = path.read_text(encoding='utf-8')
        self.assertIn('Zażółć gęślą jaźń', text)
        document = yaml.safe_load(text)

        with workspace.open_graph(self.client) as graph:
            stored = graph.query('MATCH (n:FdeNode) RETURN n.id AS id, labels(n) AS labels, n.name AS name')
            edges = graph.query('MATCH ()-[r]->() RETURN count(r) AS n')[0]['n']
        self.assertEqual(
            sorted((n['id'], n['type'], n['name']) for n in document['nodes']),
            sorted((row['id'], next(l for l in row['labels'] if l != 'FdeNode'), row['name']) for row in stored),
        )
        source = next(n for n in document['nodes'] if n['id'] == self.ids['source'])
        self.assertEqual(source['body'], BODY)

        relationships = document['relationships']
        self.assertEqual(len(relationships), edges)
        self.assertIn({'type': 'AFFECTS', 'from': self.ids['problem'], 'to': self.ids['department'],
                       'first_hand': True, 'quote': QUOTE, 'source_id': self.ids['source']}, relationships)
        self.assertIn({'type': 'HAS_VALUE', 'from': self.ids['problem'], 'to': self.ids['value']}, relationships)
        for node, quote in (('department', QUOTE), ('problem', 'Druga linia.'), ('value', QUOTE)):
            self.assertIn({'type': 'SOURCED_FROM', 'from': self.ids[node], 'to': self.ids['source'],
                           'quote': quote}, relationships)

    def test_export_is_deterministic_and_read_only(self):
        before = workspace.revision(self.client)
        texts = []
        for _ in range(2):
            with workspace.open_graph(self.client) as graph:
                texts.append(export(graph))
        self.assertEqual(texts[0], texts[1])
        self.assertEqual(workspace.revision(self.client), before)

    def test_missing_graph_fails_without_creating_a_store(self):
        empty = Path(self.enterContext(tempfile.TemporaryDirectory()))
        result = self.run_cli(empty)
        self.assertEqual(result.returncode, 1)
        self.assertIn('ERROR:', result.stderr)
        self.assertEqual(list(empty.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
