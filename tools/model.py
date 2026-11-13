"""Load and inspect the company model without depending on the CLI or live UI.

Storage boundary: load(client) returns (nodes_by_id, load_errors); exists(),
revision(), and last_modified() describe availability and changes. The Markdown
implementation lives here so another store can preserve the caller contract.
Records are dictionaries with stable IDs, full `_body` text, and an internal
`_path` used for evidence checks. Loading does not approve or verify anything.

validate(nodes) returns (errors, warnings, edges), with edges as (from, rel, to).
gaps(nodes, edges) and poc_readiness(nodes, edges) inspect that graph; stage()
combines it with visit artifacts to determine the next action. All operations
are read-only. Agents still author the records; this module does not run an LLM.
"""
import json
import math
import re
from datetime import date
from pathlib import Path

MODEL_DIRS = ['model', 'evidence']
TYPES = ['company', 'department', 'person', 'process', 'system', 'service', 'metric',
         'money_flow', 'problem', 'solution', 'trial', 'source']
RELATIONS = {
    'part_of': ({'company', 'department', 'process', 'service', 'system'}, {'company', 'department', 'process'}),
    'works_in': ({'person'}, {'department', 'company'}),
    'owns': ({'person'}, {'process', 'system', 'problem', 'service', 'metric', 'trial'}),
    'decides_on': ({'person'}, {'process', 'system', 'problem', 'solution', 'trial', 'money_flow'}),
    'uses': ({'process', 'person', 'department'}, {'system'}),
    'feeds': ({'system', 'process'}, {'system', 'process'}),
    'delivers': ({'process', 'department'}, {'service'}),
    'measures': ({'metric'}, {'process', 'service', 'problem', 'department', 'money_flow', 'trial'}),
    'from': ({'money_flow'}, {'company', 'service', 'department', 'process', 'system'}),
    'to': ({'money_flow'}, {'company', 'service', 'department', 'process', 'system'}),
    'affects': ({'problem'}, {'process', 'department', 'service', 'system', 'money_flow', 'person', 'company'}),
    'caused_by': ({'problem'}, {'problem', 'process', 'system'}),
    'addresses': ({'solution'}, {'problem'}),
    'tests': ({'trial'}, {'solution'}),
}
REVIEW = {'proposed', 'approved', 'rejected'}
BASIS = {'stated', 'document', 'data', 'estimate'}
VERDICT = {'unverified', 'confirmed', 'artifact'}
VALUE_KEYS = ['frequency', 'cost_per_occurrence', 'annual_loss', 'annual_gain']


def exists(client):
    """Return whether the client has a model store, even if it is empty."""
    return (client / 'model').is_dir()


def revision(client):
    """Return an opaque comparable token for model and evidence changes."""
    files = []
    for directory in MODEL_DIRS:
        for path in (client / directory).rglob('*.md'):
            if path.is_file():
                stat = path.stat()
                files.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(sorted(files))


def last_modified(client):
    """Return the latest model/evidence modification time, or zero if empty."""
    return max((path.stat().st_mtime for directory in MODEL_DIRS
                for path in (client / directory).rglob('*.md')), default=0)


def read_node(path):
    text = path.read_text(encoding='utf-8')
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return None, 'no front block (first line must be ---)'
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == '---')
    except StopIteration:
        return None, 'front block not closed with ---'
    try:
        meta = json.loads('\n'.join(lines[1:end]))
    except json.JSONDecodeError as exc:
        return None, f'front block is not valid JSON: {exc.msg} (line {exc.lineno})'
    if not isinstance(meta, dict):
        return None, 'front block must be a JSON object'
    meta['_body'] = '\n'.join(lines[end + 1:]).strip()
    meta['_path'] = str(path)
    return meta, None


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def load(client):
    """Return records keyed by client-relative ID and any parsing/type errors."""
    nodes, errors = {}, []
    for d in MODEL_DIRS:
        for path in sorted((client / d).rglob('*.md')):
            if path.name.lower() in ('readme.md', 'index.md'):
                continue
            meta, err = read_node(path)
            rel = path.relative_to(client)
            if err:
                errors.append(f'{rel}: {err}')
                continue
            nid = str(rel.with_suffix('')).replace('\\', '/')
            meta['id'] = nid
            if meta.get('type') not in TYPES:
                errors.append(f'{rel}: unknown type {meta.get("type")!r}; allowed: {", ".join(TYPES)}')
                continue
            nodes[nid] = meta
    return nodes, errors


def resolve(nodes, ref):
    ref = str(ref).strip().removesuffix('.md')
    if ref in nodes:
        return ref
    for prefix in ('model/', 'evidence/'):
        if prefix + ref in nodes:
            return prefix + ref
    return None


