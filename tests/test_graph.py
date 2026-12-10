"""Run graph mutation and paginated read contracts: uv run python -m unittest tests.test_graph."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID, uuid4

import relate

from tools.ontology.context import AgentContext
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.nodes import (
    DataSourceNode,
    EntityNode,
    ProblemNode,
    SolutionNode,
    TrialNode,
    ValueNode,
)
from tools.ontology.nodes.base import REVIEW
from tools.ontology.nodes.evidence import (
    SOURCE_KINDS,
    CitationRelation,
    SourceNode,
    quote_found,
    validate_evidence,
)
from tools.ontology.nodes.valuation import BASIS, VALUE_KEYS, VERDICT, ValueOwnershipRelation
from tools.ontology.relations import (
    RELATION_ENDPOINTS,
    RELATION_POLICIES,
    DomainRelation,
    ScStructuralRelation,
    validate_endpoints,
    validate_first_hand,
)
from tools.ontology.graph import Graph
from tools.ontology.graph.graph import ONTOLOGY, canonical_ontology
from tools.ontology.graph.records import node_from_record

SOURCE = {
    'kind': 'interview', 'body': 'First observation. Second observation.',
    'date': '2026-11-14', 'provenance': 'Visit recording 1', 'consent': True,
}
VALUE = {'low': 1, 'high': 2, 'unit': 'events/year', 'basis': 'stated', 'author': 'fde-agent'}
NODE_CASES = (
    (TYPES.ENTITY, EntityNode), (TYPES.DATA_SOURCE, DataSourceNode),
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
                elif node_type == TYPES.DATA_SOURCE:
                    meta['kind'] = 'table'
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
        person = EntityNode('Ada', {'role': 'CFO', 'category': 'person'}, source=str(uuid4()), quote='Observation')
        department = person.updated({'category': 'department'})
        self.assertIs(type(department), EntityNode)
        self.assertEqual(department.properties, {**person.properties, 'category': 'department'})
        with self.assertRaises(ValueError):
            person.updated({'category': 'invented'})
        with self.assertRaises(ValueError):
            person.updated({'type': TYPES.DATA_SOURCE})  # kind 'thing' is not a DataSource kind
        for node_type in (TYPES.SOURCE, TYPES.VALUE):
            with self.subTest(node_type=node_type), self.assertRaises(ValueError):
                person.updated({'type': node_type})
        self.assertIs(type(person), EntityNode)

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
                EntityNode('Ada', {}, **evidence)
        with self.assertRaises(ValueError):
            SourceNode('Visit', SOURCE, source=source.id, quote='First observation.')


class RelationPolicyTest(unittest.TestCase):
    def test_three_policies_cover_all_relations_and_share_endpoints(self):
        self.assertEqual(set(RELATION_POLICIES), set(RELATIONS))
        self.assertEqual(set(RELATION_POLICIES.values()),
                         {CitationRelation, ValueOwnershipRelation, DomainRelation, ScStructuralRelation})
        node_classes = dict(NODE_CASES)
        for relation, (starts, ends) in RELATION_ENDPOINTS.items():
            with self.subTest(relation=relation):
                for start in starts:
                    for end in ends:
                        validate_endpoints(node_classes[start], node_classes[end], relation)
        with self.assertRaisesRegex(ValueError, 'Invalid endpoints for USES: problem -> Entity'):
            validate_endpoints(ProblemNode, EntityNode, RELATIONS.USES)

    def test_evidence_selection_and_source_validation_without_database(self):
        source = SourceNode('Visit', SOURCE)
        validate_evidence(source, 'First observation.')
        with self.assertRaisesRegex(ValueError, 'Evidence needs an existing source'):
            validate_evidence(source, 'Missing quote')
        with self.assertRaisesRegex(ValueError, 'Evidence needs an existing source'):
            validate_evidence(EntityNode('Ada', {}, source=source.id, quote='First observation.'),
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
        self.reader = AgentContext(self.graph)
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
        first = self.add('Ada', TYPES.ENTITY, category='person', role='CFO')
        second = self.add('Ada', TYPES.ENTITY, category='person', role='CEO')
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(str(UUID(first.id)), first.id)
        self.assertEqual(len(self.graph.find_nodes(name='Ada')), 2)
        first = self.graph.update_node(first.id, {'name': 'Adele', 'review': 'approved'})
        self.assertEqual(self.graph.find_nodes(name='Ada'), [second])
        self.assertEqual(first.properties['review'], 'approved')

    def test_reserved_metadata_and_immutable_id(self):
        meta = {'role': 'CFO'}
        node = self.add('Ada', TYPES.ENTITY, category='person', **meta)
        self.assertEqual(meta, {'role': 'CFO'})
        for fields in ({'id': str(uuid4())}, {'name': 'Other'}, {'type': 'source'},
                       {'labels': ['source']}, {'source_id': self.evidence.id},
                       {'sources': []}, {'links': []}, {'review': 'approved'}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                EntityNode('Ada', fields,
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
        node = self.add('Ada', TYPES.ENTITY, category='person')
        for statement in (
            'CREATE (:FdeNode:Entity {id: $id, name: $name})',
            'CREATE (:FdeNode:Entity {name: $name})',
        ):
            with self.subTest(statement=statement), self.assertRaises(relate.IntegrityError):
                self.graph.query(statement, {'id': node.id, 'name': 'Duplicate'})
        self.assertEqual(self.count('(n)'), 2)

    def test_stored_ontology_document_matches_the_python_rules(self):
        self.assertEqual(self.graph.ontology(), canonical_ontology())
        document = json.loads(self.graph.ontology('json'))
        nodes, relationships = document['nodes'], document['relationships']
        self.assertEqual(set(nodes), {'FdeNode', *TYPES})
        for kind in TYPES:
            self.assertEqual(nodes[kind]['labels'], {'identifier': kind, 'implied': ['FdeNode']})
        self.assertEqual(set(relationships), set(RELATIONS))
        for relation, (starts, ends) in RELATION_ENDPOINTS.items():
            with self.subTest(relation=relation):
                entry = relationships[relation]
                self.assertEqual(entry['type'], relation)
                allowed = entry['extensions']['custom']
                for end, types in (('from', starts), ('to', ends)):
                    self.assertEqual(allowed[end], sorted(types))
                    self.assertEqual(entry[end]['node'], next(iter(types)) if len(types) == 1 else 'FdeNode')
        for node, key, values in (('FdeNode', 'review', REVIEW), ('source', 'kind', SOURCE_KINDS),
                                  ('value', 'kind', VALUE_KEYS), ('value', 'basis', BASIS),
                                  ('value', 'verdict', VERDICT)):
            self.assertEqual(set(nodes[node]['properties'][key]['one_of']), set(values), (node, key))

    def test_writer_stores_ontology_once_and_readers_see_it(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'graph'
            Graph(path).close()
            stored = json.loads((path / '.relate/schema/ontology.json').read_text(encoding='utf-8'))
            self.assertEqual(set(stored['nodes']), {'FdeNode', *TYPES})
            with patch.object(Graph, 'query', autospec=True, side_effect=Graph.query) as query:
                Graph(path).close()
            self.assertFalse([call for call in query.call_args_list if 'ontology.set' in call.args[1]])
            with Graph(path, read_only=True) as graph:
                self.assertEqual(graph.ontology(), canonical_ontology())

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
        company = self.add('Acme', TYPES.ENTITY, category='company')
        for source, quote in (
            (None, None), (self.evidence.id, ''), (self.evidence.id, '  '),
            (self.evidence.id, 'Invented quotation'), (company.id, 'First observation.'),
            (str(uuid4()), 'First observation.'), (self.evidence.id, 123),
        ):
            with self.subTest(source=source, quote=quote), self.assertRaises(ValueError):
                self.graph.add_node('Ada', TYPES.ENTITY, {'category': 'person'}, source=source, quote=quote)
        self.assertEqual(self.graph.find_nodes(name='Ada'), [])
        self.assertEqual(self.count('(n)'), 2)

    def test_quote_normalization_and_distinct_quotes(self):
        self.assertTrue(quote_found('She said: „YES” — twice.\n Next.', 'she said: "yes" - twice. next.'))
        self.assertFalse(quote_found('Actual evidence', 'Invented evidence'))
        node = self.add('Ada', TYPES.ENTITY, category='person')
        for _ in range(2):
            self.graph.link_node(node.id, self.evidence.id, RELATIONS.SOURCED_FROM,
                                 quote='Second observation.')
        quotes = self.graph.query(
            'MATCH ()-[r:SOURCED_FROM]->() RETURN r.quote AS quote ORDER BY quote',
        )
        self.assertEqual([row['quote'] for row in quotes],
                         ['First observation.', 'Second observation.'])

    def test_source_content_cannot_change_after_entity_citation(self):
        self.add('Ada', TYPES.ENTITY, category='person')
        for changes in ({'body': 'Rewritten'}, {'kind': 'document'}, {'date': '2026-11-13'},
                        {'provenance': 'Other file'}, {'consent': None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.graph.update_node(self.evidence.id, {'name': 'Renamed', **changes})
            self.assertEqual(self.graph.find_nodes(name='Visit'), [self.evidence])
        renamed = self.graph.update_node(self.evidence.id, {'name': 'Interview'})
        self.assertEqual(renamed.id, self.evidence.id)

    def test_domain_edges_need_evidence_and_preserve_each_quote(self):
        person, system = self.add('Ada', TYPES.ENTITY, category='person'), self.add('ERP', TYPES.ENTITY, category='system')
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
            problem = self.add('Rework', TYPES.PROBLEM)
            self.link(problem, system, RELATIONS.USES)

    def test_categories_limit_edges_only_when_every_entity_has_one(self):
        person, system = self.add('Ada', TYPES.ENTITY, category='person'), self.add('ERP', TYPES.ENTITY, category='system')
        plain, marked = self.add('Order', TYPES.ENTITY), self.add('Invoice', TYPES.ENTITY, category='object')
        metric, problem = self.add('Rate', TYPES.ENTITY, category='metric'), self.add('Rework', TYPES.PROBLEM)
        for start, end, relation, ends in ((system, person, RELATIONS.USES, 'system -> person'),
                                           (problem, metric, RELATIONS.AFFECTS, 'problem -> metric')):
            with self.subTest(relation=relation), self.assertRaisesRegex(ValueError, f'Invalid categories for .*: {ends}'):
                self.link(start, end, relation)
        for start, end, relation in ((person, system, RELATIONS.USES), (plain, system, RELATIONS.USES),
                                     (system, marked, RELATIONS.FEEDS), (problem, plain, RELATIONS.AFFECTS)):
            self.link(start, end, relation)
        with self.assertRaisesRegex(ValueError, 'Invalid categories for USES'):
            self.graph.update_node(system.id, {'category': 'person'})
        self.assertEqual(self.graph.find_nodes(name='ERP'), [system])

    def test_link_policy_validation_order_and_special_arguments(self):
        person, system = self.add('Ada', TYPES.ENTITY, category='person'), self.add('ERP', TYPES.ENTITY, category='system')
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
        person, company = self.add('Ada', TYPES.ENTITY, category='person'), self.add('Acme', TYPES.ENTITY, category='company')
        other = self.graph.add_node('Other', TYPES.SOURCE, {**SOURCE, 'kind': 'document'})
        self.link(person, company, RELATIONS.WORKS_IN, source_id=other.id)
        with self.assertRaises(ValueError):
            self.graph.update_node(other.id, {'body': 'Changed'})
        self.assertEqual(self.graph.find_nodes(name='Other'), [other])

    def test_related_to_uses_target_id_not_ambiguous_name(self):
        company, other = self.add('Acme', TYPES.ENTITY, category='company'), self.add('Acme', TYPES.ENTITY, category='company')
        department, person = self.add('Sales', TYPES.ENTITY, category='department'), self.add('Ada', TYPES.ENTITY, category='person')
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
        person, company = self.add('Ada', TYPES.ENTITY, category='person'), self.add('Acme', TYPES.ENTITY, category='company')
        self.link(person, company, RELATIONS.WORKS_IN)
        for node, type in ((person, TYPES.DATA_SOURCE), (company, TYPES.PROBLEM),
                           (company, TYPES.SOURCE), (company, TYPES.VALUE)):
            with self.subTest(type=type), self.assertRaises(ValueError):
                self.graph.update_node(node.id, {'name': 'Changed', 'type': type})
            self.assertEqual(self.graph.find_nodes(name=node.name), [node])
        department = self.graph.update_node(company.id, {'category': 'department'})
        self.assertEqual(department.id, company.id)
        self.assertEqual(department.type, TYPES.ENTITY)
        self.assertEqual(department.properties['category'], 'department')
        self.assertIs(self.graph.find_nodes(name=company.name)[0].__class__, EntityNode)
        with self.assertRaises(ValueError):
            self.graph.update_node(self.evidence.id, {'type': TYPES.ENTITY})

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
                self.add('Unwritten', TYPES.ENTITY, category='person')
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
        person = self.add('Ada Lovelace', TYPES.ENTITY, category='person', aliases=['Countess', 'Augusta'])
        self.add('Countess engine', TYPES.PROBLEM)
        for name in ('ADA', 'lovel', 'COUNTESS', 'augusta'):
            with self.subTest(name=name):
                page = self.reader.search_nodes(name=name, type=TYPES.ENTITY)
                self.assertEqual([n['id'] for n in page['nodes']], [person.id])
                self.assertIsNone(page['next_offset'])
        self.assertEqual(self.graph.find_nodes(name='countess'), [])
        self.assertEqual(self.graph.find_nodes(name='Ada Lovelace'), [person])
        self.assertEqual(self.reader.search_nodes(name="' OR true //")['nodes'], [])
        source = self.reader.search_nodes(type=TYPES.SOURCE)['nodes'][0]
        self.assertEqual(set(source), {'id', 'type', 'name', 'aliases', 'review'})
        self.assertEqual(source['review'], 'proposed')
        self.assertEqual(source['aliases'], [])
        self.assertEqual(page['nodes'][0]['aliases'], ['Countess', 'Augusta'])

    def test_search_pages_duplicate_names_deterministically(self):
        people = [self.add(name, TYPES.ENTITY, category='person') for name in ('beta', 'Ada', 'ada', 'Ada', 'Zed')]
        expected = [n.id for n in sorted(people, key=lambda n: (n.name.lower(), n.id))]
        found, offset = [], 0
        while offset is not None:
            page = self.reader.search_nodes(type=TYPES.ENTITY, limit=2, offset=offset)
            found.extend(n['id'] for n in page['nodes'])
            self.assertLessEqual(len(page['nodes']), 2)
            offset = page['next_offset']
        self.assertEqual(found, expected)
        self.assertEqual(self.reader.search_nodes(type=TYPES.ENTITY, offset=5),
                         {'nodes': [], 'next_offset': None})

    def test_read_nodes_preserves_write_metadata_without_source_body(self):
        person = self.add('Ada', TYPES.ENTITY, category='person', aliases=['Augusta'], role='CFO')
        rows = self.graph.read_nodes([person.id.upper(), self.evidence.id, person.id])
        self.assertEqual(len(rows), 2)
        by_id = {row['id']: row for row in rows}
        for node in (person, self.evidence):
            row = by_id[node.id]
            self.assertEqual(set(row), {'id', 'type', 'name', 'properties'})
            self.assertEqual(row['type'], node.type)
            self.assertEqual(row['name'], node.name)
            self.assertEqual(row['properties'],
                             {key: value for key, value in node.properties.items() if key != 'body'})
        with self.assertRaises(ValueError):
            self.graph.read_nodes([person.id, str(uuid4())])

    def test_context_connects_two_hops_values_and_shared_evidence(self):
        owner = self.add('Ada', TYPES.ENTITY, category='person')
        problem = self.add('Rework', TYPES.PROBLEM, baseline='No rework')
        system = self.add('ERP', TYPES.ENTITY, category='system')
        downstream = self.add('Downstream', TYPES.ENTITY, category='system')
        self.link(owner, problem, RELATIONS.OWNS, first_hand=True)
        self.link(problem, system, RELATIONS.AFFECTS)
        self.link(system, downstream, RELATIONS.FEEDS)
        value = self.value(problem)
        self.graph.update_node(owner.id, {'review': 'approved'})
        self.graph.update_node(system.id, {'review': 'rejected'})
        self.graph.query(
            'MATCH ()-[r:OWNS]->() SET r.review = $review',
            {'review': 'approved'},
        )
        self.graph.link_node(problem.id, self.evidence.id, RELATIONS.SOURCED_FROM,
                             quote='Second observation.')
        pages = self._pages(self.reader, 'get_context', nodes=[owner.id])
        for page in pages:
            self.assertEqual(page['coverage']['selection'], 'nodes')
            self.assertEqual(page['coverage']['seed_ids'], [owner.id])
            self.assertEqual(page['coverage']['domain_hops'], 2)
        nodes = {node['id']: node for page in pages for node in page['nodes']}
        self.assertEqual(set(nodes), {owner.id, problem.id, system.id, value.id})
        self.assertEqual(nodes[owner.id]['properties']['review'], 'approved')
        self.assertEqual(nodes[system.id]['properties']['review'], 'rejected')
        self.assertEqual(nodes[value.id]['properties'],
                         {key: val for key, val in value.properties.items() if key not in ('id', 'name')})
        edges = [edge for page in pages for edge in page['relationships']]
        owns = next(edge for edge in edges if edge['type'] == 'OWNS')
        self.assertEqual((owns['source'], owns['target']), (owner.id, problem.id))
        self.assertEqual(owns['properties']['source_id'], self.evidence.id)
        self.assertEqual(owns['properties']['quote'], 'First observation.')
        self.assertIs(owns['properties']['first_hand'], True)
        self.assertEqual(owns['properties']['review'], 'approved')
        affects = next(edge for edge in edges if edge['type'] == 'AFFECTS')
        self.assertEqual((affects['source'], affects['target']), (problem.id, system.id))
        self.assertIs(affects['properties']['first_hand'], False)
        component = next(edge for edge in edges if edge['type'] == 'HAS_VALUE')
        self.assertEqual((component['source'], component['target']), (problem.id, value.id))
        citations = [edge for edge in edges
                     if edge['type'] == 'SOURCED_FROM' and edge['source'] == problem.id]
        self.assertEqual({edge['properties']['quote'] for edge in citations},
                         {'First observation.', 'Second observation.'})
        self.assertEqual(len({edge['id'] for edge in citations}), 2)
        self.assertTrue(all(edge['target'] == self.evidence.id for edge in citations))
        sources = [source for page in pages for source in page['sources']]
        self.assertEqual({source['id'] for source in sources}, {self.evidence.id})
        self.assertEqual(sources[0]['body'], SOURCE['body'])
        self.assertTrue(sources[0]['complete'])
        self.assertEqual(sources[0]['properties']['provenance'], SOURCE['provenance'])
        self.assertIs(sources[0]['properties']['consent'], True)
        self.assertFalse(self.reader.has_pending)
        self.assertEqual(len(sources), 1, 'Shared evidence must be emitted once, not once per citation')

    def test_context_retains_incoming_relationship_direction(self):
        owner = self.add('Ada', TYPES.ENTITY, category='person')
        problem = self.add('Rework', TYPES.PROBLEM)
        self.link(owner, problem, RELATIONS.OWNS, first_hand=True)
        pages = self._pages(self.reader, 'get_context', nodes=[problem.id])
        owns = next(edge for page in pages for edge in page['relationships'] if edge['type'] == 'OWNS')
        self.assertEqual((owns['source'], owns['target']), (owner.id, problem.id))
        self.assertIs(owns['properties']['first_hand'], True)

    def test_context_preserves_independent_value_verification(self):
        problem = self.add('Rework', TYPES.PROBLEM)
        value = self.value(problem)
        document = self.graph.add_node('Report', TYPES.SOURCE, {**SOURCE, 'kind': 'document'})
        self.graph.link_node(value.id, document.id, RELATIONS.SOURCED_FROM, quote='First observation.')
        verification = {
            'basis': 'document', 'verdict': 'confirmed', 'verified_by': 'verification-agent',
            'verification_source': document.id, 'verification_quote': 'First observation.',
        }
        self.graph.update_node(value.id, verification)
        pages = self._pages(self.reader, 'get_context', nodes=[problem.id])
        actual = next(node for page in pages for node in page['nodes'] if node['id'] == value.id)
        for key, expected in {**VALUE, **verification}.items():
            self.assertEqual(actual['properties'][key], expected)
        self.assertEqual({source['id'] for page in pages for source in page['sources']},
                         {self.evidence.id, document.id})
        self.assertTrue(any(len(page['sources']) > 1 for page in pages))

    def test_source_reads_batch_distinct_short_bodies_and_deduplicate_ids(self):
        other = self.graph.add_node('Other', TYPES.SOURCE, {**SOURCE, 'body': 'Other observation.'})
        third = self.graph.add_node('Third', TYPES.SOURCE, {**SOURCE, 'body': 'Third observation.'})
        pages = self._pages(self.reader, 'get_sources',
                            nodes=[self.evidence.id, other.id, third.id, self.evidence.id.upper()])
        self.assertEqual(len(pages), 1)
        sources = {source['id']: source for source in pages[0]['sources']}
        self.assertEqual(set(sources), {self.evidence.id, other.id, third.id})
        self.assertEqual(sources[self.evidence.id]['body'], SOURCE['body'])
        self.assertEqual(sources[other.id]['body'], 'Other observation.')
        self.assertEqual(sources[third.id]['body'], 'Third observation.')
        self.assertTrue(all(source['complete'] for source in sources.values()))
        self.assertFalse(self.reader.has_pending)

    def test_query_discovers_body_only_match_and_returns_matching_excerpt(self):
        needle = 'obsidianquartz'
        body = ('Unrelated preamble. ' * 800) + needle + (' Closing notes.' * 800)
        source = self.graph.add_node('Interview', TYPES.SOURCE, {**SOURCE, 'body': body})
        person = self.graph.add_node('Ada', TYPES.ENTITY, {'category': 'person'}, source=source.id, quote=needle)
        self.assertEqual(self.reader.search_nodes(name=needle)['nodes'], [])
        reader = AgentContext(self.graph, max_bytes=8192)
        pages = self._pages(reader, 'get_context', max_bytes=8192, query=needle.upper())
        self.assertTrue(all(page['coverage']['selection'] == 'query' for page in pages))
        self.assertIn(person.id, {node['id'] for page in pages for node in page['nodes']})
        excerpts = [item for page in pages for item in page['sources'] if item['id'] == source.id]
        self.assertTrue(excerpts)
        self.assertTrue(any(needle in item['body'] for item in excerpts))
        for item in excerpts:
            self.assertEqual(item['body'], body[item['offset']:item['offset'] + len(item['body'])])
        self.assertTrue(any(page['coverage']['sources_cursor'] for page in pages
                            if any(not item['complete'] for item in page['sources'])))

    def test_body_match_seeds_domain_only_evidence_endpoints_and_their_neighbors(self):
        needle = 'obsidianquartz'
        source = self.graph.add_node('Interview', TYPES.SOURCE, {**SOURCE, 'body': needle})
        person = self.add('Ada', TYPES.ENTITY, category='person')
        system = self.add('ERP', TYPES.ENTITY, category='system')
        downstream = self.add('Warehouse', TYPES.ENTITY, category='system')
        self.link(person, system, RELATIONS.USES, source_id=source.id, quote=needle)
        self.link(system, downstream, RELATIONS.FEEDS)
        pages = self._pages(self.reader, 'get_context', query=needle)
        self.assertEqual({node['id'] for page in pages for node in page['nodes']},
                         {person.id, system.id, downstream.id})
        edges = [edge for page in pages for edge in page['relationships']]
        uses = next(edge for edge in edges if edge['type'] == 'USES')
        self.assertEqual((uses['source'], uses['target']), (person.id, system.id))
        self.assertEqual(uses['properties']['source_id'], source.id)
        self.assertTrue(any(edge['type'] == 'FEEDS' and edge['target'] == downstream.id for edge in edges))
        self.assertIn(source.id, {item['id'] for page in pages for item in page['sources']})

    def test_context_keeps_conflicting_and_rejected_evidence(self):
        person = self.add('Ada', TYPES.ENTITY, category='person')
        system = self.add('ERP', TYPES.ENTITY, category='system')
        statements = ('Ada uses ERP every day.', 'Ada never uses ERP.')
        source_ids = set()
        for index, statement in enumerate(statements):
            source = self.graph.add_node(f'Interview {index}', TYPES.SOURCE,
                                         {**SOURCE, 'body': statement})
            source_ids.add(source.id)
            self.link(person, system, RELATIONS.USES, source_id=source.id, quote=statement)
            if index:
                self.graph.update_node(source.id, {'review': 'rejected'})
                self.graph.query(
                    'MATCH ()-[r:USES]->() WHERE r.source_id = $source SET r.review = $review',
                    {'source': source.id, 'review': 'rejected'},
                )
        pages = self._pages(self.reader, 'get_context', nodes=[person.id])
        uses = [edge for page in pages for edge in page['relationships'] if edge['type'] == 'USES']
        self.assertEqual({edge['properties']['quote'] for edge in uses}, set(statements))
        self.assertEqual({edge['properties']['source_id'] for edge in uses}, source_ids)
        rejected = next(edge for edge in uses if edge['properties']['quote'] == statements[1])
        self.assertEqual(rejected['properties']['review'], 'rejected')
        sources = {source['id']: source for page in pages for source in page['sources']}
        self.assertEqual(sources[rejected['properties']['source_id']]['properties']['review'], 'rejected')
        self.assertTrue(source_ids <= sources.keys())

    def test_unicode_sources_reconstruct_without_gaps_with_actual_byte_budget(self):
        body = ('Zażółć 🦊 gęślą e\u0301 "quoted" \n' * 1600) + 'KONIEC'
        source = self.graph.add_node('Unicode', TYPES.SOURCE, {**SOURCE, 'body': body})
        reader = AgentContext(self.graph, max_bytes=4096)
        pages = self._pages(reader, 'get_sources', max_bytes=4096, nodes=[source.id, source.id.upper()])
        self.assertGreater(len(pages), 1)
        self._assert_body(pages, source.id, body)
        for page in pages:
            self.assertEqual(page['nodes'], [])
            self.assertEqual(page['relationships'], [])
            self.assertFalse(page['sources'][0]['complete'])
        self.assertFalse(reader.has_pending)

    def test_context_source_cursor_reads_full_attached_body(self):
        body = ('Zażółć 🦊. ' * 2000) + 'The decisive observation.' + (' Afterward.' * 2000)
        source = self.graph.add_node('Long interview', TYPES.SOURCE, {**SOURCE, 'body': body})
        person = self.graph.add_node('Ada', TYPES.ENTITY, {'category': 'person'}, source=source.id,
                                     quote='The decisive observation.')
        reader = AgentContext(self.graph, max_bytes=8192)
        pages = self._pages(reader, 'get_context', max_bytes=8192, nodes=[person.id])
        excerpts = [item for page in pages for item in page['sources'] if item['id'] == source.id]
        self.assertTrue(any('The decisive observation.' in item['body'] for item in excerpts))
        self.assertTrue(any(not item['complete'] for item in excerpts))
        cursor = next(page['coverage']['sources_cursor'] for page in pages
                      if page['coverage']['sources_cursor'])
        self.assertTrue(reader.has_pending)
        full = self._pages(reader, 'get_sources', max_bytes=8192, cursor=cursor)
        self._assert_body(full, source.id, body)
        self.assertFalse(reader.has_pending)

    def test_context_pages_all_high_degree_cyclic_edges_in_deterministic_order(self):
        owner = self.add('Ada', TYPES.ENTITY, category='person', aliases=['integration-hub'])
        systems = [self.add(f'System {index:03}', TYPES.ENTITY, category='system') for index in range(130)]
        for system in systems:
            self.link(owner, system, RELATIONS.USES)
        for system, downstream in zip(systems, systems[1:] + systems[:1]):
            self.link(system, downstream, RELATIONS.FEEDS)
        expected_nodes = {owner.id, *(system.id for system in systems)}
        traversals = []
        for selectors in ({}, {'query': 'INTEGRATION-HUB'}, {'nodes': [owner.id]},
                          {'nodes': [self.evidence.id]}):
            for _ in range(2):
                reader = AgentContext(self.graph, max_bytes=8192)
                pages = self._pages(reader, 'get_context', max_bytes=8192, **selectors)
                traversals.append([
                    ([node['id'] for node in page['nodes']],
                     [edge['id'] for edge in page['relationships']],
                     [(source['id'], source['offset'], source['body']) for source in page['sources']])
                    for page in pages
                ])
            self.assertEqual(traversals[-2], traversals[-1])
            first = pages[0]
            self._assert_envelope(first, 8192)
            self.assertIsNotNone(first['next_cursor'])
            self.assertGreater(len(pages), 1)
            self.assertEqual({node['id'] for page in pages for node in page['nodes']}, expected_nodes)
            edges = [edge for page in pages for edge in page['relationships']]
            self.assertEqual(len({edge['id'] for edge in edges}), 391)
            uses = {(edge['source'], edge['target']) for edge in edges if edge['type'] == 'USES'}
            self.assertEqual(uses, {(owner.id, system.id) for system in systems})
            feeds = {(edge['source'], edge['target']) for edge in edges if edge['type'] == 'FEEDS'}
            self.assertEqual(feeds, {(system.id, downstream.id)
                                    for system, downstream in zip(systems, systems[1:] + systems[:1])})
            self.assertEqual({edge['source'] for edge in edges if edge['type'] == 'SOURCED_FROM'},
                             expected_nodes)
            self.assertTrue(all(edge['target'] == self.evidence.id
                                for edge in edges if edge['type'] == 'SOURCED_FROM'))
            self.assertFalse(reader.has_pending)
            self.assertEqual([source['id'] for page in pages for source in page['sources']],
                             [self.evidence.id])

    def test_empty_selection_and_canonical_duplicate_ids(self):
        with Graph() as graph:
            reader = AgentContext(graph)
            page = reader.get_context()
            self._assert_envelope(page)
            self.assertEqual((page['nodes'], page['relationships'], page['sources']), ([], [], []))
            self.assertIsNone(page['next_cursor'])
            self.assertFalse(reader.has_pending)
        person = self.add('Ada', TYPES.ENTITY, category='person')
        pages = self._pages(self.reader, 'get_context', nodes=[person.id.upper(), person.id])
        self.assertEqual([node['id'] for page in pages for node in page['nodes']], [person.id])
        missing = self.reader.get_context(query='nothing-matches-this')
        self.assertEqual((missing['nodes'], missing['relationships'], missing['sources']), ([], [], []))

    def test_read_bounds_selectors_types_and_identifiers_are_validated(self):
        person = self.add('Ada', TYPES.ENTITY, category='person')
        for limit in (0, -1, 101, True, 1.5, '2', None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.reader.search_nodes(limit=limit)
        for offset in (-1, True, 1.5, '2', None):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                self.reader.search_nodes(offset=offset)
        for node_type in ('invented', True, 42, [], {}):
            with self.subTest(type=node_type), self.assertRaises(ValueError):
                self.reader.search_nodes(type=node_type)
        for name in (42, True, [], {}):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.reader.search_nodes(name=name)
        for query in ('', '   ', True, 42, [], {}):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.reader.get_context(query=query)
        for ids in ([], [person.id] * 101, person.id, (person.id,), True, 42,
                    ['not-a-uuid'], [None], [12], [True], [str(uuid4())]):
            for read in (self.graph.read_nodes, lambda ids: self.reader.get_context(nodes=ids),
                         lambda ids: self.reader.get_sources(nodes=ids)):
                with self.subTest(ids=ids, read=read), self.assertRaises(ValueError):
                    read(ids)
        for arguments in ({}, {'nodes': None}, {'nodes': [person.id]}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                self.reader.get_sources(**arguments)
        with self.assertRaises(ValueError):
            self.reader.get_context(query='Ada', nodes=[person.id])
        for budget in (0, -1, True, 1.5, '4096', None):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                AgentContext(self.graph, max_bytes=budget)

    def test_oversized_indivisible_metadata_fails_explicitly(self):
        person = self.add('Ada', TYPES.ENTITY, category='person', description='不可分' * 8000)
        source = self.graph.add_node('Metadata', TYPES.SOURCE,
                                     {**SOURCE, 'provenance': '不可分' * 8000})
        for method, identity in (('get_context', person.id), ('get_sources', source.id)):
            reader = AgentContext(self.graph, max_bytes=4096)
            with self.subTest(method=method), self.assertRaisesRegex(ValueError, 'budget|fit|large|size'):
                getattr(reader, method)(nodes=[identity])

    def test_response_size_callback_budgets_actual_consumer_envelope(self):
        body = 'Zażółć 🦊 "quoted" \n' * 700
        source = self.graph.add_node('Unicode', TYPES.SOURCE, {**SOURCE, 'body': body})
        measured = []

        def response_size(result):
            envelope = {'text': json.dumps(result, ensure_ascii=False), 'structured': result}
            size = len(json.dumps(envelope, ensure_ascii=False).encode('utf-8')) + 512
            measured.append(size)
            return size

        reader = AgentContext(self.graph, max_bytes=4096, response_size=response_size)
        pages = self._pages(reader, 'get_sources', max_bytes=4096, nodes=[source.id])
        self.assertTrue(measured)
        self.assertGreater(len(pages), 1)
        self._assert_body(pages, source.id, body)
        for page in pages:
            self.assertLessEqual(response_size(page), 4096)

    def test_cursor_validation_method_mismatch_and_failed_pack_preserve_continuation(self):
        source = self.graph.add_node('Long', TYPES.SOURCE, {**SOURCE, 'body': 'Zażółć 🦊 ' * 3000})
        fail_packing = False

        def response_size(result):
            return 10 ** 9 if fail_packing else len(json.dumps(result, ensure_ascii=False).encode('utf-8'))

        prefix = f'{uuid4()}.'
        reader = AgentContext(self.graph, max_bytes=4096, cursor_prefix=prefix, response_size=response_size)
        first = reader.get_sources(nodes=[source.id])
        cursor = first['next_cursor']
        self.assertIsNotNone(cursor)
        self.assertTrue(cursor.startswith(prefix))
        self.assertEqual(str(UUID(cursor[len(prefix):])), cursor[len(prefix):])
        self.assertTrue(reader.has_pending)
        with self.assertRaises(ValueError):
            reader.get_context(cursor=cursor)
        for method in (reader.get_context, reader.get_sources):
            for token in ('', 'not-a-token', str(uuid4()), True, 42):
                with self.subTest(method=method, token=token), self.assertRaises(ValueError):
                    method(cursor=token)
            with self.assertRaises(ValueError):
                method(nodes=[source.id], cursor=cursor)
        with self.assertRaises(ValueError):
            reader.get_context(query='Long', cursor=cursor)
        fail_packing = True
        with self.assertRaises(ValueError):
            reader.get_sources(cursor=cursor)
        fail_packing = False
        pages = [first, *self._pages(reader, 'get_sources', max_bytes=4096, cursor=cursor)]
        self._assert_body(pages, source.id, source.properties['body'])
        self.assertFalse(reader.has_pending)

    def _pages(self, reader, method, *, max_bytes=65536, **selectors):
        pages = []
        seen = set()
        for _ in range(1000):
            page = getattr(reader, method)(**selectors)
            self._assert_envelope(page, max_bytes)
            pages.append(page)
            cursor = page['next_cursor']
            if method == 'get_context':
                self.assertEqual(page['coverage']['expansion_complete'], cursor is None)
            if cursor is None:
                return pages
            self.assertIsInstance(cursor, str)
            self.assertNotIn(cursor, seen, 'Pagination must advance instead of repeating a cursor')
            seen.add(cursor)
            self.assertTrue(reader.has_pending)
            selectors = {'cursor': cursor}
        self.fail('Pagination did not finish within 1000 pages')

    def _assert_envelope(self, page, max_bytes=65536):
        self.assertEqual(set(page), {'nodes', 'relationships', 'sources', 'coverage', 'next_cursor'})
        self.assertLessEqual(len(json.dumps(page, ensure_ascii=False).encode('utf-8')), max_bytes)
        self.assertIsInstance(page['coverage'], dict)
        self.assertIn('sources_cursor', page['coverage'])
        self.assertIsInstance(page['coverage']['sources_cursor'], (str, type(None)))
        if page['coverage']['selection'] != 'sources':
            self.assertEqual(page['coverage']['domain_hops'], 2)
        if page['next_cursor'] is not None:
            self.assertIsInstance(page['next_cursor'], str)
        self.assertEqual(len({source['id'] for source in page['sources']}), len(page['sources']))
        for node in page['nodes']:
            self.assertEqual(set(node), {'id', 'type', 'name', 'properties'})
            self.assertNotEqual(node['type'], 'source')
        for source in page['sources']:
            self.assertEqual(set(source),
                             {'id', 'type', 'name', 'properties', 'body', 'offset', 'length', 'complete'})
            self.assertEqual(source['type'], 'source')
            self.assertGreaterEqual(source['offset'], 0)
            self.assertLessEqual(source['offset'] + len(source['body']), source['length'])
            self.assertEqual(source['complete'],
                             source['offset'] == 0 and len(source['body']) == source['length'])
            if not source['complete']:
                self.assertIn(source['id'], page['coverage']['incomplete_source_ids'])
        for node in [*page['nodes'], *page['sources']]:
            self.assertEqual(str(UUID(node['id'])), node['id'])
            self.assertFalse({'id', 'name', 'body'} & node['properties'].keys())
        for edge in page['relationships']:
            self.assertEqual(set(edge), {'id', 'source', 'target', 'type', 'properties'})
            for endpoint in ('source', 'target'):
                self.assertEqual(str(UUID(edge[endpoint])), edge[endpoint])
            available_nodes = {node['id'] for node in page['nodes']}
            available_sources = {source['id'] for source in page['sources']}
            referenced_nodes = set(page['coverage']['referenced_node_ids'])
            referenced_sources = set(page['coverage']['referenced_source_ids'])
            self.assertIn(edge['source'], available_nodes | referenced_nodes)
            if edge['type'] == 'SOURCED_FROM':
                self.assertIn(edge['target'], available_sources | referenced_sources)
            else:
                self.assertIn(edge['target'], available_nodes | referenced_nodes)
            if edge['properties'].get('source_id'):
                self.assertIn(edge['properties']['source_id'], available_sources | referenced_sources)
        self.assertEqual(len({edge['id'] for edge in page['relationships']}), len(page['relationships']))

    def _assert_body(self, pages, identity, body):
        offset = 0
        chunks = []
        for page in pages:
            self.assertEqual(len(page['sources']), 1)
            source = page['sources'][0]
            self.assertEqual(source['id'], identity)
            self.assertEqual(source['length'], len(body))
            self.assertEqual(source['offset'], offset)
            self.assertTrue(source['body'])
            chunks.append(source['body'])
            offset += len(source['body'])
        self.assertEqual(''.join(chunks), body)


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
                                    if node_type == TYPES.DATA_SOURCE:
                                        meta['kind'] = 'table'
                                    node = graph.add_node(node_type, node_type, meta,
                                                          source=source.id, quote='First observation.')
                                properties = {**meta, 'id': node.id, 'name': node.name, 'review': 'proposed'}
                                if node_type == TYPES.VALUE:
                                    properties.update(kind='frequency', verdict='unverified')
                                elif node_type == TYPES.ENTITY:
                                    properties['kind'] = 'thing'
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
                        person = graph.add_node('Ada', TYPES.ENTITY, {'category': 'person'},
                                                source=source.id, quote='First observation.')
                        renamed = graph.update_node(person.id, {'name': 'Operations', 'category': 'department'})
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
                            graph.query('CREATE (:FdeNode:Entity {id: $id})', {'id': person.id})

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

    def test_committed_template_client_reopens_after_clone(self):
        """The template's ignore rules must keep every file Relate needs, and only drop the lease."""
        git = ['git', '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
               '-c', 'commit.gpgsign=false']
        with TemporaryDirectory() as tmp:
            origin, clone = Path(tmp) / 'origin', Path(tmp) / 'clone'
            shutil.copytree(Path(__file__).parents[1] / 'templates' / 'client', origin)
            with Graph(origin / 'graph') as graph:
                source = graph.add_node('Visit', TYPES.SOURCE, SOURCE)
            for command in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'graph']):
                subprocess.run([*git, *command], cwd=origin, check=True, capture_output=True)
            subprocess.run([*git, 'clone', '-q', str(origin), str(clone)], check=True, capture_output=True)
            with Graph(clone / 'graph', read_only=True) as graph:
                self.assertEqual(graph.find_nodes(), [source])
            with Graph(clone / 'graph'):
                pass
            status = subprocess.run([*git, 'status', '--porcelain'], cwd=clone, check=True,
                                    capture_output=True, text=True).stdout
            self.assertEqual(status, '', 'opening a clone must not dirty the working tree')


if __name__ == '__main__':
    unittest.main()
