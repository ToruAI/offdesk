"""Run the graph mutation contract: uv run python -m tools.ontology.test_graph."""
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

import relate

from .enums import RELATIONS, TYPES
from .graph import Graph
from .node import GraphNode, quote_found


SOURCE = {
    'kind': 'interview', 'body': 'First observation. Second observation.',
    'date': '2026-11-14', 'provenance': 'Visit recording 1', 'consent': True,
}
VALUE = {'low': 1, 'high': 2, 'unit': 'events/year', 'basis': 'stated', 'author': 'fde-agent'}


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.graph = self.enterContext(Graph())
        self.evidence = self.graph.add_node('Visit', TYPES.SOURCE, SOURCE)

    def add(self, name, type, **meta):
        return self.graph.add_node(name, type, meta,
                                   source=self.evidence.id, quote='First observation.')

    def link(self, source, target, relation, **evidence):
        return self.graph.link_node(
            source.id, target.id, relation,
            **{'source_id': self.evidence.id, 'quote': 'First observation.', **evidence},
        )

    def count(self, pattern):
        return self.graph.query(f'MATCH {pattern} RETURN count(*) AS n')[0]['n']

    def value(self, problem, kind='frequency', **meta):
        return self.graph.add_value(problem.id, kind, {**VALUE, **meta},
                                    source=self.evidence.id, quote='First observation.')

    def test_identity_is_generated_not_merged_by_name(self):
        first = self.add('Ada', TYPES.PERSON, role='CFO')
        second = self.add('Ada', TYPES.PERSON, role='CEO')
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(str(UUID(first.id)), first.id)
        self.assertEqual(len(self.graph.find_nodes(name='Ada')), 2)
        first = self.graph.update_node(first.id, {'name': 'Adele', 'review': 'approved'})
        self.assertEqual(self.graph.find_nodes(name='Ada'), [second])
        self.assertEqual(first.properties['review'], 'approved')

    def test_reserved_metadata_and_immutable_id(self):
        meta = {'role': 'CFO'}
        node = self.add('Ada', TYPES.PERSON, **meta)
        self.assertEqual(meta, {'role': 'CFO'})
        for fields in ({'id': str(uuid4())}, {'name': 'Other'}, {'type': 'source'},
                       {'labels': ['source']}, {'source_id': self.evidence.id},
                       {'sources': []}, {'links': []}, {'review': 'approved'}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                GraphNode('Ada', TYPES.PERSON, fields,
                          source=self.evidence.id, quote='First observation.')
        for changes in ({'id': node.id}, {'id': None}, {'name': ''},
                        {'name': None}, {'review': 'invented'}, {'type': 'invented'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(node.id, changes)
            self.assertEqual(self.graph.find_nodes(name='Ada'), [node])

    def test_global_database_identity_constraint(self):
        node = self.add('Ada', TYPES.PERSON)
        for statement in (
            'CREATE (:FdeNode:system {id: $id, name: $name})',
            'CREATE (:FdeNode:system {name: $name})',
        ):
            with self.subTest(statement=statement), self.assertRaises(relate.IntegrityError):
                self.graph.query(statement, {'id': node.id, 'name': 'Duplicate'})
        self.assertEqual(self.count('(n)'), 2)

    def test_source_contract(self):
        for changes in ({'kind': 'request'}, {'body': ''}, {'body': None},
                        {'date': '2026-02-30'}, {'provenance': ''}, {'consent': False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.add_node('Invalid', TYPES.SOURCE, {**SOURCE, **changes})
        self.assertEqual(self.count('(n)'), 1)
        note = self.graph.add_node('Note', TYPES.SOURCE, {**SOURCE, 'kind': 'fde_note'})
        changed = self.graph.update_node(note.id, {'body': 'Corrected before citation.'})
        self.assertEqual(changed.properties['body'], 'Corrected before citation.')

    def test_invalid_quotes_and_sources_create_nothing(self):
        company = self.add('Acme', TYPES.COMPANY)
        for source, quote in (
            (None, None), (self.evidence.id, ''), (self.evidence.id, '  '),
            (self.evidence.id, 'Invented quotation'), (company.id, 'First observation.'),
            (str(uuid4()), 'First observation.'), (self.evidence.id, 123),
        ):
            with self.subTest(source=source, quote=quote), self.assertRaises(ValueError):
                self.graph.add_node('Ada', TYPES.PERSON, {}, source=source, quote=quote)
        self.assertEqual(self.graph.find_nodes(name='Ada'), [])
        self.assertEqual(self.count('(n)'), 2)

    def test_quote_normalization_and_distinct_quotes(self):
        self.assertTrue(quote_found('She said: „YES” — twice.\n Next.', 'she said: "yes" - twice. next.'))
        self.assertFalse(quote_found('Actual evidence', 'Invented evidence'))
        node = self.add('Ada', TYPES.PERSON)
        for _ in range(2):
            self.graph.link_node(node.id, self.evidence.id, RELATIONS.SOURCED_FROM,
                                 quote='Second observation.')
        quotes = self.graph.query(
            'MATCH ()-[r:SOURCED_FROM]->() RETURN r.quote AS quote ORDER BY quote',
        )
        self.assertEqual([row['quote'] for row in quotes],
                         ['First observation.', 'Second observation.'])

    def test_source_content_cannot_change_after_entity_citation(self):
        self.add('Ada', TYPES.PERSON)
        for changes in ({'body': 'Rewritten'}, {'kind': 'document'}, {'date': '2026-11-13'},
                        {'provenance': 'Other file'}, {'consent': None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(self.evidence.id, {'name': 'Renamed', **changes})
            self.assertEqual(self.graph.find_nodes(name='Visit'), [self.evidence])
        renamed = self.graph.update_node(self.evidence.id, {'name': 'Interview'})
        self.assertEqual(renamed.id, self.evidence.id)

    def test_domain_edges_need_evidence_and_preserve_each_quote(self):
        person, system = self.add('Ada', TYPES.PERSON), self.add('ERP', TYPES.SYSTEM)
        for evidence in ({}, {'source_id': person.id, 'quote': 'First observation.'},
                         {'source_id': self.evidence.id, 'quote': 'Not in the source'},
                         {'source_id': self.evidence.id, 'quote': 'First observation.', 'first_hand': 'yes'}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                self.graph.link_node(person.id, system.id, RELATIONS.USES, **evidence)
        self.link(person, system, RELATIONS.USES, first_hand=True)
        self.link(person, system, RELATIONS.USES, first_hand=True)
        self.link(person, system, RELATIONS.USES, quote='Second observation.')
        self.assertEqual(self.count('()-[:USES]->()'), 2)
        rows = self.graph.query('MATCH ()-[r:USES]->() RETURN r.first_hand AS direct ORDER BY r.quote')
        self.assertEqual([r['direct'] for r in rows], [True, False])
        with self.assertRaises(ValueError):
            self.link(system, person, RELATIONS.USES)

    def test_source_protection_includes_domain_only_evidence(self):
        person, company = self.add('Ada', TYPES.PERSON), self.add('Acme', TYPES.COMPANY)
        other = self.graph.add_node('Other', TYPES.SOURCE, {**SOURCE, 'kind': 'document'})
        self.link(person, company, RELATIONS.WORKS_IN, source_id=other.id)
        with self.assertRaises(ValueError):
            self.graph.update_node(other.id, {'body': 'Changed'})
        self.assertEqual(self.graph.find_nodes(name='Other'), [other])

    def test_related_to_uses_target_id_not_ambiguous_name(self):
        company, other = self.add('Acme', TYPES.COMPANY), self.add('Acme', TYPES.COMPANY)
        department, person = self.add('Sales', TYPES.DEPARTMENT), self.add('Ada', TYPES.PERSON)
        self.link(department, company, RELATIONS.PART_OF)
        self.link(person, department, RELATIONS.WORKS_IN)
        self.assertEqual([n.name for n in self.graph.find_nodes(related_to=company.id)], ['Ada', 'Sales'])
        self.assertEqual(self.graph.find_nodes(related_to=other.id), [])
        self.assertEqual(self.graph.find_nodes(related_to='Acme'), [])
        self.assertEqual(self.graph.find_nodes(related_to=company.id, relation=RELATIONS.PART_OF),
                         [department])
        with self.assertRaises(ValueError):
            self.graph.find_nodes(relation=RELATIONS.PART_OF)

    def test_type_correction_validates_incoming_and_outgoing_edges(self):
        person, company = self.add('Ada', TYPES.PERSON), self.add('Acme', TYPES.COMPANY)
        self.link(person, company, RELATIONS.WORKS_IN)
        for node, type in ((person, TYPES.PROCESS), (company, TYPES.SYSTEM),
                           (company, TYPES.SOURCE), (company, TYPES.VALUE)):
            with self.subTest(type=type), self.assertRaises(ValueError):
                self.graph.update_node(node.id, {'name': 'Changed', 'type': type})
            self.assertEqual(self.graph.find_nodes(name=node.name), [node])
        department = self.graph.update_node(company.id, {'type': TYPES.DEPARTMENT})
        self.assertEqual(department.id, company.id)
        self.assertEqual(department.type, TYPES.DEPARTMENT)
        with self.assertRaises(ValueError):
            self.graph.update_node(self.evidence.id, {'type': TYPES.PERSON})

    def test_values_are_owned_components_not_generic_nodes(self):
        problem = self.add('Rework', TYPES.PROBLEM, baseline='No rework', unit_of_occurrence='Visit')
        value = self.value(problem)
        self.assertEqual(value.type, TYPES.VALUE)
        self.assertEqual(value.properties['verdict'], 'unverified')
        self.assertEqual(self.count('(:problem)-[:HAS_VALUE]->(:value)'), 1)
        self.assertEqual(self.count('(:value)-[:SOURCED_FROM]->(:source)'), 1)
        for operation in (
            lambda: self.value(problem),
            lambda: self.value(problem, verdict='confirmed', basis='document'),
            lambda: self.graph.add_node('Frequency', TYPES.VALUE, {**VALUE, 'kind': 'frequency'},
                                        source=self.evidence.id, quote='First observation.'),
            lambda: self.graph.add_value(problem.id, 'frequency', VALUE,
                                         source=self.evidence.id, quote='Missing'),
            lambda: self.graph.update_node(value.id, {'type': TYPES.PROBLEM}),
        ):
            with self.assertRaises(ValueError):
                operation()
            self.assertEqual(self.count('(n:value)'), 1)

    def test_value_ranges_and_kinds_are_validated(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        for meta in ({'low': True}, {'high': float('inf')}, {'low': 3}, {'unit': ''},
                     {'basis': 'invented'}, {'verdict': 'artifact'}):
            with self.subTest(meta=meta), self.assertRaises(ValueError):
                self.value(problem, **meta)
        with self.assertRaises(ValueError):
            self.value(problem, 'invented')
        self.assertEqual(self.count('(n:value)'), 0)

    def test_value_uniqueness_in_generic_link_and_update(self):
        first, second = self.add('One', TYPES.PROBLEM), self.add('Two', TYPES.PROBLEM)
        value = self.value(first)
        other = self.value(second)
        cost = self.value(first, 'cost_per_occurrence')
        self.graph.link_node(first.id, value.id, RELATIONS.HAS_VALUE)
        self.assertEqual(self.count('()-[:HAS_VALUE]->()'), 3)
        for operation in (
            lambda: self.graph.link_node(first.id, other.id, RELATIONS.HAS_VALUE),
            lambda: self.graph.link_node(second.id, cost.id, RELATIONS.HAS_VALUE),
            lambda: self.graph.update_node(cost.id, {'kind': 'frequency', 'low': 0}),
        ):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(self.graph.find_nodes(name='cost_per_occurrence'), [cost])
        self.assertEqual(self.count('()-[:HAS_VALUE]->()'), 3)

    def test_confirmation_requires_independent_document_or_data_verification(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        value = self.value(problem)
        self.graph.update_node(value.id, {'review': 'approved'})
        document = self.graph.add_node('Report', TYPES.SOURCE, {**SOURCE, 'kind': 'document'})
        verification = {
            'basis': 'document', 'verdict': 'confirmed', 'verified_by': 'verification-agent',
            'verification_source': document.id, 'verification_quote': 'First observation.',
        }
        with self.assertRaises(ValueError):
            self.graph.update_node(value.id, verification)
        self.graph.link_node(value.id, document.id, RELATIONS.SOURCED_FROM, quote='First observation.')
        for changes in (
            {'basis': 'stated'}, {'basis': 'estimate'}, {'basis': 'data'},
            {'verified_by': None}, {'verified_by': ' FDE-AGENT '}, {'author': 'Other author'},
            {'verification_quote': 'Second observation.'}, {'verification_source': self.evidence.id},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(value.id, {**verification, **changes})
        value = self.graph.update_node(value.id, verification)
        self.assertEqual(value.properties['verdict'], 'confirmed')
        with self.assertRaises(ValueError):
            self.graph.update_node(value.id, {'basis': 'data'})
        with self.assertRaises(ValueError):
            self.graph.update_node(document.id, {'kind': 'data'})
        self.assertEqual(self.graph.find_nodes(name='frequency'), [value])

    def test_transaction_rolls_back_value_and_entity_after_failed_citation_write(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        with patch.object(self.graph, '_citation', side_effect=RuntimeError('storage failure')):
            with self.assertRaises(RuntimeError):
                self.value(problem)
            with self.assertRaises(RuntimeError):
                self.add('Unwritten', TYPES.PERSON)
        self.assertEqual(self.count('(n:value)'), 0)
        self.assertEqual(self.graph.find_nodes(name='Unwritten'), [])
        self.assertEqual(self.count('()-[:HAS_VALUE]->()'), 0)
        self.value(problem)
        self.assertEqual(self.count('(n:value)'), 1)

    def test_failed_evidence_creates_no_orphan_value(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        for source, quote in ((str(uuid4()), 'First observation.'), (self.evidence.id, 'Invented')):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.graph.add_value(problem.id, 'frequency', VALUE, source=source, quote=quote)
            self.assertEqual(self.count('(n:value)'), 0)
        with self.assertRaises(ValueError):
            self.graph.add_value(self.evidence.id, 'frequency', VALUE,
                                 source=self.evidence.id, quote='First observation.')
        self.assertEqual(self.count('(n:value)'), 0)

    def test_properties_are_native_and_query_is_eager(self):
        node = self.add("O'Brien\") DETACH DELETE n //", TYPES.PROBLEM, tags=['native', 'data'])
        rows = self.graph.query('MATCH (n {id: $id}) RETURN n', {'id': node.id})
        self.assertIsInstance(rows, list)
        self.assertEqual(GraphNode.from_record(rows[0]['n']), node)
        updated = self.graph.update_node(node.id, {'tags': None})
        self.assertNotIn('tags', updated.properties)
        self.assertEqual(updated.id, node.id)


class PersistenceTest(unittest.TestCase):
    def test_identity_evidence_and_values_survive_reopen(self):
        with TemporaryDirectory() as tmp:
            for path in (Path(tmp) / 'graph', Path(tmp) / 'graph.rl'):
                with self.subTest(path=path):
                    with Graph(path) as graph:
                        source = graph.add_node('Visit', TYPES.SOURCE, SOURCE)
                        person = graph.add_node('Ada', TYPES.PERSON, {},
                                                source=source.id, quote='First observation.')
                        renamed = graph.update_node(person.id, {'name': 'Operations', 'type': TYPES.DEPARTMENT})
                        problem = graph.add_node('Rework', TYPES.PROBLEM, {},
                                                 source=source.id, quote='First observation.')
                        value = graph.add_value(problem.id, 'frequency', VALUE,
                                                source=source.id, quote='First observation.')
                    with Graph(path, read_only=True) as graph:
                        self.assertEqual(graph.find_nodes(name='Operations'), [renamed])
                        self.assertEqual(graph.find_nodes(name='frequency'), [value])
                        rows = graph.query('MATCH (n {id: $id})-[r:SOURCED_FROM]->(s) RETURN r.quote AS quote',
                                           {'id': person.id})
                        self.assertEqual(rows[0]['quote'], 'First observation.')
                        with self.assertRaises(relate.OperationalError):
                            graph.add_node('Forbidden', TYPES.SOURCE, SOURCE)
                    with Graph(path) as graph:
                        with self.assertRaises(relate.IntegrityError):
                            graph.query('CREATE (:FdeNode:company {id: $id})', {'id': person.id})

    def test_directory_allows_independent_reader_while_writer_is_open(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'graph'
            with Graph(path) as graph:
                source = graph.add_node('Visit', TYPES.SOURCE, SOURCE)
                result = subprocess.run(
                    [sys.executable, '-c',
                     'import sys; from tools.ontology.graph import Graph; '
                     'g = Graph(sys.argv[1], read_only=True); '
                     'print(g.find_nodes()[0].id); g.close()', str(path)],
                    capture_output=True, text=True, timeout=20,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), source.id)

    def test_read_only_never_creates_store_or_schema(self):
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing'
            with self.assertRaises(relate.OperationalError):
                Graph(missing, read_only=True)
            self.assertFalse(missing.exists())
            path = Path(tmp) / 'raw'
            with relate.connect(str(path)) as conn:
                conn.execute('CREATE (:Unmanaged {name: "untouched"})').consume()
            with Graph(path, read_only=True) as graph:
                self.assertEqual(graph.query('SHOW CONSTRAINTS'), [])
                self.assertEqual(graph.query('MATCH (n) RETURN n.name AS name')[0]['name'], 'untouched')


if __name__ == '__main__':
    unittest.main()