def _norm(t):
    t = re.sub(r'[„”“"«»]', '"', str(t)).replace('’', "'").replace('–', '-').replace('—', '-').replace('|', ' ')
    return re.sub(r'\s+', ' ', t).strip().lower()


def quote_found(nodes, ref, quote):
    """True if every fragment of the quote (split on ...) appears in the source file text."""
    sid = resolve(nodes, ref or '')
    if not sid or nodes[sid]['type'] != 'source' or not quote:
        return True
    text = _norm(Path(nodes[sid]['_path']).read_text(encoding='utf-8'))
    parts = [x.strip(' ."') for x in re.split(r'\.\.\.|…|\[\.\.\.\]| / ', _norm(quote))]
    return all(x in text for x in parts if len(x) > 3)


def validate(nodes):
    """Check evidence, links, and values; return errors, warnings, and edges."""
    errors, warnings, edges = [], [], []
    for nid, n in nodes.items():
        where = n['_path'].split('/model/')[-1].split('/evidence/')[-1]
        if not n.get('title'):
            errors.append(f'{nid}: missing "title"')
        if n['type'] != 'source':
            if n.get('review') not in REVIEW:
                errors.append(f'{nid}: "review" must be one of {sorted(REVIEW)}')
            srcs = n.get('sources') or []
            if not srcs:
                warnings.append(f'{nid}: no "sources" — every node needs at least one source with a quote')
            for s in srcs:
                ref = s.get('source') if isinstance(s, dict) else s
                root = Path(n['_path'].split('/model/')[0])
                is_request = str(ref or '').startswith('requests/') and \
                    ((root / ref).exists() or (root / (str(ref).removesuffix('.md') + '.md')).exists())
                if not resolve(nodes, ref or '') and not is_request:
                    errors.append(f'{nid}: source {ref!r} does not exist')
                if isinstance(s, dict) and not s.get('quote'):
                    warnings.append(f'{nid}: source {ref!r} has no "quote"')
                elif isinstance(s, dict) and not quote_found(nodes, ref, s.get('quote')):
                    errors.append(f'{nid}: quote not found in {ref}: {str(s.get("quote"))[:60]!r} — copy quotes only from the source file')
        for link in n.get('links') or []:
            rel, target = (link.get('rel'), link.get('to')) if isinstance(link, dict) else (None, None)
            if rel not in RELATIONS:
                errors.append(f'{nid}: unknown relation {rel!r}; allowed: {", ".join(RELATIONS)}')
                continue
            tid = resolve(nodes, target or '')
            if not tid:
                errors.append(f'{nid}: link {rel} -> {target!r} points to no node')
                continue
            src_types, dst_types = RELATIONS[rel]
            if n['type'] not in src_types or nodes[tid]['type'] not in dst_types:
                warnings.append(f'{nid}: relation {n["type"]} -{rel}-> {nodes[tid]["type"]} is unusual; check guidelines/ontology.md')
            edges.append((nid, rel, tid))
        if n['type'] == 'problem':
            v = n.get('value') or {}
            for key in VALUE_KEYS:
                e = v.get(key)
                if e is None:
                    continue
                if not (isinstance(e, dict) and number(e.get('low')) and number(e.get('high')) and e['low'] <= e['high'] and e.get('unit')):
                    errors.append(f'{nid}: value.{key} needs numeric low <= high and a unit')
                    continue
                if e.get('basis') not in BASIS:
                    errors.append(f'{nid}: value.{key}.basis must be one of {sorted(BASIS)}')
                if e.get('verdict', 'unverified') not in VERDICT:
                    errors.append(f'{nid}: value.{key}.verdict must be one of {sorted(VERDICT)}')
                if e.get('basis') == 'estimate' and e.get('verdict') == 'confirmed':
                    errors.append(f'{nid}: value.{key} is an agent estimate and cannot be confirmed')
                for ev in e.get('evidence') or []:
                    if isinstance(ev, dict) and ev.get('source') and ev.get('quote') and not quote_found(nodes, ev['source'], ev['quote']):
                        errors.append(f'{nid}: value.{key}: quote not found in {ev["source"]}: {str(ev["quote"])[:60]!r}')
                if e.get('basis') != 'estimate' and not e.get('evidence'):
                    warnings.append(f'{nid}: value.{key} has no "evidence" (source + quote or query)')
    return errors, warnings, edges


