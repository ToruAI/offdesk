"""Read-only model checks and visit workflow, queried directly from Relate."""
import re

from .enums import RELATIONS, TYPES
from .node import RELATION_ENDPOINTS, quote_found, number, validate_properties

DATE_RE = re.compile(r'(\d{4}-\d{2}-\d{2})')
STAGE_TEXT = {
    'pl': {
        'start': ('Etap: start. Nowy klient: krótki wywiad (guidelines/start.md) — nazwa firmy, KRS lub NIP, strona, kto nas zaprosił i po co.', 'fde start'),
        'after-visit': ('Etap: po wizycie {visit}. Jest nagranie bez transkrypcji ({files}): następny krok to transkrypcja, propozycje do modelu i sesja z FDE.', 'fde after-visit'),
        'before-visit': ('Etap: przed wizytą {visit} ({date}). Pytania czekają w {file}; {focus}', 'fde questions'),
        'poc': ('Etap: POC. Problem „{title}” spełnia warunki z guidelines/poc.md: następny krok to opis próby, którą klient przyjmie albo odrzuci na liczbach.', 'fde poc'),
        'questions': ('Etap: między wizytami. Nie ma pytań na następną wizytę: następny krok to lista pytań (pogłębić i poszerzyć).', 'fde questions'),
        'focus1': 'na pierwszej wizycie najważniejsza jest ścieżka jednego zamówienia (guidelines/first-visit.md).',
        'focusN': 'dopytaj o brakujące liczby i dokumenty, poszerz o działy, o które nikt nie pytał (guidelines/questions.md).',
    },
    'en': {
        'start': ('Stage: start. New client: short interview (guidelines/start.md) — company name, registry number, website, who invited us and why.', 'fde start'),
        'after-visit': ('Stage: after visit {visit}. A recording has no transcript yet ({files}): next is the transcript, model proposals and the session with the FDE.', 'fde after-visit'),
        'before-visit': ('Stage: before visit {visit} ({date}). Questions wait in {file}; {focus}', 'fde questions'),
        'poc': ('Stage: POC. Problem "{title}" meets guidelines/poc.md: next is a trial the client can accept or reject on numbers.', 'fde poc'),
        'questions': ('Stage: between visits. No questions for the next visit yet: next is the question list (deepen and widen).', 'fde questions'),
        'focus1': 'at the first visit the path of one order matters most (guidelines/first-visit.md).',
        'focusN': 'ask for missing numbers and documents, widen to departments nobody asked about (guidelines/questions.md).',
    },
}


def _query(graph, statement, **params):
    return graph.query(statement, {'rejected': 'rejected', **params})


def _active(*names):
    return ' AND '.join(f'({n}.review IS NULL OR {n}.review <> $rejected)' for n in names)


def _exists(graph, pattern, names, *, where='true', **params):
    return bool(_query(graph, f'MATCH {pattern} WHERE {_active(*names)} AND ({where}) RETURN 1 AS found LIMIT 1', **params))


def _nodes(graph, kind):
    return [row['properties'] for row in _query(
        graph, f'MATCH (n) WHERE $kind IN labels(n) AND {_active("n")} RETURN properties(n) AS properties ORDER BY n.name, n.id', kind=kind)]


def _values(graph, problem):
    rows = _query(graph, f'''MATCH (p:problem {{id: $id}})-[r:HAS_VALUE]->(v:value)
        WHERE {_active('p', 'r', 'v')} RETURN properties(v) AS value''', id=problem)
    # A duplicate component is invalid, not an arbitrary winner for readiness.
    values = {}
    for row in rows:
        value = row['value']
        kind = value.get('kind')
        if isinstance(kind, str):
            values[kind] = None if kind in values else value
    return {kind: value for kind, value in values.items()
            if value is not None and value.get('verdict') != 'artifact'}


def _range(value):
    return bool(value and number(value.get('low')) and number(value.get('high'))
                and value['low'] <= value['high'] and isinstance(value.get('unit'), str)
                and value['unit'].strip() and value.get('verdict') != 'artifact')


