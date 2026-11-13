"""Check the pure model rules on plain records: python3 tools/test_model_rules.py."""
import copy

if __package__:
    from . import model
else:
    import model


SOURCE_ID = 'evidence/interviews/2026-11-10-visit'
QUOTE = 'We return twelve times each year.'
PROBLEM_ID = 'model/problems/returns'
PROCESS_ID = 'model/processes/installation'


def records():
    """A client whose only problem meets guidelines/poc.md."""
    evidence = [{'source': SOURCE_ID, 'quote': QUOTE}]
    common = {'review': 'approved', 'sources': evidence}
    number = {'low': 12, 'high': 12, 'unit': 'per year', 'basis': 'stated', 'verdict': 'confirmed', 'evidence': evidence}
    return {
        SOURCE_ID: {'type': 'source', 'title': 'Visit with Secret Title Words', 'kind': 'interview',
                    'date': '2026-11-10', '_body': QUOTE},
        'model/company/client': {**common, 'type': 'company', 'title': 'Client'},
        PROCESS_ID: {**common, 'type': 'process', 'title': 'Installation',
                     'links': [{'rel': 'uses', 'to': 'systems/schedule.md'}]},
        'model/systems/schedule': {**common, 'type': 'system', 'title': 'Schedule', 'access': 'CSV export'},
        'model/people/owner': {**common, 'type': 'person', 'title': 'Owner', 'influence': 'decider',
                               'links': [{'rel': 'owns', 'to': PROBLEM_ID}, {'rel': 'decides_on', 'to': PROBLEM_ID}]},
        PROBLEM_ID: {**common, 'type': 'problem', 'title': 'Returns', 'kind': 'persistent',
                     'links': [{'rel': 'affects', 'to': PROCESS_ID}],
                     'value': {'baseline': 'No repeat visits', 'unit_of_occurrence': 'One return visit',
                               'frequency': number, 'cost_per_occurrence': {**number, 'unit': 'PLN'},
                               'annual_loss': {**number, 'low': 1000, 'high': 2000, 'unit': 'PLN/year'}}},
    }


def errors(nodes, **kwargs):
    return model.validate(nodes, **kwargs)[0]


def check_validation():
    nodes = records()
    assert errors(nodes) == []
    _, _, edges = model.validate(nodes)
    assert (PROCESS_ID, 'uses', 'model/systems/schedule') in edges

    # Quotes are checked against the source body only, not its metadata.
    for quote in ('An invented statement never spoken.', 'Secret Title Words'):
        bogus = copy.deepcopy(nodes)
        bogus[PROBLEM_ID]['sources'][0]['quote'] = quote
        assert any('quote not found' in e for e in errors(bogus)), quote

    # Request files count as sources when storage reports them, with or without .md.
    requested = copy.deepcopy(nodes)
    requested[PROBLEM_ID]['sources'] = [{'source': 'requests/analysis', 'quote': 'Verified against the export.'}]
    assert errors(requested, requests={'requests/analysis.md'}) == []
    requested[PROBLEM_ID]['sources'][0]['source'] = 'requests/analysis.md'
    assert errors(requested, requests=['requests/analysis']) == []
    assert errors(requested) == [f"{PROBLEM_ID}: source 'requests/analysis.md' does not exist"]

    estimate = copy.deepcopy(nodes)
    estimate[PROBLEM_ID]['value']['annual_loss']['basis'] = 'estimate'
    assert errors(estimate) == [f'{PROBLEM_ID}: value.annual_loss is an agent estimate and cannot be confirmed']

    evidence_link = copy.deepcopy(nodes)
    evidence_link[PROCESS_ID]['links'][0]['rel'] = 'sourced_from'
    assert any("unknown relation 'sourced_from'" in e for e in errors(evidence_link))


def stage(nodes, **kwargs):
    _, _, edges = model.validate(nodes)
    return model.stage(nodes, edges, lang='en', **kwargs)


def check_stage():
    nodes = records()
    live = ('2026-11-18', 'raw/live/2026-11-18-0900.jsonl')
    questions = [('2026-11-17', 'questions/2026-11-17-owner.md')]

    # Precedence: start > after-visit > before-visit > poc.
    no_company = {k: v for k, v in nodes.items() if v['type'] != 'company'}
    assert stage(no_company, recordings=[live], questions=questions)['stage'] == 'start'
    after = stage(nodes, recordings=[live], questions=questions, load_errors=['model/broken.md: bad'])
    assert after['stage'] == 'after-visit' and after['visit'] == 2 and after['model_errors'] == 1
    assert after['recordings_without_transcript'] == [live[1]] and live[1] in after['sentence']
    assert stage(nodes, questions=questions)['stage'] == 'before-visit'
    assert stage(nodes)['stage'] == 'poc'

    # A dated transcript closes both the recording and the earlier question list;
    # without a `date` field the date comes from the name, then the ID basename.
    for extra in ({'date': '2026-11-18'}, {'name': '2026-11-18 visit'}, {'name': 'Interview'}, {}):
        visited = {**nodes, 'evidence/interviews/2026-11-18-visit': {
            'type': 'source', 'title': 'Second visit', 'kind': 'interview', '_body': QUOTE, **extra}}
        after_visit = stage(visited, recordings=[live], questions=questions)
        assert after_visit['stage'] == 'poc' and after_visit['visits_done'] == 2, extra

    unready = copy.deepcopy(nodes)
    unready[PROBLEM_ID]['kind'] = None
    assert stage(unready)['stage'] == 'questions'


if __name__ == '__main__':
    check_validation()
    check_stage()
    print('Model rules passed: evidence, requests, estimates, stage precedence, and visit dates.')
