#!/usr/bin/env python3
"""Render a client folder into one offline HTML view and report gaps.

Usage:
  python3 tools/render.py <client-dir>                 # work view (FDE): everything, with statuses
  python3 tools/render.py <client-dir> --mode client   # client view: approved nodes, confirmed numbers only
  python3 tools/render.py <client-dir> --check         # only print problems and gaps, write nothing
  python3 tools/render.py <client-dir> --stage         # where the work stands: one JSON line, then one sentence
  python3 tools/render.py <client-dir> --json          # the whole model as compact JSON (one read instead of many)

Standard library only. Every node is a Markdown file whose first block is JSON
between two lines containing only '---'. See guidelines/ontology.md.
"""
import argparse
import html
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

FRAMEWORK = Path(__file__).resolve().parent.parent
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

LABELS = {
    'pl': {'lane_problems': 'Problemy', 'lane_steps': 'Kroki', 'lane_people': 'Kto prowadzi', 'lane_systems': 'Systemy', 'no_steps': 'Brak procesów: dodaj kroki, żeby narysować mapę.', 'title': 'Mapa firmy', 'work': 'widok roboczy FDE', 'client': 'widok dla klienta',
           'problems': 'Problemy i ich wartość', 'graph': 'Mapa firmy', 'gaps': 'Luki: o to warto zapytać',
           'nodes': 'węzłów', 'links': 'powiązań', 'sources': 'źródeł', 'none': 'brak wyceny',
           'pending': 'w trakcie weryfikacji', 'annual_loss': 'Roczna strata', 'annual_gain': 'Możliwy zysk rocznie',
           'frequency': 'Częstość', 'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
           'unit_of_occurrence': 'Jedno wystąpienie to', 'stage': 'etap', 'symptom': 'Objaw słowami klienta',
           'evidence': 'Dowody', 'select': 'Kliknij węzeł na mapie, żeby zobaczyć szczegóły.', 'no_problems': 'Brak problemów.',
           'generated': 'Wygenerowano', 'legend': 'Ramka ciągła: zatwierdzone przez FDE. Ramka przerywana: propozycja agenta. Wielkość koła: roczna strata.'},
    'en': {'lane_problems': 'Problems', 'lane_steps': 'Steps', 'lane_people': 'Who runs it', 'lane_systems': 'Systems', 'no_steps': 'No processes yet: add steps to draw the map.', 'title': 'Company map', 'work': 'FDE work view', 'client': 'client view',
           'problems': 'Problems and value', 'graph': 'Company map', 'gaps': 'Gaps: worth asking about',
           'nodes': 'nodes', 'links': 'links', 'sources': 'sources', 'none': 'no estimate',
           'pending': 'being verified', 'annual_loss': 'Annual loss', 'annual_gain': 'Possible annual gain',
           'frequency': 'Frequency', 'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
           'unit_of_occurrence': 'One occurrence is', 'stage': 'stage', 'symptom': 'Symptom in client words',
           'evidence': 'Evidence', 'select': 'Click a node on the map to see details.', 'no_problems': 'No problems yet.',
           'generated': 'Generated', 'legend': 'Solid frame: approved by the FDE. Dashed frame: agent proposal. Circle size: annual loss.'},
}
COLORS = {'company': '#111827', 'department': '#2563eb', 'person': '#7c3aed', 'process': '#0891b2',
          'system': '#64748b', 'service': '#059669', 'metric': '#ca8a04', 'money_flow': '#16a34a',
          'problem': '#dc2626', 'solution': '#ea580c', 'trial': '#db2777', 'source': '#9ca3af'}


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
    nodes, errors = load(client) if (client / 'model').is_dir() else ({}, [])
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


def visible(n, mode):
    return mode == 'work' or (n.get('review') == 'approved' or n['type'] == 'source')


def fmt(e, mode, L):
    if not isinstance(e, dict) or not number(e.get('low')):
        return f'<span class="muted">{L["none"]}</span>'
    if mode == 'client' and e.get('verdict') != 'confirmed':
        return f'<span class="muted">{L["pending"]}</span>'
    lo, hi = e['low'], e['high']
    num = (lambda x: f'{x:,.0f}'.replace(',', ' ') if abs(x) >= 1000 else f'{x:g}')
    val = num(lo) if lo == hi else f'{num(lo)}–{num(hi)}'
    tag = '' if mode == 'client' else f' <span class="tag {html.escape(str(e.get("verdict", "unverified")))}">{html.escape(str(e.get("basis", "?")))} · {html.escape(str(e.get("verdict", "unverified")))}</span>'
    return f'{html.escape(val)} {html.escape(str(e.get("unit", "")))}{tag}'


