"""Run with: uv run python -m unittest tests.test_workflow"""
import unittest

from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph
from tools.ontology.nodes import ValueNode
from tools.workflow import GAP_TEXT, WIDEN, EngagementWorkflow


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.graph = self.enterContext(Graph())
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
        self.add('Acme', TYPES.ENTITY, category='company')
        problem = self.add('Delayed orders', TYPES.PROBLEM, kind='one_off',
                           baseline='Orders delivered on time', unit_of_occurrence='one order')
        person = self.add('Owner and decider', TYPES.ENTITY, category='person', influence='decider')
        system = self.add('ERP', TYPES.ENTITY, category='system', access='Read-only export')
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
        self.assertEqual(self.workflow.poc_readiness(), [{
            'id': empty.id, 'title': 'Unexplored issue',
            'missing': ['value range', 'baseline', 'frequency and cost per occurrence',
                        'owner', 'decider', 'data access (system with access)',
                        'kind one_off or persistent'],
        }])
        self.graph.update_node(empty.id, {'review': 'rejected'})
        problem, _, _, _ = self.ready_problem()
        self.assertEqual(self.workflow.poc_readiness(), [{'id': problem.id, 'title': problem.name, 'missing': []}])
        self.assertEqual(self.workflow.stage(lang='en')['stage'], 'poc')

    def test_review_and_first_hand_are_not_confirmation(self):
        problem, person, system, values = self.ready_problem()
        self.graph.update_node(values['frequency'].id, {'verdict': 'unverified', 'review': 'approved'})
        self.graph.query('MATCH ()-[r:OWNS]->(p {id: $id}) SET r.first_hand = $value',
                         {'id': problem.id, 'value': False})
        self.graph.update_node(system.id, {'access': False})
        missing = self.workflow.poc_readiness()[0]['missing']
        self.assertIn('frequency or cost confirmed', missing)
        self.assertIn('owner', missing)
        self.assertIn('data access (system with access)', missing)
        self.graph.update_node(person.id, {'review': 'rejected'})
        self.assertIn('decider', self.workflow.poc_readiness()[0]['missing'])

    def test_annual_loss_is_computed_when_not_stored_and_rejection_removes_readiness(self):
        _, _, _, values = self.ready_problem()
        self.assertEqual(self.workflow.annual_losses()[0]['annual_loss']['id'], values['annual_loss'].id)
        self.graph.update_node(values['annual_loss'].id, {'review': 'rejected'})
        loss = self.workflow.annual_losses()[0]['annual_loss']
        self.assertEqual((loss['low'], loss['high'], loss['unit']), (1200, 2400, 'PLN/order × orders/year'))
        self.assertEqual((loss['basis'], loss['verdict']), ('data', 'unverified'))  # only frequency is confirmed
        self.assertEqual(loss['computed_from'], [values['frequency'].id, values['cost_per_occurrence'].id])
        self.assertEqual(self.workflow.poc_readiness()[0]['missing'], [])
        self.graph.update_node(values['cost_per_occurrence'].id, {'basis': 'estimate'})
        self.assertEqual(self.workflow.annual_losses()[0]['annual_loss']['basis'], 'estimate')
        self.graph.update_node(values['frequency'].id, {'review': 'rejected'})
        self.assertIsNone(self.workflow.annual_losses()[0]['annual_loss'])
        self.assertIn('value range', self.workflow.poc_readiness()[0]['missing'])
        result = self.workflow.stage()
        self.assertEqual(result['stage'], 'questions')
        self.assertEqual(result['poc_ready'], [])

    def test_rejected_edges_sources_and_artifacts_do_not_make_problem_ready(self):
        problem, _, _, values = self.ready_problem()
        self.graph.query('MATCH ()-[r:DECIDES_ON]->(p {id: $id}) SET r.review = $review',
                         {'id': problem.id, 'review': 'rejected'})
        self.graph.update_node(values['annual_loss'].id, {'verdict': 'artifact'})
        missing = self.workflow.poc_readiness()[0]['missing']
        self.assertIn('decider', missing)
        self.assertNotIn('value range', missing)  # computed from frequency and cost
        self.graph.update_node(self.source.id, {'review': 'rejected'})
        missing = self.workflow.poc_readiness()[0]['missing']
        self.assertIn('frequency or cost confirmed', missing)
        self.assertIn('owner', missing)

    def test_confirmation_requires_independent_verifier_and_selected_citation(self):
        _, _, _, values = self.ready_problem()
        frequency = self.graph.find_nodes(name=values['frequency'].name)[0]
        for changes in ({'verified_by': ' ANALYST '},
                        {'verification_quote': 'A different quote not in the source.'}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.graph.update_node(frequency.id, changes)
                current = self.graph.find_nodes(name=frequency.name)[0]
                self.assertEqual(current.properties, frequency.properties)
                self.assertEqual(self.workflow.poc_readiness()[0]['missing'], [])

    def test_confirmation_requires_matching_document_or_data_citation(self):
        _, _, _, values = self.ready_problem()
        value = self.graph.find_nodes(name=values['frequency'].name)[0]
        cases = (
            ({'verification_source': values['annual_loss'].id}, {}, self.quote),
            ({}, {'kind': 'document'}, self.quote),
            ({}, {'body': 'A different export.'}, self.quote),
            ({}, {'date': 'invalid'}, self.quote),
            ({}, {}, f' {self.quote} '),
        )
        for changes, source_changes, quote in cases:
            with self.subTest(changes=changes, source_changes=source_changes, quote=quote):
                current = value.updated(changes)
                source = {**self.source.properties, **source_changes}
                with self.assertRaisesRegex(ValueError, 'Confirmation needs its verification citation'):
                    current.validate_confirmation([(source, quote)])
                self.assertFalse(ValueNode.confirmation_valid(current.properties, [(source, quote)]))

    def test_rejected_verification_citation_remains_valid_but_ineligible(self):
        _, _, _, values = self.ready_problem()
        value = self.graph.find_nodes(name=values['frequency'].name)[0]
        self.graph.query('MATCH (v {id: $id})-[r:SOURCED_FROM]->() SET r.review = $review',
                         {'id': value.id, 'review': 'rejected'})
        value.validate_confirmation([(self.source.properties, self.quote)])
        citations = self.graph.verification_citations(value.properties)
        self.assertTrue(ValueNode.confirmation_valid(
            value.properties, ((row['source'], row['quote']) for row in citations),
        ))
        self.assertFalse(ValueNode.confirmation_eligible(value.properties, citations))

    def test_breadth_queries_ignore_rejected_nodes_and_edges(self):
        self.add('Acme', TYPES.ENTITY, category='company')
        department = self.add('Sales', TYPES.ENTITY, category='department')
        service = self.add('Delivery', TYPES.ENTITY, category='service')
        process = self.add('Offer', TYPES.ENTITY, category='process', journey_step=1)
        problem = self.add('Delay', TYPES.PROBLEM)
        person = self.add('Ada', TYPES.ENTITY, category='person', influence='user')
        self.link(process, department, RELATIONS.PART_OF)
        self.link(person, department, RELATIONS.WORKS_IN)
        self.link(person, process, RELATIONS.OWNS, first_hand=True)
        self.link(problem, process, RELATIONS.AFFECTS)
        self.link(process, service, RELATIONS.DELIVERS)
        initial = self.workflow.gaps()
        self.assertTrue(any('order path is not mapped' in gap for gap in initial))
        self.assertTrue(any('no money flows' in gap for gap in initial))
        self.assertTrue(any('all problems sit in one place' in gap for gap in initial))
        self.assertFalse(any('Sales: nobody asked' in gap for gap in initial))
        self.assertFalse(any('Delivery: we do not know' in gap for gap in initial))
        self.graph.update_node(problem.id, {'review': 'rejected'})
        self.graph.query('MATCH ()-[r:DELIVERS]->() SET r.review = $review', {'review': 'rejected'})
        widened = self.workflow.gaps()
        self.assertTrue(any('Sales: nobody asked' in gap for gap in widened))
        self.assertTrue(any('Delivery: we do not know' in gap for gap in widened))
        self.graph.update_node(process.id, {'review': 'rejected'})
        self.assertIn('Sales: no known processes in this department.', self.workflow.gaps())

    def test_every_gap_code_has_text_in_every_language(self):
        for lang, texts in GAP_TEXT.items():
            self.assertEqual(set(texts), set(GAP_TEXT['en']), lang)
        self.assertLessEqual(WIDEN, set(GAP_TEXT['en']))

    def test_second_hand_owner_is_named_instead_of_reported_missing(self):
        process = self.add('Invoicing', TYPES.ENTITY, category='process')
        self.assertIn('Invoicing: process without an owner.', self.workflow.gaps())
        owner = self.add('Basia', TYPES.ENTITY, category='person')
        self.link(owner, process, RELATIONS.OWNS)
        self.assertNotIn('Invoicing: process without an owner.', self.workflow.gaps())
        self.assertIn('Invoicing: owner known only second-hand (Basia); confirm with that person.', self.workflow.gaps())
        self.link(owner, process, RELATIONS.OWNS, first_hand=True)
        self.assertFalse([gap for gap in self.workflow.gaps() if gap.startswith('Invoicing')])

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


class LossPeriodTest(unittest.TestCase):
    def test_frequency_without_year_is_not_an_annual_loss(self):
        from tools.ontology.nodes.valuation import ValueNode
        cost = {'id': 'c', 'low': 10, 'high': 20, 'unit': 'USD/order', 'basis': 'stated'}
        yearly = ValueNode.annual_loss({'cost_per_occurrence': cost, 'frequency': {
            'id': 'f', 'low': 5, 'high': 5, 'unit': 'orders/year', 'basis': 'data'}})
        event = ValueNode.annual_loss({'cost_per_occurrence': cost, 'frequency': {
            'id': 'f', 'low': 5, 'high': 5, 'unit': 'orders in the December 2022 outage', 'basis': 'data'}})
        self.assertTrue(yearly['per_year'])
        self.assertFalse(event['per_year'])
        self.assertEqual((event['low'], event['high']), (50, 100))
