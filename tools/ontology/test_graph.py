"""Run graph mutation and paginated read contracts: uv run python -m tools.ontology.test_graph."""
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

import relate

from .enums import RELATIONS, TYPES
from .graph import Graph, node_from_record
from .reader import GraphReader
from .nodes import (
    CompanyNode, DepartmentNode, PersonNode, ProcessNode, SystemNode, ServiceNode,
    MetricNode, MoneyFlowNode, ProblemNode, SolutionNode, TrialNode, SourceNode, ValueNode,
)
from .nodes.source import quote_found
from .relations import (
    RELATION_ENDPOINTS, RELATION_POLICIES,
    CitationRelation, ValueOwnershipRelation, DomainRelation,
    relation_errors, validate_endpoints, validate_evidence, validate_first_hand,
)


SOURCE = {
    'kind': 'interview', 'body': 'First observation. Second observation.',
    'date': '2026-11-14', 'provenance': 'Visit recording 1', 'consent': True,
}
VALUE = {'low': 1, 'high': 2, 'unit': 'events/year', 'basis': 'stated', 'author': 'fde-agent'}
NODE_CASES = (
    (TYPES.COMPANY, CompanyNode), (TYPES.DEPARTMENT, DepartmentNode),
    (TYPES.PERSON, PersonNode), (TYPES.PROCESS, ProcessNode),
    (TYPES.SYSTEM, SystemNode), (TYPES.SERVICE, ServiceNode),
    (TYPES.METRIC, MetricNode), (TYPES.MONEY_FLOW, MoneyFlowNode),
    (TYPES.PROBLEM, ProblemNode), (TYPES.SOLUTION, SolutionNode),
    (TYPES.TRIAL, TrialNode), (TYPES.SOURCE, SourceNode), (TYPES.VALUE, ValueNode),
)