def gaps(nodes, edges):
    out = []
    by_type = lambda t: [i for i, n in nodes.items() if n['type'] == t and n.get('review') != 'rejected']
    has = lambda i, rel, outgoing=True: any((e[0] == i if outgoing else e[2] == i) and e[1] == rel for e in edges)
    if not by_type('company'):
        out.append('No company node yet: start with guidelines/start.md.')
    for d in by_type('department'):
        if not any(e[1] == 'part_of' and e[2] == d and nodes[e[0]]['type'] == 'process' for e in edges):
            out.append(f'{nodes[d]["title"]}: no known processes in this department.')
        if not any(e[1] == 'works_in' and e[2] == d for e in edges):
            out.append(f'{nodes[d]["title"]}: nobody known who works here.')
    for p in by_type('process'):
        if not has(p, 'owns', outgoing=False):
            out.append(f'{nodes[p]["title"]}: process without an owner.')
    for p in by_type('problem'):
        n, v = nodes[p], nodes[p].get('value') or {}
        if not v.get('annual_loss') and not v.get('annual_gain'):
            out.append(f'{n["title"]}: problem without a value estimate.')
        if not v.get('baseline') or str(v.get('baseline')).lower().startswith(('unknown', 'nieznan', '?')):
            out.append(f'{n["title"]}: no baseline (what it would be without the problem).')
        if not v.get('unit_of_occurrence'):
            out.append(f'{n["title"]}: what counts as one occurrence is not defined.')
        if not has(p, 'affects'):
            out.append(f'{n["title"]}: not linked to any process, department or service.')
        if not has(p, 'owns', outgoing=False):
            out.append(f'{n["title"]}: nobody at the client owns this problem.')
        for key in VALUE_KEYS:
            e = v.get(key)
            if isinstance(e, dict) and e.get('basis') in ('stated', 'estimate') and e.get('verdict') != 'confirmed':
                out.append(f'{n["title"]}: {key} rests on {e.get("basis")} — find a document or data to confirm it.')
    for i in by_type('person'):
        if not nodes[i].get('influence'):
            out.append(f'{nodes[i]["title"]}: unknown influence on decisions (decider / user / blocker / informant).')
    # Breadth: what we have not looked at yet (against fixation on one thread).
    steps = [p for p in by_type('process') if nodes[p].get('journey_step') is not None]
    if by_type('company') and len(steps) < 3:
        out.append('WIDEN: the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).')
    for d in by_type('department'):
        if not any(nodes[e[0]]['type'] == 'problem' and e[1] == 'affects' and e[2] == d for e in edges) and \
           not any(nodes[e[0]]['type'] == 'problem' and e[1] == 'affects' and any(x[0] == e[2] and x[1] == 'part_of' and x[2] == d for x in edges) for e in edges):
            out.append(f'WIDEN: {nodes[d]["title"]}: nobody asked yet what goes wrong here.')
    for s in by_type('service'):
        if not any(e[1] == 'delivers' and e[2] == s for e in edges):
            out.append(f'WIDEN: {nodes[s]["title"]}: we do not know who delivers this service and how.')
    if by_type('company') and not by_type('money_flow'):
        out.append('WIDEN: no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?')
    if by_type('problem') and len({e[2] for e in edges if e[1] == 'affects' and nodes[e[0]]['type'] == 'problem'}) <= 1:
        out.append('WIDEN: all problems sit in one place; ask about other departments before going deeper.')
    return out


AUDIO = {'.m4a', '.mp3', '.wav', '.webm', '.ogg', '.opus', '.mp4', '.aac', '.flac', '.aiff'}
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


def _node_date(n):
    d = n.get('date') or ''
    m = DATE_RE.search(str(d)) or DATE_RE.search(Path(n['_path']).name)
    return m.group(1) if m else None


def poc_readiness(nodes, edges):
    """Per open problem: which conditions from guidelines/poc.md are still missing."""
    out = []
    for pid, p in nodes.items():
        if p['type'] != 'problem' or p.get('review') == 'rejected' or p.get('stage') in ('in_trial', 'solved', 'rejected'):
            continue
        v, missing = p.get('value') or {}, []
        loss = v.get('annual_loss') or {}
        if not (isinstance(loss, dict) and number(loss.get('low')) and number(loss.get('high'))):
            missing.append('value range')
        base = str(v.get('baseline') or '')
        if not base or base.lower().startswith(('unknown', 'nieznan', '?')):
            missing.append('baseline')
        f, c = v.get('frequency') or {}, v.get('cost_per_occurrence') or {}
        if not (isinstance(f, dict) and f.get('low') is not None and isinstance(c, dict) and c.get('low') is not None):
            missing.append('frequency and cost per occurrence')
        elif not (f.get('verdict') == 'confirmed' or c.get('verdict') == 'confirmed'):
            missing.append('frequency or cost confirmed')
        if not any(r == 'owns' and b == pid and nodes[a]['type'] == 'person' for a, r, b in edges):
            missing.append('owner')
        if not any(r == 'decides_on' and b == pid and nodes[a]['type'] == 'person' for a, r, b in edges):
            missing.append('decider')
        touched = {b for a, r, b in edges if a == pid and r == 'affects'}
        systems = {t for t in touched if nodes[t]['type'] == 'system'} | \
                  {b for a, r, b in edges if a in touched and r == 'uses' and nodes[b]['type'] == 'system'}
        if not any(nodes[s].get('access') for s in systems):
            missing.append('data access (system with access)')
        if p.get('kind') not in ('one_off', 'persistent'):
            missing.append('kind one_off or persistent')
        out.append({'id': pid, 'title': p.get('title', pid), 'missing': missing})
    return out