def _confirmed(graph, value, *, active_only=True):
    if (not value or value.get('verdict') != 'confirmed'
            or validate_properties(TYPES.VALUE, value)):
        return False
    review_filter = _active('v', 'r', 's') if active_only else 'true'
    rows = _query(graph, f'''MATCH (v:value {{id: $id}})-[r:SOURCED_FROM]->(s:source)
        WHERE {review_filter} AND s.kind = $basis
        AND s.id = $source AND r.quote = $quote
        RETURN properties(s) AS source, r.quote AS quote''',
        id=value['id'], basis=value['basis'], source=value['verification_source'],
        quote=value['verification_quote'])
    return any(not validate_properties(TYPES.SOURCE, row['source'])
               and quote_found(row['source'].get('body'), row['quote']) for row in rows)


def _responsible(graph, problem, relation):
    rows = _query(graph, f'''MATCH (p:person)-[r]->(n {{id: $id}}), (s:source)
        WHERE type(r) = $relation AND r.first_hand = $first_hand AND s.id = r.source_id
        AND {_active('p', 'r', 'n', 's')} RETURN s.body AS body, r.quote AS quote''',
        id=problem, relation=relation, first_hand=True)
    return any(quote_found(row['body'], row['quote']) for row in rows)


def validation(graph):
    """Return errors and warnings, including malformed writes made outside Graph's API."""
    errors, warnings = [], []
    for row in graph.query('MATCH (n) RETURN labels(n) AS labels, properties(n) AS properties'):
        props, labels = row['properties'], row['labels']
        nid = props.get('id', '<missing id>')
        kinds = [label for label in labels if label != 'FdeNode']
        if 'FdeNode' not in labels:
            errors.append(f'{nid}: missing FdeNode identity label')
        if len(kinds) != 1 or kinds[0] not in TYPES:
            errors.append(f'{nid}: unknown or ambiguous node type {kinds!r}')
            continue
        kind = TYPES(kinds[0])
        errors.extend(f'{nid}: {error}' for error in validate_properties(kind, props))
        if kind != TYPES.SOURCE and not graph.query(
                'MATCH (n {id: $id})-[:SOURCED_FROM]->(:source) RETURN 1 AS found LIMIT 1',
                {'id': nid}):
            errors.append(f'{nid}: no sources — every node needs at least one source with a quote')
        if kind == TYPES.VALUE and props.get('verdict') == 'confirmed' and not _confirmed(graph, props, active_only=False):
            errors.append(f'{nid}: confirmed value needs matching document or data evidence with a valid quote')
    for row in graph.query('MATCH (n) WITH n.id AS id, count(*) AS total WHERE total > 1 RETURN id, total'):
        errors.append(f'{row["id"]}: duplicate identity ({row["total"]} nodes)')
    for row in graph.query('''MATCH (a)-[r]->(b)
            OPTIONAL MATCH (s:source) WHERE s.id = r.source_id
            RETURN a.id AS id, labels(a) AS start, labels(b) AS end,
                type(r) AS relation, properties(r) AS properties, b.body AS body,
                b.id AS target, s.id AS source, s.body AS source_body'''):
        nid, relation, props = row['id'], row['relation'], row['properties']
        if props.get('review', 'proposed') not in ('proposed', 'approved', 'rejected'):
            errors.append(f'{nid}: invalid relationship review for {relation}')
        if relation == RELATIONS.SOURCED_FROM:
            if TYPES.SOURCE not in row['end'] or TYPES.SOURCE in row['start']:
                errors.append(f'{nid}: invalid SOURCED_FROM endpoints')
            if not quote_found(row['body'], props.get('quote')):
                errors.append(f'{nid}: quote not found in {row["target"]}: {str(props.get("quote"))[:60]!r}')
        elif relation == RELATIONS.HAS_VALUE:
            if TYPES.PROBLEM not in row['start'] or TYPES.VALUE not in row['end']:
                errors.append(f'{nid}: invalid HAS_VALUE endpoints')
        elif relation in RELATION_ENDPOINTS:
            starts, ends = RELATION_ENDPOINTS[relation]
            if not starts.intersection(row['start']) or not ends.intersection(row['end']):
                errors.append(f'{nid}: invalid endpoints for {relation}')
            if not isinstance(props.get('first_hand'), bool):
                errors.append(f'{nid}: {relation} needs boolean first_hand')
            if row['source'] is None:
                errors.append(f'{nid}: {relation} evidence source does not exist')
            elif not quote_found(row['source_body'], props.get('quote')):
                errors.append(f'{nid}: {relation} quote not found in {row["source"]}')
        else:
            errors.append(f'{nid}: unknown relation {relation!r}')
    for row in graph.query('''MATCH (p:problem)-[:HAS_VALUE]->(v:value)
            WITH p.id AS id, v.kind AS kind, count(*) AS total
            WHERE total > 1 RETURN id, kind'''):
        errors.append(f'{row["id"]}: duplicate value component {row["kind"]}')
    for row in graph.query('''MATCH (v:value) OPTIONAL MATCH (p:problem)-[r:HAS_VALUE]->(v)
            WITH v.id AS id, count(r) AS total WHERE total <> 1 RETURN id, total'''):
        errors.append(f'{row["id"]}: value must belong to exactly one problem (found {row["total"]})')
    return errors, warnings