def blueprint(shown, edges, mode, L):
    """Service-blueprint map: problems above the process steps, people and systems in lanes below."""
    esc = lambda s: html.escape(str(s), quote=True)
    procs = [i for i, n in shown.items() if n['type'] == 'process']
    procs.sort(key=lambda i: (shown[i].get('journey_step') is None, shown[i].get('journey_step') or 0, shown[i]['title']))
    if not procs:
        return f'<p class="muted">{L["no_steps"]}</p>'
    col, cw, ch, x0 = 230, 200, 64, 110
    ly = {'problem': 70, 'step': 210, 'person': 380, 'system': 520}
    pos = {p: x0 + k * col for k, p in enumerate(procs)}
    def placed(kind, rel, reverse):
        order = []
        for p in procs:
            for a, r, b in edges:
                other = a if reverse else b
                if r == rel and (b if reverse else a) == p and other in shown and shown[other]['type'] == kind and other not in order:
                    order.append(other)
        return order
    people, systems = placed('person', 'owns', True), placed('system', 'uses', False)
    problems = [a for a in shown if shown[a]['type'] == 'problem']
    width = x0 + max(len(procs), len(people), len(systems), 1) * col + 20
    svg = [f'<svg class="bp" viewBox="0 0 {width} 620" width="{width}" height="620" role="img">',
           '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#1f2937"/></marker></defs>']
    for key, label in (('problem', L['lane_problems']), ('step', L['lane_steps']), ('person', L['lane_people']), ('system', L['lane_systems'])):
        svg.append(f'<text x="8" y="{ly[key] + 36}" class="lane">{esc(label)}</text>')
    def box(i, x, y, sub):
        n = shown[i]; dash = ' prop' if n.get('review') == 'proposed' and mode == 'work' else ''
        t = n['title'] if len(n['title']) <= 28 else n['title'][:27] + '…'
        return (f'<g class="node{dash}" data-id="{esc(i)}"><rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10"/>'
                f'<text x="{x + cw / 2}" y="{y + 27}" class="t">{esc(t)}</text><text x="{x + cw / 2}" y="{y + 46}" class="s">{esc((sub or "")[:34])}</text></g>')
    def curve(x1, y1, x2, y2, cls='ln'):
        m = (y1 + y2) / 2
        return f'<path class="{cls}" d="M{x1},{y1} C{x1},{m} {x2},{m} {x2},{y2}"/>'
    ppos = {p: x0 + k * col for k, p in enumerate(people)}
    spos = {s: x0 + k * col for k, s in enumerate(systems)}
    for a, r, b in edges:
        if r == 'owns' and a in ppos and b in pos:
            svg.append(curve(pos[b] + cw / 2, ly['step'] + ch, ppos[a] + cw / 2, ly['person']))
        if r == 'uses' and a in pos and b in spos:
            svg.append(curve(pos[a] + cw / 2, ly['step'] + ch, spos[b] + cw / 2, ly['system']))
    for k in range(len(procs) - 1):
        xa, y = pos[procs[k]] + cw, ly['step'] + ch / 2
        svg.append(f'<path class="arrow" d="M{xa + 6},{y} L{xa + col - cw - 8},{y}" marker-end="url(#ah)"/>')
    for p in procs:
        svg.append(box(p, pos[p], ly['step'], shown[p].get('summary', '')))
    for i in people:
        svg.append(box(i, ppos[i], ly['person'], shown[i].get('role', '')))
    for i in systems:
        svg.append(box(i, spos[i], ly['system'], shown[i].get('summary', '')))
    lows = [((shown[i].get('value') or {}).get('annual_loss') or {}).get('low') for i in problems]
    top = max([v for v in lows if number(v)] or [1])
    slot = {}
    for i in problems:
        tgt = next((b for a, r, b in edges if a == i and r == 'affects' and b in pos), None)
        if tgt is None:
            continue
        e = (shown[i].get('value') or {}).get('annual_loss') or {}
        known = number(e.get('low')) and not (mode == 'client' and e.get('verdict') != 'confirmed')
        rad = 10 + 22 * math.sqrt(max(e['low'], 0) / top) if known else 14
        k = slot.get(tgt, 0); slot[tgt] = k + 1
        cx, cy = pos[tgt] + cw / 2 + k * 70, ly['problem'] + 40
        amount = re.sub('<[^>]+>', '', fmt(e, mode, L)).split(' stated')[0].split(' data')[0].split(' document')[0].split(' estimate')[0] if known else L['none']
        svg.append(curve(cx, cy + rad, pos[tgt] + cw / 2, ly['step'], 'pl'))
        svg.append(f'<g class="bub{"" if known else " unk"}" data-id="{esc(i)}"><circle cx="{cx}" cy="{cy}" r="{rad:.1f}"/>'
                   f'<text x="{cx}" y="{cy - rad - 22}" class="pt">{esc(shown[i]["title"][:30])}</text>'
                   f'<text x="{cx}" y="{cy - rad - 7}" class="pa">{esc(amount)}</text></g>')
    svg.append('</svg>')
    return ''.join(svg)


