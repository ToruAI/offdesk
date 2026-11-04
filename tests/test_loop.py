"""Sprawdzian istniejącego silnika na jawnej fikcji, bez kodu klienta."""
import copy
import hashlib
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fde
import synthetic


class LoopTests(unittest.TestCase):
    def test_init_uses_english_types_without_warnings_and_keeps_ids(self):
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fde.init_client(root, 'test', 'Synthetic')
            self.assertEqual({c['id']: c['type'] for c in fde.cards(root)}, {
                'test:zrodlo:start': 'source', 'test:firma:glowna': 'company'})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(fde.main(['--client', str(root), 'check']), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result['errors'], [])
            self.assertEqual(result['warnings'], [])

    def test_synthetic_money_warnings_name_exact_problem_set(self):
        data = fde.cards(synthetic.model(self))
        money_warnings = [w for w in fde.field_diagnostics(data)[1] if 'money value remains unknown' in w]
        self.assertCountEqual(money_warnings, [
            f'sample:problem:{key}: WARNING missing value.annual_value_lost; money value remains unknown'
            for key in ('delay', 'rework')])

    def test_empty_company_keeps_goal_question_after_basic_answer(self):
        data = [{'id': 'test:firma:start', 'type': 'firma', 'title': 'SYMULACJA',
                 'knowledge': {'business_model': 'SYMULACJA: usługi',
                               'scope': 'SYMULACJA: jeden proces'}}]
        ask = fde.questions(data)
        self.assertNotIn('F-01', {q['rule'] for q in ask})
        self.assertIn('F-02', {q['rule'] for q in ask})
        data[0]['knowledge']['business_goal'] = 'SYMULACJA: cel deklarowany'
        self.assertEqual(fde.questions(data), [])

    def test_metric_emits_explicit_open_question_without_fake_problem(self):
        data = fde.cards(synthetic.model(self))
        metric = next(c for c in data if c['type'] == 'metric')
        ask = [q for q in fde.questions(data) if q['card'] == metric['id']]
        self.assertEqual(len(ask), 1)
        self.assertEqual(ask[0]['rule'], 'M-01')
        self.assertEqual(ask[0]['question'], metric['knowledge']['next_question'])
        self.assertEqual(ask[0]['missing'], [])
        self.assertEqual(ask[0]['question_field'], 'next_question')
        for empty in (None, '', '   ', False):
            metric['knowledge']['next_question'] = empty
            self.assertEqual([q for q in fde.questions(data) if q['card'] == metric['id']], [])

    def test_populated_and_empty_entry_eight_stages_in_isolated_copies(self):
        import contextlib
        import io
        import tempfile
        actuals = [synthetic.model(self), synthetic.model(self, populated=False)]
        snapshot = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                    for root in actuals for p in root.rglob('*') if p.is_file()}
        folders = {'źródło': 'sources', 'firma': 'company', 'proces': 'company', 'usługa': 'company',
                   'metryka': 'company', 'problem': 'problems', 'rozwiązanie': 'solutions', 'projekt': 'projects',
                   'source': 'sources', 'company': 'company', 'person': 'company', 'system': 'company',
                   'metric': 'company', 'solution': 'solutions',
                   # Exercise canonical process/service cards as well as aliases.
                   'process': 'company', 'service': 'company'}
        for actual in actuals:
            with self.subTest(case=str(actual)), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for folder in fde.FOLDERS:
                    (root / folder).mkdir()
                # Copied cards retain named roots, so copy their declaration too.
                if (actual / 'roots.yaml').exists():
                    (root / 'roots.yaml').write_bytes((actual / 'roots.yaml').read_bytes())
                data = copy.deepcopy(fde.cards(actual))
                company = next(c for c in data if c['type'] in ('firma', 'company'))
                prefix = company['id'].split(':')[0]
                answer_id = f'{prefix}:zrodlo:symulacja'
                stages_seen = []
                def card(kind, key, **extra):
                    c = {'id': f'{prefix}:{key}:symulacja', 'type': kind,
                         'title': f'SYMULACJA: {kind}', 'summary': 'SYMULACJA, nie odpowiedź klienta.',
                         'state': 'otwarte', 'sources': [answer_id], 'links': [], 'claims': []}
                    c.update(extra)
                    data.append(c)
                    return c
                def stage(name):
                    for c in data:
                        meta = {k: v for k, v in c.items() if not k.startswith('_')}
                        fde.save_card(root / folders[c['type']] / (c['id'].replace(':', '-') + '.md'),
                                      meta, 'SYMULACJA: tylko sprawdzian struktury. Notatka symulacji.')
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        code = fde.main(['--client', str(root), 'check'])
                    result = json.loads(output.getvalue())
                    self.assertEqual(code, 0)
                    self.assertEqual(result['errors'], [])
                    expected_warnings = []
                    if any(c['type'] == 'metric' for c in data):
                        expected_warnings.extend([
                            f'sample:problem:{key}: WARNING missing value.annual_value_lost; money value remains unknown'
                            for key in ('delay', 'rework')])
                    if name in ('rozmowa', 'korekta modelu', 'diagnoza', 'próba', 'odbiór mechaniki, nie biznesowy'):
                        expected_warnings.append(f"{prefix}:zrodlo:symulacja: WARNING legacy type 'źródło' -> use 'source'")
                    if name in ('korekta modelu', 'diagnoza', 'próba', 'odbiór mechaniki, nie biznesowy'):
                        expected_warnings.extend([
                            f"{prefix}:proces:symulacja: WARNING legacy type 'proces' -> use 'process'",
                            f"{prefix}:usluga:symulacja: WARNING legacy type 'usługa' -> use 'service'",
                            f'{prefix}:proces:symulacja: WARNING legacy relation alias: process -> uses -> service (input: korzysta_z)',
                            f'{prefix}:usluga:symulacja: WARNING legacy relation alias: service -> concerns_company -> company (input: dotyczy_firmy)'])
                    if name in ('diagnoza', 'próba', 'odbiór mechaniki, nie biznesowy'):
                        expected_warnings.append(f'{prefix}:problem:symulacja: WARNING legacy relation alias: problem -> concerns -> process (input: dotyczy)')
                        expected_warnings.append(f'{prefix}:problem:symulacja: WARNING missing value.annual_value_lost; money value remains unknown')
                    if name in ('próba', 'odbiór mechaniki, nie biznesowy'):
                        expected_warnings.extend([
                            f"{prefix}:rozwiazanie:symulacja: WARNING legacy type 'rozwiązanie' -> use 'solution'",
                            f"{prefix}:projekt:symulacja: WARNING legacy type 'projekt' -> use 'project'",
                            f'{prefix}:rozwiazanie:symulacja: WARNING legacy relation alias: solution -> addresses -> problem (input: odpowiada_na)',
                            f'{prefix}:projekt:symulacja: WARNING legacy relation alias: project -> considers -> solution (input: rozważa)'])
                        expected_warnings.append(f'{prefix}:projekt:symulacja: WARNING unknown domain field knowledge.acceptance')
                    self.assertCountEqual(result['warnings'], expected_warnings)
                    rendered = fde.render(root, root / 'view.html')
                    text = (root / 'view.html').read_text()
                    self.assertEqual(rendered['cards'], len(data))
                    for c in data:
                        self.assertIn('id="' + c['id'] + '"', text)
                    stages_seen.append(name)
                    return {q['rule'] for q in fde.questions(data)}
                stage('materiał')
                stage('model firmy')
                initial = stage('braki i pytania')
                self.assertIn('F-02', initial)
                if any(c['type'] == 'metric' for c in data):
                    self.assertNotIn('F-01', initial)
                    self.assertIn('M-01', initial)
                else:
                    self.assertIn('F-01', initial)
                # Notatka lokalna wystarcza: brak zewnętrznego dokumentu i nagrania.
                card('źródło', 'zrodlo', sources=[], local_ref={
                    'path': f'sources/{prefix}-zrodlo-symulacja.md', 'selector': 'Notatka symulacji'})
                stage('rozmowa')
                company['knowledge'].update(business_model='SYMULACJA: firma usługowa',
                                            scope='SYMULACJA: obsługa jednego zgłoszenia',
                                            business_goal='SYMULACJA: mniej poprawek')
                company['sources'].append(answer_id)
                claim = {'id': f'{prefix}:twierdzenie:symulacja', 'text': 'SYMULACJA: ręczne przekazanie zgłoszenia.',
                         'kind': 'SYMULACJA: wypowiedź', 'scope': 'Fikcyjny przykład, nie pomiar firmy',
                         'sources': [answer_id], 'limitations': 'Brak pomiaru, akceptacji i wyniku biznesowego.'}
                service = card('usługa', 'usluga', links=[{'relation': 'dotyczy_firmy', 'target': company['id']}])
                process = card('proces', 'proces', claims=[claim],
                               links=[{'relation': 'korzysta_z', 'target': service['id']}])
                corrected = stage('korekta modelu')
                self.assertFalse({'F-01', 'F-02'} & corrected)
                old = copy.deepcopy(claim)
                claim['text'] = 'SYMULACJA: deklaracja poprawek tylko w jednym kroku procesu.'
                self.assertNotEqual(fde.fingerprint(old), fde.fingerprint(claim))
                problem = card('problem', 'problem', links=[{'relation': 'dotyczy', 'target': process['id']}],
                               knowledge={'impact': 'SYMULACJA: powtórna praca, skala nieznana'})
                diagnosis = stage('diagnoza')
                self.assertTrue({'P-03', 'P-04', 'P-05', 'P-07', 'P-08', 'P-09', 'P-10'} <= diagnosis)
                self.assertNotIn('P-02', diagnosis)
                self.assertNotIn('P-06', diagnosis)
                solution = card('rozwiązanie', 'rozwiazanie', state='propozycja',
                                links=[{'relation': 'odpowiada_na', 'target': problem['id']}])
                card('projekt', 'projekt', state='propozycja', links=[{'relation': 'rozważa', 'target': solution['id']}],
                     knowledge={'acceptance': 'SYMULACJA: odtworzyć jeden przepływ; kryteria biznesowe nieuzgodnione'})
                self.assertTrue({'R-01', 'R-02', 'J-01'} <= stage('próba'))
                self.assertTrue({'R-02', 'J-01'} <= stage('odbiór mechaniki, nie biznesowy'))
                self.assertEqual(len(stages_seen), 8)
                self.assertFalse(any(c['state'] == 'potwierdzone u źródła' for c in data))
        self.assertEqual(snapshot, {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                                    for root in actuals for p in root.rglob('*') if p.is_file()})

    def test_isolated_answer_correction_and_acceptance_gate(self):
        output = synthetic.model(self, populated=False)
        actual = synthetic.model(self)
        protected = [actual, output]
        snapshot = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                    for root in protected for p in root.rglob('*') if p.is_file()}
        import shutil
        import tempfile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        output = Path(temp.name) / 'measurement-correction'
        output.mkdir()
        (output / 'PRZEBIEG.md').write_text('# Invented scenario\n1. Materiał wejściowy\n4. Nowa odpowiedź testowa')
        source = 'symulacja:zrodlo:notatka'
        answer = 'symulacja:zrodlo:odpowiedz'
        company = 'symulacja:firma:glowna'
        problem = 'symulacja:problem:raporty'
        solution = 'symulacja:rozwiazanie:uzgodnienie'
        project = 'symulacja:projekt:proba'
        old = {
            'id': 'symulacja:twierdzenie:przyczyna',
            'text': 'Hipoteza testowa: raporty mają wspólną populację, a rozjazd może wynikać z brakujących przypisań.',
            'kind': 'SYMULACJA: hipoteza',
            'scope': 'Wymyślony scenariusz przed odpowiedzią',
            'sources': [source],
            'limitations': 'Nie wykazano rozjazdu ani wspólnej populacji. To nie dane klienta.'}
        before = [
            {'id': source, 'type': 'źródło', 'title': 'SYMULACJA: notatka wejściowa',
             'sources': [], 'local_ref': {'path': '../PRZEBIEG.md', 'selector': '1. Materiał wejściowy'}},
            {'id': company, 'type': 'firma', 'title': 'SYMULACJA: firma testowa',
             'knowledge': {'business_model': None, 'scope': 'Test uzgadniania raportów'}},
            {'id': problem, 'type': 'problem', 'title': 'SYMULACJA: nieporównane raporty',
             'claims': [old], 'links': [{'relation': 'dotyczy', 'target': company}],
             'knowledge': {'impact': None, 'impact_verified': None}}]
        for card in before:
            card.setdefault('sources', [source])
            card.setdefault('links', [])
            card.setdefault('claims', [])
            card.setdefault('state', 'hipoteza' if card['type'] == 'problem' else 'otwarte')
            card['summary'] = 'SYMULACJA. Wymyślony materiał, nie ustalenie o kliencie.'
        after = copy.deepcopy(before)
        new = copy.deepcopy(old)
        new.update({
            'text': 'Nie ustalono wspólnej populacji. Według odpowiedzi testowej badana ścieżka nadaje przypisanie nowym rekordom, ale pomija konflikt; stare rekordy i inne ścieżki pozostają nieznane.',
            'kind': 'SYMULACJA: korekta hipotezy po deklaracji',
            'scope': 'Wymyślony scenariusz po odpowiedzi', 'sources': [source, answer]})
        after[2]['claims'] = [new]
        after[2]['sources'] = [source, answer]
        after[2]['knowledge']['impact'] = 'SYMULACJA: ręczne uzgadnianie zabiera czas; skala niezmierzona.'
        after.extend([
            {'id': answer, 'type': 'źródło', 'title': 'SYMULACJA: nowa odpowiedź',
             'sources': [], 'local_ref': {'path': '../PRZEBIEG.md', 'selector': '4. Nowa odpowiedź testowa'}},
            {'id': solution, 'type': 'rozwiązanie', 'title': 'SYMULACJA: uzgodnić definicje przed naprawą',
             'links': [{'relation': 'odpowiada-na', 'target': problem}],
             'knowledge': {'baseline': None, 'threshold': None, 'measurement_window': None,
                           'consent': None, 'rollback': 'Bez wdrożeń; przerwij przy braku zgody.'}},
            {'id': project, 'type': 'projekt', 'title': 'SYMULACJA: propozycja porównania',
             'links': [{'relation': 'sprawdza', 'target': solution}],
             'knowledge': {'approved_scope': None, 'acceptance_owner': None,
                           'acceptance': 'Wyjaśnić każdą różnicę definicją lub wskazanym błędem; oszczędność do uzgodnienia.'}}])
        for card in after:
            card.setdefault('sources', [answer])
            card.setdefault('links', [])
            card.setdefault('claims', [])
            card.setdefault('state', 'propozycja' if card['type'] in ('projekt', 'rozwiązanie') else 'otwarte')
            card.setdefault('summary', 'SYMULACJA. Wymyślony materiał, nie ustalenie o kliencie.')
        groups = {'źródło': 'sources', 'firma': 'company', 'problem': 'problems',
                  'rozwiązanie': 'solutions', 'projekt': 'projects'}
        results: dict = {'path_root': 'fde-framework'}
        question_sets = {}
        for phase, model in [('before', before), ('after', after)]:
            folder = output / phase
            for name in fde.FOLDERS:
                (folder / name).mkdir(parents=True, exist_ok=True)
            for card in model:
                fde.save_card(folder / groups[card['type']] / (card['id'].split(':')[-1] + '.md'),
                              card, 'SYMULACJA. Etapy i zastrzeżenia: ../PRZEBIEG.md. Brak zgody na rzeczywistą próbę.')
            (folder / 'CARD.md').write_text('# SYMULACJA\n\nWymyślona firma testowa. Przebieg: ../PRZEBIEG.md\n', encoding='utf-8')
            (folder / 'sources' / 'verdicts.json').write_text('{}\n', encoding='utf-8')
            data = fde.cards(folder)
            self.assertEqual(fde.validate(folder, data), [])
            self.assertEqual(len(data), len(model))
            questions = fde.questions(data)
            question_sets[phase] = {(q['card'], q['rule']) for q in questions}
            build = fde.render(folder, folder / 'view.html')
            build['output'] = Path(build['output']).relative_to(output).as_posix()
            text = (folder / 'view.html').read_text(encoding='utf-8')
            for card in data:
                self.assertIn('SYMULACJA', card['title'])
                self.assertIn('id="' + card['id'] + '"', text)
                self.assertNotEqual(card['state'], 'potwierdzone u źródła')
            self.assertNotIn('Invented Workshop', text)
            self.assertIn('Unconfirmed in this draft.', text)
            results[phase] = {'build': build, 'questions': questions}
        self.assertIn((problem, 'P-01'), question_sets['before'])
        self.assertNotIn((problem, 'P-01'), question_sets['after'])
        self.assertNotIn((problem, 'P-02'), question_sets['after'])
        self.assertIn((problem, 'P-10'), question_sets['after'])
        self.assertIn((project, 'J-01'), question_sets['after'])
        self.assertIn((project, 'R-02'), question_sets['after'])
        self.assertNotIn((solution, 'R-02'), question_sets['after'])
        self.assertNotEqual(fde.fingerprint(old), fde.fingerprint(new))
        # Kontrolowany zegar i fikcyjny werdykt tylko do kontroli mechaniki.
        record = {'verdict': 'potwierdzone u źródła', 'fingerprint': fde.fingerprint(old),
                  'author': 'synthetic-author', 'verifier': 'synthetic-verifier', 'skeptic': 'synthetic-skeptic',
                  'source_locator': 'synthetic', 'query': 'synthetic', 'evidence': 'synthetic',
                  'checked_at': '2026-11-01T00:00:00+00:00', 'valid_until': '2026-11-02T00:00:00+00:00'}
        now = datetime(2026, 11, 1, 6, tzinfo=timezone.utc)
        self.assertTrue(fde.confirmed(old, {old['id']: record}, now=now))
        self.assertFalse(fde.confirmed(new, {old['id']: record}, now=now))
        results.update({'synthetic': True, 'business_acceptance': 'otwarte: brak zgody i pomiaru',
                        'mechanical_acceptance': 'passed', 'actual_model_unchanged': True,
                        'old_fingerprint': fde.fingerprint(old), 'new_fingerprint': fde.fingerprint(new),
                        'checked_at': datetime.now(timezone.utc).isoformat()})
        (output / 'result.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        final_snapshot = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                          for root in protected for p in root.rglob('*') if p.is_file()}
        self.assertEqual(snapshot, final_snapshot)


    def test_simulation_result_alias_and_conflict_in_scenario_directory(self):
        import contextlib
        import io
        import re
        import tempfile
        import warnings
        with tempfile.TemporaryDirectory() as directory:
            scenario = Path(directory)
            (scenario / 'PRZEBIEG.md').write_text('# Synthetic scenario\n')
            (scenario / 'wynik.json').write_text('{}\n')
            notice = 'Legacy file "wynik.json"; use "result.json" instead.'
            conflict = 'Conflicting files: "result.json" and legacy "wynik.json" both exist.'
            for name in ('before', 'after', 'model'):
                root = scenario / name
                fde.init_client(root, 'test', 'Synthetic')
                with self.subTest(model=name):
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter('always')
                        fde.cards(root)
                    self.assertIn(notice, [str(w.message) for w in caught])
                    self.assertIn(notice, fde.path_diagnostics(root)[1])
                    with warnings.catch_warnings(record=True), contextlib.redirect_stdout(io.StringIO()) as output:
                        warnings.simplefilter('always')
                        self.assertEqual(fde.main(['--client', str(root), 'check']), 0)
                    self.assertIn(notice, json.loads(output.getvalue())['warnings'])
                    (scenario / 'result.json').write_text('{}\n')
                    self.assertIn(conflict, fde.validate(root, []))
                    with self.assertRaisesRegex(ValueError, '^' + re.escape(conflict) + '$'):
                        fde.cards(root)
                    output = io.StringIO()
                    with contextlib.redirect_stderr(output):
                        self.assertEqual(fde.main(['--client', str(root), 'check']), 1)
                    self.assertIn(conflict, output.getvalue())
                    (scenario / 'result.json').unlink()
            # A regular client must not inherit a sibling scenario's diagnostics.
            regular = scenario / 'regular-client'
            fde.init_client(regular, 'test', 'Synthetic')
            (scenario / 'result.json').write_text('{}\n')
            self.assertEqual(fde.path_diagnostics(regular), ([], []))
            (scenario / 'PRZEBIEG.md').unlink()
            for name in ('before', 'after', 'model'):
                self.assertEqual(fde.path_diagnostics(scenario / name), ([], []))


if __name__ == '__main__':
    unittest.main()
