"""Real graph/render CLI contracts: uv run python -m unittest tests.test_render."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import workspace
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph


RENDER = Path(__file__).resolve().parents[1] / 'tools' / 'render.py'
QUOTE = 'The export records twelve return visits with a documented annual cost.'


class GraphCLIContract(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.client = Path(self.directory)
        (self.client / 'fde.json').write_text('{"language": "en"}', encoding='utf-8')

    def run_cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, '-B', str(RENDER), str(self.client), *args],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, status, (args, result.stdout, result.stderr))
        return result

    def stage(self, *, status=0):
        return json.loads(self.run_cli('--stage', status=status).stdout.splitlines()[0])

    def html(self, mode):
        path = self.client / f'{mode}.html'
        self.run_cli('--mode', mode, '--out', str(path))
        document = path.read_text(encoding='utf-8')
        data = json.loads(re.search(
            r'<script id="data" type="application/json">(.*?)</script>', document, re.S,
        )[1])
        return {n['id']: n for n in data['nodes']}, data['edges'], document

    def populate(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Order export', TYPES.SOURCE, {
                'kind': 'data', 'body': 'Full source context. ' * 400 + QUOTE,
                'date': '2026-11-10', 'provenance': 'ERP export orders.csv',
            })
            self.source = source.id

            def add(name, node_type, **meta):
                node = graph.add_node(name, node_type, meta, source=source.id, quote=QUOTE)
                graph.update_node(node.id, {'review': 'approved'})
                return node.id

            self.company = add('Client', TYPES.ENTITY, category='company')
            self.process = add('Installation', TYPES.ENTITY, category='process', journey_step=1, body='The full process description.')
            self.system = add('Schedule', TYPES.ENTITY, category='system', access='CSV export')
            self.owner = add('Owner', TYPES.ENTITY, category='person', influence='decider')
            self.problem = add('Returns', TYPES.PROBLEM, kind='persistent',
                               baseline='No repeat visits', unit_of_occurrence='One return visit',
                               symptom='Customers call us back.')
            for start, end, relation in (
                    (self.process, self.system, RELATIONS.USES),
                    (self.problem, self.process, RELATIONS.AFFECTS),
                    (self.owner, self.process, RELATIONS.OWNS),
                    (self.owner, self.problem, RELATIONS.OWNS),
                    (self.owner, self.problem, RELATIONS.DECIDES_ON)):
                graph.link_node(start, end, relation, source_id=source.id, quote=QUOTE, first_hand=True)
            self.values = {}
            for kind, amount, unit in (
                    ('annual_loss', 987654, 'PLN/year'),
                    ('frequency', 12, 'visits/year'),
                    ('cost_per_occurrence', 100, 'PLN/visit')):
                value = graph.add_value(self.problem, kind, {
                    'low': amount, 'high': amount, 'unit': unit, 'basis': 'data', 'author': 'analyst',
                }, source=source.id, quote=QUOTE)
                graph.update_node(value.id, {'review': 'approved'})
                self.values[kind] = value.id

    def confirm(self, graph, kind):
        graph.update_node(self.values[kind], {
            'verdict': 'confirmed', 'verified_by': 'reviewer',
            'verification_source': self.source, 'verification_quote': QUOTE,
        })

    def store_files(self):
        path = workspace.graph_path(self.client)
        return {str(file.relative_to(path)): (file.read_bytes(), file.stat().st_mtime_ns)
                for file in path.rglob('*') if file.is_file()}

    def test_missing_store_is_empty_start_and_json_is_removed(self):
        revision = workspace.revision(self.client)
        stage = self.stage()
        self.assertEqual(stage['stage'], 'start')
        self.assertNotIn('model_errors', stage)
        lines = self.run_cli('--check').stdout.splitlines()
        self.assertEqual(lines[0], f'{len(lines) - 1} gaps')
        self.assertTrue(all(line.startswith('GAP    ') for line in lines[1:]))
        nodes, edges, document = self.html('work')
        self.assertEqual((nodes, edges), ({}, []))
        self.assertIn('No problems yet.', document)
        self.assertIn('The model is empty', document)
        self.assertFalse(workspace.graph_path(self.client).exists())
        self.assertEqual(workspace.revision(self.client), revision)
        result = self.run_cli('--json', status=2)
        self.assertIn('unrecognized arguments: --json', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_the_same_link_from_two_people_is_one_link_with_both_sources(self):
        self.populate()
        with Graph(workspace.graph_path(self.client)) as graph:
            other = graph.add_node('Second talk', TYPES.SOURCE, {'kind': 'fde_note', 'body': 'We plan it in the schedule.',
                                                                 'date': '2026-11-12', 'provenance': 'notes'}).id
            graph.link_node(self.process, self.system, RELATIONS.USES, source_id=other, quote='We plan it in the schedule', review='proposed')
        _, edges, _ = self.html('work')
        (uses,) = [e for e in edges if e['r'] == 'USES']
        self.assertEqual(sorted(x['name'] for x in uses['src']), ['Order export', 'Second talk'])
        self.assertNotIn('review', uses)  # one of them is already known
        _, edges, document = self.html('client')
        self.assertEqual([e for e in edges if e['r'] == 'USES'], [{'s': self.process, 'r': 'USES', 't': self.system}])
        self.assertNotIn('We plan it', document)

    def test_visibility_evidence_blueprint_and_separate_value_nodes(self):
        self.populate()
        self.run_cli('--check')
        work, edges, document = self.html('work')
        self.assertEqual(work[self.process]['name'], 'Installation')
        self.assertEqual(work[self.process]['body'], 'The full process description.')
        self.assertTrue(work[self.source]['body'].endswith(QUOTE))
        self.assertGreater(len(work[self.source]['body']), 1500)
        self.assertIn({'s': self.problem, 'r': 'HAS_VALUE', 't': self.values['annual_loss']}, edges)
        (uses,) = [e for e in edges if e['r'] == 'USES']
        self.assertEqual((uses['s'], uses['t'], [x['name'] for x in uses['src']]), (self.process, self.system, ['Order export']))
        self.assertIn({'s': self.problem, 'r': 'SOURCED_FROM', 't': self.source}, edges)
        self.assertIn('id="graph"', document)
        self.assertIn('987 654', document)
        self.assertIn(QUOTE, document)
        self.assertIn('ERP export orders.csv', document)
        self.assertEqual(work[self.values['annual_loss']]['sources'][0]['source'], self.source)
        self.assertEqual(work[self.values['annual_loss']]['basis'], 'data')
        public, _, document = self.html('client')
        self.assertIn(self.problem, public)
        self.assertNotIn(self.source, public)
        self.assertNotIn(self.values['annual_loss'], public)
        self.assertNotIn('987 654', document)
        self.assertNotIn('987654', document)
        self.assertIn('unknown', document)
        with Graph(workspace.graph_path(self.client)) as graph:
            self.confirm(graph, 'annual_loss')
            graph.update_node(self.values['annual_loss'], {'review': 'proposed'})
        self.assertNotIn(self.values['annual_loss'], self.html('client')[0])
        self.assertIn(self.values['annual_loss'], self.html('work')[0])
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.update_node(self.values['annual_loss'], {'review': 'approved'})
        public, _, document = self.html('client')
        self.assertIn(self.values['annual_loss'], public)
        self.assertIn('987 654', document)
        self.assertIn(QUOTE, document)
        self.assertIn('Order export', document)
        self.assertEqual(public[self.values['annual_loss']]['basis'], 'data')
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.update_node(self.values['annual_loss'], {'review': 'rejected'})
        self.assertNotIn(self.values['annual_loss'], self.html('client')[0])
        self.assertNotIn(self.values['annual_loss'], self.html('work')[0])
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.update_node(self.problem, {'review': 'proposed'})
        self.assertNotIn(self.problem, self.html('client')[0])
        self.assertIn(self.problem, self.html('work')[0])
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.update_node(self.problem, {'review': 'rejected'})
        self.assertNotIn(self.problem, self.html('work')[0])
        self.assertNotIn(self.values['frequency'], self.html('work')[0])

    def test_artifact_cannot_rank_and_zero_is_not_unknown(self):
        self.populate()
        with Graph(workspace.graph_path(self.client)) as graph:
            artifact = graph.add_node('Artifact problem', TYPES.PROBLEM, {}, source=self.source, quote=QUOTE)
            graph.update_node(artifact.id, {'review': 'approved'})
            value = graph.add_value(artifact.id, 'annual_loss', {
                'low': 9999999, 'high': 9999999, 'unit': 'PLN/year', 'basis': 'data', 'author': 'analyst',
            }, source=self.source, quote=QUOTE)
            graph.update_node(value.id, {'review': 'approved', 'verdict': 'artifact'})
            graph.link_node(artifact.id, self.process, RELATIONS.AFFECTS, source_id=self.source, quote=QUOTE)
            graph.update_node(self.values['annual_loss'], {'low': 0, 'high': 0})
            self.confirm(graph, 'annual_loss')
        for mode in ('work', 'client'):
            nodes, _, document = self.html(mode)
            cards = re.findall(r'<article class="card" data-id="([^"]+)"', document)
            self.assertLess(cards.index(self.problem), cards.index(artifact.id))
            self.assertIn('0 PLN/year', document)
            self.assertEqual(nodes[self.problem]['amount'], '0 PLN/year')
            self.assertIsNone(nodes[artifact.id]['amount'])
            self.assertNotIn('9 999 999', document)
            if mode == 'client':
                self.assertNotIn(value.id, nodes)
            else:
                self.assertEqual(nodes[value.id]['verdict'], 'artifact')

    def test_stages_persistence_and_read_only_consumers(self):
        self.populate()
        self.assertEqual(self.stage()['stage'], 'questions')
        with Graph(workspace.graph_path(self.client)) as graph:
            self.confirm(graph, 'frequency')
        self.assertEqual(self.stage()['poc_ready'], ['Returns'])
        self.assertEqual(self.stage()['stage'], 'poc')
        questions = self.client / 'questions'
        questions.mkdir()
        (questions / '2026-11-17-owner.md').write_text('Questions', encoding='utf-8')
        self.assertEqual(self.stage()['stage'], 'before-visit')
        raw = self.client / 'raw'
        raw.mkdir()
        (raw / '2026-11-18-0900.webm').touch()
        self.assertEqual(self.stage()['stage'], 'after-visit')
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.add_node('Second visit', TYPES.SOURCE, {
                'kind': 'interview', 'date': '2026-11-18', 'body': QUOTE,
                'provenance': 'raw/2026-11-18-0900.webm', 'consent': True,
            })
        self.assertEqual(self.stage()['stage'], 'poc')
        before, revision = self.store_files(), workspace.revision(self.client)
        self.assertIsNotNone(workspace.last_modified(self.client))
        self.run_cli('--check')
        self.stage()
        self.html('work')
        self.html('client')
        with workspace.open_graph(self.client) as graph:
            self.assertEqual(graph.find_nodes(name='Client')[0].id, self.company)
            with self.assertRaises(Exception):
                graph.query('CREATE (:Forbidden {name: $name})', {'name': 'read-only write'})
        self.assertEqual(self.store_files(), before)
        self.assertEqual(workspace.revision(self.client), revision)
        (raw / 'unprocessed.txt').write_text('Not graph evidence', encoding='utf-8')
        self.assertEqual(workspace.revision(self.client), revision)
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.update_node(self.company, {'name': 'Renamed Client'})
        self.assertNotEqual(workspace.revision(self.client), revision)
        self.assertEqual(self.stage()['company'], 'Renamed Client')
        with Graph(workspace.graph_path(self.client)):
            self.run_cli('--check')
            self.assertEqual(self.stage()['stage'], 'poc')

    def test_corrupt_store_never_falls_back_to_empty_success(self):
        workspace.graph_path(self.client).write_text('This is not a Relate store', encoding='utf-8')
        for args in (('--check',), ('--stage',), ()):
            result = self.run_cli(*args, status=1)
            self.assertIn('ERROR', result.stderr)
            self.assertNotIn('"stage": "start"', result.stdout)
            self.assertNotIn('Written', result.stdout)
        self.assertFalse((self.client / 'view').exists())

    def test_process_map_and_graph_controls_in_rendered_html(self):
        self.populate()
        for mode in ('work', 'client'):
            nodes, _, document = self.html(mode)
            self.assertIn('data-view="process"', document)
            self.assertIn('id="process"', document)
            self.assertNotIn('id="layout"', document)
            self.assertNotIn('id="filter"', document)
            self.assertNotIn('id="structure"', document)
            self.assertIn('id="zoomIn"', document)
            self.assertIn('id="zoomOut"', document)
            self.assertEqual(nodes[self.process]['journey_step'], 1)
            if mode == 'work':
                self.assertEqual(nodes[self.problem]['loss_low'], 987654)
                self.assertIn('data-ask=', document)


if __name__ == '__main__':
    unittest.main()
