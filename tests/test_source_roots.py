"""Named locators stay portable without opening the source files."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import fde


class SourceRootTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fde.init_client(self.root, 'test', 'Test company')
        self.data = fde.cards(self.root)
        self.source = next(c for c in self.data if c['type'] == 'source')

    def test_absolute_or_home_root_is_a_specific_cli_error(self):
        for value in ('/home/example/repo', '~/repo'):
            with self.subTest(root=value):
                self.source['local_ref']['root'] = value
                fde.save_card(self.root / self.source['_path'], self.source, '')
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    result = fde.main(['--client', str(self.root), 'check'])
                self.assertEqual(result, 1)
                self.assertIn(
                    'test:zrodlo:start: local_ref.root must use a name from roots.yaml, not an absolute or ~ path',
                    json.loads(out.getvalue())['errors'])

    def test_undeclared_root_is_a_specific_error(self):
        self.source['local_ref']['root'] = 'client_repo'
        (self.root / 'roots.yaml').unlink(missing_ok=True)
        self.assertIn(
            "test:zrodlo:start: local_ref.root references undeclared root 'client_repo' in roots.yaml",
            fde.validate(self.root, self.data))

    def test_declared_root_does_not_require_source_access(self):
        (self.root / 'roots.yaml').write_text('client_repo: "~/not-mounted/source-repository"\n')
        self.source['local_ref']['root'] = 'client_repo'
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_usage_chain_root_uses_declared_name_and_optional_subpath(self):
        (self.root / 'roots.yaml').write_text('client_repo: "~/repo"\n')
        for value, message in (
                ('/home/example/repo', 'must use a name from roots.yaml, not an absolute or ~ path'),
                ('~/repo', 'must use a name from roots.yaml, not an absolute or ~ path'),
                ('missing:src', "references undeclared root 'missing' in roots.yaml"),
                ('client_repo:/absolute', 'suffix must be a nonempty relative path'),
                ('client_repo:~/source', 'suffix must be a nonempty relative path')):
            with self.subTest(value=value):
                self.source['usage_chain_root'] = value
                self.assertIn(f'test:zrodlo:start: usage_chain_root {message}',
                              fde.validate(self.root, self.data))
        for value in ('client_repo', 'client_repo:steering-center'):
            self.source['usage_chain_root'] = value
            self.assertEqual(fde.validate(self.root, self.data), [])

    def test_usage_chain_suffix_rejects_parent_segments(self):
        for suffix in ('../outside', 'src/../../outside', 'src/../safe', '..'):
            with self.subTest(suffix=suffix):
                self.source['usage_chain_root'] = f'client_repo:{suffix}'
                self.assertIn(
                    "test:zrodlo:start: usage_chain_root suffix must not contain '..' segments",
                    fde.validate(self.root, self.data))
        self.source['usage_chain_root'] = 'client_repo:src/version..old'
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_absolute_local_path_cannot_bypass_named_roots(self):
        for value in ('/home/example/source.md', '~/source.md'):
            self.source['local_ref']['path'] = value
            self.assertIn('test:zrodlo:start: local_ref.path must be relative; use a name from roots.yaml for its base',
                          fde.validate(self.root, self.data))

    def test_named_local_path_rejects_parent_segments(self):
        self.source['local_ref']['root'] = 'client_repo'
        for value in ('../outside.md', 'docs/../../outside.md', 'docs/../source.md', '..'):
            with self.subTest(path=value):
                self.source['local_ref']['path'] = value
                self.assertIn(
                    "test:zrodlo:start: local_ref.path must not contain '..' segments with a named root",
                    fde.validate(self.root, self.data))
        self.source['local_ref']['path'] = 'docs/version..old/source.md'
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_empty_roots_configuration_is_a_specific_error(self):
        # load_yaml intentionally returns {} for an empty/comment-only document.
        self.assertEqual(fde.load_yaml(''), {})
        for document in ('', '  \n', '# No configured roots\n'):
            with self.subTest(document=document):
                (self.root / 'roots.yaml').write_text(document)
                self.assertIn(
                    'roots.yaml: expected a nonempty mapping of root names to nonempty base paths',
                    fde.validate(self.root, self.data))

    def test_invalid_roots_configuration_is_an_error_not_a_crash(self):
        for document, message in (
                ('null\n', 'YAML line 1: expected a block mapping entry'),
                ('~\n', 'YAML line 1: expected a block mapping entry'),
                ('plain scalar\n', 'YAML line 1: expected a block mapping entry'),
                ('- invalid\n', 'expected a nonempty mapping of root names to nonempty base paths'),
                ('client_repo: null\n', 'expected a nonempty mapping of root names to nonempty base paths'),
                ('client_repo: ""\n', 'expected a nonempty mapping of root names to nonempty base paths'),
                ('client_repo: "unterminated\n', 'YAML line 1: unterminated quote or multiline string'),
                ('bad/name: "~/repo"\n', 'expected a nonempty mapping of root names to nonempty base paths')):
            with self.subTest(document=document):
                (self.root / 'roots.yaml').write_text(document)
                self.assertIn(f'roots.yaml: {message}', fde.validate(self.root, self.data))
        (self.root / 'roots.yaml').write_text('client_repo: "~/repo"\n')
        for value in ([], {}, 7, '', 'bad/name'):
            self.source['local_ref']['root'] = value
            self.assertIn('test:zrodlo:start: local_ref.root must be a root name from roots.yaml',
                          fde.validate(self.root, self.data))

    def test_project_json_rejects_machine_paths_with_filename_and_key(self):
        path = self.root / 'sources' / 'nested' / 'access.projekt.json'
        path.parent.mkdir()
        path.write_text(json.dumps({
            'access': {'read_roots': ['/private/repo', '~/repo', '~other/repo']},
            'entries': [{'path_base': '/private/source'}],
        }))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fde.main(['--client', str(self.root), 'check']), 1)
        errors = json.loads(out.getvalue())['errors']
        for key in ('$.access.read_roots[0]', '$.access.read_roots[1]',
                    '$.access.read_roots[2]', '$.entries[0].path_base'):
            self.assertIn(
                f'sources/nested/access.projekt.json: {key} must not be an absolute or ~ path; use a name from roots.yaml',
                errors)

    def test_project_json_allows_urls_anchors_and_portable_references(self):
        (self.root / 'config.projekt.json').write_text(json.dumps({
            'values': ['https://example.org/source#section', 'http://example.org/source',
                       '#section', '../../reviews/review.md', 'client_repo:src/code.py',
                       'client_repo', None, 3, False],
        }))
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_project_json_parse_error_names_the_file(self):
        (self.root / 'config.projekt.json').write_text('{')
        self.assertIn(
            'config.projekt.json: invalid JSON: Expecting property name enclosed in double quotes',
            fde.validate(self.root, self.data))

    def test_init_creates_roots_template_without_skeleton_warnings(self):
        self.assertTrue((self.root / 'roots.yaml').is_file())
        self.assertEqual(fde.load_yaml((self.root / 'roots.yaml').read_text()),
                         {'client_repo': '~/Documents/client-repository'})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(fde.main(['--client', str(self.root), 'check']), 0)
        self.assertEqual(json.loads(out.getvalue())['warnings'], [])

    def test_model_relative_paths_work_without_roots_file(self):
        (self.root / 'roots.yaml').unlink(missing_ok=True)
        self.assertEqual(fde.validate(self.root, self.data), [])
        self.source['local_ref'].update(root=None, path='../shared/source.md')
        self.assertEqual(fde.validate(self.root, self.data), [])
        self.source['local_ref'].pop('root')
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_render_shows_named_root_not_its_machine_path(self):
        (self.root / 'roots.yaml').write_text('client_repo: "/home/example/private-repo"\n')
        self.source['local_ref'].update(root='client_repo', path='docs/source.md')
        fde.save_card(self.root / self.source['_path'], self.source, '')
        output = self.root / 'view.html'
        fde.render(self.root, output)
        page = output.read_text()
        self.assertIn('<code>client_repo/docs/source.md</code>', page)
        self.assertNotIn('/home/example/private-repo', page)
        self.source['local_ref'].pop('root')
        fde.save_card(self.root / self.source['_path'], self.source, '')
        fde.render(self.root, output)
        self.assertIn('<code>docs/source.md</code>', output.read_text())

    def write_taxonomy(self, path, source_root='client_repo'):
        (self.root / 'taxonomy.yaml').write_text(
            'concept_scheme: Test\nlanguage: en\nsource_root: ' + json.dumps(source_root) + '\nterms:\n'
            '  - id: term\n    prefLabel: term\n    altLabel: []\n'
            '    broader: []\n    narrower: []\n    system_terms: []\n'
            '    maps_to: system\n    status: draft\n    source:\n'
            '      entry_id: term\n      path: ' + json.dumps(path) + '\n')

    def test_cross_platform_named_locators_reject_machine_and_parent_paths(self):
        for value in (r'..\x', r'a\..\..', r'C:\x', 'C:/x', r'\\server\share'):
            with self.subTest(path=value):
                self.source['local_ref'].update(root='client_repo', path=value)
                self.source['usage_chain_root'] = f'client_repo:{value}'
                self.write_taxonomy(value, f'client_repo:{value}')
                errors = fde.validate(self.root, self.data)
                if value in (r'..\x', r'a\..\..'):
                    path_message = "must not contain '..' segments with a named root"
                    suffix_message = "suffix must not contain '..' segments"
                else:
                    path_message = 'must be relative; use a name from roots.yaml for its base'
                    suffix_message = 'suffix must be a nonempty relative path'
                self.assertIn(f'test:zrodlo:start: local_ref.path {path_message}', errors)
                self.assertIn(f'taxonomy term: source.path {path_message}', errors)
                self.assertIn(f'test:zrodlo:start: usage_chain_root {suffix_message}', errors)
                self.assertIn(f'taxonomy: source_root {suffix_message}', errors)

    def test_project_json_rejects_windows_paths_and_file_uris(self):
        for value in (r'C:\x', 'C:/x', r'\\server\share', 'file:///private/source.md'):
            with self.subTest(path=value):
                (self.root / 'config.projekt.json').write_text(json.dumps({'path': value}))
                self.assertIn(
                    'config.projekt.json: $.path must not be an absolute or ~ path; use a name from roots.yaml',
                    fde.validate(self.root, self.data))

    def test_portable_dot_names_and_references_are_not_parent_segments(self):
        for value in ('v1..2.md', '...', r'docs\v1..2.md', 'https://example.org/v1..2.md', '#section'):
            with self.subTest(path=value):
                self.source['local_ref'].update(root='client_repo', path=value)
                self.source['usage_chain_root'] = f'client_repo:{value}'
                self.write_taxonomy(value, f'client_repo:{value}')
                (self.root / 'config.projekt.json').write_text(json.dumps({'path': value}))
                self.assertEqual(fde.validate(self.root, self.data), [])

    def test_taxonomy_term_paths_are_relative_to_named_source_root(self):
        for value, message in (
                ('../outside.md', "must not contain '..' segments with a named root"),
                ('docs/../source.md', "must not contain '..' segments with a named root"),
                ('/private/source.md', 'must be relative; use a name from roots.yaml for its base'),
                ('~/source.md', 'must be relative; use a name from roots.yaml for its base')):
            with self.subTest(path=value):
                self.write_taxonomy(value)
                self.assertIn(f'taxonomy term: source.path {message}',
                              fde.validate(self.root, self.data))

    def test_taxonomy_source_root_uses_the_same_named_locator(self):
        (self.root / 'roots.yaml').write_text('client_repo: "~/repo"\n')
        path = self.root / 'taxonomy.yaml'
        base = 'concept_scheme: Test\nlanguage: pl\nterms: []\nsource_root: '
        path.write_text(base + '"client_repo:steering-center"\n')
        self.assertEqual(fde.validate(self.root, self.data), [])
        path.write_text(base + '"missing:steering-center"\n')
        self.assertIn("taxonomy: source_root references undeclared root 'missing' in roots.yaml",
                      fde.validate(self.root, self.data))
        path.write_text(base + '"client_repo:../outside"\n')
        self.assertIn("taxonomy: source_root suffix must not contain '..' segments",
                      fde.validate(self.root, self.data))
