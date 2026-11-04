"""Synthetic discovery: unknown money and typed implementation references."""
import unittest
import fde
import synthetic

class DiscoveryTests(unittest.TestCase):
    def test_solution_system_is_declared_and_references_a_system(self):
        schema = fde.load_ontology()
        solution = next(c for c in schema['concepts'] if c['name'] == 'solution')
        self.assertIn('system', solution['fields'])
        self.assertEqual(solution['fields']['system']['target'], 'system')
        cards = {c['id']: c for c in fde.cards(synthetic.model(self))}
        solutions = [c for c in cards.values() if c['type'] == 'solution']
        self.assertEqual(len(solutions), 1)
        for card in solutions:
            self.assertEqual(cards[card['knowledge']['system']]['type'], 'system')
            self.assertTrue(any(link['relation'] == 'addresses' for link in card['links']))

    def test_solution_system_rejects_wrong_type_and_missing_target(self):
        for target in ('sample:firma:glowna', 'sample:system:missing'):
            cards = fde.cards(synthetic.model(self))
            solution = next(c for c in cards if c['type'] == 'solution')
            solution['knowledge']['system'] = target
            errors, _ = fde.field_diagnostics(cards)
            self.assertIn(solution['id'] + ': knowledge.system must reference an existing system card: ' + target, errors)

    def test_money_is_not_invented_from_spending_in_body(self):
        root = synthetic.model(self)
        synthetic.add(root, 'problem', 'spending', knowledge={'kind': None, 'lifecycle': 'open',
            'value': {'cost_per_occurrence': None, 'annual_value_lost': None, 'baseline': None}})
        path = root / 'problems/spending.md'
        path.write_text(path.read_text() + '\nInvented spend: 120 units, not waste.\n')
        before = path.read_bytes()
        fde.render(root, root / 'view.html')
        self.assertEqual(path.read_bytes(), before)
        problem = next(c for c in fde.cards(root) if c['id'] == 'sample:problem:spending')
        for key in ('cost_per_occurrence', 'annual_value_lost', 'baseline'):
            self.assertIsNone(problem['knowledge']['value'][key])
        self.assertEqual(problem['knowledge']['lifecycle'], 'open')
        self.assertIsNone(problem['knowledge']['kind'])

    def test_new_terms_can_be_proposed_without_acceptance(self):
        root = synthetic.model(self, populated=False)
        (root / 'taxonomy.yaml').write_text(synthetic.TAXONOMY.replace('status: draft', 'status: proposed'))
        self.assertEqual(fde.validate(root), [])
        taxonomy = fde.load_yaml((root / 'taxonomy.yaml').read_text())
        self.assertEqual(taxonomy['terms'][0]['status'], 'proposed')
        self.assertTrue(taxonomy['terms'][0]['source']['selector'])