def gaps(graph):
    """Find depth and breadth gaps without materializing an application graph snapshot."""
    out = []
    company = _exists(graph, '(n:company)', ('n',))
    if not company:
        out.append('No company node yet: start with guidelines/start.md.')
    for department in _nodes(graph, TYPES.DEPARTMENT):
        did, name = department['id'], department['name']
        if not _exists(graph, '(p:process)-[r:PART_OF]->(d:department {id: $id})', ('p', 'r', 'd'), id=did):
            out.append(f'{name}: no known processes in this department.')
        if not _exists(graph, '(p:person)-[r:WORKS_IN]->(d:department {id: $id})', ('p', 'r', 'd'), id=did):
            out.append(f'{name}: nobody known who works here.')
    for process in _nodes(graph, TYPES.PROCESS):
        if not _responsible(graph, process['id'], RELATIONS.OWNS):
            out.append(f'{process["name"]}: process without an owner.')
    for problem in _nodes(graph, TYPES.PROBLEM):
        pid, name = problem['id'], problem['name']
        values = _values(graph, pid)
        if not values.get('annual_loss') and not values.get('annual_gain'):
            out.append(f'{name}: problem without a value estimate.')
        if _missing_baseline(problem):
            out.append(f'{name}: no baseline (what it would be without the problem).')
        if not problem.get('unit_of_occurrence'):
            out.append(f'{name}: what counts as one occurrence is not defined.')
        if not _exists(graph, '(p:problem {id: $id})-[r:AFFECTS]->(n)', ('p', 'r', 'n'), id=pid):
            out.append(f'{name}: not linked to any process, department or service.')
        if not _responsible(graph, pid, RELATIONS.OWNS):
            out.append(f'{name}: nobody at the client owns this problem.')
        for kind, value in values.items():
            if value.get('basis') in ('stated', 'estimate') and not _confirmed(graph, value):
                out.append(f'{name}: {kind} rests on {value.get("basis")} — find a document or data to confirm it.')
    for person in _nodes(graph, TYPES.PERSON):
        if not person.get('influence'):
            out.append(f'{person["name"]}: unknown influence on decisions (decider / user / blocker / informant).')
    steps = _query(graph, f'MATCH (p:process) WHERE {_active("p")} AND p.journey_step IS NOT NULL RETURN count(p) AS total')[0]['total']
    if company and steps < 3:
        out.append('WIDEN: the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).')
    for department in _nodes(graph, TYPES.DEPARTMENT):
        direct = _exists(graph, '(p:problem)-[r:AFFECTS]->(d:department {id: $id})', ('p', 'r', 'd'), id=department['id'])
        indirect = _exists(graph, '(p:problem)-[r:AFFECTS]->(n)-[part:PART_OF]->(d:department {id: $id})', ('p', 'r', 'n', 'part', 'd'), id=department['id'])
        if not direct and not indirect:
            out.append(f'WIDEN: {department["name"]}: nobody asked yet what goes wrong here.')
    for service in _nodes(graph, TYPES.SERVICE):
        if not _exists(graph, '(n)-[r:DELIVERS]->(s:service {id: $id})', ('n', 'r', 's'), id=service['id']):
            out.append(f'WIDEN: {service["name"]}: we do not know who delivers this service and how.')
    if company and not _exists(graph, '(n:money_flow)', ('n',)):
        out.append('WIDEN: no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?')
    touched = _query(graph, f'MATCH (p:problem)-[r:AFFECTS]->(n) WHERE {_active("p", "r", "n")} RETURN count(DISTINCT n) AS total')[0]['total']
    if _exists(graph, '(n:problem)', ('n',)) and touched <= 1:
        out.append('WIDEN: all problems sit in one place; ask about other departments before going deeper.')
    return out


