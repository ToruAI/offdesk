"""Canonical relation directions and explicit legacy compatibility."""
import ast
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
import fde
import synthetic

ROOT = Path(__file__).resolve().parents[1]


class RelationTests(unittest.TestCase):
    def legacy_model(self, phase):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        fde.init_client(root, 'symulacja', 'Invented scenario')
        (root / 'sources/start.md').unlink()
        (root / 'company/company.md').unlink()
        specs = [('zrodlo:notatka', 'źródło', []), ('firma:glowna', 'firma', []),
                 ('problem:raporty', 'problem', [('dotyczy', 'firma:glowna')])]
        if phase == 'po':
            specs += [('zrodlo:odpowiedz', 'źródło', []),
                      ('rozwiazanie:uzgodnienie', 'rozwiązanie', [('odpowiada-na', 'problem:raporty')]),
                      ('projekt:proba', 'projekt', [('sprawdza', 'rozwiazanie:uzgodnienie')])]
        for key, kind, links in specs:
            card = {'id': 'symulacja:' + key, 'type': kind, 'title': 'Invented',
                    'summary': 'Synthetic', 'state': 'otwarte', 'claims': [],
                    'sources': [] if kind == 'źródło' else ['symulacja:zrodlo:notatka'],
                    'links': [{'relation': rel, 'target': 'symulacja:' + target} for rel, target in links]}
            if kind == 'źródło': card['local_ref'] = {'path': 'CARD.md', 'selector': 'Scope'}
            fde.save_card(root / 'company' / (key.replace(':','-') + '.md'), card, 'Invented')
        return root

    def test_example_cards_use_only_base_relation_names_and_pairs(self):
        ontology = fde.load_ontology()
        base = fde.ontology_relations(ontology)
        for name in base:
            self.assertRegex(name, r'^[a-z]+(?:_[a-z]+)*$')
        for root in [synthetic.model(self)]:
            if not root.is_dir():
                continue
            data = fde.cards(root)
            for card in data:
                for link in card.get('links', []):
                    with self.subTest(client=root.name, card=card['id'], relation=link['relation']):
                        self.assertIn(link['relation'], base)
            self.assertEqual(fde.relation_diagnostics(data), ([], []))

    def test_person_role_is_distinct_from_service_company_association(self):
        ontology = fde.load_ontology()
        base = fde.ontology_relations(ontology)
        self.assertEqual(base.get('has_role_in'), {('person', 'company')})
        self.assertEqual(base['concerns_company'], {('service', 'company')})
        person = next(c for c in ontology['concepts'] if c['name'] == 'person')
        self.assertTrue({'role', 'department', 'decision_influence'} <= person['fields'].keys())

    def test_person_company_association_requires_role_relation(self):
        for name, expected in (
            ('concerns_company', 'a: disallowed ontology relation pair: person -> concerns_company -> company (input: concerns_company); use has_role_in for a person\'s role in a company'),
            ('dotyczy_firmy', 'a: disallowed ontology relation pair: person -> concerns_company -> company (input: dotyczy_firmy); use has_role_in for a person\'s role in a company'),
        ):
            for person_type, company_type in (('person', 'company'), ('osoba', 'firma')):
                with self.subTest(relation=name, person_type=person_type):
                    data = [{'id': 'a', 'type': person_type, 'links': [
                        {'relation': name, 'target': 'b'}]},
                        {'id': 'b', 'type': company_type, 'links': []}]
                    self.assertEqual(fde.relation_diagnostics(data), ([expected], []))

    def test_base_relation_alias_warns_but_canonical_name_does_not(self):
        data = [{'id': 'a', 'type': 'process', 'links': [
            {'relation': 'korzysta_z', 'target': 'b'}]},
            {'id': 'b', 'type': 'system', 'links': []}]
        self.assertEqual(fde.relation_diagnostics(data), ([], [
            'a: WARNING legacy relation alias: process -> uses -> system (input: korzysta_z)']))
        data[0]['links'][0]['relation'] = 'uses'
        self.assertEqual(fde.relation_diagnostics(data), ([], []))

    def test_graph_projects_english_provenance(self):
        data = [{'id': 'a', 'type': 'system', 'title': 'A', '_path': 'a.md',
                 'links': [], 'sources': ['s']}]
        self.assertEqual(fde.graph(data)['edges'], [
            {'source': 'a', 'relation': 'derived_from', 'target': 's'}])

    def test_base_relations_do_not_declare_inverse_names(self):
        base = fde.ontology_relations(fde.load_ontology())
        for name, pairs in base.items():
            for other, other_pairs in base.items():
                if name < other:
                    self.assertFalse(pairs & {(target, source) for source, target in other_pairs},
                                     f'Inverse relation declarations: {name}, {other}')



    def test_removed_supports_requires_process_side_uses(self):
        for name in ('supports', 'obsługuje'):
            with self.subTest(relation=name):
                data = [{'id': 'test:system:a', 'type': 'system', 'links': [
                    {'relation': name, 'target': 'test:process:b'}]},
                    {'id': 'test:process:b', 'type': 'process', 'links': []}]
                self.assertEqual(fde.relation_diagnostics(data), ([
                    'test:system:a: obsługuje/supports removed: use uses from the process side'], []))
        ontology = fde.load_ontology()
        self.assertNotIn('supports', fde.ontology_relations(ontology))
        self.assertNotIn('obsługuje', ontology['legacy_aliases']['relations'])

    def test_service_connects_to_company_and_process_without_new_names(self):
        data = [
            {'id': 'test:firma:glowna', 'type': 'firma', 'links': []},
            {'id': 'test:usluga:test', 'type': 'usługa', 'links': [
                {'relation': 'dotyczy_firmy', 'target': 'test:firma:glowna'}]},
            {'id': 'test:proces:test', 'type': 'proces', 'links': [
                {'relation': 'korzysta_z', 'target': 'test:usluga:test'}]},
        ]
        self.assertEqual(fde.relation_errors(data), [])
        data[2]['links'][0]['target'] = 'test:firma:glowna'
        self.assertEqual(fde.relation_errors(data), [
            'test:proces:test: disallowed ontology relation pair: process -> uses -> company (input: korzysta_z)'])


    def test_unknown_relation_fails_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fde.init_client(root, 'test', 'Test company')
            data = fde.cards(root)
            company = next(c for c in data if c['type'] == 'company')
            source = next(c for c in data if c['type'] == 'source')
            company['links'] = [{'relation': 'nieznana', 'target': source['id']}]
            path = root / company.pop('_path')
            fde.save_card(path, company, company.pop('_body'))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = fde.main(['--client', str(root), 'check'])
            result = json.loads(output.getvalue())
            self.assertEqual(code, 1)
            self.assertFalse(result['ok'])
            self.assertIn('test:firma:glowna: unknown ontology relation: nieznana', result['errors'])
            self.assertEqual(result['warnings'], [])

    def test_legacy_pairs_warn_in_check_without_becoming_base_rules(self):
        for model, pairs in [
            ('przed', [('problem', 'concerns', 'company', 'dotyczy')]),
            ('po', [('problem', 'concerns', 'company', 'dotyczy'),
                    ('solution', 'addresses', 'problem', 'odpowiada-na'),
                    ('project', 'tests_solution', 'solution', 'sprawdza')]),
        ]:
            with self.subTest(model=model):
                root = self.legacy_model(model)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    code = fde.main(['--client', str(root), 'check'])
                result = json.loads(output.getvalue())
                self.assertEqual(code, 0)
                self.assertEqual(result['errors'], [])
                field_warnings = fde.field_diagnostics(fde.cards(root))[1]
                type_warnings = [
                    "symulacja:zrodlo:notatka: WARNING legacy type 'źródło' -> use 'source'",
                    "symulacja:firma:glowna: WARNING legacy type 'firma' -> use 'company'"]
                if model == 'po':
                    type_warnings.extend([
                        "symulacja:zrodlo:odpowiedz: WARNING legacy type 'źródło' -> use 'source'",
                        "symulacja:rozwiazanie:uzgodnienie: WARNING legacy type 'rozwiązanie' -> use 'solution'",
                        "symulacja:projekt:proba: WARNING legacy type 'projekt' -> use 'project'"])
                self.assertCountEqual([w for w in result['warnings'] if 'legacy type' in w], type_warnings)
                warnings = [w for w in result['warnings'] if w not in field_warnings + type_warnings]
                self.assertEqual(len(warnings), len(pairs))
                for start, relation, end, original in pairs:
                    expected = f'WARNING legacy-compatibility pair: {start} -> {relation} -> {end} (input: {original})'
                    self.assertTrue(any(expected in w for w in warnings), expected)
        ontology = fde.load_ontology()
        self.assertNotIn('sprawdza', ontology['legacy_aliases']['relations'])
        self.assertNotIn('odpowiada-na', ontology['legacy_aliases']['relations'])
        self.assertNotIn(('problem', 'company'), fde.ontology_relations(ontology)['concerns'])
        self.assertNotIn('tests_solution', fde.ontology_relations(ontology))
        invalid = [{'id': 'a', 'type': 'company', 'links': [{'relation': 'sprawdza', 'target': 'b'}]},
                   {'id': 'b', 'type': 'solution', 'links': []}]
        self.assertEqual(fde.relation_warnings(invalid), [])
        self.assertEqual(fde.relation_errors(invalid), [
            'a: disallowed ontology relation pair: company -> tests_solution -> solution (input: sprawdza)'])

    def test_historical_compatibility_is_explicit_and_not_a_merge(self):
        ontology = fde.load_ontology()
        base = fde.ontology_relations(ontology, include_legacy=False)
        effective = fde.ontology_relations(ontology, include_legacy=True)
        self.assertEqual(effective['concerns'] - base['concerns'], {('problem', 'company')})
        self.assertEqual(effective['tests_solution'], {('project', 'solution')})
        self.assertEqual(ontology['legacy_compatibility']['aliases']['sprawdza'], 'tests_solution')
        for model in ('przed', 'po'):
            root = self.legacy_model(model)
            self.assertEqual(fde.validate(root), [])


if __name__ == '__main__':
    unittest.main()
