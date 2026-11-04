"""English model paths and read compatibility, using synthetic cards only."""
import contextlib
import io
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest
import unicodedata
import warnings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fde


class ModelPathTests(unittest.TestCase):
    def test_nfd_legacy_folder_loads_with_warning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = unicodedata.normalize('NFD', 'źródła')
            fde.save_card(root / legacy / 'sample.md', {'id': 'test:source:sample'}, 'Synthetic')
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                data = fde.cards(root)
            self.assertEqual([c['id'] for c in data], ['test:source:sample'])
            message = f'Legacy folder "{legacy}"; use "sources" instead.'
            self.assertIn(message, [str(w.message) for w in caught])
            self.assertIn(message, fde.path_diagnostics(root)[1])

    def test_nfc_and_nfd_folder_variants_are_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('źródła', unicodedata.normalize('NFD', 'źródła')):
                (root / name).mkdir()
            message = 'Conflicting folders: multiple Unicode variants of legacy "źródła" (NFC/NFD); keep only one or rename it to "sources".'
            with self.assertRaisesRegex(ValueError, '^' + re.escape(message) + '$'):
                fde.cards(root)
            self.assertIn(message, fde.validate(root, []))

    def test_unknown_model_folder_warns_but_known_folders_do_not(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            for name in ('.cache', '__pycache__'):
                (root / name).mkdir()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                fde.cards(root)
            self.assertEqual(caught, [])
            (root / 'soruces').mkdir()
            message = 'Unknown model folder "soruces"; its contents are not loaded.'
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                fde.cards(root)
            self.assertEqual([str(w.message) for w in caught], [message])
            self.assertIn(message, fde.path_diagnostics(root)[1])

    def test_scenario_names_inside_a_model_are_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            for name in ('model', 'before', 'after'):
                (root / name).mkdir()
            expected = [f'Unknown model folder "{name}"; its contents are not loaded.'
                        for name in ('after', 'before', 'model')]
            self.assertEqual(fde.path_diagnostics(root)[1], expected)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                fde.cards(root)
            self.assertEqual([str(w.message) for w in caught], expected)

    def test_generated_file_aliases_read_with_warning_and_reject_duplicates(self):
        aliases = {'CARD.md': 'KARTA.md', 'view.html': 'widok.html',
                   'company.md': 'firma.md', 'result.json': 'wynik.json'}
        for name, legacy in aliases.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / legacy).write_text('Synthetic')
                message = f'Legacy file "{legacy}"; use "{name}" instead.'
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    self.assertEqual(fde.file_path(root, name).read_text(), 'Synthetic')
                self.assertEqual([str(w.message) for w in caught], [message])
                (root / name).write_text('Canonical')
                message = f'Conflicting files: "{name}" and legacy "{legacy}" both exist.'
                with self.assertRaisesRegex(ValueError, '^' + re.escape(message) + '$'):
                    fde.file_path(root, name)

    def test_check_and_render_diagnose_legacy_files(self):
        for relative, legacy in (('CARD.md', 'KARTA.md'), ('view.html', 'widok.html'),
                                 ('company/company.md', 'company/firma.md')):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                fde.init_client(root, 'test', 'Synthetic')
                canonical, old = root / relative, root / legacy
                if not canonical.exists():
                    canonical.write_text('Synthetic view')
                canonical.rename(old)
                message = f'Legacy file "{old.name}"; use "{canonical.name}" instead.'
                output = io.StringIO()
                with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(output):
                    warnings.simplefilter('always')
                    self.assertEqual(fde.main(['--client', str(root), 'check']), 0)
                self.assertIn(message, [str(w.message) for w in caught])
                self.assertIn(message, json.loads(output.getvalue())['warnings'])
                canonical.write_text(old.read_text())
                message = f'Conflicting files: "{canonical.name}" and legacy "{old.name}" both exist.'
                self.assertIn(message, fde.validate(root, []))
                with self.assertRaisesRegex(ValueError, re.escape(message)):
                    fde.render(root, root / 'test.html')
                self.assertFalse((root / 'test.html').exists())

    def test_default_build_writes_view_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fde.main(['--client', str(root), 'build']), 0)
            self.assertTrue((root / 'view.html').is_file())
            self.assertFalse((root / 'widok.html').exists())

    def test_default_build_reuses_legacy_view_without_creating_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            (root / 'widok.html').write_text('Legacy view')
            with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(io.StringIO()):
                warnings.simplefilter('always')
                self.assertEqual(fde.main(['--client', str(root), 'build']), 0)
            self.assertIn('Legacy file "widok.html"; use "view.html" instead.',
                          [str(w.message) for w in caught])
            self.assertIn('<!doctype html>', (root / 'widok.html').read_text())
            self.assertFalse((root / 'view.html').exists())
            self.assertEqual(fde.path_diagnostics(root)[0], [])

    def test_view_compatibility_symlink_is_not_a_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            (root / 'view.html').write_text('Synthetic')
            (root / 'widok.html').symlink_to('view.html')
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                self.assertEqual(fde.file_path(root, 'view.html'), root / 'view.html')
                self.assertEqual(fde.validate(root), [])
            self.assertEqual(caught, [])
            self.assertEqual(fde.path_diagnostics(root)[1], [])
            (root / 'widok.html').unlink()
            (root / 'different.html').write_text('Different')
            (root / 'widok.html').symlink_to('different.html')
            with self.assertRaisesRegex(ValueError, 'Conflicting files: "view.html" and legacy "widok.html" both exist'):
                fde.file_path(root, 'view.html')


    def test_duplicate_verdict_files_are_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            (root / 'sources' / 'werdykty.json').write_text('{}')
            message = 'Conflicting files: "verdicts.json" and legacy "werdykty.json" both exist.'
            with self.assertRaisesRegex(ValueError, '^' + re.escape(message) + '$'):
                fde.verdicts(root)
            self.assertIn(message, fde.validate(root))

    def test_legacy_verdict_filename_loads_with_specific_warning(self):
        for folder in ('sources', 'źródła'):
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / folder).mkdir()
                record = {'test:claim:sample': {'verdict': 'otwarte'}}
                (root / folder / 'werdykty.json').write_text(json.dumps(record))
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always')
                    self.assertEqual(fde.verdicts(root), record)
                message = 'Legacy file "werdykty.json"; use "verdicts.json" instead.'
                self.assertIn(message, [str(w.message) for w in caught])
                self.assertIn(message, fde.path_diagnostics(root)[1])
                self.assertFalse((root / folder / 'verdicts.json').exists())

    def test_init_creates_only_english_folders_and_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fde.init_client(root, 'test', 'Synthetic')
            self.assertEqual({p.name for p in root.iterdir() if p.is_dir()},
                             {'sources', 'company', 'problems', 'solutions', 'projects'})
            self.assertTrue((root / 'sources/verdicts.json').is_file())
            self.assertTrue((root / 'company/company.md').is_file())
            self.assertFalse((root / 'company/firma.md').exists())
            self.assertFalse((root / 'KARTA.md').exists())
            self.assertIn('company/company.md', (root / 'CARD.md').read_text())
            self.assertIn('sources/start.md', (root / 'CARD.md').read_text())
            self.assertEqual(fde.load_card(root / 'sources/start.md')['local_ref']['path'], 'CARD.md')
            self.assertEqual(fde.validate(root), [])

    def test_duplicate_english_and_legacy_folder_is_error(self):
        for normalization in ('NFC', 'NFD'):
            with self.subTest(normalization=normalization), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for folder in ('sources', unicodedata.normalize(normalization, 'źródła')):
                    (root / folder).mkdir()
                message = 'Conflicting folders: "sources" and legacy "źródła" both exist.'
                with self.assertRaisesRegex(ValueError, '^' + re.escape(message) + '$'):
                    fde.cards(root)
                self.assertIn(message, fde.validate(root, []))
                output = io.StringIO()
                with contextlib.redirect_stderr(output):
                    self.assertEqual(fde.main(['--client', str(root), 'check']), 1)
                self.assertIn(message, output.getvalue())

    def test_legacy_folders_load_with_specific_warning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for folder in ('źródła', 'firma', 'problemy', 'rozwiązania', 'projekty'):
                (root / folder).mkdir()
            fde.save_card(root / 'źródła' / 'sample.md', {
                'id': 'test:source:sample', 'type': 'źródło', 'title': 'Synthetic',
                'state': 'otwarte', 'summary': 'Synthetic', 'sources': [],
                'links': [], 'claims': [],
                'local_ref': {'path': 'KARTA.md', 'selector': 'Scope'},
            }, 'Synthetic note.')
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                data = fde.cards(root)
                self.assertEqual(fde.validate(root, data), [])
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(fde.main(['--client', str(root), 'check']), 0)
            message = 'Legacy folder "źródła"; use "sources" instead.'
            self.assertIn(message, [str(w.message) for w in caught])
            self.assertIn(message, json.loads(output.getvalue())['warnings'])
            self.assertEqual(data[0]['id'], 'test:source:sample')
            self.assertEqual(data[0]['type'], 'źródło')
            self.assertFalse((root / 'sources').exists())


if __name__ == '__main__':
    unittest.main()