def stage(client, lang='pl'):
    """Where the work with this client stands and what comes next. Reads files only, writes nothing.

    Order: start (no company node) > after-visit (a recording or live transcript in raw/ with no
    interview transcript of that date) > before-visit (a question file with no visit on or after its
    date) > poc (a problem meets guidelines/poc.md) > questions (nothing pending: prepare the next list).
    """
    T = STAGE_TEXT.get(lang, STAGE_TEXT['en'])
    nodes, errors = load(client) if exists(client) else ({}, [])
    _, _, edges = validate(nodes)
    company = [n for n in nodes.values() if n['type'] == 'company' and n.get('review') != 'rejected']
    sources = [n for n in nodes.values() if n['type'] == 'source']
    interview_dates = {d for n in sources if n.get('kind') == 'interview' and (d := _node_date(n))}
    visit_dates = sorted({d for n in sources if n.get('kind') in ('interview', 'fde_note') and (d := _node_date(n))})
    recordings = []
    raw = client / 'raw'
    if raw.is_dir():
        files = [f for f in sorted(raw.rglob('*')) if f.is_file()]
        audio_stems = {f.stem for f in files if f.suffix.lower() in AUDIO}
        for f in files:
            # live transcripts of the screen (tools/live): raw/live/<date>-<hhmm>.jsonl, unless its audio is there
            live = f.parent.name == 'live' and re.fullmatch(r'\d{4}-\d{2}-\d{2}-\d{4}(-\d+)?\.jsonl', f.name) and f.stem not in audio_stems
            if f.suffix.lower() in AUDIO or live:
                m = DATE_RE.search(f.name)
                d = m.group(1) if m else date.fromtimestamp(f.stat().st_mtime).isoformat()
                if d not in interview_dates:
                    recordings.append((d, str(f.relative_to(client))))
    qfiles = []
    if (client / 'questions').is_dir():
        for f in sorted((client / 'questions').glob('*.md')):
            m = re.match(r'(\d{4}-\d{2}-\d{2})', f.name)
            if m:
                qfiles.append((m.group(1), str(f.relative_to(client))))
    pending = [(d, f) for d, f in qfiles if not any(v >= d for v in visit_dates)]
    poc = poc_readiness(nodes, edges)
    ready = [p for p in poc if not p['missing']]
    out = {'stage': None, 'visit': len(visit_dates) + 1, 'visits_done': len(visit_dates),
           'company': company[0].get('title') if company else None, 'recordings_without_transcript': [f for _, f in recordings],
           'pending_questions': pending[-1][1] if pending else None, 'poc_ready': [p['title'] for p in ready],
           'poc_closest': sorted((p for p in poc if p['missing']), key=lambda p: len(p['missing']))[:3],
           'model_errors': len(errors)}
    if not company:
        out['stage'] = 'start'
        out['visit'] = 1
        sentence, cmd = T['start']
    elif recordings:
        d = recordings[0][0]
        out['stage'] = 'after-visit'
        out['visit'] = len([v for v in visit_dates if v < d]) + 1
        sentence, cmd = T['after-visit']
        sentence = sentence.format(visit=out['visit'], files=', '.join(f for _, f in recordings[:3]))
    elif pending:
        d, f = pending[-1]
        out['stage'] = 'before-visit'
        out['visit'] = len([v for v in visit_dates if v < d]) + 1
        sentence, cmd = T['before-visit']
        sentence = sentence.format(visit=out['visit'], date=d, file=f, focus=T['focus1'] if out['visit'] == 1 else T['focusN'])
    elif ready:
        out['stage'] = 'poc'
        sentence, cmd = T['poc']
        sentence = sentence.format(title=ready[0]['title'])
    else:
        out['stage'] = 'questions'
        sentence, cmd = T['questions']
    out['command'], out['sentence'] = cmd, sentence
    return out


