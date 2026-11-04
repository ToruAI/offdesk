"""Invented fixtures, generated in temporary directories, never client copies."""
import tempfile
from pathlib import Path
import fde

TAXONOMY = '''concept_scheme: synthetic
language: pl
source_root: "client_repo"
terms:
  - id: sample-building
    prefLabel: budynek
    altLabel: [obiekt]
    broader: []
    narrower: []
    maps_to: building
    status: draft
    system_terms:
      - system: Example CRM
        label: Inwestycja
    source:
      path: dictionary.ts
      entry_id: inwestycja
      revision: origin/main
      selector: summary
'''

def model(test, populated=True):
    temp = tempfile.TemporaryDirectory()
    test.addCleanup(temp.cleanup)
    root = Path(temp.name) / 'model'
    fde.init_client(root, 'sample', 'Invented Workshop')
    if populated:
        company = fde.load_card(root / 'company/company.md')
        company.pop('_body')
        company['knowledge'].update(business_model='Invented workshop services', scope='One fictional order flow')
        fde.save_card(root / 'company/company.md', company, 'Synthetic populated starting point.')
        add(root, 'service', 'repair', links=[{'relation': 'concerns_company', 'target': 'sample:firma:glowna'}])
        add(root, 'person', 'steward', links=[{'relation': 'has_role_in', 'target': 'sample:firma:glowna'}])
        add(root, 'process', 'intake', links=[{'relation': 'uses', 'target': 'sample:service:repair'}])
        for key in ('delay', 'rework'):
            add(root, 'problem', key, knowledge={'impact': 'Fictional repeated work', 'value': {'annual_value_lost': None}},
                claims=[{'id': f'sample:claim:{key}', 'text': 'Invented observation, not measured.',
                         'kind': 'synthetic', 'scope': 'Test only', 'sources': ['sample:zrodlo:start'],
                         'limitations': 'No business result or acceptance.'}])
        add(root, 'system', 'tool')
        add(root, 'solution', 'option', knowledge={'system': 'sample:system:tool'},
            links=[{'relation': 'addresses', 'target': 'sample:problem:delay'}])
        dictionary = root.parent / 'dictionary.ts'
        dictionary.write_text("export const ENTRIES: Entry[] = [{id: 'counter', section: 'measures', term: 'Synthetic counter', summary: 'Invented event count', status: 'open'}];")
        fde.import_concepts(dictionary, root, write=True)
        metric = next(c for c in fde.cards(root) if c['type'] == 'metric')
        concept = metric.pop('concept')
        concept['concept_id'] = metric.pop('concept_id')
        concept['source'] = metric.pop('source')
        metric['semantic_mapping'] = concept
        metric.setdefault('knowledge', {})['next_question'] = 'Which synthetic events should count?'
        fde.save_card(root / metric.pop('_path'), metric, metric.pop('_body'))
    return root

def add(root, kind, key, **extra):
    folder = {'problem':'problems', 'source':'sources', 'solution':'solutions', 'project':'projects'}.get(kind, 'company')
    card = {'id': f'sample:{kind}:{key}', 'type': kind, 'title': f'Invented {key}',
            'summary': 'Entirely synthetic test data.', 'state': 'otwarte',
            'sources': ['sample:zrodlo:start'], 'links': [], 'claims': []}
    card.update(extra)
    fde.save_card(root / folder / (key + '.md'), card, 'Invented fixture, not a client observation.')
    return card
