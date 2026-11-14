"""Run with: uv run python -m tools.ontology.test_inspection"""
import unittest

from .enums import RELATIONS, TYPES
from .evidence import ConfirmationEvidence
from .graph import Graph
from .integrity import ModelIntegrity
from .qualification import ProblemQualification
from .nodes import SourceNode, ValueNode
from ..workflow import EngagementWorkflow


class InspectionTest(unittest.TestCase):
    def setUp(self):
        self.graph = self.enterContext(Graph())
        self.integrity = ModelIntegrity(self.graph)
        self.qualification = ProblemQualification(self.graph)
        self.workflow = EngagementWorkflow(self.graph)
        self.quote = 'The export contains twelve delayed orders costing 100 PLN each.'
        self.source = self.graph.add_node('Order export', TYPES.SOURCE, {
            'kind': 'data', 'body': 'Context. ' * 400 + self.quote,
            'date': '2026-11-01', 'provenance': 'ERP export orders.csv',
        })

    def add(self, name, node_type, **meta):
        return self.graph.add_node(name, node_type, meta, source=self.source.id, quote=self.quote)

    def link(self, source, target, relation, *, first_hand=False):
        return self.graph.link_node(source.id, target.id, relation, source_id=self.source.id,
                                    quote=self.quote, first_hand=first_hand)

    def ready_problem(self):
        self.add('Acme', TYPES.COMPANY)
        problem = self.add('Delayed orders', TYPES.PROBLEM, kind='one_off',
                           baseline='Orders delivered on time', unit_of_occurrence='one order')
        person = self.add('Owner and decider', TYPES.PERSON, influence='decider')
        system = self.add('ERP', TYPES.SYSTEM, access='Read-only export')
        self.link(person, problem, RELATIONS.OWNS, first_hand=True)
        self.link(person, problem, RELATIONS.DECIDES_ON, first_hand=True)
        self.link(problem, system, RELATIONS.AFFECTS)
        values = {}
        for kind, low, high, unit in (
                ('annual_loss', 1200, 2400, 'PLN/year'),
                ('frequency', 12, 24, 'orders/year'),
                ('cost_per_occurrence', 100, 100, 'PLN/order')):
            values[kind] = self.graph.add_value(problem.id, kind, {
                'low': low, 'high': high, 'unit': unit, 'basis': 'data', 'author': 'analyst',
            }, source=self.source.id, quote=self.quote)
        self.graph.update_node(values['frequency'].id, {
            'verdict': 'confirmed', 'verified_by': 'reviewer',
            'verification_source': self.source.id, 'verification_quote': self.quote,
        })
        return problem, person, system, values

    def test_missing_conditions_and_complete_problem_use_names_and_full_source(self):
        empty = self.add('Unexplored issue', TYPES.PROBLEM)
        self.assertEqual(self.qualification.poc_readiness(), [{
            'id': empty.id, 'title': 'Unexplored issue',
            'missing': ['value range', 'baseline', 'frequency and cost per occurrence',
                        'owner', 'decider', 'data access (system with access)',
                        'kind one_off or persistent'],
        }])
        self.graph.update_node(empty.id, {'review': 'rejected'})
        problem, _, _, _ = self.ready_problem()
        self.assertEqual(self.integrity.validate(), ([], []))
        self.assertEqual(self.qualification.poc_readiness(), [{'id': problem.id, 'title': problem.name, 'missing': []}])
        self.assertEqual(self.workflow.stage(lang='en')['stage'], 'poc')

    def test_review_and_first_hand_are_not_confirmation(self):
        problem, person, system, values = self.ready_problem()
        self.graph.update_node(values['frequency'].id, {'verdict': 'unverified', 'review': 'approved'})
        self.graph.query('MATCH ()-[r:OWNS]->(p {id: $id}) SET r.first_hand = $value',
                         {'id': problem.id, 'value': False})
        self.graph.update_node(system.id, {'access': False})
        missing = self.qualification.poc_readiness()[0]['missing']
        self.assertIn('frequency or cost confirmed', missing)
        self.assertIn('owner', missing)
        self.assertIn('data access (system with access)', missing)
        self.graph.update_node(person.id, {'review': 'rejected'})
        self.assertIn('decider', self.qualification.poc_readiness()[0]['missing'])

    def test_rejecting_confirmed_value_preserves_valid_evidence_but_removes_readiness(self):
        _, _, _, values = self.ready_problem()
        loss = values['annual_loss']
        self.graph.update_node(loss.id, {
            'verdict': 'confirmed', 'verified_by': 'reviewer',
            'verification_source': self.source.id, 'verification_quote': self.quote,
        })
        self.graph.update_node(loss.id, {'review': 'rejected'})
        self.assertEqual(self.integrity.validate(), ([], []))
        self.assertIn('value range', self.qualification.poc_readiness()[0]['missing'])
        result = self.workflow.stage()
        self.assertEqual(result['model_errors'], 0)
        self.assertEqual(result['poc_ready'], [])

    def test_rejected_edges_sources_and_artifacts_do_not_make_problem_ready(self):
        problem, _, _, values = self.ready_problem()
        self.graph.query('MATCH ()-[r:DECIDES_ON]->(p {id: $id}) SET r.review = $review',
                         {'id': problem.id, 'review': 'rejected'})
        self.graph.update_node(values['annual_loss'].id, {'verdict': 'artifact'})
        missing = self.qualification.poc_readiness()[0]['missing']
        self.assertIn('decider', missing)
        self.assertIn('value range', missing)
        self.graph.update_node(self.source.id, {'review': 'rejected'})
        missing = self.qualification.poc_readiness()[0]['missing']
        self.assertIn('frequency or cost confirmed', missing)
        self.assertIn('owner', missing)
        self.assertEqual(self.integrity.validate(), ([], []))

    def test_cypher_quote_bypass_is_an_error_and_blocks_poc_stage(self):
        problem, _, _, _ = self.ready_problem()
        self.graph.query('MATCH (p {id: $id})-[r:SOURCED_FROM]->() SET r.quote = $quote',
                         {'id': problem.id, 'quote': 'This sentence never appeared.'})
        errors, _ = self.integrity.validate()
        self.assertTrue(any('quote not found' in error for error in errors), errors)
        result = self.workflow.stage(lang='en')
        self.assertEqual(result['stage'], 'questions')
        self.assertEqual(result['poc_ready'], [])
        self.assertGreater(result['model_errors'], 0)

    def test_confirmation_requires_independent_verifier_and_selected_citation(self):
        _, _, _, values = self.ready_problem()
        frequency = values['frequency'].id
        for changes in ({'verified_by': ' ANALYST '},
                        {'verification_quote': 'A different quote not in the source.'}):
            with self.subTest(changes=changes):
                self.graph.query('MATCH (v {id: $id}) SET v += $changes',
                                 {'id': frequency, 'changes': changes})
                self.assertIn('frequency or cost confirmed', self.qualification.poc_readiness()[0]['missing'])
                self.assertTrue(self.integrity.validate()[0])
                self.graph.update_node(frequency, {
                    'verified_by': 'reviewer', 'verification_quote': self.quote,
                })

    def test_direct_cypher_invalid_properties_endpoints_and_duplicate_components(self):
        problem, _, system, values = self.ready_problem()
        self.graph.query('''MATCH (p {id: $problem}), (s {id: $system}), (v {id: $value})
            CREATE (p)-[:OWNS]->(s), (p)-[:HAS_VALUE]->(v)
            SET v.low = $low, v.review = $review''', {
                'problem': problem.id, 'system': system.id, 'value': values['frequency'].id,
                'low': True, 'review': 'invalid',
            })
        self.graph.query('CREATE (:alien {id: $id, name: $name})', {'id': 'not-a-uuid', 'name': 'Alien'})
        self.graph.query('CREATE (:company {id: $id, name: $name, review: $review})',
                         {'id': 'invalid-identity', 'name': 'Malformed company', 'review': 'proposed'})
        errors, _ = self.integrity.validate()
        for fragment in ('numeric', 'review', 'invalid endpoints', 'first_hand', 'evidence source',
                         'duplicate value component', 'exactly one problem', 'unknown or ambiguous', 'UUID'):
            self.assertTrue(any(fragment in error for error in errors), (fragment, errors))
        self.assertEqual(self.workflow.stage()['poc_ready'], [])

    def test_hydration_preserves_invalid_properties_for_inspection(self):
        _, _, _, values = self.ready_problem()
        value = values['annual_loss']
        self.graph.query('MATCH (v {id: $id}) SET v.low = $low REMOVE v.verdict, v.review',
                         {'id': value.id, 'low': True})
        self.graph.query('MATCH (s {id: $id}) REMOVE s.body', {'id': self.source.id})
        hydrated_value = self.graph.find_nodes(name=value.name)[0]
        hydrated_source = self.graph.find_nodes(name=self.source.name)[0]
        self.assertIs(type(hydrated_value), ValueNode)
        self.assertIs(type(hydrated_source), SourceNode)
        self.assertEqual(hydrated_value.id, value.id)
        self.assertIs(hydrated_value.properties['low'], True)
        self.assertNotIn('verdict', hydrated_value.properties)
        self.assertNotIn('review', hydrated_value.properties)
        self.assertNotIn('body', hydrated_source.properties)
        errors, _ = self.integrity.validate()
        for fragment in ('numeric', 'verdict', 'review', 'source body'):
            self.assertTrue(any(fragment in error for error in errors), (fragment, errors))
        self.assertEqual(self.workflow.stage()['poc_ready'], [])

    def test_confirmation_matching_is_shared_by_mutation_and_inspection(self):
        _, _, _, values = self.ready_problem()
        value = self.graph.find_nodes(name=values['frequency'].name)[0]
        evidence = ConfirmationEvidence(self.graph)
        cases = (
            ({'verification_source': values['annual_loss'].id}, {}, self.quote),
            ({'verified_by': ' ANALYST '}, {}, self.quote),
            ({}, {'kind': 'document'}, self.quote),
            ({}, {'body': 'A different export.'}, self.quote),
            ({}, {'date': 'invalid'}, self.quote),
            ({}, {}, f' {self.quote} '),
        )
        for changes, source_changes, quote in cases:
            with self.subTest(changes=changes, source_changes=source_changes, quote=quote):
                self.graph.query('''MATCH (v {id: $value})-[r:SOURCED_FROM]->(s {id: $source})
                    SET v += $changes, s += $source_changes, r.quote = $quote''', {
                        'value': value.id, 'source': self.source.id, 'changes': changes,
                        'source_changes': source_changes, 'quote': quote,
                    })
                current = self.graph.find_nodes(name=value.name)[0]
                source = {**self.source.properties, **source_changes}
                self.assertFalse(current.matches_verification(source, quote))
                with self.assertRaisesRegex(ValueError, 'Confirmation needs its verification citation'):
                    current.validate_confirmation([(source, quote)])
                self.assertFalse(evidence.is_valid(current.properties))
                self.assertIn(
                    f'{value.id}: confirmed value needs matching document or data evidence with a valid quote',
                    self.integrity.validate()[0],
                )
                self.graph.query('''MATCH (v {id: $value})-[r:SOURCED_FROM]->(s {id: $source})
                    SET v += $properties, s += $source_properties, r.quote = $quote''', {
                        'value': value.id, 'source': self.source.id, 'properties': value.properties,
                        'source_properties': self.source.properties, 'quote': self.quote,
                    })

    def test_rejected_verification_citation_remains_valid_but_ineligible(self):
        _, _, _, values = self.ready_problem()
        value = self.graph.find_nodes(name=values['frequency'].name)[0]
        self.graph.query('MATCH (v {id: $id})-[r:SOURCED_FROM]->() SET r.review = $review',
                         {'id': value.id, 'review': 'rejected'})
        self.assertTrue(value.matches_verification(self.source.properties, self.quote))
        value.validate_confirmation([(self.source.properties, self.quote)])
        evidence = ConfirmationEvidence(self.graph)
        self.assertTrue(evidence.is_valid(value.properties))
        self.assertFalse(evidence.is_eligible(value.properties))
        self.assertEqual(self.integrity.validate(), ([], []))

    def test_malformed_labels_preserve_component_owner_and_identity_diagnostics(self):
        problem, _, _, values = self.ready_problem()
        value = values['frequency']
        self.graph.query('''MATCH (p {id: $problem}), (v {id: $value})
            SET p:alien, v:alien CREATE (p)-[:HAS_VALUE]->(v)''',
                         {'problem': problem.id, 'value': value.id})
        self.graph.query('CREATE (:value:alien {name: $name}), (:alien {id: $id})',
                         {'name': 'Malformed orphan', 'id': self.source.id})
        errors, _ = self.integrity.validate()
        for expected in (
                f'{problem.id}: duplicate value component frequency',
                f'{value.id}: value must belong to exactly one problem (found 2)',
                'None: value must belong to exactly one problem (found 0)',
                f'{self.source.id}: duplicate identity (2 nodes)',
                '<missing id>: missing FdeNode identity label'):
            self.assertIn(expected, errors)
        for nid in (problem.id, value.id, '<missing id>'):
            self.assertTrue(any(error.startswith(f'{nid}: unknown or ambiguous node type')
                                for error in errors), errors)

    def test_malformed_unhashable_identity_still_inspects_its_citations(self):
        self.graph.query('''MATCH (s {id: $source})
            CREATE (n:company {id: $id, name: $name, review: $review}),
                (n)-[:SOURCED_FROM {quote: $quote}]->(s)''', {
                    'source': self.source.id, 'id': ['invalid'], 'name': 'Malformed identity',
                    'review': 'proposed', 'quote': self.quote,
                })
        errors, _ = self.integrity.validate()
        self.assertIn("['invalid']: id must be a UUID", errors)
        self.assertFalse(any('no sources' in error for error in errors), errors)

    def test_breadth_queries_ignore_rejected_nodes_and_edges(self):
        self.add('Acme', TYPES.COMPANY)
        department = self.add('Sales', TYPES.DEPARTMENT)
        service = self.add('Delivery', TYPES.SERVICE)
        process = self.add('Offer', TYPES.PROCESS, journey_step=1)
        problem = self.add('Delay', TYPES.PROBLEM)
        person = self.add('Ada', TYPES.PERSON, influence='user')
        self.link(process, department, RELATIONS.PART_OF)
        self.link(person, department, RELATIONS.WORKS_IN)
        self.link(person, process, RELATIONS.OWNS, first_hand=True)
        self.link(problem, process, RELATIONS.AFFECTS)
        self.link(process, service, RELATIONS.DELIVERS)
        initial = self.qualification.gaps()
        self.assertTrue(any('order path is not mapped' in gap for gap in initial))
        self.assertTrue(any('no money flows' in gap for gap in initial))
        self.assertTrue(any('all problems sit in one place' in gap for gap in initial))
        self.assertFalse(any('Sales: nobody asked' in gap for gap in initial))
        self.assertFalse(any('Delivery: we do not know' in gap for gap in initial))
        self.graph.update_node(problem.id, {'review': 'rejected'})
        self.graph.query('MATCH ()-[r:DELIVERS]->() SET r.review = $review', {'review': 'rejected'})
        widened = self.qualification.gaps()
        self.assertTrue(any('Sales: nobody asked' in gap for gap in widened))
        self.assertTrue(any('Delivery: we do not know' in gap for gap in widened))
        self.graph.update_node(process.id, {'review': 'rejected'})
        self.assertIn('Sales: no known processes in this department.', self.qualification.gaps())

    def test_stage_precedence_and_visit_dates_are_filesystem_free(self):
        recording = ('2026-11-02', 'raw/2026-11-02.wav')
        question = ('2026-11-03', 'questions/2026-11-03.md')
        self.assertEqual(self.workflow.stage(recordings=[recording], questions=[question])['stage'], 'start')
        self.ready_problem()
        result = self.workflow.stage(recordings=[recording], questions=[question], lang='en')
        self.assertEqual((result['stage'], result['visit'], result['visits_done']), ('after-visit', 1, 0))
        self.graph.add_node('Visit', TYPES.SOURCE, {
            'kind': 'interview', 'body': 'Consented interview transcript.', 'date': recording[0],
            'provenance': recording[1], 'consent': True,
        })
        result = self.workflow.stage(recordings=[recording], questions=[question], lang='en')
        self.assertEqual((result['stage'], result['visit'], result['visits_done']), ('before-visit', 2, 1))
        self.assertEqual(result['recordings_without_transcript'], [])
        self.assertEqual(result['pending_questions'], question[1])
        self.graph.add_node('Follow-up notes', TYPES.SOURCE, {
            'kind': 'fde_note', 'body': 'Follow-up visit notes.', 'date': question[0],
            'provenance': 'FDE notes',
        })
        self.assertEqual(self.workflow.stage(questions=[question])['stage'], 'poc')
        self.graph.query('MATCH (p:problem) SET p.stage = $stage', {'stage': 'in_trial'})
        self.assertEqual(self.workflow.stage()['stage'], 'questions')


if __name__ == '__main__':
    unittest.main()
