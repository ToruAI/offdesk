"""Declared card domain fields, independent of client wording and links."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fde


class FieldTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fde.init_client(self.root, 'test', 'Test company')
        self.data = fde.cards(self.root)
        self.card = next(c for c in self.data if c['type'] == 'company')
        self.source = next(c for c in self.data if c['type'] == 'source')

    def fields(self, concept, **values):
        self.card['type'] = concept
        self.card['knowledge'] = values
        return fde.validate(self.root, self.data)

    def test_bad_enum_is_a_specific_error(self):
        self.assertIn('test:firma:glowna: knowledge.kind must be one of: one_off, persistent, external',
                      self.fields('problem', kind='temporary'))

    def test_estimate_rejects_unknown_keys(self):
        self.assertIn('test:firma:glowna: knowledge.value_change unknown key: currency',
                      self.fields('solution', value_change={'currency': 'PLN'}))

    def test_nested_records_validate_types_and_references(self):
        self.assertIn('test:firma:glowna: knowledge.value.annual_value_lost.low must be a decimal',
                      self.fields('problem', value={'annual_value_lost': {'low': True}}))
        self.assertIn('test:firma:glowna: knowledge.cause.sources[0] must reference an existing source card: missing',
                      self.fields('problem', cause={'sources': ['missing']}))

    def test_problem_value_baseline_is_a_nullable_string(self):
        fields = fde.load_ontology()['embedded_records']['problem_value']['fields']
        self.assertEqual(set(fields), {'frequency', 'scale', 'cost_per_occurrence',
                                      'annual_value_lost', 'annual_value_gain', 'baseline'})
        self.assertEqual(fields['baseline']['type'], 'string')
        self.assertIs(fields['baseline']['nullable'], True)
        for value in (None, 'Reception orders in 2026 without re-entry, per the meeting note.'):
            with self.subTest(value=value):
                self.assertEqual(self.fields('problem', value={'baseline': value}), [])
        self.assertIn('test:firma:glowna: knowledge.value.baseline must be a string',
                      self.fields('problem', value={'baseline': 100}))

    def test_confirmed_cause_requires_sources(self):
        for sources in (None, []):
            self.assertIn('test:firma:glowna: knowledge.cause.sources requires at least one source for status confirmed',
                          self.fields('problem', cause={'status': 'confirmed', 'sources': sources}))
        self.assertIn('test:firma:glowna: knowledge.cause.sources requires at least one source for status confirmed',
                      self.fields('problem', cause={'status': 'confirmed'}))
        self.assertIn('test:firma:glowna: knowledge.cause.sources[0] must reference an existing source card: missing',
                      self.fields('problem', cause={'status': 'confirmed', 'sources': ['missing']}))
        self.assertEqual(self.fields('problem', cause={'status': 'confirmed', 'sources': [self.source['id']]}), [])
        self.assertEqual(self.fields('problem', cause={'status': 'hypothesis', 'sources': []}), [])

    def test_source_dates_must_be_chronological(self):
        self.source['stated_at'] = '2026-11-02'
        self.source['knowledge'] = {'processed_at': '2026-11-01'}
        del self.source['processed_at']
        self.assertIn('test:zrodlo:start: stated_at must be <= processed_at',
                      fde.validate(self.root, self.data))
        for date in ('2026-11-02', '2026-11-03', None):
            self.source['knowledge']['processed_at'] = date
            self.assertEqual(fde.validate(self.root, self.data), [])
        self.source['stated_at'] = []
        self.assertIn('test:zrodlo:start: stated_at must be an ISO date (YYYY-MM-DD)',
                      fde.validate(self.root, self.data))

    def test_source_dates_require_iso_calendar_dates(self):
        for value in ('2026-2-01', '2026-02-30', '2026-11-01T12:00:00Z', 20261101):
            with self.subTest(value=value):
                self.source['stated_at'] = value
                self.assertIn('test:zrodlo:start: stated_at must be an ISO date (YYYY-MM-DD)',
                              fde.validate(self.root, self.data))

    def test_source_and_estimate_share_one_evidence_enum(self):
        ontology = fde.load_ontology()
        self.assertIn('enums', ontology)
        fields = next(c['fields'] for c in ontology['concepts'] if c['name'] == 'source')
        confidence = ontology['embedded_records']['estimate']['fields']['confidence']
        self.assertEqual(fields['reliability']['enum_ref'], confidence['enum_ref'])
        self.assertEqual(ontology['enums'][confidence['enum_ref']], ['stated', 'company_document', 'data'])
        for value in ('stated', 'company_document', 'data'):
            self.source['reliability'] = value
            self.assertEqual(self.fields('solution', value_change={'confidence': value}), [])
        self.source['reliability'] = 'hard_data'
        self.assertIn('test:zrodlo:start: reliability must be one of: stated, company_document, data',
                      fde.validate(self.root, self.data))
        self.assertIn('test:firma:glowna: knowledge.value_change.confidence must be one of: stated, company_document, data',
                      self.fields('solution', value_change={'confidence': 'document'}))

    def test_nullable_records_and_estimates_accept_valid_values(self):
        estimate = {'low': 0, 'high': 12.5, 'unit': 'PLN/year',
                    'sources': [self.source['id']], 'confidence': 'company_document'}
        self.assertEqual(self.fields('problem', kind=None, value={'annual_value_lost': estimate},
                                     cause={'text': 'Possible cause', 'status': 'hypothesis',
                                            'sources': [self.source['id']]}), [])
        self.assertEqual(self.fields('solution', value_change=None), [])

    def test_numbered_estimate_requires_range_unit_sources_and_confidence(self):
        complete = {'low': 0, 'high': 2, 'unit': 'PLN/year',
                    'sources': [self.source['id']], 'confidence': 'stated'}
        for key in complete:
            for empty in (None, '', [], '   '):
                if key in ('low', 'high') and empty is not None:
                    continue
                with self.subTest(key=key, empty=empty):
                    self.assertIn(f'test:firma:glowna: knowledge.value_change.{key} '
                                  'is required when an estimate bound is set',
                                  self.fields('solution', value_change={**complete, key: empty}))
            incomplete = {k: v for k, v in complete.items() if k != key}
            self.assertIn(f'test:firma:glowna: knowledge.value_change.{key} '
                          'is required when an estimate bound is set',
                          self.fields('solution', value_change=incomplete))
        self.assertEqual(self.fields('solution', value_change=complete), [])
        self.assertEqual(self.fields('solution', value_change=dict.fromkeys(complete)), [])

    def test_estimate_low_must_not_exceed_high(self):
        self.assertIn('test:firma:glowna: knowledge.value_change.low must be <= high',
                      self.fields('solution', value_change={'low': 5, 'high': 2}))
        self.assertEqual(self.fields('solution', value_change={'low': 2, 'high': 2, 'unit': 'PLN/year',
                                                              'sources': [self.source['id']],
                                                              'confidence': 'data'}), [])

    def test_persistent_and_external_problems_cannot_be_solved(self):
        for kind in ('persistent', 'external'):
            with self.subTest(kind=kind):
                self.assertIn('test:firma:glowna: lifecycle solved is not allowed for kind ' + kind,
                              self.fields('problem', kind=kind, lifecycle='solved'))
        self.assertEqual(self.fields('problem', kind='one_off', lifecycle='solved'), [])

    def criteria(self):
        metric = dict(self.card, id='test:metric:count', type='metryka', knowledge={})
        person = dict(self.card, id='test:person:owner', type='osoba', knowledge={})
        self.data.extend([metric, person])
        return {'metric': metric['id'], 'success_threshold': '>= 10',
                'deadline': '2026-12-01', 'signed_off_by': person['id']}

    def test_started_or_accepted_trial_requires_complete_criteria(self):
        criteria = self.criteria()
        for status in ('started', 'accepted'):
            for value in (None, {}, 'Legacy description',
                          *({**criteria, key: None} for key in criteria),
                          {**criteria, 'success_threshold': ' '}):
                with self.subTest(status=status, value=value):
                    self.assertIn('test:firma:glowna: no criteria, no trial: ' + status +
                                  ' requires complete acceptance_criteria record',
                                  self.fields('project', trial_status=status, acceptance_criteria=value))
            self.assertEqual(self.fields('project', trial_status=status, acceptance_criteria=criteria), [])
        self.assertEqual(self.fields('project', trial_status='proposed', acceptance_criteria={}), [])

    def test_trial_criteria_references_require_metric_and_person(self):
        criteria = self.criteria()
        for key, target in (('metric', 'metric'), ('signed_off_by', 'person')):
            for identifier in ('test:missing:card', self.source['id'], [], ''):
                with self.subTest(key=key, identifier=identifier):
                    self.assertIn(f'test:firma:glowna: knowledge.acceptance_criteria.{key} '
                                  f'must reference an existing {target} card: {identifier}',
                                  self.fields('project', acceptance_criteria={**criteria, key: identifier}))

    def test_legacy_string_criteria_warns_without_failure(self):
        self.assertEqual(self.fields('projekt', acceptance_criteria='Legacy description'), [])
        self.assertIn('test:firma:glowna: WARNING knowledge.acceptance_criteria uses legacy string; use a record',
                      fde.field_diagnostics(self.data)[1])

    def test_owner_comparison_normalizes_whitespace_and_case(self):
        for owner in ('US', ' Us ', '\tus\n'):
            self.assertIn('test:firma:glowna: owner us requires stage', self.fields('system', owner=owner))
            self.assertEqual(self.fields('system', owner=owner, stage='poc'), [])
            self.assertEqual(self.card['knowledge']['owner'], owner)

    def test_system_stage_requires_owner_us(self):
        for owner in (None, 'client'):
            with self.subTest(owner=owner):
                self.assertIn('test:firma:glowna: stage is only allowed when owner is us',
                              self.fields('system', owner=owner, stage='poc'))
        for stage in (None, ''):
            self.assertIn('test:firma:glowna: owner us requires stage',
                          self.fields('system', owner='us', stage=stage))
        self.assertEqual(self.fields('system', owner='us', stage='mvp'), [])
        self.assertEqual(self.fields('system', owner='client', stage=None), [])

    def test_all_concept_enums_are_declared_and_checked(self):
        examples = [('problem', 'lifecycle', 'closed'), ('source', 'kind', 'chat'),
                    ('source', 'reliability', 'certain'), ('person', 'decision_influence', 'boss'),
                    ('system', 'kind', 'app'), ('system', 'access', 'ftp'),
                    ('system', 'stage', 'draft'), ('project', 'trial_status', 'done')]
        for concept, field, value in examples:
            with self.subTest(concept=concept, field=field):
                errors = self.fields(concept, **{field: value})
                self.assertTrue(any(e.startswith(f'test:firma:glowna: knowledge.{field} must be one of: ')
                                    for e in errors), errors)

    def test_money_warning_requires_two_numeric_bounds(self):
        message = 'test:firma:glowna: WARNING missing value.annual_value_lost; money value remains unknown'
        for estimate in (None, {}, {'low': None, 'high': None, 'unit': None,
                                    'sources': None, 'confidence': None},
                         {'low': 1}, {'low': True, 'high': 2},
                         {'low': '1', 'high': 2}, {'low': float('inf'), 'high': 2}):
            with self.subTest(estimate=estimate):
                self.fields('problem', value={'annual_value_lost': estimate})
                self.assertIn(message, fde.field_diagnostics(self.data)[1])
        self.fields('problem', value={'annual_value_lost': {'low': 0, 'high': 0}})
        self.assertNotIn(message, fde.field_diagnostics(self.data)[1])

    def test_check_warnings_preserve_success_exit_status(self):
        self.fields('problem')
        fde.save_card(self.root / self.card['_path'], self.card, '')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = fde.main(['--client', str(self.root), 'check'])
        result = json.loads(output.getvalue())
        self.assertEqual(status, 0)
        self.assertTrue(result['ok'])
        self.assertEqual(result['errors'], [])
        self.assertIn('test:firma:glowna: WARNING missing value.annual_value_lost; money value remains unknown',
                      result['warnings'])
        self.fields('project', acceptance_criteria='Legacy description')
        fde.save_card(self.root / self.card['_path'], self.card, '')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(fde.main(['--client', str(self.root), 'check']), 0)
        self.assertIn('test:firma:glowna: WARNING knowledge.acceptance_criteria uses legacy string; use a record',
                      json.loads(output.getvalue())['warnings'])

    def test_conflicting_field_locations_cannot_bypass_constraints(self):
        self.card['kind'] = 'persistent'
        self.assertIn('test:firma:glowna: conflicting kind in card and knowledge',
                      self.fields('problem', kind='one_off', lifecycle='solved'))

    def test_malformed_locator_returns_errors_not_an_exception(self):
        for value in (None, [], 'source'):
            with self.subTest(value=value):
                self.source['local_ref'] = value
                errors = fde.validate(self.root, self.data)
                self.assertIn('test:zrodlo:start: brak ścieżki/selektora źródła', errors)

    def test_business_rule_parameters_follow_schema(self):
        ontology = copy.deepcopy(fde.load_ontology())
        self.assertIn('problem', ontology.get('rules', {}))
        rules = ontology['rules']
        concepts = {c['name']: c['fields'] for c in ontology['concepts']}
        for values, enum in (
            (rules['problem']['unsolved_kinds'], concepts['problem']['kind']['enum']),
            ([rules['problem']['forbidden_lifecycle']], concepts['problem']['lifecycle']['enum']),
            (rules['project']['complete_criteria_when'], concepts['project']['trial_status']['enum']),
            (rules['cause']['sources_when'], ontology['embedded_records']['cause']['fields']['status']['enum']),
        ):
            self.assertTrue(set(values) <= set(enum), (values, enum))
        estimate_fields = ontology['embedded_records']['estimate']['fields']
        self.assertTrue(set(rules['estimate']['bounds']) <= set(estimate_fields))
        self.assertTrue(set(rules['estimate']['required_with_bounds']) <= set(estimate_fields))
        self.assertEqual(concepts['system']['owner']['type'], 'string')  # Free text, not an enum.
        rules['problem'].update(unsolved_kinds=['one_off'], forbidden_lifecycle='rejected')
        rules['project']['complete_criteria_when'] = ['proposed']
        rules['system']['stage_owner'] = 'team'
        rules['cause']['sources_when'] = ['hypothesis']
        for concept, values, message in (
            ('problem', {'kind': 'one_off', 'lifecycle': 'rejected'},
             'lifecycle rejected is not allowed for kind one_off'),
            ('project', {'trial_status': 'proposed'},
             'no criteria, no trial: proposed requires complete acceptance_criteria record'),
            ('system', {'owner': 'team'}, 'owner team requires stage'),
            ('problem', {'cause': {'status': 'hypothesis'}},
             'knowledge.cause.sources requires at least one source for status hypothesis'),
        ):
            self.card.update(type=concept, knowledge=values)
            self.assertIn('test:firma:glowna: ' + message, fde.field_diagnostics(self.data, ontology)[0])

    def test_schema_changes_drive_enums_and_record_keys(self):
        schema = self.root / 'core.yaml'
        text = fde.ONTOLOGY.read_text().replace(
            'enum: [one_off, persistent, external]', 'enum: [one_off, persistent, external, test_kind]')
        text = text.replace('      low:\n        type: decimal',
                            '      note:\n        type: string\n        nullable: true\n'
                            '      low:\n        type: decimal', 1)
        schema.write_text(text)
        with patch.object(fde, 'ONTOLOGY', schema):
            self.assertEqual(self.fields('problem', kind='test_kind'), [])
            self.assertEqual(self.fields('solution', value_change={'note': 'From schema'}), [])
            self.assertIn('test:firma:glowna: knowledge.value_change.note must be a string',
                          self.fields('solution', value_change={'note': []}))

    def test_unknown_domain_fields_warn_with_obvious_suggestion(self):
        self.assertEqual(self.fields('problem', lifecyle='open', xyzzy=None), [])
        warnings = fde.field_diagnostics(self.data)[1]
        self.assertIn('test:firma:glowna: WARNING unknown domain field knowledge.lifecyle; did you mean lifecycle?', warnings)
        self.assertIn('test:firma:glowna: WARNING unknown domain field knowledge.xyzzy', warnings)
        self.assertFalse(any('did you mean' in w for w in warnings if 'xyzzy' in w))
        self.card['type'] = 'undeclared'
        self.assertEqual(fde.field_diagnostics(self.data), ([], []))

    def test_domain_validation_does_not_mutate_cards(self):
        self.fields('problem', kind='persistent', lifecycle='solved')
        before = copy.deepcopy(self.data)
        fde.field_diagnostics(self.data)
        fde.validate(self.root, self.data)
        self.assertEqual(self.data, before)

    def test_record_shapes_reject_unknown_keys_at_each_level(self):
        for concept, values, message in [
            ('problem', {'cause': {'certainty': 'high'}}, 'knowledge.cause unknown key: certainty'),
            ('problem', {'value': {'total': 10}}, 'knowledge.value unknown key: total'),
            ('problem', {'value': {'frequency': {'extra': 1}}}, 'knowledge.value.frequency unknown key: extra'),
            ('project', {'acceptance_criteria': {'owner': 'role'}}, 'knowledge.acceptance_criteria unknown key: owner'),
            ('solution', {'value_change': []}, 'knowledge.value_change must be a record of type estimate'),
            ('solution', {'value_change': {'sources': 'test'}}, 'knowledge.value_change.sources must be a list of source card ids'),
            ('person', {'department': 12}, 'knowledge.department must be a string'),
        ]:
            with self.subTest(values=values):
                self.assertIn('test:firma:glowna: ' + message, self.fields(concept, **values))

    def test_nested_enums_dates_and_finite_numbers(self):
        for value in (True, '12', float('inf'), float('nan')):
            self.assertIn('test:firma:glowna: knowledge.value_change.low must be a decimal',
                          self.fields('solution', value_change={'low': value}))
        self.assertIn('test:firma:glowna: knowledge.cause.status must be one of: hypothesis, confirmed',
                      self.fields('problem', cause={'status': 'certain'}))
        self.assertIn('test:firma:glowna: knowledge.value_change.confidence must be one of: stated, company_document, data',
                      self.fields('solution', value_change={'confidence': 'certain'}))
        self.assertIn('test:firma:glowna: knowledge.acceptance_criteria.deadline must be an ISO date (YYYY-MM-DD)',
                      self.fields('project', acceptance_criteria={'deadline': '2026-02-29'}))
        self.source['processed_at'] = '2026-11-01'
        self.source['stated_at'] = '2024-02-29'
        self.assertEqual(self.fields('person', role='Sponsor', department='Operations',
                                     decision_influence='supporter', decision_authority='Legacy authority'), [])

    def test_top_level_fields_are_also_validated(self):
        self.card['type'] = 'problem'
        self.card['kind'] = 'external'
        self.card['lifecycle'] = 'solved'
        self.assertIn('test:firma:glowna: lifecycle solved is not allowed for kind external',
                      fde.validate(self.root, self.data))
        self.card['kind'] = 'invalid'
        self.assertIn('test:firma:glowna: kind must be one of: one_off, persistent, external',
                      fde.validate(self.root, self.data))

    def test_alias_conflict_fails_check_and_question_commands(self):
        ontology = copy.deepcopy(fde.load_ontology())
        ontology['legacy_aliases']['knowledge_fields'] = {'project': {'old_limit': 'acceptance_criteria.success_threshold'}}
        with patch.object(fde, 'load_ontology', return_value=ontology):
            self.fields('project', old_limit='20', acceptance_criteria={'success_threshold': '30'})
            fde.save_card(self.root / self.card['_path'], self.card, '')
            message = 'test:firma:glowna: conflicting legacy alias knowledge.old_limit and acceptance_criteria.success_threshold'
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(fde.main(['--client', str(self.root), 'check']), 1)
            self.assertEqual(json.loads(output.getvalue())['errors'], [message])
            error = io.StringIO()
            with contextlib.redirect_stderr(error):
                self.assertEqual(fde.main(['--client', str(self.root), 'questions']), 1)
            self.assertEqual(error.getvalue().strip(), message)

    def test_problem_owner_requires_a_person_reference(self):
        person = dict(self.card, id='test:person:owner', type='person', knowledge={})
        self.data.append(person)
        for owner in ('Operations', self.source['id'], 123):
            self.assertEqual(self.fields('problem', owner=owner), [
                f'test:firma:glowna: knowledge.owner must reference an existing person card: {owner}'])
        self.assertEqual(self.fields('problem', owner=person['id']), [])
        self.assertEqual(self.fields('problem', owner=None), [])

    def test_new_optional_fields_validate_schema_types(self):
        for concept, values in (
            ('company', {'business_goal': 'Improve service'}),
            ('metric', {'next_question': 'Which period?'}),
            ('problem', {'decision_maker': 'Spending sponsor', 'why_now': 'This quarter', 'budget_process': 'Review'}),
            ('project', {'consent': 'Scope approved', 'rollback': 'Restore prior version',
                         'acceptance_criteria': {'baseline': '10', 'measurement_window': 'week'}}),
        ):
            with self.subTest(concept=concept):
                self.assertEqual(self.fields(concept, **values), [])
                for name, value in values.items():
                    if not isinstance(value, dict):
                        self.assertEqual(self.fields(concept, **{name: 123}), [
                            f'test:firma:glowna: knowledge.{name} must be a string'])
        self.assertEqual(self.fields('project', acceptance_criteria={'baseline': 10, 'measurement_window': []}), [
            'test:firma:glowna: knowledge.acceptance_criteria.baseline must be a string',
            'test:firma:glowna: knowledge.acceptance_criteria.measurement_window must be a string'])

    def test_legacy_answers_never_bypass_trial_readiness(self):
        criteria = self.criteria()
        self.assertIn('test:firma:glowna: no criteria, no trial: started requires complete acceptance_criteria record',
                      self.fields('project', trial_status='started', acceptance_owner='Sponsor',
                                  acceptance_criteria={**criteria, 'signed_off_by': None}))
        self.assertEqual(self.fields('project', trial_status='started', acceptance_criteria=criteria), [])
        self.assertEqual(fde.field_diagnostics(self.data)[1], [])
        ontology = copy.deepcopy(fde.load_ontology())
        ontology['rules']['project']['required_criteria'].append('measurement_window')
        self.assertEqual(fde.field_diagnostics(self.data, ontology)[0], [
            'test:firma:glowna: no criteria, no trial: started requires complete acceptance_criteria record'])

    def test_init_source_includes_nullable_optional_fields(self):
        for key in ('kind', 'speaker_role', 'stated_at', 'processed_at', 'reliability'):
            self.assertIn(key, self.source)
            self.assertIsNone(self.source[key])


if __name__ == '__main__':
    unittest.main()
