"""English ontology and strict, dependency-free YAML subset."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
import fde
import synthetic

ROOT = Path(__file__).resolve().parents[1]


class YamlTests(unittest.TestCase):
    def test_block_collections_and_scalar_subset(self):
        self.assertTrue(hasattr(fde, 'load_yaml'), 'Missing strict YAML loader: load_yaml')
        value = fde.load_yaml('''# example
name: "Example # literal"
entries:
  - name: 'it''s a label'
    types: [company, "person", 'system'] # comment
    fields:
      count: 12
      enabled: true
      missing: null
  - name: second
    types: []
flags:
  - false
  - -2
''')
        self.assertEqual(value, {'name': 'Example # literal', 'entries': [
            {'name': "it's a label", 'types': ['company', 'person', 'system'],
             'fields': {'count': 12, 'enabled': True, 'missing': None}},
            {'name': 'second', 'types': []}], 'flags': [False, -2]})


    def test_quotes_only_protect_hashes_at_scalar_start(self):
        self.assertEqual(fde.load_yaml("a: it 'b # c'"), {'a': "it 'b"})
        self.assertEqual(fde.load_yaml('a: x "b # c"'), {'a': 'x "b'})
        self.assertEqual(fde.load_yaml('a: "b # c" # comment'), {'a': 'b # c'})
        self.assertEqual(fde.load_yaml("a: [it's plain, 'b # c', \"d # e\"]"),
                         {'a': ["it's plain", 'b # c', 'd # e']})
        with self.assertRaises(ValueError) as raised:
            fde.load_yaml('a: x "b: c"')
        self.assertEqual(str(raised.exception), 'YAML line 1: unsupported scalar or flow mapping')
        with self.assertRaises(ValueError) as raised:
            fde.load_yaml('a: "unterminated')
        self.assertEqual(str(raised.exception), 'YAML line 1: unterminated quote or multiline string')

    def test_initial_utf8_bom_is_stripped(self):
        self.assertEqual(fde.load_yaml('\ufeffa: value'), {'a': 'value'})

    def test_rejects_unsupported_yaml_with_line_numbers(self):
        cases = [
            ('name: ok\nvalue: &anchor text', 'YAML line 2: anchors and aliases are not supported'),
            ('name: ok\nvalue: *anchor', 'YAML line 2: anchors and aliases are not supported'),
            ('name: ok\n\tvalue: x', 'YAML line 2: tabs are not supported'),
            ('name: ok\nvalue: |\n  words', 'YAML line 2: multiline strings are not supported'),
            ('name: ok\nvalue: {a: b}', 'YAML line 2: unsupported YAML syntax'),
            ('name: ok\nname: duplicate', 'YAML line 2: duplicate key: name'),
            ('name: ok\nvalue: !!str 3', 'YAML line 2: unsupported YAML syntax'),
            ('name: ok\nvalue: 3.5', 'YAML line 2: unsupported scalar; quote this value as a string'),
            ('name: ok\nvalue: - item', 'YAML line 2: nested sequence markers are not supported'),
        ]
        for text, message in cases:
            with self.subTest(text=text):
                with self.assertRaises(ValueError) as raised:
                    fde.load_yaml(text)
                self.assertEqual(str(raised.exception), message)


class OntologyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fde.init_client(self.root, 'test', 'Test company')
        self.data = fde.cards(self.root)
        self.company = next(c for c in self.data if c['type'] == 'company')
        self.source = next(c for c in self.data if c['type'] == 'source')

    def test_building_can_be_derived_from_a_source(self):
        self.company['type'] = 'building'
        for relation in ('derived_from', 'pochodzi_z'):
            self.company['links'] = [{'relation': relation, 'target': self.source['id']}]
            self.assertEqual(fde.validate(self.root, self.data), [])
            expected = [] if relation == 'derived_from' else [
                'test:firma:glowna: WARNING legacy relation alias: building -> derived_from -> source (input: pochodzi_z)']
            self.assertEqual(fde.relation_warnings(self.data), expected)

    def test_unknown_relation_is_an_error(self):
        self.company['links'] = [{'relation': 'teleports', 'target': self.source['id']}]
        self.assertIn('test:firma:glowna: unknown ontology relation: teleports',
                      fde.validate(self.root, self.data))

    def test_disallowed_pair_is_an_error(self):
        self.company['links'] = [{'relation': 'opisuje', 'target': self.source['id']}]
        self.assertIn('test:firma:glowna: disallowed ontology relation pair: company -> describes -> source (input: opisuje)',
                      fde.validate(self.root, self.data))

    def test_english_and_legacy_aliases_are_equivalent(self):
        self.company['type'] = 'firma'
        self.source['type'] = 'źródło'
        self.company['links'] = [{'relation': 'pochodzi_z', 'target': self.source['id']}]
        self.assertEqual(fde.validate(self.root, self.data), [])
        self.company['type'] = 'company'
        self.source['type'] = 'source'
        self.company['links'][0]['relation'] = 'derived_from'
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_check_warns_on_legacy_types_without_migrating_cards(self):
        pairs = [('firma', 'company'), ('osoba', 'person'), ('proces', 'process'),
                 ('usługa', 'service'), ('metryka', 'metric'), ('źródło', 'source'),
                 ('rozwiązanie', 'solution'), ('projekt', 'project'),
                 ('system', 'system'), ('problem', 'problem')]
        source = {k: v for k, v in self.source.items() if not k.startswith('_')}
        source['type'] = 'source'
        fde.save_card(self.root / self.source['_path'], source, self.source['_body'])
        for old, english in pairs:
            for kind in dict.fromkeys((old, english)):
                with self.subTest(type=kind):
                    card = {k: v for k, v in self.company.items() if not k.startswith('_')}
                    card.update(type=kind, knowledge={})
                    if english == 'source':
                        card['local_ref'] = source['local_ref']
                    path = self.root / self.company['_path']
                    fde.save_card(path, card, self.company['_body'])
                    before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        code = fde.main(['--client', str(self.root), 'check'])
                    result = json.loads(output.getvalue())
                    self.assertEqual(code, 0, result)
                    self.assertEqual(result['errors'], [])
                    expected = [] if kind == english else [
                        f"test:firma:glowna: WARNING legacy type '{old}' -> use '{english}'"]
                    self.assertEqual([w for w in result['warnings'] if 'legacy type' in w], expected)
                    self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def taxonomy(self, before, after):
        text = synthetic.TAXONOMY
        (self.root / 'taxonomy.yaml').write_text(text.replace(before, after))
        return fde.validate(self.root, self.data)

    def test_taxonomy_rejects_undocumented_keys_at_every_level(self):
        for before, after, message in [
            ('language: pl', 'language: pl\nrogue: value', 'taxonomy: unknown key: rogue'),
            ('prefLabel: budynek', 'prefLabel: budynek\n    rogue: value', 'taxonomy sample-building: unknown key: rogue'),
            ('label: Inwestycja', 'label: Inwestycja\n        rogue: value', 'taxonomy sample-building system_terms: unknown key: rogue'),
            ('entry_id: inwestycja', 'entry_id: inwestycja\n      rogue: value', 'taxonomy sample-building source: unknown key: rogue'),
        ]:
            with self.subTest(message=message):
                self.assertIn(message, self.taxonomy(before, after))
        self.assertEqual(self.taxonomy('language: pl', 'language: pl'), [])


    def test_taxonomy_preserves_synthetic_fields_and_scope(self):
        text = synthetic.TAXONOMY.replace('    maps_to: building',
            '    maps_to: building\n    definition: Invented physical object\n    scope_note: Not a measured count')
        document = fde.load_yaml(text)
        term = document['terms'][0]
        self.assertEqual(term['prefLabel'], 'budynek')
        self.assertEqual(term['maps_to'], 'building')
        self.assertEqual(term['status'], 'draft')
        self.assertEqual(term['system_terms'], [{'system': 'Example CRM', 'label': 'Inwestycja'}])
        self.assertEqual(term['definition'], 'Invented physical object')
        self.assertEqual(term['scope_note'], 'Not a measured count')
        self.assertEqual(term['source']['selector'], 'summary')
        (self.root / 'taxonomy.yaml').write_text(text)
        self.assertEqual(fde.validate(self.root, self.data), [])

    def test_ontology_defines_field_types_and_preserves_relation_caveats(self):
        ontology = fde.load_ontology()
        concepts = {c['name']: c for c in ontology['concepts']}
        records = [ontology['card_fields']] + [c['fields'] for c in concepts.values()]
        records += [c['fields'] for c in ontology['embedded_records'].values()]
        for fields in records:
            for field in fields.values():
                self.assertIn(field['type'], ontology['field_types'])
                if 'unit_field' in field:
                    self.assertIn(field['unit_field'], fields)
        for concept in concepts.values():
            for relation in concept['relations']:
                self.assertTrue(relation.get('description'), (concept['name'], relation['name']))
        def description(concept, name):
            return next(r['description'] for r in concepts[concept]['relations'] if r['name'] == name)
        self.assertIn('does not imply consent or result', description('project', 'investigates'))
        self.assertIn('Proposed', description('solution', 'addresses'))
        self.assertIn('source card may also refer to another source', description('source', 'derived_from'))

    def test_optional_taxonomy_fields_have_specific_diagnostics(self):
        for before, after, message in [
            # The taxonomy now names client_repo directly; term paths include steering-center.
            ('source_root: "client_repo"', 'source_root: []', 'taxonomy: source_root must be a nonempty string'),
            ('    maps_to: building', '    maps_to: building\n    scope_note: []', 'taxonomy sample-building: scope_note must be a nonempty string'),
            ('    maps_to: building', '    maps_to: building\n    definition: null', 'taxonomy sample-building: definition must be a nonempty string'),
            ('      revision: origin/main', '      revision: []', 'taxonomy sample-building: source revision must be a nonempty string'),
            ('      selector: summary', '      selector: null', 'taxonomy sample-building: source selector must be a nonempty string'),
        ]:
            with self.subTest(message=message):
                self.assertIn(message, self.taxonomy(before, after))

    def test_bad_taxonomy_concept_is_an_error(self):
        self.assertIn('taxonomy sample-building: unknown ontology concept: missing',
                      self.taxonomy('maps_to: building', 'maps_to: missing'))

    def test_missing_broader_term_is_an_error(self):
        self.assertIn('taxonomy sample-building: broader references missing term: nowhere',
                      self.taxonomy('broader: []', 'broader: [nowhere]'))

    def test_missing_narrower_term_is_an_error(self):
        self.assertIn('taxonomy sample-building: narrower references missing term: nowhere',
                      self.taxonomy('narrower: []', 'narrower: [nowhere]'))

    def test_taxonomy_status_is_checked(self):
        self.assertIn('taxonomy sample-building: invalid status: accepted',
                      self.taxonomy('status: draft', 'status: accepted'))

    def test_valid_taxonomy(self):
        self.assertEqual(self.taxonomy('status: draft', 'status: draft'), [])

    def test_ontology_command_does_not_require_client(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = fde.main(['--client', str(self.root / 'missing'), 'ontology'])
        self.assertEqual(code, 0)
        document = json.loads(output.getvalue())
        self.assertIn('company', [c['name'] for c in document['concepts']])
        self.assertIn('describes', document['relations'])
        self.assertNotIn('tests_solution', document['relations'])
        self.assertIn('tests_solution', [r['name'] for r in document['legacy_compatibility']['relations']])
        self.assertEqual(document['ossie']['status'], 'draft_mapping_not_schema_validated')

    def test_unknown_type_is_an_error(self):
        self.company['type'] = 'alien'
        self.assertIn('test:firma:glowna: unknown ontology type: alien',
                      fde.validate(self.root, self.data))


if __name__ == '__main__':
    unittest.main()
