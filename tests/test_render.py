import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fde
import synthetic


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids = []
        self.targets = []
        self.section = None
        self.in_heading = False
        self.sections_by_id = {}
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'section':
            self.section = ''
        if tag == 'h2':
            self.in_heading = True
        if 'id' in attrs:
            self.ids.append(attrs['id'])
            self.sections_by_id[attrs['id']] = self.section
        href = attrs.get('href') or ''
        if tag == 'a' and href.startswith('#'):
            self.targets.append(href[1:])

    def handle_data(self, data):
        if self.in_heading:
            self.section = (self.section or '') + data

    def handle_endtag(self, tag):
        if tag == 'h2':
            self.in_heading = False
        if tag == 'section':
            self.section = None


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'company'
        fde.init_client(self.root, 'proba', 'Firma testowa')

    def render(self):
        output = self.root / 'view.html'
        result = fde.render(self.root, output)
        return result, output.read_text(encoding='utf-8')

    def test_canonical_types_share_alias_questions_and_sections(self):
        ontology = fde.load_ontology()
        source_id = 'proba:zrodlo:start'
        for alias, canonical in ontology['legacy_aliases']['types'].items():
            with self.subTest(alias=alias):
                card = {'id': 'proba:test:alias', 'type': alias,
                        'title': 'Alias test', 'summary': 'Test', 'state': 'otwarte',
                        'sources': [source_id], 'links': [], 'claims': [],
                        'local_ref': {'path': 'test', 'selector': 'test'},
                        'knowledge': {'next_question': 'Metric question?'}}
                path = self.root / 'company' / 'alias.md'
                fde.save_card(path, card, 'Test')
                _, legacy_html = self.render()
                legacy_questions = fde.questions([card])
                card['type'] = canonical
                fde.save_card(path, card, 'Test')
                _, canonical_html = self.render()
                self.assertEqual(fde.questions([card]), legacy_questions)
                self.assertEqual(Page(canonical_html).sections_by_id[card['id']],
                                 Page(legacy_html).sections_by_id[card['id']])
                self.assertEqual(canonical_html, legacy_html)
                rule = {'id': 'TEST', 'type': canonical, 'missing_any': ['missing'],
                        'question': 'Question?', 'purpose': 'Test'}
                card['type'] = alias
                self.assertEqual(len(fde.questions([card], [rule])), 1)

    def test_synthetic_artifact_contains_all_cards_and_claims(self):
        client = synthetic.model(self)
        output = Path(self.temp.name) / 'sample.html'
        result = fde.render(client, output)
        text = output.read_text(encoding='utf-8')
        page = Page(text)
        data = fde.cards(client)
        card_ids = {c['id'] for c in data}
        self.assertTrue(card_ids <= set(page.ids))
        self.assertEqual(len([i for i in page.ids if i in card_ids]), result['cards'])
        self.assertEqual(len(page.ids), len(set(page.ids)))
        self.assertTrue(set(page.targets) <= set(page.ids))
        self.assertEqual(sum(len(c['claims']) for c in data), 2)
        for card in data:
            for claim in card['claims']:
                self.assertIn(claim['id'], text)
        self.assertIn('Unconfirmed in this draft.', text)
        self.assertIn('Invented delay', text)

    def test_extension_type_is_not_silently_dropped(self):
        fde.save_card(self.root / 'company' / 'nowy.md', {
            'id': 'proba:kanal:test', 'type': 'building',
            'title': 'Kanał testowy', 'summary': 'Rozszerzenie schematu',
            'state': 'otwarte', 'sources': ['proba:zrodlo:start'],
            'links': [], 'claims': []}, 'Typ rozszerzający.')
        result, text = self.render()
        page = Page(text)
        card_ids = {c['id'] for c in fde.cards(self.root)}
        self.assertTrue(card_ids <= set(page.ids))
        self.assertEqual(len([i for i in page.ids if i in card_ids]), result['cards'])
        self.assertEqual(len(page.ids), len(set(page.ids)))
        self.assertEqual(page.sections_by_id['proba:kanal:test'], 'Company model')

    def test_empty_company_does_not_inherit_another_clients_history(self):
        result, text = self.render()
        self.assertNotIn('Invented delay', text)
        self.assertNotIn('30.10.2026', text)
        self.assertIn('Nie zebrano jeszcze źródeł o firmie.', text)
        self.assertIn('Working model, not a confirmed diagnosis.', text)
        self.assertEqual(result['claims'], 0)

    def test_metric_is_visible_with_evidence_and_relationship(self):
        fde.save_card(self.root / 'company' / 'metryka.md', {
            'id': 'proba:metryka:koszt', 'type': 'metryka',
            'title': 'Koszt testowy', 'summary': 'Definicja testowa',
            'state': 'otwarte', 'sources': ['proba:zrodlo:start'],
            'links': [{'relation': 'opisuje', 'target': 'proba:firma:glowna'}],
            'claims': []}, 'Ograniczenie testowe: to nie pomiar.')
        result, text = self.render()
        page = Page(text)
        self.assertIn('proba:metryka:koszt', page.ids)
        self.assertEqual(page.sections_by_id['proba:metryka:koszt'], 'Company model')
        self.assertIn('Ograniczenie testowe: to nie pomiar.', text)
        self.assertTrue(set(page.targets) <= set(page.ids))
        self.assertEqual(result['cards'], len(fde.cards(self.root)))


if __name__ == '__main__':
    unittest.main()
