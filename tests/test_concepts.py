"""Syntetyczne słowniki i kopie modeli; bez wykonywania kodu klienta."""
import contextlib
import copy
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fde
import synthetic

ROOT = Path(__file__).resolve().parents[1]


SYNTHETIC = """// Dane w całości syntetyczne. Nie pochodzą od klienta.
const NOTE = 'Przykład testowy.';
export const TEST_ENTRIES: Entry[] = [
  { id: 'syntetyczna', section: 'measures', term: 'Miara testowa',
    summary: 'Liczba syntetycznych zdarzeń.', status: 'demo',
    statusNote: `${NOTE} Bez akceptacji.`, views: [] },
  { id: 'uzgodniona', section: 'measures', term: 'Druga miara',
    summary: 'Inna definicja testowa.', status: 'agreed', views: [] },
  { id: 'otwarta', section: 'measures', term: 'Otwarta miara',
    summary: 'Definicja do rozmowy.', status: 'open', views: [] },
  { id: 'dynamiczna', section: 'measures', term: makeTerm(),
    summary: 'Nie wolno wykonać kodu.', status: 'demo', views: [] },
];
"""


class ConceptTests(unittest.TestCase):
    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fde.main(list(args))
        self.assertEqual(code, 0, err.getvalue())
        return json.loads(out.getvalue())

    def test_import_writes_into_legacy_folders_without_duplicates(self):
        import warnings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            source.write_text(SYNTHETIC)
            model = root / 'model'
            fde.init_client(model, 'test', 'Synthetic')
            for name, legacy in fde.LEGACY_FOLDERS.items():
                (model / name).rename(model / legacy)
            with warnings.catch_warnings(record=True):
                warnings.simplefilter('always')
                result = self.cli('import-concepts', str(source), str(model), '--write')
                self.assertEqual(result['written'], 4)
                self.assertEqual(fde.validate(model), [])
            self.assertFalse((model / 'sources').exists())
            self.assertFalse((model / 'company').exists())

    def test_preview_import_preserves_labels_without_acceptance_or_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            source.write_text(SYNTHETIC)
            model = root / 'model'
            fde.init_client(model, 'test', 'Firma syntetyczna')
            before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
            result = self.cli('import-concepts', str(source), str(model))
            self.assertEqual(result['recognized'], 3)
            self.assertEqual(result['skipped'], 1)
            self.assertEqual(result['labels'], {'demo': 1, 'agreed': 1, 'open': 1})
            self.assertEqual(result['written'], 0)
            self.assertEqual(result['skipped_entries'][0]['source_status'], 'demo')
            for card in result['drafts']:
                concept = card['concept']
                self.assertEqual(concept['provenance'], 'import')
                self.assertEqual(concept['agreement_evidence'], {'state': 'nie_sprawdzono', 'source_id': None, 'selector': None})
                self.assertEqual(concept['review']['verdict'], 'otwarte')
                self.assertEqual(card['state'], 'otwarte')
                self.assertEqual(card['source']['version_or_digest'], 'sha256:' + hashlib.sha256(source.read_bytes()).hexdigest())
                self.assertTrue(card['source']['selector'])
            self.assertEqual(result['drafts'][0]['concept']['source_status']['note'], 'Przykład testowy. Bez akceptacji.')
            self.assertEqual(before, {p: p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_write_to_temporary_copy_then_check_and_reject_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            source.write_text(SYNTHETIC)
            model = root / 'model'
            fde.init_client(model, 'sample', 'Invented Workshop')
            fde.render(model, model / 'view.html')
            (model / 'widok.html').symlink_to('view.html')
            self.assertTrue((model / 'widok.html').is_symlink())
            before = {p.relative_to(model): p.read_bytes() for p in model.rglob('*') if p.is_file()}
            result = self.cli('import-concepts', str(source), str(model), '--write')
            self.assertEqual(result['written'], 4)  # Trzy metryki i jedno źródło.
            for relative, content in before.items():
                self.assertEqual((model / relative).read_bytes(), content)
            check = self.cli('--client', str(model), 'check')
            self.assertTrue(check['ok'])
            self.assertEqual(check['errors'], [])
            token = hashlib.sha256(SYNTHETIC.encode()).hexdigest()[:12]
            self.assertEqual((result['source']['id'], result['source']['type']),
                             (f'sample:zrodlo:import-{token}', 'source'))
            self.assertEqual({c['id']: c['type'] for c in result['drafts']}, {
                f'sample:metryka:import-{token}-{key}': 'metric'
                for key in ('otwarta', 'syntetyczna', 'uzgodniona')})
            self.assertEqual(check['warnings'], [])
            data = fde.cards(model)
            metric = next(c for c in data if 'concept' in c)
            self.assertEqual(metric['concept']['agreement_evidence']['state'], 'nie_sprawdzono')
            path = model / metric.pop('_path')
            body = metric.pop('_body')
            del metric['source']
            fde.save_card(path, metric, body)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = fde.main(['--client', str(model), 'check'])
            self.assertEqual(code, 1)
            self.assertIn(metric['id'] + ': concept: brak źródła w sources lub selektora',
                          json.loads(out.getvalue())['errors'])

    def test_acceptance_requires_distinct_source_and_import_stays_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            source.write_text(SYNTHETIC)
            model = root / 'model'
            fde.init_client(model, 'test', 'Syntetyczna firma')
            result = fde.import_concepts(source, model)
            for alias in ('concept', 'semantic_mapping'):
                card = copy.deepcopy(result['drafts'][0])
                concept = card.pop('concept')
                card[alias] = concept
                if alias == 'semantic_mapping':
                    concept['source'] = card.pop('source')
                    concept['concept_id'] = card.pop('concept_id')
                concept['provenance'] = 'ręcznie'
                concept['agreement_evidence'] = {
                    'state': 'zaakceptowane', 'source_id': result['source']['id'], 'selector': 'decyzja'}
                data = fde.cards(model) + [result['source'], card]
                errors = fde.validate(model, data)
                self.assertIn(card['id'] + ': concept: akceptacja wymaga osobnego źródła i selektora', errors)
                self.assertIn(card['id'] + ': concept: szkic importu nie nadaje akceptacji', errors)
                decision = copy.deepcopy(result['source'])
                decision['id'] = 'test:zrodlo:decyzja'
                decision['provenance'] = 'ręcznie'
                card['sources'].append(decision['id'])
                concept['agreement_evidence']['source_id'] = decision['id']
                errors = fde.validate(model, data + [decision])
                self.assertIn(card['id'] + ': concept: szkic importu nie nadaje akceptacji', errors)
                manual_source = copy.deepcopy(result['source'])
                manual_source['provenance'] = 'ręcznie'
                self.assertEqual(fde.validate(model, fde.cards(model) + [manual_source, decision, card]), [])

    def test_import_identity_is_content_based_and_paths_are_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, moved = root / 'one.ts', root / 'other.ts'
            source.write_text(SYNTHETIC)
            moved.write_bytes(source.read_bytes())
            model = root / 'model'
            fde.init_client(model, 'test', 'Syntetyczna firma')
            first = fde.import_concepts(source, model)
            second = fde.import_concepts(moved, model)
            self.assertEqual(first['source']['id'], second['source']['id'])
            self.assertEqual([c['id'] for c in first['drafts']], [c['id'] for c in second['drafts']])
            self.assertFalse(Path(first['source']['local_ref']['path']).is_absolute())
            # Imports use the supported model-relative locator, not an undeclared placeholder root.
            self.assertNotIn('root', first['source']['local_ref'])
            self.assertEqual(first['source']['local_ref']['path'], '../one.ts')
            self.assertEqual((model / first['source']['local_ref']['path']).resolve(), source.resolve())
            fde.import_concepts(source, model, write=True)
            with self.assertRaisesRegex(ValueError, 'Powtórzone identyfikatory kart'):
                fde.import_concepts(moved, model, write=True)
            for card_path in model.rglob('*.md'):
                self.assertNotIn('/home/', card_path.read_text())

    def test_check_rejects_duplicate_concept_ids_across_both_aliases(self):
        model = synthetic.model(self)
        data = fde.cards(model)
        original = next(c for c in data if c['type'] == 'metric')
        duplicate = copy.deepcopy(original)
        duplicate['id'] = 'sample:metryka:duplikat'
        concept = duplicate.pop('semantic_mapping')
        duplicate['concept'] = concept
        duplicate['concept_id'] = concept.pop('concept_id')
        duplicate['source'] = concept.pop('source')
        concept['metric_card_id'] = duplicate['id']
        duplicate['claims'] = []
        expected = 'Powtórzone concept_id: ' + duplicate['concept_id']
        self.assertIn(expected, fde.validate(model, data + [duplicate]))

    def test_escaped_template_interpolation_stays_literal(self):
        self.assertEqual(fde.ts_string(r'`\${X}`', {'X': 'podstawione'}), '${X}')
        self.assertEqual(fde.ts_string(r'`\${UNKNOWN} ${X}`', {'X': 'tak'}), '${UNKNOWN} tak')
        self.assertEqual(fde.ts_string(r'`\\${X}`', {'X': 'tak'}), '\\tak')

    def test_template_constants_are_not_decoded_twice(self):
        literal = r"'C:\\nowe'"
        constant = fde.ts_string(literal, {})
        self.assertEqual(fde.ts_string('`${NOTE}`', {'NOTE': constant}), constant)

    def test_text_inside_template_does_not_define_a_constant(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'synthetic.ts'
            source.write_text("const TEXT = `\nconst NOTE = 'Fałszywa stała';\n`;\n" + SYNTHETIC.replace("const NOTE = 'Przykład testowy.';", ''))
            entries, skipped, _ = fde.read_concept_entries(source)
            self.assertEqual(len(entries), 2)
            self.assertEqual(len(skipped), 2)

    def test_unsupported_entries_are_reported_without_guessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            variants = [
                "{ id: 'a', section: 'measures', term: 'A', summary: `A ${REMOTE}`, status: 'open' }",
                "{ id: 'b', section: 'measures', term: 'B', summary: 'B', status: 'demo', ...override }",
                "{ id: 'c', section: 'measures', term: 'C', summary: 'C', status: 'demo', status: 'agreed' }",
                "{ id: '../x', section: 'measures', term: 'X', summary: 'X', status: 'open' }",
                "{ id: 'e', section: 'measures', term: 'E', status: 'open' }",
                "...dynamicEntries()",
            ]
            source.write_text('// Syntetyczne przypadki odrzucenia\nexport const TEST: Entry[] = [' + ','.join(variants) + '];')
            entries, skipped, _ = fde.read_concept_entries(source)
            self.assertEqual(entries, [])
            self.assertEqual(len(skipped), len(variants))
            self.assertTrue(all(item['reason'] for item in skipped))

    def test_write_conflicts_do_not_overwrite_existing_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'synthetic.ts'
            source.write_text(SYNTHETIC)
            model = root / 'model'
            fde.init_client(model, 'test', 'Syntetyczna firma')
            fde.import_concepts(source, model, write=True)
            before = {p: p.read_bytes() for p in model.rglob('*') if p.is_file()}
            with self.assertRaisesRegex(ValueError, 'Powtórzone identyfikatory kart'):
                fde.import_concepts(source, model, write=True)
            self.assertEqual(before, {p: p.read_bytes() for p in model.rglob('*') if p.is_file()})
            source.write_text(SYNTHETIC.replace('Liczba syntetycznych', 'Inna liczba syntetycznych'))
            with self.assertRaisesRegex(ValueError, 'Powtórzone concept_id: test:pojecie:syntetyczna'):
                fde.import_concepts(source, model, write=True)
            self.assertEqual(before, {p: p.read_bytes() for p in model.rglob('*') if p.is_file()})

    def test_existing_target_and_partial_write_leave_model_unchanged(self):
        for scenario in ('existing', 'open_failure', 'write_failure'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source, model = root / 'synthetic.ts', root / 'model'
                source.write_text(SYNTHETIC)
                fde.init_client(model, 'test', 'Syntetyczna firma')
                preview = fde.import_concepts(source, model)
                target = model / 'company' / (preview['drafts'][0]['id'].split(':')[-1] + '.md')
                if scenario == 'existing':
                    # Poprawna, obca karta pod docelową nazwą. Nie kolizja id.
                    card = copy.deepcopy(fde.cards(model)[0])
                    card['id'] = 'test:zrodlo:obca'
                    fde.save_card(target, card, 'Nie nadpisuj.')
                before = {p: p.read_bytes() for p in model.rglob('*') if p.is_file()}
                if scenario == 'existing':
                    with self.assertRaisesRegex(ValueError, 'Odmowa nadpisania lub zapisu przez dowiązanie'):
                        fde.import_concepts(source, model, write=True)
                else:
                    real_open = Path.open
                    class BrokenStream:
                        def __init__(self, stream): self.stream = stream
                        def __enter__(self): return self
                        def __exit__(self, *args): self.stream.close()
                        def write(self, value):
                            self.stream.write(value[:12])
                            raise OSError('syntetyczny błąd zapisu')
                    def failing_open(path, mode='r', *args, **kwargs):
                        if path == target and mode == 'x':
                            if scenario == 'open_failure':
                                raise OSError('syntetyczny błąd zapisu')
                            return BrokenStream(real_open(path, mode, *args, **kwargs))
                        return real_open(path, mode, *args, **kwargs)
                    with patch.object(Path, 'open', failing_open):
                        with self.assertRaisesRegex(OSError, 'syntetyczny błąd zapisu'):
                            fde.import_concepts(source, model, write=True)
                self.assertEqual(before, {p: p.read_bytes() for p in model.rglob('*') if p.is_file()})

    def test_directory_requires_one_dictionary_and_source_file_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model, dictionary = root / 'model', root / 'dictionary'
            fde.init_client(model, 'test', 'Syntetyczna firma')
            dictionary.mkdir()
            with self.assertRaises(ValueError):
                fde.import_concepts(dictionary, model)
            (dictionary / 'one.ts').write_text(SYNTHETIC)
            self.assertEqual(fde.import_concepts(dictionary, model)['recognized'], 3)
            (dictionary / 'two.ts').write_text(SYNTHETIC)
            with self.assertRaises(ValueError):
                fde.import_concepts(dictionary, model)
            with self.assertRaises(OSError):
                fde.import_concepts(root / 'missing.ts', model)

    def test_check_validates_semantic_mapping_and_concept(self):
        model = synthetic.model(self)
        original = fde.cards(model)
        self.assertEqual(fde.validate(model, original), [])
        for alias in ('semantic_mapping', 'concept'):
            for broken in ('mapping', 'source', 'selector', 'status', 'agreement', 'identity', 'digest'):
                with self.subTest(alias=alias, broken=broken):
                    data = copy.deepcopy(original)
                    card = next(c for c in data if c['type'] == 'metric')
                    concept = card.pop('semantic_mapping')
                    card[alias] = concept
                    if alias == 'concept':
                        card['concept_id'] = concept.pop('concept_id')
                        card['source'] = concept.pop('source')
                    source = concept.get('source', card.get('source'))
                    if broken == 'mapping': del concept['mapping']['definition']
                    if broken == 'source': source['card_id'] = 'sample:zrodlo:nieistniejace'
                    if broken == 'selector': source['selector'] = ''
                    if broken == 'status': concept['source_status']['literal'] = 'potwierdzone'
                    if broken == 'agreement': concept['agreement_evidence'] = {'state': 'agreed'}
                    if broken == 'identity': concept['metric_card_id'] = 'inna:metryka:x'
                    if broken == 'digest': source['version_or_digest'] = None
                    expected = {
                        'mapping': 'brak definicji',
                        'source': 'brak źródła w sources lub selektora',
                        'selector': 'brak źródła w sources lub selektora',
                        'status': 'source_status.literal musi zachować agreed/demo/open',
                        'agreement': 'akceptacja wymaga osobnego źródła i selektora',
                        'identity': 'metric_card_id różni się od id karty',
                        'digest': 'brak wersji lub odcisku źródła',
                    }[broken]
                    self.assertIn(card['id'] + ': concept: ' + expected, fde.validate(model, data))


if __name__ == '__main__':
    unittest.main()
