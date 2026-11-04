"""Questions and legacy knowledge use the core ontology's field dictionary."""
import copy
import json
import unittest
from unittest.mock import patch

import fde


class QuestionFieldTests(unittest.TestCase):
    def setUp(self):
        self.ontology = fde.load_ontology()
        self.rules = json.loads(fde.RULES.read_text())

    def assert_schema_path(self, concept, path):
        fields = next(c['fields'] for c in self.ontology['concepts'] if c['name'] == concept)
        field = {}
        for part in path.split('.'):
            self.assertIn(part, fields, (concept, path))
            field = fields[part]
            fields = self.ontology['embedded_records'].get(field['type'], {}).get('fields', {})
        return field

    def test_problem_value_baseline_and_symptom_questions(self):
        estimate = {'low': 1, 'high': 2, 'unit': 'occurrences/year',
                    'sources': ['test:source'], 'confidence': 'stated'}
        complete = {
            'symptom': 'We re-enter orders each morning at reception.',
            'value': {
                'frequency': estimate,
                'scale': dict(estimate, unit='orders/occurrence'),
                'cost_per_occurrence': dict(estimate, unit='PLN/occurrence'),
                'annual_value_lost': dict(estimate, unit='PLN/year'),
                'annual_value_gain': dict(estimate, unit='PLN/year'),
                'baseline': 'No re-entry for reception orders in 2026, per test:source.',
            },
        }
        empty = {'symptom': None, 'value': dict.fromkeys(complete['value'])}
        partial = copy.deepcopy(complete)
        partial['value']['scale'] = None
        del partial['value']['cost_per_occurrence']
        cases = [
            ('complete', complete, []),
            ('nulls', empty, [
                ('test:nulls', 'P-07', ['value.frequency', 'value.scale', 'value.cost_per_occurrence']),
                ('test:nulls', 'P-08', ['value.baseline']),
                ('test:nulls', 'P-09', ['symptom']),
            ]),
            ('absent', {}, [
                ('test:absent', 'P-07', ['value.frequency', 'value.scale', 'value.cost_per_occurrence']),
                ('test:absent', 'P-08', ['value.baseline']),
                ('test:absent', 'P-09', ['symptom']),
            ]),
            ('partial', partial, [
                ('test:partial', 'P-07', ['value.scale', 'value.cost_per_occurrence']),
            ]),
        ]
        for location in ('knowledge', 'card'):
            for name, values, expected in cases:
                with self.subTest(location=location, case=name):
                    card = {'id': f'test:{name}', 'type': 'problem', 'title': 'Test'}
                    if location == 'knowledge':
                        card['knowledge'] = values
                    else:
                        card.update(values)
                    actual = [(q['card'], q['rule'], q['missing']) for q in fde.questions([card])
                              if q['rule'] in ('P-07', 'P-08', 'P-09')]
                    self.assertEqual(actual, expected)

    def test_empty_estimates_and_whitespace_do_not_answer_questions(self):
        placeholder = {'low': None, 'high': None, 'unit': None, 'sources': [], 'confidence': None}
        values = {'symptom': ' \t\n', 'value': {
            'frequency': placeholder, 'scale': {'estimate': placeholder},
            'cost_per_occurrence': placeholder}}
        for location in ('knowledge', 'card'):
            with self.subTest(location=location):
                card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test'}
                if location == 'knowledge':
                    card['knowledge'] = values
                else:
                    card.update(values)
                self.assertEqual([(q['rule'], q['missing']) for q in fde.questions([card])
                                  if q['rule'] in ('P-07', 'P-09')], [
                    ('P-07', ['value.frequency', 'value.scale', 'value.cost_per_occurrence']),
                    ('P-09', ['symptom']),
                ])

    def test_missing_values_and_meaningful_falsy_values(self):
        rule = {'id': 'test', 'type': 'problem', 'missing_any': ['impact'],
                'question': 'Test?', 'purpose': 'Test'}
        for value in (None, '', ' \t', [], {}, {'nested': {'text': ' ', 'items': []}}):
            with self.subTest(empty=value):
                card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test', 'impact': value}
                self.assertEqual([q['missing'] for q in fde.questions([card], [rule])], [['impact']])
        for value in (0, False, {'low': 0}, 'Given', ['test:source']):
            with self.subTest(present=value):
                card['impact'] = value
                self.assertEqual(fde.questions([card], [rule]), [])

    def test_empty_knowledge_does_not_hide_top_level_or_alias_value(self):
        card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test',
                'knowledge': {'impact': {'empty': None}}, 'impact': 'Lost time'}
        rule = next(r for r in self.rules if r['id'] == 'P-01')
        self.assertEqual(fde.question_value(card, 'impact', self.ontology), 'Lost time')
        self.assertEqual(fde.questions([card], [rule]), [])
        del card['impact']
        card['knowledge']['old_impact'] = 'Lost time'
        ontology = copy.deepcopy(self.ontology)
        ontology['legacy_aliases']['knowledge_fields'] = {'problem': {'old_impact': 'impact'}}
        with patch.object(fde, 'load_ontology', return_value=ontology):
            self.assertEqual(fde.question_value(card, 'impact', ontology), 'Lost time')
            self.assertEqual(fde.questions([card], [rule]), [])

    def test_annual_loss_evidence_requires_a_present_estimate(self):
        rule = next(r for r in self.rules if r['id'] == 'P-02')
        self.assertEqual(rule.get('when_present'), ['value.annual_value_lost'])
        cases = [
            ({}, []),
            ({'annual_value_lost': None}, []),
            ({'annual_value_lost': {'low': None, 'high': None, 'unit': ' ',
                                    'sources': [], 'confidence': None}}, []),
            ({'annual_value_lost': {'low': 0, 'high': 10}}, ['P-02']),
            ({'annual_value_lost': {'low': 1, 'confidence': 'stated'}}, ['P-02']),
            ({'annual_value_lost': {'low': 1, 'confidence': 'company_document'}}, ['P-02']),
            ({'annual_value_lost': {'low': 1, 'confidence': 'data'}}, []),
        ]
        for location in ('knowledge', 'card'):
            for value, expected in cases:
                with self.subTest(location=location, value=value):
                    card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test',
                            'knowledge': {}}
                    container = card['knowledge'] if location == 'knowledge' else card
                    container['value'] = value
                    self.assertEqual([q['rule'] for q in fde.questions([card], [rule])], expected)

    def test_when_present_requires_every_path_for_both_rule_shapes(self):
        missing_rule = {'id': 'test', 'type': 'problem', 'when_present': ['value.frequency', 'symptom'],
                        'missing_any': ['impact'], 'question': 'Test?', 'purpose': 'Test'}
        manual_rule = {'id': 'manual', 'type': 'problem', 'when_present': ['value.frequency', 'symptom'],
                       'question_field': 'next_question', 'purpose': 'Test'}
        card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test',
                'next_question': 'What is missing?', 'value': {'frequency': {'low': 0}}, 'symptom': ' '}
        rules = [missing_rule, manual_rule]
        self.assertEqual(fde.questions([card], rules), [])
        card['symptom'] = 'Repeated entry'
        card['value']['frequency'] = {'low': None}
        self.assertEqual(fde.questions([card], rules), [])
        card['value']['frequency'] = {'low': 0}
        self.assertEqual([(q['rule'], q['missing']) for q in fde.questions([card], rules)],
                         [('test', ['impact']), ('manual', [])])

    def test_weak_evidence_and_hypotheses_keep_questions_open(self):
        cases = [
            ('P-02', {'value': {'annual_value_lost': {'confidence': 'stated'}}}, True),
            ('P-02', {'value': {'annual_value_lost': {'confidence': 'company_document'}}}, True),
            ('P-02', {'value': {'annual_value_lost': {'confidence': 'data'}}}, False),
            ('P-03', {'cause': {'status': 'hypothesis'}}, True),
            ('P-03', {'cause': {'status': 'confirmed'}}, False),
            ('P-02', {'impact_verified': 'Checked in source'}, False),
            ('P-03', {'cause_verified': 'Checked in source'}, True),
        ]
        for rule_id, values, fires in cases:
            rule = next(r for r in self.rules if r['id'] == rule_id)
            for location in ('knowledge', 'card'):
                with self.subTest(rule=rule_id, values=values, location=location):
                    card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test'}
                    if location == 'knowledge':
                        card['knowledge'] = values
                    else:
                        card.update(values)
                    self.assertEqual([q['rule'] for q in fde.questions([card], [rule])],
                                     [rule_id] if fires else [])

    def test_annual_value_question_lists_only_missing_values(self):
        cases = [
            ({}, [('P-10', ['value.annual_value_lost', 'value.annual_value_gain'])]),
            ({'annual_value_lost': {'low': None}, 'annual_value_gain': {}},
             [('P-10', ['value.annual_value_lost', 'value.annual_value_gain'])]),
            ({'annual_value_lost': {'low': 0}}, [('P-10', ['value.annual_value_gain'])]),
            ({'annual_value_gain': {'low': 10}}, [('P-10', ['value.annual_value_lost'])]),
            ({'annual_value_lost': {'low': 0}, 'annual_value_gain': {'low': 10}}, []),
        ]
        for location in ('knowledge', 'card'):
            for value, expected in cases:
                with self.subTest(location=location, value=value):
                    card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test', 'knowledge': {}}
                    container = card['knowledge'] if location == 'knowledge' else card
                    container['value'] = value
                    self.assertEqual([(q['rule'], q['missing']) for q in fde.questions([card])
                                      if q['rule'] == 'P-10'], expected)

    def test_complete_problem_closes_impact_and_value_questions(self):
        estimate = {'low': 1, 'high': 2, 'unit': 'occurrences/year',
                    'sources': ['test:source'], 'confidence': 'data'}
        values = {'impact': 'Lost reception time', 'symptom': 'We re-enter orders every morning.',
                  'value': {'frequency': estimate, 'scale': dict(estimate, unit='orders/occurrence'),
                            'cost_per_occurrence': dict(estimate, unit='PLN/occurrence'),
                            'annual_value_lost': dict(estimate, unit='PLN/year'),
                            'annual_value_gain': dict(estimate, unit='PLN/year'),
                            'baseline': 'No re-entry for reception orders in 2026, per test:source.'}}
        for location in ('knowledge', 'card'):
            with self.subTest(location=location):
                card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test', 'knowledge': {}}
                if location == 'knowledge':
                    card['knowledge'] = values
                else:
                    card.update(values)
                self.assertEqual([q['rule'] for q in fde.questions([card])
                                  if q['rule'] in ('P-01', 'P-02', 'P-07', 'P-08', 'P-09', 'P-10')], [])

    def test_rule_counts(self):
        self.assertEqual(len(self.rules), 16)
        self.assertEqual(sum('missing_any' in r for r in self.rules), 15)
        self.assertEqual([r['id'] for r in self.rules if 'question_field' in r], ['M-01'])

    def test_satisfaction_options_are_declared_enum_values(self):
        expected = {'P-02': {'value.annual_value_lost.confidence': ['data']},
                    'P-03': {'cause.status': ['confirmed']}}
        self.assertEqual({r['id']: r['satisfied_when'] for r in self.rules if 'satisfied_when' in r}, expected)
        for rule in self.rules:
            for path, allowed in rule.get('satisfied_when', {}).items():
                self.assertIn(path, rule['missing_any'])
                field = self.assert_schema_path(fde.canonical_type(rule['type'], self.ontology), path)
                enum = field.get('enum', self.ontology['enums'].get(field.get('enum_ref'), []))
                self.assertTrue(allowed)
                self.assertTrue(set(allowed) <= set(enum), (rule['id'], path, allowed, enum))

    def test_satisfaction_options_drive_behavior_not_rule_ids(self):
        rule = {'id': 'test', 'type': 'problem', 'missing_any': ['cause.status'],
                'satisfied_when': {'cause.status': ['hypothesis']}, 'question': 'Test?', 'purpose': 'Test'}
        card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test', 'cause': {'status': 'confirmed'}}
        self.assertEqual([q['missing'] for q in fde.questions([card], [rule])], [['cause.status']])
        card['cause']['status'] = 'hypothesis'
        self.assertEqual(fde.questions([card], [rule]), [])

    def test_all_question_paths_are_declared_on_the_rule_type(self):
        for rule in self.rules:
            concept = fde.canonical_type(rule['type'], self.ontology)
            for path in (rule.get('missing_any', []) + rule.get('when_present', [])
                         + ([rule['question_field']] if 'question_field' in rule else [])):
                with self.subTest(rule=rule['id'], path=path):
                    self.assert_schema_path(concept, path)

    def test_alias_targets_are_declared_on_their_type(self):
        for concept, aliases in self.ontology['legacy_aliases'].get('knowledge_fields', {}).items():
            for old, target in aliases.items():
                with self.subTest(concept=concept, old=old):
                    self.assertNotEqual(old, target)
                    self.assert_schema_path(concept, target)

    def test_trial_questions_belong_only_to_project(self):
        for kind in ('problem', 'solution', 'project', 'projekt'):
            card = {'id': 'test:card', 'type': kind, 'title': 'Test'}
            actual = [q['rule'] for q in fde.questions([card]) if q['rule'] in ('P-06', 'R-01', 'R-02', 'J-01')]
            self.assertEqual(actual, ['P-06', 'R-01', 'R-02', 'J-01'] if kind in ('project', 'projekt') else [])
        for kind in ('problem', 'solution'):
            fields = next(c['fields'] for c in self.ontology['concepts'] if c['name'] == kind)
            self.assertTrue({'acceptance_criteria', 'consent', 'rollback'}.isdisjoint(fields))

    def test_project_questions_cover_all_upfront_criteria(self):
        card = {'id': 'test:project', 'type': 'project', 'title': 'Test', 'knowledge': {
            'approval': 'Approved', 'consent': 'Approved with limits', 'rollback': 'Restore',
            'acceptance_criteria': {'metric': 'test:metric', 'baseline': '10', 'success_threshold': '20',
                                    'measurement_window': 'week', 'deadline': '2026-12-01',
                                    'signed_off_by': 'test:person'}}}
        self.assertEqual(fde.questions([card]), [])
        for field, expected in (('metric', ['R-01']), ('deadline', ['P-06']),
                                ('success_threshold', ['P-06', 'R-01']), ('signed_off_by', ['J-01'])):
            partial = copy.deepcopy(card)
            del partial['knowledge']['acceptance_criteria'][field]
            self.assertEqual([q['rule'] for q in fde.questions([partial])], expected)

    def test_spending_approver_is_not_trial_signoff(self):
        rule = next(r for r in self.rules if r['id'] == 'P-05')
        card = {'id': 'test:problem', 'type': 'problem', 'title': 'Test', 'knowledge': {
            'acceptance_criteria': {'signed_off_by': 'test:person'},
            'why_now': 'This quarter', 'budget_process': 'Review'}}
        self.assertEqual([q['missing'] for q in fde.questions([card], [rule])], [['decision_maker']])
        card['knowledge']['decision_maker'] = 'Spending sponsor'
        self.assertEqual(fde.questions([card], [rule]), [])
        project = {'id': 'test:project', 'type': 'project', 'title': 'Test',
                   'knowledge': {'approval': 'Approved', 'decision_maker': 'Spending sponsor'}}
        rule = next(r for r in self.rules if r['id'] == 'J-01')
        self.assertEqual([q['missing'] for q in fde.questions([project], [rule])], [['acceptance_criteria.signed_off_by']])

    def test_removed_solution_fields_are_unknown_not_aliases(self):
        card = {'id': 'test:solution', 'type': 'rozwiązanie', 'knowledge': {
            'metric': 'Legacy description', 'baseline': None, 'threshold': '20', 'measurement_window': 'week',
            'acceptance_criteria': {}, 'consent': None, 'rollback': 'Restore'}}
        before = copy.deepcopy(card)
        self.assertEqual(fde.field_diagnostics([card]), ([], [
            f'test:solution: WARNING unknown domain field knowledge.{field}'
            for field in ('metric', 'baseline', 'threshold', 'measurement_window', 'acceptance_criteria', 'consent', 'rollback')]))
        self.assertEqual(card, before)

    def test_alias_table_changes_drive_both_consumers(self):
        ontology = copy.deepcopy(self.ontology)
        ontology['legacy_aliases']['knowledge_fields'] = {'project': {'old_limit': 'acceptance_criteria.success_threshold'}}
        card = {'id': 'test:project', 'type': 'project', 'title': 'Test', 'knowledge': {
            'old_limit': '20', 'acceptance_criteria': {'deadline': '2026-12-01'}}}
        rule = next(r for r in self.rules if r['id'] == 'P-06')
        with patch.object(fde, 'load_ontology', return_value=ontology):
            self.assertEqual(fde.questions([card], [rule]), [])
            self.assertEqual(fde.field_diagnostics([card]), ([], [
                'test:project: WARNING legacy aliases in knowledge: old_limit -> acceptance_criteria.success_threshold; '
                'migrate values to schema types']))
            for location in ('knowledge', 'card'):
                conflict = copy.deepcopy(card)
                conflict['knowledge'].pop('acceptance_criteria')
                container = conflict['knowledge'] if location == 'knowledge' else conflict
                container['acceptance_criteria'] = {'success_threshold': '30'}
                self.assertEqual(fde.field_diagnostics([conflict])[0], [
                    'test:project: conflicting legacy alias knowledge.old_limit and acceptance_criteria.success_threshold'])
                container['acceptance_criteria']['success_threshold'] = '20'
                self.assertEqual(fde.field_diagnostics([conflict])[0], [])
        self.assertEqual(fde.field_diagnostics([{'id': 'test:metric', 'type': 'metric', 'knowledge': {'old_limit': None}}], ontology),
                         ([], ['test:metric: WARNING unknown domain field knowledge.old_limit']))

    def test_top_level_schema_paths_and_manual_question_are_read(self):
        card = {'id': 'test:project', 'type': 'project', 'title': 'Test',
                'acceptance_criteria': {'metric': 'test:metric', 'baseline': '10', 'success_threshold': '20',
                                        'measurement_window': 'week', 'deadline': '2026-12-01'}}
        self.assertEqual([q['rule'] for q in fde.questions([card])], ['R-02', 'J-01'])
        card.update(type='metric', next_question='Who signs off?')
        self.assertEqual([(q['rule'], q['question']) for q in fde.questions([card])], [('M-01', 'Who signs off?')])

    def test_partial_or_legacy_string_records_do_not_answer_nested_paths(self):
        rule = next(r for r in self.rules if r['id'] == 'R-01')
        for value in (None, 'Legacy prose', [], {}):
            card = {'id': 'test:project', 'type': 'project', 'title': 'Test',
                    'knowledge': {'acceptance_criteria': value}}
            self.assertEqual([q['missing'] for q in fde.questions([card], [rule])], [[
                'acceptance_criteria.metric', 'acceptance_criteria.baseline',
                'acceptance_criteria.success_threshold', 'acceptance_criteria.measurement_window']])
        card['knowledge'] = {'baseline': '10', 'acceptance_criteria': {'measurement_window': 'week'}}
        self.assertEqual([q['missing'] for q in fde.questions([card], [rule])], [[
            'acceptance_criteria.metric', 'acceptance_criteria.baseline', 'acceptance_criteria.success_threshold']])

    def test_unused_aliases_are_removed_and_rule_fields_retained(self):
        self.assertEqual(self.ontology['legacy_aliases'].get('knowledge_fields', {}), {})
        for concept, field, rule_id in (('company', 'business_goal', 'F-02'), ('metric', 'next_question', 'M-01'),
                                        ('problem', 'why_now', 'P-05'), ('problem', 'budget_process', 'P-05')):
            self.assert_schema_path(concept, field)
            rule = next(r for r in self.rules if r['id'] == rule_id)
            self.assertIn(field, rule.get('missing_any', []) + [rule.get('question_field')])
        metric_fields = next(c['fields'] for c in self.ontology['concepts'] if c['name'] == 'metric')
        self.assertNotIn('business_goal', metric_fields)

    def test_synthetic_model_has_exact_money_warnings(self):
        import synthetic
        data = fde.cards(synthetic.model(self))
        errors, notices = fde.field_diagnostics(data)
        self.assertEqual(errors, [])
        self.assertEqual(notices, [
            f'sample:problem:{key}: WARNING missing value.annual_value_lost; money value remains unknown'
            for key in ('delay', 'rework')])


if __name__ == '__main__':
    unittest.main()