def _missing_baseline(problem):
    baseline = str(problem.get('baseline') or '').strip().lower()
    return not baseline or baseline.startswith(('unknown', 'nieznan', '?'))


def poc_readiness(graph):
    """Return missing POC conditions per active, open problem; names populate title."""
    out = []
    for problem in _nodes(graph, TYPES.PROBLEM):
        if problem.get('stage') in ('in_trial', 'solved', 'rejected'):
            continue
        pid, missing = problem['id'], []
        values = _values(graph, pid)
        if not _range(values.get('annual_loss')):
            missing.append('value range')
        if _missing_baseline(problem):
            missing.append('baseline')
        frequency, cost = values.get('frequency'), values.get('cost_per_occurrence')
        if not (_range(frequency) and _range(cost)):
            missing.append('frequency and cost per occurrence')
        elif not (_confirmed(graph, frequency) or _confirmed(graph, cost)):
            missing.append('frequency or cost confirmed')
        for relation, label in ((RELATIONS.OWNS, 'owner'), (RELATIONS.DECIDES_ON, 'decider')):
            if not _responsible(graph, pid, relation):
                missing.append(label)
        direct = _query(graph, f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(s:system)
            WHERE {_active('p', 'r', 's')} RETURN s.access AS access''', id=pid)
        indirect = _query(graph, f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(n)-[u:USES]->(s:system)
            WHERE {_active('p', 'r', 'n', 'u', 's')} RETURN s.access AS access''', id=pid)
        if not any(row['access'] for row in direct + indirect):
            missing.append('data access (system with access)')
        if problem.get('kind') not in ('one_off', 'persistent'):
            missing.append('kind one_off or persistent')
        out.append({'id': pid, 'title': problem.get('name', pid), 'missing': missing})
    return out


def stage(graph, *, recordings=(), questions=(), lang='pl'):
    """Choose start > after-visit > before-visit > POC > questions, without filesystem I/O."""
    text = STAGE_TEXT.get(lang, STAGE_TEXT['en'])
    companies = _nodes(graph, TYPES.COMPANY)
    visits, interviews = set(), set()
    for source in _nodes(graph, TYPES.SOURCE):
        if source.get('kind') not in ('interview', 'fde_note'):
            continue
        date = next((match.group(1) for candidate in (source.get('date'), source.get('name'), source.get('id'))
                     if (match := DATE_RE.search(str(candidate or '')))), None)
        if date:
            visits.add(date)
            if source['kind'] == 'interview':
                interviews.add(date)
    visit_dates = sorted(visits)
    recordings = sorted((d, f) for d, f in recordings if d not in interviews)
    pending = sorted((d, f) for d, f in questions if not any(v >= d for v in visit_dates))
    errors, _ = validation(graph)
    poc = poc_readiness(graph) if not errors else []
    ready = [problem for problem in poc if not problem['missing']]
    out = {'stage': None, 'visit': len(visit_dates) + 1, 'visits_done': len(visit_dates),
           'company': companies[0].get('name') if companies else None,
           'recordings_without_transcript': [f for _, f in recordings],
           'pending_questions': pending[-1][1] if pending else None,
           'poc_ready': [problem['title'] for problem in ready],
           'poc_closest': sorted((problem for problem in poc if problem['missing']), key=lambda problem: len(problem['missing']))[:3],
           'model_errors': len(errors)}
    if not companies:
        out['stage'], out['visit'] = 'start', 1
        sentence, command = text['start']
    elif recordings:
        day = recordings[0][0]
        out['stage'], out['visit'] = 'after-visit', sum(v < day for v in visit_dates) + 1
        sentence, command = text['after-visit']
        sentence = sentence.format(visit=out['visit'], files=', '.join(f for _, f in recordings[:3]))
    elif pending:
        day, filename = pending[-1]
        out['stage'], out['visit'] = 'before-visit', sum(v < day for v in visit_dates) + 1
        sentence, command = text['before-visit']
        sentence = sentence.format(visit=out['visit'], date=day, file=filename, focus=text['focus1'] if out['visit'] == 1 else text['focusN'])
    elif ready:
        out['stage'] = 'poc'
        sentence, command = text['poc']
        sentence = sentence.format(title=ready[0]['title'])
    else:
        out['stage'] = 'questions'
        sentence, command = text['questions']
    out['command'], out['sentence'] = command, sentence
    return out