class NodeTest(unittest.TestCase):
    def test_concrete_construction_and_updates_without_database(self):
        source = SourceNode('Visit', SOURCE)
        for node_type, node_class in NODE_CASES:
            with self.subTest(node_type=node_type):
                meta = {'description': 'Original'}
                evidence = {'source': source.id, 'quote': 'First observation.'}
                if node_type == TYPES.SOURCE:
                    meta.update(SOURCE)
                    evidence = {}
                elif node_type == TYPES.VALUE:
                    meta.update(VALUE, kind='frequency')
                node = node_class('Original', meta, **evidence)
                self.assertEqual(node.type, node_type)
                self.assertEqual(node_class.validate_properties(node.properties), [])
                original = dict(node.properties)
                updated = node.updated({'name': 'Renamed', 'description': None, 'review': 'approved'})
                self.assertIs(type(updated), node_class)
                self.assertEqual(updated.id, node.id)
                self.assertEqual(updated.name, 'Renamed')
                self.assertEqual(updated.properties['review'], 'approved')
                self.assertNotIn('description', updated.properties)
                self.assertEqual(node.properties, original)
                with self.assertRaises(ValueError):
                    node.updated({'id': str(uuid4())})
                self.assertEqual(node.properties, original)

    def test_type_change_validates_destination_properties_without_database(self):
        person = PersonNode('Ada', {'role': 'CFO'}, source=str(uuid4()), quote='Observation')
        department = person.updated({'type': TYPES.DEPARTMENT})
        self.assertIs(type(department), DepartmentNode)
        self.assertEqual(department.properties, person.properties)
        for node_type in (TYPES.SOURCE, TYPES.VALUE):
            with self.subTest(node_type=node_type), self.assertRaises(ValueError):
                person.updated({'type': node_type})
        self.assertIs(type(person), PersonNode)

    def test_source_and_value_validation_without_database(self):
        source = SourceNode('Visit', SOURCE)
        value = ValueNode('Frequency', {**VALUE, 'kind': 'frequency'},
                          source=source.id, quote='First observation.')
        for changes in ({'low': True}, {'high': float('inf')}, {'low': 3}, {'unit': ''},
                        {'basis': 'invented'}, {'verdict': 'confirmed'}):
            with self.subTest(changes=changes):
                self.assertTrue(ValueNode.validate_properties({**value.properties, **changes}))
                with self.assertRaises(ValueError):
                    value.updated(changes)
        for changes in ({'body': ''}, {'date': '2026-02-30'}, {'consent': False}):
            with self.subTest(changes=changes):
                self.assertTrue(SourceNode.validate_properties({**source.properties, **changes}))
                with self.assertRaises(ValueError):
                    source.updated(changes)
        for evidence in ({}, {'source': source.id, 'quote': '  '}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                PersonNode('Ada', {}, **evidence)
        with self.assertRaises(ValueError):
            SourceNode('Visit', SOURCE, source=source.id, quote='First observation.')


class RelationPolicyTest(unittest.TestCase):
    def row(self, relation, **changes):
        starts, ends = RELATION_ENDPOINTS[relation]
        return {
            'id': 'start', 'relation': relation,
            'start': ['FdeNode', next(iter(starts))],
            'end': ['FdeNode', next(iter(ends))],
            'properties': {'first_hand': False, 'quote': 'First observation.'},
            'body': SOURCE['body'], 'target': 'target',
            'source': 'evidence', 'source_body': SOURCE['body'],
            **changes,
        }

    def test_three_policies_cover_all_relations_and_share_endpoints(self):
        self.assertEqual(set(RELATION_POLICIES), set(RELATIONS))
        self.assertEqual(set(RELATION_POLICIES.values()),
                         {CitationRelation, ValueOwnershipRelation, DomainRelation})
        node_classes = dict(NODE_CASES)
        for relation, (starts, ends) in RELATION_ENDPOINTS.items():
            with self.subTest(relation=relation):
                self.assertEqual(relation_errors(self.row(relation)), [])
                for start in starts:
                    for end in ends:
                        validate_endpoints(node_classes[start], node_classes[end], relation)
        with self.assertRaisesRegex(ValueError, 'Invalid endpoints for USES: system -> person'):
            validate_endpoints(SystemNode, PersonNode, RELATIONS.USES)

    def test_raw_domain_diagnostics_preserve_order_and_missing_evidence(self):
        row = self.row(RELATIONS.USES, start=['system'], end=['person'], source=None,
                       properties={'review': 'invented', 'first_hand': 1})
        self.assertEqual(relation_errors(row), [
            'invalid relationship review for USES', 'invalid endpoints for USES',
            'USES needs boolean first_hand', 'USES evidence source does not exist',
        ])
        self.assertEqual(relation_errors(self.row(RELATIONS.USES, source_body=None)),
                         ['USES quote not found in evidence'])
        self.assertEqual(relation_errors({**row, 'relation': 'INVENTED'}), [
            'invalid relationship review for INVENTED', "unknown relation 'INVENTED'",
        ])

    def test_raw_citations_and_ownership_keep_distinct_inspection_rules(self):
        row = self.row(RELATIONS.SOURCED_FROM, start=['FdeNode', 'unrecognized'],
                       properties={'quote': 'First observation.'}, source=None)
        self.assertEqual(relation_errors(row), [])
        self.assertEqual(relation_errors({
            **row, 'start': ['source'], 'end': ['person'], 'body': None,
        }), [
            'invalid SOURCED_FROM endpoints', "quote not found in target: 'First observation.'",
        ])
        row = self.row(RELATIONS.HAS_VALUE, properties={'first_hand': 'ignored'}, source=None)
        self.assertEqual(relation_errors(row), [])
        self.assertEqual(relation_errors({**row, 'end': ['system']}), ['invalid HAS_VALUE endpoints'])

    def test_evidence_selection_and_source_validation_without_database(self):
        source = SourceNode('Visit', SOURCE)
        validate_evidence(source, 'First observation.')
        with self.assertRaisesRegex(ValueError, 'Evidence needs an existing source'):
            validate_evidence(source, 'Missing quote')
        with self.assertRaisesRegex(ValueError, 'Evidence needs an existing source'):
            validate_evidence(PersonNode('Ada', {}, source=source.id, quote='First observation.'),
                              'First observation.')
        self.assertEqual(CitationRelation.evidence_id('target', None, 'quote', False), 'target')
        self.assertEqual(DomainRelation.evidence_id('target', 'source', 'quote', True), 'source')
        self.assertIsNone(ValueOwnershipRelation.evidence_id('target', None, None, False))
        for invalid in (None, 0, 1, 'true'):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'first_hand must be a boolean'):
                validate_first_hand(invalid)


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.graph = self.enterContext(Graph())
        self.reader = GraphReader(self.graph)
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
                PersonNode('Ada', fields,
                           source=self.evidence.id, quote='First observation.')
        for changes in ({'id': node.id}, {'id': None}, {'name': ''},
                        {'name': None}, {'review': 'invented'}, {'type': 'invented'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(node.id, changes)
            self.assertEqual(self.graph.find_nodes(name='Ada'), [node])

    def test_update_missing_node_reports_lookup_before_invalid_changes(self):
        for changes in ({'id': str(uuid4())}, {'name': ''}, {'type': 'invented'}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, 'must exist'):
                self.graph.update_node(str(uuid4()), changes)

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

    def test_link_policy_validation_order_and_special_arguments(self):
        person, system = self.add('Ada', TYPES.PERSON), self.add('ERP', TYPES.SYSTEM)
        problem = self.add('Rework', TYPES.PROBLEM)
        value = self.value(problem)
        cases = (
            ('missing', 'missing', RELATIONS.USES, {'first_hand': 1}, 'first_hand must be a boolean'),
            (system.id, person.id, RELATIONS.SOURCED_FROM, {'source_id': 'missing'},
             'Invalid endpoints for SOURCED_FROM'),
            (person.id, self.evidence.id, RELATIONS.SOURCED_FROM, {'source_id': 'missing'},
             'Citation evidence is its target'),
            (person.id, self.evidence.id, RELATIONS.SOURCED_FROM, {'first_hand': True},
             'Citation evidence is its target'),
            (problem.id, value.id, RELATIONS.HAS_VALUE, {'quote': ''},
             'HAS_VALUE is structural'),
            (problem.id, value.id, RELATIONS.HAS_VALUE, {'source_id': 'missing'},
             'HAS_VALUE is structural'),
            (problem.id, value.id, RELATIONS.HAS_VALUE, {'first_hand': True},
             'HAS_VALUE is structural'),
        )
        for start, end, relation, arguments, message in cases:
            with self.subTest(relation=relation, arguments=arguments), self.assertRaisesRegex(ValueError, message):
                self.graph.link_node(start, end, relation, **arguments)
        self.assertEqual(self.count('()-[:HAS_VALUE]->()'), 1)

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
        self.assertIs(department.__class__, DepartmentNode)
        self.assertIs(self.graph.find_nodes(name=company.name)[0].__class__, DepartmentNode)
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
        self.assertEqual(node_from_record(rows[0]['n']), node)
        updated = self.graph.update_node(node.id, {'tags': None})
        self.assertNotIn('tags', updated.properties)
        self.assertEqual(updated.id, node.id)

    def test_search_matches_names_and_aliases_without_changing_find_nodes(self):
        person = self.add('Ada Lovelace', TYPES.PERSON, aliases=['Countess', 'Augusta'])
        self.add('Countess engine', TYPES.SYSTEM)
        for name in ('ADA', 'lovel', 'COUNTESS', 'augusta'):
            with self.subTest(name=name):
                page = self.reader.search_nodes(name=name, type=TYPES.PERSON)
                self.assertEqual([n['id'] for n in page['nodes']], [person.id])
                self.assertIsNone(page['next_offset'])
        self.assertEqual(self.graph.find_nodes(name='countess'), [])
        self.assertEqual(self.graph.find_nodes(name='Ada Lovelace'), [person])
        self.assertEqual(self.reader.search_nodes(name="' OR true //")['nodes'], [])
        source = self.reader.search_nodes(type=TYPES.SOURCE)['nodes'][0]
        self.assertEqual(source['properties']['provenance'], SOURCE['provenance'])
        self.assertNotIn('body', source['properties'])

    def test_search_pages_duplicate_names_stably_in_the_query(self):
        people = [self.add(name, TYPES.PERSON) for name in ('beta', 'Ada', 'ada', 'Ada', 'Zed')]
        expected = [n.id for n in sorted(people, key=lambda n: (n.name.lower(), n.id))]
        found, offset = [], 0
        with patch.object(self.graph, 'query', wraps=self.graph.query) as query:
            while offset is not None:
                page = self.reader.search_nodes(type=TYPES.PERSON, limit=2, offset=offset)
                found.extend(n['id'] for n in page['nodes'])
                self.assertLessEqual(len(page['nodes']), 2)
                offset = page['next_offset']
            for call in query.call_args_list:
                self.assertIn('SKIP $offset LIMIT $limit', call.args[0])
                self.assertEqual(call.args[1]['limit'], 3)
        self.assertEqual(found, expected)
        self.assertEqual(self.reader.search_nodes(type=TYPES.PERSON, offset=5),
                         {'nodes': [], 'next_offset': None})

    def test_node_pages_include_incoming_edges_citations_values_and_evidence(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        owner = self.add('Ada', TYPES.PERSON)
        system = self.add('ERP', TYPES.SYSTEM)
        self.link(owner, problem, RELATIONS.OWNS, first_hand=True)
        self.link(problem, system, RELATIONS.AFFECTS)
        value = self.value(problem)
        self.graph.link_node(problem.id, self.evidence.id, RELATIONS.SOURCED_FROM,
                             quote='Second observation.')
        edges, offset = [], 0
        with patch.object(self.graph, 'query', wraps=self.graph.query) as query:
            while offset is not None:
                page = self.reader.get_node(problem.id, limit=2, offset=offset)
                self.assertEqual(page['node']['id'], problem.id)
                self.assertLessEqual(len(page['relationships']), 2)
                edges.extend(page['relationships'])
                offset = page['next_offset']
            edge_calls = [call for call in query.call_args_list if '-[r]-' in call.args[0]]
            self.assertEqual(len(edge_calls), 3)
            for call in edge_calls:
                self.assertIn('SKIP $offset LIMIT $limit', call.args[0])
                self.assertEqual(call.args[1]['limit'], 3)
        self.assertEqual(len(edges), 5)
        self.assertEqual(edges, self.reader.get_node(problem.id)['relationships'])
        owns = next(edge for edge in edges if edge['type'] == 'OWNS')
        self.assertEqual(owns['direction'], 'incoming')
        self.assertEqual(owns['source']['id'], owner.id)
        self.assertEqual(owns['target']['id'], problem.id)
        self.assertTrue(owns['properties']['first_hand'])
        self.assertEqual(owns['evidence']['source']['properties']['provenance'], SOURCE['provenance'])
        self.assertEqual(owns['evidence']['quote'], 'First observation.')
        component = next(edge for edge in edges if edge['type'] == 'HAS_VALUE')
        self.assertEqual(component['direction'], 'outgoing')
        self.assertEqual(component['target']['id'], value.id)
        self.assertEqual(component['target']['properties']['low'], VALUE['low'])
        self.assertEqual(component['target']['properties']['verdict'], 'unverified')
        citations = [edge for edge in edges if edge['type'] == 'SOURCED_FROM']
        self.assertEqual({edge['evidence']['quote'] for edge in citations},
                         {'First observation.', 'Second observation.'})
        for edge in edges:
            for endpoint in (edge['source'], edge['target']):
                self.assertNotIn('body', endpoint['properties'])
            if edge['evidence']:
                self.assertEqual(edge['evidence']['source']['id'], self.evidence.id)
                self.assertNotIn('body', edge['evidence']['source']['properties'])
        self.assertEqual(self.reader.get_node(problem.id, offset=5)['relationships'], [])
        source_page = self.reader.get_node(self.evidence.id, limit=1)
        self.assertNotIn('body', source_page['node']['properties'])
        self.assertEqual(source_page['relationships'][0]['direction'], 'incoming')
        self.assertEqual(source_page['next_offset'], 1)

    def test_source_body_pages_use_character_ranges(self):
        body = 'Zażółć 🦊 gęślą'
        source = self.graph.add_node('Unicode', TYPES.SOURCE, {**SOURCE, 'body': body})
        chunks, offset = [], 0
        while offset is not None:
            page = self.reader.get_source(source.id, offset=offset, limit=3)
            self.assertEqual(page['offset'], offset)
            self.assertEqual(page['body'], body[offset:offset + 3])
            self.assertEqual(page['node']['properties']['kind'], 'interview')
            self.assertNotIn('body', page['node']['properties'])
            chunks.append(page['body'])
            offset = page['next_offset']
        self.assertEqual(''.join(chunks), body)
        for offset in (len(body), len(body) + 3):
            page = self.reader.get_source(source.id, offset=offset)
            self.assertEqual(page['body'], '')
            self.assertIsNone(page['next_offset'])
        self.assertEqual(self.reader.get_source(source.id, limit=16000)['body'], body)

    def test_read_bounds_and_identifiers_are_validated(self):
        person = self.add('Ada', TYPES.PERSON)
        for read, maximum in (
            (self.reader.search_nodes, 100),
            (lambda **kwargs: self.reader.get_node(person.id, **kwargs), 100),
            (lambda **kwargs: self.reader.get_source(self.evidence.id, **kwargs), 16000),
        ):
            for limit in (0, -1, maximum + 1, True, 1.5, '2', None):
                with self.subTest(limit=limit, maximum=maximum), self.assertRaises(ValueError):
                    read(limit=limit)
            for offset in (-1, True, 1.5, '2', None):
                with self.subTest(offset=offset, maximum=maximum), self.assertRaises(ValueError):
                    read(offset=offset)
        for node in ('not-a-uuid', None, 12, str(uuid4())):
            for read in (self.reader.get_node, self.reader.get_source):
                with self.subTest(node=node, read=read), self.assertRaises(ValueError):
                    read(node)
        with self.assertRaisesRegex(ValueError, 'source'):
            self.reader.get_source(person.id)
        with self.assertRaises(ValueError):
            self.reader.search_nodes(type='invented')
        with self.assertRaises(ValueError):
            self.reader.search_nodes(name=42)


class PersistenceTest(unittest.TestCase):
    def test_all_concrete_nodes_survive_creation_hydration_and_reopen(self):
        with TemporaryDirectory() as tmp:
            for path in (Path(tmp) / 'all-nodes', Path(tmp) / 'all-nodes.rl'):
                with self.subTest(path=path):
                    expected = {}
                    with Graph(path) as graph:
                        source = graph.add_node('Evidence', TYPES.SOURCE, SOURCE)
                        problem = graph.add_node('Owner', TYPES.PROBLEM, {},
                                                 source=source.id, quote='First observation.')
                        for node_type, node_class in NODE_CASES:
                            with self.subTest(node_type=node_type):
                                meta = {'description': f'{node_type} details', 'tags': ['native', 'data']}
                                if node_type == TYPES.SOURCE:
                                    meta.update(SOURCE)
                                    node = graph.add_node(node_type, node_type, meta)
                                elif node_type == TYPES.VALUE:
                                    meta.update(VALUE)
                                    node = graph.add_value(problem.id, 'frequency', meta,
                                                           source=source.id, quote='First observation.')
                                else:
                                    node = graph.add_node(node_type, node_type, meta,
                                                          source=source.id, quote='First observation.')
                                properties = {**meta, 'id': node.id, 'name': node.name, 'review': 'proposed'}
                                if node_type == TYPES.VALUE:
                                    properties.update(kind='frequency', verdict='unverified')
                                self.assertIs(type(node), node_class)
                                self.assertEqual(str(UUID(node.id)), node.id)
                                self.assertEqual(node.name, 'frequency' if node_type == TYPES.VALUE else node_type)
                                self.assertEqual(node.properties, properties)
                                record = graph.query('MATCH (n {id: $id}) RETURN n', {'id': node.id})[0]['n']
                                hydrated = node_from_record(record)
                                self.assertIs(type(hydrated), node_class)
                                self.assertEqual(hydrated.properties, properties)
                                expected[node.id] = (node_class, node_type, properties)
                    with Graph(path, read_only=True) as graph:
                        actual = {node.id: node for node in graph.find_nodes()}
                        for identity, (node_class, node_type, properties) in expected.items():
                            with self.subTest(node_type=node_type):
                                node = actual[identity]
                                self.assertIs(type(node), node_class)
                                self.assertEqual(node.type, node_type)
                                self.assertEqual(node.properties, properties)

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
