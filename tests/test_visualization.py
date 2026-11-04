"""Offline visualization contract, using invented models only."""
import json
import re
import unittest
from pathlib import Path
import fde
import synthetic

class VisualizationTests(unittest.TestCase):
    def test_build_contains_inline_logo_graph_and_ranked_problems(self):
        root = synthetic.model(self)
        source = 'sample:zrodlo:start'
        def estimate(low, high, unit):
            return {'low': low, 'high': high, 'unit': unit, 'sources': [source], 'confidence': 'stated'}
        for key, low, high in [('small', 100, 200), ('large', 1000, 2000), ('zero', 0, 0)]:
            synthetic.add(root, 'problem', key, title='Problem ' + key, knowledge={'value': {
                'frequency': estimate(2, 4, 'per month'), 'scale': estimate(1, 3, 'events'),
                'cost_per_occurrence': estimate(10, 20, 'PLN'),
                'annual_value_lost': estimate(low, high, 'PLN/year')}})
        result = fde.render(root, root / 'view.html')
        page = (root / 'view.html').read_text()
        self.assertIn('FDE Framework', page)
        self.assertIn('id="toruai-logo"', page)
        self.assertIn('id="model-graph"', page)
        self.assertIn('id="problem-values"', page)
        self.assertIn('brak wyceny', page)
        self.assertIn('1000 - 2000 PLN/year', page)
        self.assertIn('0 - 0 PLN/year', page)
        values = page.split('id="problem-values"', 1)[1].split('</section>', 1)[0]
        self.assertLess(values.index('Problem large'), values.index('Problem small'))
        self.assertLess(values.index('Problem small'), values.index('Problem zero'))
        self.assertLess(values.index('Problem zero'), values.index('Invented delay'))
        self.assertIn('2 - 4 per month', values)
        self.assertIn('1 - 3 events', values)
        self.assertIn('10 - 20 PLN', values)
        payload = re.search(r'<script id="model-data" type="application/json">(.*?)</script>',page,re.S)
        graph = json.loads(payload[1])
        expected = fde.graph(fde.cards(root))
        self.assertEqual({n['id'] for n in graph['nodes']}, {n['id'] for n in expected['nodes']})
        self.assertEqual(graph['edges'], expected['edges'])
        self.assertEqual(result['cards'], len(expected['nodes']))
        self.assertNotIn('—', page)
        self.assertNotRegex(page, r'<(?:script|img)[^>]+src=')

    def test_client_labels_are_escaped_and_not_executed(self):
        root = synthetic.model(self, populated=False)
        synthetic.add(root, 'problem', 'unsafe', title='</script><script>alert(1)</script>',
                      summary='</h3><img src=x onerror=alert(2)>')
        fde.render(root, root / 'view.html')
        page = (root / 'view.html').read_text()
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertNotIn('<img src=x', page)
        self.assertIn('&lt;script&gt;', page)

    def test_value_at_card_level_is_not_dropped(self):
        root = synthetic.model(self, populated=False)
        synthetic.add(root, 'problem', 'top', value={'annual_value_lost': {
            'low': 42, 'high': 84, 'unit': 'PLN/year', 'sources': ['sample:zrodlo:start'], 'confidence': 'stated'}})
        fde.render(root, root / 'view.html')
        self.assertIn('42 - 84 PLN/year', (root / 'view.html').read_text())
