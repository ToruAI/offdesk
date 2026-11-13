"""Run the model's CLI contract check: python3 tools/test_model.py."""
import copy
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import workspace


RENDER = Path(__file__).with_name('render.py')


def record(client, node_id, metadata, body=''):
    path = client / f'{node_id}.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('---\n' + json.dumps(metadata) + '\n---\n' + body, encoding='utf-8')


def run(client, *args, status=0):
    result = subprocess.run([sys.executable, '-B', str(RENDER), str(client), *args],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == status, (args, result.stdout, result.stderr)
    return result.stdout


def stage(client):
    return json.loads(run(client, '--stage').splitlines()[0])


def graph(client, mode):
    path = client / f'{mode}.html'
    run(client, '--mode', mode, '--out', str(path))
    html = path.read_text(encoding='utf-8')
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)[1])
    return {n['id']: n for n in data['nodes']}, data['edges'], html


def check():
    with tempfile.TemporaryDirectory() as directory:
        client = Path(directory)
        (client / 'fde.json').write_text('{"language": "en"}', encoding='utf-8')
        assert stage(client)['stage'] == 'start'
        assert json.loads(run(client, '--json')) == []

        source_id = 'evidence/interviews/2026-11-10-visit'
        quote = 'We return twelve times each year.'
        source = {'type': 'source', 'title': 'Visit', 'kind': 'interview', 'date': '2026-11-10'}
        record(client, source_id, source, quote)
        evidence = [{'source': source_id, 'quote': quote}]
        common = {'review': 'approved', 'sources': evidence}
        company_id = 'model/company/client'
        process_id = 'model/processes/installation'
        problem_id = 'model/problems/returns'
        record(client, company_id, {**common, 'type': 'company', 'title': 'Client'})
        record(client, process_id, {**common, 'type': 'process', 'title': 'Installation',
                                   'links': [{'rel': 'uses', 'to': 'systems/schedule.md'}]})
        record(client, 'model/systems/schedule', {**common, 'type': 'system', 'title': 'Schedule',
                                                 'access': 'CSV export'})
        record(client, 'model/people/owner', {**common, 'type': 'person', 'title': 'Owner',
                                             'influence': 'decider', 'links': [
                                                 {'rel': 'owns', 'to': problem_id},
                                                 {'rel': 'decides_on', 'to': problem_id}]})
        number = {'low': 12, 'high': 12, 'unit': 'per year', 'basis': 'stated',
                  'verdict': 'unverified', 'evidence': evidence}
        problem = {**common, 'type': 'problem', 'title': 'Returns', 'review': 'proposed',
                   'kind': 'persistent', 'links': [{'rel': 'affects', 'to': process_id}],
                   'value': {'baseline': 'No repeat visits', 'unit_of_occurrence': 'One return visit',
                             'frequency': number, 'cost_per_occurrence': {**number, 'unit': 'PLN'},
                             'annual_loss': {**number, 'low': 987654, 'high': 987654, 'unit': 'PLN/year'}}}
        record(client, problem_id, problem)
        run(client, '--check')
        exported = {n['id']: n for n in json.loads(run(client, '--json'))}
        assert exported[problem_id]['value'] == problem['value']
        assert exported[source_id]['_body'] == quote
        work, edges, _ = graph(client, 'work')
        public, _, _ = graph(client, 'client')
        assert problem_id in work and problem_id not in public
        assert {'s': problem_id, 'r': 'source', 't': source_id} in edges
        assert {'s': process_id, 'r': 'uses', 't': 'model/systems/schedule'} in edges
        assert stage(client)['stage'] == 'questions'

        problem['review'] = 'approved'
        record(client, problem_id, problem)
        public, _, html = graph(client, 'client')
        assert problem_id in public and '987 654' not in html
        problem['value']['annual_loss']['verdict'] = 'confirmed'
        record(client, problem_id, problem)
        assert '987 654' in graph(client, 'client')[2]
        problem['value']['cost_per_occurrence']['verdict'] = 'confirmed'
        record(client, problem_id, problem)
        assert stage(client)['poc_ready'] == ['Returns']
        assert stage(client)['stage'] == 'poc'

        questions = client / 'questions'
        questions.mkdir()
        (questions / '2026-11-17-owner.md').write_text('Questions', encoding='utf-8')
        assert stage(client)['stage'] == 'before-visit'
        raw = client / 'raw'
        raw.mkdir()
        (raw / '2026-11-18-0900.webm').touch()
        assert stage(client)['stage'] == 'after-visit'
        record(client, 'evidence/interviews/2026-11-18-visit', {**source, 'date': '2026-11-18'}, quote)
        assert stage(client)['stage'] == 'poc'

        for change in ('quote', 'source', 'target', 'relation', 'range', 'boolean', 'estimate'):
            invalid = copy.deepcopy(problem)
            if change == 'quote':
                invalid['sources'][0]['quote'] = 'An invented statement never spoken.'
            elif change == 'source':
                invalid['sources'][0]['source'] = 'evidence/interviews/missing'
            elif change == 'target':
                invalid['links'][0]['to'] = 'model/processes/missing'
            elif change == 'relation':
                invalid['links'][0]['rel'] = 'invented'
            elif change == 'range':
                invalid['value']['annual_loss']['high'] = 0
            elif change == 'boolean':
                invalid['value']['annual_loss']['low'] = True
            else:
                invalid['value']['annual_loss']['basis'] = 'estimate'
            record(client, problem_id, invalid)
            run(client, '--check', status=1)
        record(client, problem_id, problem)

        request = client / 'requests' / 'analysis.md'
        request.parent.mkdir()
        request.write_text('Verified against the export.', encoding='utf-8')
        problem['sources'] = [{'source': 'requests/analysis', 'quote': 'Verified against the export.'}]
        record(client, problem_id, problem)
        run(client, '--check')
        (client / 'model' / 'broken.md').write_text('---\n{invalid JSON}\n---', encoding='utf-8')
        run(client, '--check', status=1)
        assert problem_id in {n['id'] for n in json.loads(run(client, '--json'))}

        revision = workspace.revision(client)
        (raw / 'unprocessed.txt').write_text('Raw data is not model evidence.', encoding='utf-8')
        assert workspace.revision(client) == revision
        note_id = 'evidence/notes/refresh'
        record(client, note_id, {'type': 'source', 'title': 'Note'}, 'A new observation.')
        added = workspace.revision(client)
        assert added != revision
        record(client, note_id, {'type': 'source', 'title': 'Note'}, 'A corrected, longer observation.')
        assert workspace.revision(client) != added
        (client / f'{note_id}.md').unlink()
        assert workspace.revision(client) == revision
    print('Model CLI contract passed: evidence, links, values, visibility, and workflow stages.')


if __name__ == '__main__':
    check()