def render(client, nodes, edges, mode, lang):
    L = LABELS.get(lang, LABELS['en'])
    esc = lambda s: html.escape(str(s), quote=True)
    shown = {i: n for i, n in nodes.items() if visible(n, mode) and n.get('review') != 'rejected'}
    shown_edges = [e for e in edges if e[0] in shown and e[2] in shown]
    company = next((n['title'] for n in shown.values() if n['type'] == 'company'), client.name)
    logo_path = FRAMEWORK / 'assets' / 'toruai-logo.svg'
    logo = logo_path.read_text(encoding='utf-8') if logo_path.exists() else ''
    if '<svg' in logo:
        logo = logo[logo.index('<svg'):]

    def loss_key(n):
        e = (n.get('value') or {}).get('annual_loss') or {}
        lo = e.get('low') if number(e.get('low')) else None
        if mode == 'client' and e.get('verdict') != 'confirmed':
            lo = None
        return (lo is None, -(lo or 0), n['title'])

    problems = sorted((n for n in shown.values() if n['type'] == 'problem'), key=loss_key)
    cards = []
    for n in problems:
        v = n.get('value') or {}
        rows = ''.join(f'<div><dt>{L[k]}</dt><dd>{fmt(v.get(k), mode, L)}</dd></div>' for k in ['annual_loss', 'annual_gain', 'frequency', 'cost_per_occurrence'])
        extra = ''
        for k in ['unit_of_occurrence', 'baseline', 'symptom']:
            val = v.get(k) if k != 'symptom' else n.get('symptom')
            if val:
                extra += f'<p><b>{L[k]}:</b> {esc(val)}</p>'
        status = '' if mode == 'client' else f'<span class="tag {esc(n.get("review"))}">{esc(n.get("review"))}</span> '
        cards.append(f'<article class="card" data-id="{esc(n["id"])}"><h3>{status}{esc(n["title"])} <small>{L["stage"]}: {esc(n.get("stage", "open"))}</small></h3><dl>{rows}</dl>{extra}</article>')
    graph = {'nodes': [{'id': i, 'title': n['title'], 'type': n['type'], 'review': n.get('review', 'approved'),
                        'summary': n.get('summary', ''), 'body': n['_body'][:1500],
                        'sources': [(s.get('source'), s.get('quote')) if isinstance(s, dict) else (s, None) for s in (n.get('sources') or [])] if mode == 'work' else [],
                        'color': COLORS[n['type']]} for i, n in shown.items() if n['type'] != 'source' or mode == 'work'],
             'edges': [{'s': a, 'r': r, 't': b} for a, r, b in shown_edges]}
    ids = {x['id'] for x in graph['nodes']}
    if mode == 'work':
        for i, n in shown.items():
            for s in n.get('sources') or []:
                sid = resolve(nodes, (s.get('source') if isinstance(s, dict) else s) or '')
                if sid and sid != i and sid in ids:
                    graph['edges'].append({'s': i, 'r': 'source', 't': sid})
    graph['edges'] = [e for e in graph['edges'] if e['s'] in ids and e['t'] in ids]
    payload = json.dumps(graph, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    gap_html = ''
    if mode == 'work':
        g = gaps(nodes, edges)
        gap_html = f'<section><h2>{L["gaps"]} ({len(g)})</h2><ul>' + ''.join(f'<li>{esc(x)}</li>' for x in g) + '</ul></section>'
    legend = ''.join(f'<span><i style="background:{c}"></i>{t}</span>' for t, c in COLORS.items())
    n_sources = sum(1 for n in nodes.values() if n['type'] == 'source')
    return f'''<!doctype html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(company)} — {L["title"]}</title><style>
:root{{--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--bg:#f8fafc;--card:#fff;--accent:#dc2626}}
*{{box-sizing:border-box}}body{{margin:0;font:15px/1.5 Inter,system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}}
header{{display:flex;align-items:center;gap:16px;padding:16px 24px;background:#fff;border-bottom:1px solid var(--line);flex-wrap:wrap}}
header svg{{height:28px;width:auto}}header h1{{font-size:20px;margin:0}}header .mode{{margin-left:auto;font-size:13px;color:var(--muted)}}
main{{max-width:1200px;margin:0 auto;padding:16px}}section{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:16px 0}}
h2{{font-size:17px;margin:0 0 12px}}.stats{{display:flex;gap:24px;color:var(--muted);font-size:14px}}.stats b{{color:var(--ink);font-size:20px;display:block}}
.card{{border:1px solid var(--line);border-radius:10px;padding:12px;margin:10px 0;cursor:pointer}}.card h3{{margin:0 0 8px;font-size:15px}}.card small{{color:var(--muted);font-weight:400}}
dl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin:0}}dt{{font-size:12px;color:var(--muted)}}dd{{margin:0;font-weight:600}}
.card p{{margin:6px 0 0;font-size:14px}}.muted{{color:var(--muted);font-weight:400}}
.tag{{display:inline-block;font-size:11px;font-weight:500;padding:1px 6px;border-radius:6px;background:#f3f4f6;color:#374151}}
.tag.confirmed,.tag.approved{{background:#dcfce7;color:#166534}}.tag.artifact,.tag.rejected{{background:#fee2e2;color:#991b1b}}.tag.proposed,.tag.unverified{{background:#fef3c7;color:#92400e}}
.mapwrap{{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:12px}}@media(max-width:820px){{.mapwrap{{grid-template-columns:1fr}}}}
.bpwrap{{overflow-x:auto;border:1px solid var(--line);border-radius:10px;background:#fff}}svg.bp{{display:block}}
.bp .lane{{font-size:12px;fill:#6b7280}}.bp .node rect{{fill:#fff;stroke:#cbd5e1;stroke-width:1.2}}.bp .node.prop rect{{stroke-dasharray:4 3}}
.bp .node:hover rect,.bp .sel rect{{stroke:#111827;stroke-width:2}}.bp .t{{font-size:14px;font-weight:600;text-anchor:middle;fill:#111827}}
.bp .s{{font-size:11px;text-anchor:middle;fill:#6b7280}}.bp .ln{{fill:none;stroke:#d1d5db;stroke-width:1.2}}.bp .pl{{fill:none;stroke:#dc2626;stroke-width:1.4}}
.bp .arrow{{stroke:#1f2937;stroke-width:1.4}}.bp .bub circle{{fill:#dc2626;opacity:.85}}.bp .bub.unk circle{{fill:#fee2e2;stroke:#dc2626;stroke-dasharray:3 2;opacity:1}}
.bp .pt{{font-size:12px;text-anchor:middle;fill:#111827}}.bp .pa{{font-size:13px;font-weight:700;text-anchor:middle;fill:#dc2626}}.bp g{{cursor:pointer}}.bp .sel circle{{stroke:#111827;stroke-width:3}}
svg#map{{width:100%;height:560px;border:1px solid var(--line);border-radius:10px;background:#fff;touch-action:none}}
#detail{{border:1px solid var(--line);border-radius:10px;padding:12px;font-size:14px;max-height:560px;overflow:auto}}#detail h3{{margin:0 0 6px}}
#detail blockquote{{margin:6px 0;padding-left:8px;border-left:3px solid var(--line);color:#374151}}
.legend{{display:flex;flex-wrap:wrap;gap:10px;font-size:12px;color:var(--muted);margin-top:8px}}.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:middle}}
footer{{color:var(--muted);font-size:12px;text-align:center;padding:16px}}ul{{margin:0;padding-left:20px}}li{{margin:3px 0}}
</style></head><body>
<header>{logo}<h1>{esc(company)}</h1><span class="mode">{L["title"]} · {L[mode]}</span></header><main>
<section><div class="stats"><div><b>{len(graph["nodes"])}</b>{L["nodes"]}</div><div><b>{len(graph["edges"])}</b>{L["links"]}</div><div><b>{len(problems)}</b>{L["problems"].split()[0].lower()}</div><div><b>{n_sources}</b>{L["sources"]}</div></div></section>
<section><h2>{L["problems"]}</h2>{"".join(cards) or f"<p class=muted>{L['no_problems']}</p>"}</section>
<section><h2>{L["graph"]}</h2><div class="mapwrap"><div class="bpwrap">{blueprint(shown, edges, mode, L)}</div><div id="detail"><p class="muted">{L["select"]}</p></div></div>
<p class="muted" style="font-size:12px">{L["legend"] if mode == "work" else ""}</p></section>
{gap_html}</main><footer>FDE Framework · ToruAI · {L["generated"]} {date.today().isoformat()}</footer>
<script id="data" type="application/json">{payload}</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),byId=new Map(D.nodes.map(n=>[n.id,n]));
function esc(s){{return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c])}}
function show(id){{const n=byId.get(id);if(!n)return;const rel=D.edges.filter(e=>(e.s===id||e.t===id)&&e.r!=='source').map(e=>'<li>'+(e.s===id?esc(e.r)+' → '+esc((byId.get(e.t)||{{}}).title):esc((byId.get(e.s)||{{}}).title)+' — '+esc(e.r))+'</li>').join('');
const src=(n.sources||[]).map(s=>'<blockquote>„'+esc(s[1]||'')+'”<br><small>'+esc(s[0])+'</small></blockquote>').join('');
document.getElementById('detail').innerHTML='<h3>'+esc(n.title)+'</h3><p class=muted>'+esc(n.type)+(n.review?' · '+esc(n.review):'')+'</p><p>'+esc(n.summary)+'</p>'+(rel?'<ul>'+rel+'</ul>':'')+src+(n.body?'<p style="white-space:pre-wrap">'+esc(n.body)+'</p>':'');
document.querySelectorAll('[data-id]').forEach(x=>x.classList.toggle('sel',x.dataset.id===id))}}
document.querySelectorAll('[data-id]').forEach(x=>x.addEventListener('click',()=>show(x.dataset.id)));
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path)
    ap.add_argument('--mode', choices=['work', 'client'], default='work')
    ap.add_argument('--check', action='store_true', help='print errors, warnings and gaps only')
    ap.add_argument('--json', action='store_true', help='print the model (nodes with sources, values and links) as JSON, write nothing')
    ap.add_argument('--stage', action='store_true', help='print the work stage and next step (JSON line + sentence), write nothing')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    client = args.client.resolve()
    if args.json:
        nodes, _ = load(client) if (client / 'model').is_dir() else ({}, [])
        keep = lambda n: {k: v for k, v in n.items() if k != '_path' and v not in (None, '', [], {})}
        print(json.dumps([keep({**n, '_body': n['_body'][:600]}) for n in nodes.values()], ensure_ascii=False))
        sys.exit(0)
    if args.stage:
        cfg = json.loads((client / 'fde.json').read_text(encoding='utf-8')) if (client / 'fde.json').exists() else {}
        st = stage(client, cfg.get('language', 'pl'))
        print(json.dumps(st, ensure_ascii=False))
        print(st['sentence'])
        sys.exit(0)
    if not (client / 'model').is_dir():
        sys.exit(f'{client} has no model/ folder. Create the client folder from templates/client first.')
    cfg = {}
    if (client / 'fde.json').exists():
        cfg = json.loads((client / 'fde.json').read_text(encoding='utf-8'))
    nodes, errors = load(client)
    more, warnings, edges = validate(nodes)
    errors += more
    g = gaps(nodes, edges)
    print(f'{len(nodes)} nodes, {len(edges)} links, {len(errors)} errors, {len(warnings)} warnings, {len(g)} gaps')
    for e in errors:
        print('ERROR  ', e)
    for w in warnings:
        print('WARNING', w)
    if args.check:
        for x in g:
            print('GAP    ', x)
        sys.exit(1 if errors else 0)
    out = args.out or client / 'view' / ('index.html' if args.mode == 'work' else 'client.html')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(client, nodes, edges, args.mode, cfg.get('language', 'pl')), encoding='utf-8')
    print(f'Written {out}')
    sys.exit(1 if errors else 0)


if __name__ == '__main__':
    main()
