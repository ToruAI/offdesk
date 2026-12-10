#!/usr/bin/env python3
"""Render a client's Relate graph as an offline HTML view.

Usage:
  uv run python tools/render.py <client-dir>                 # FDE work view
  uv run python tools/render.py <client-dir> --mode client   # approved, confirmed values
  uv run python tools/render.py <client-dir> --check         # read-only discovery gaps
  uv run python tools/render.py <client-dir> --stage         # read-only JSON stage + sentence

The graph lives in <client-dir>/graph/. The former --json snapshot export is removed;
use Graph.query() for native Cypher reads.
"""
import argparse
import html
import json
import sys
from datetime import date
from pathlib import Path

if __package__:
    from . import workspace
    from .workflow import GAP_TEXT, EngagementWorkflow
    from .ontology.nodes.valuation import VALUE_KEYS, ProblemNode, ValueNode, number
else:
    import workspace
    from workflow import GAP_TEXT, EngagementWorkflow
    from ontology.nodes.valuation import VALUE_KEYS, ProblemNode, ValueNode, number

FRAMEWORK = Path(__file__).resolve().parent.parent

ASSETS = Path(__file__).resolve().parent / 'map'

LABELS = {
    'pl': {
        'title': 'Mapa firmy', 'map': 'Mapa', 'process': 'Mapa procesu', 'problems': 'Problemy', 'gaps': 'Do zapytania',
        'find': 'Szukaj…', 'fit': 'Dopasuj', 'structure': 'Struktura działów', 'sections': 'Kolumny',
        'structure_title': 'Pokaż też relacje organizacyjne (kto w jakim dziale pracuje)',
        'sections_title': 'Przełącz układ między grafem (chmura) a kolumnami wg typu',
        'filter_all': 'Wszystkie', 'filter_top3': 'Top 3 problemy', 'filter_problems': 'Problemy',
        'filter_processes': 'Procesy', 'filter_people': 'Ludzie', 'filter_systems': 'Systemy i dane',
        'empty': 'Model jest pusty. Mapa pojawi się po pierwszych węzłach.', 'no_problems': 'Brak problemów.',
        'no_gaps': 'Brak luk.', 'loss_unknown': 'jeszcze nieznana', 'whole_company': 'Cała firma',
        'gaps_intro': 'Tego jeszcze nie wiemy. Agent układa z tego pytania na wizytę.',
        'only': {'stated': 'z rozmowy', 'estimate': 'z szacunku agenta'}, 'none': 'nieznane', 'pending': 'w trakcie weryfikacji', 'per_year': 'rocznie',
        'annual_loss': 'Roczna strata', 'annual_gain': 'Możliwy zysk rocznie', 'frequency': 'Częstość',
        'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
        'unit_of_occurrence': 'Jedno wystąpienie to', 'evidence': 'Skąd to wiemy',
        'basis': {'stated': 'powiedziane', 'document': 'dokument', 'data': 'dane', 'estimate': 'szacunek agenta'},
        'verdict': {'confirmed': 'potwierdzone', 'unverified': 'niepotwierdzone', 'artifact': 'błędna liczba'},
        'ui': {
            'none': 'brak wyceny', 'proposed': 'propozycja agenta', 'close': 'Zamknij', 'values': 'Liczby', 'links': 'Powiązania',
            'data': 'Dane', 'said': 'Skąd to wiemy', 'loose': 'Bez powiązań:', 'gaps_label': 'Do zapytania',
            'links_count': 'powiązań', 'show_on_map': 'Pokaż na grafie', 'show_on_process': 'Pokaż na mapie procesu',
            'sections': {'problems': 'Problemy', 'processes': 'Procesy', 'people': 'Ludzie i działy',
                         'systems': 'Systemy i dane', 'money': 'Pieniądze, miary i obiekty'},
            'process': {
                'empty': 'Brak kroków procesu w modelu. Dodaj procesy (category: process) z numerem kroku (journey_step), aby zobaczyć ścieżkę.',
                'path_label': 'Ścieżka procesu', 'path_sub': 'Kolejne kroki procesu na podstawie grafu Relate. Kliknij dowolny kafelek, aby zobaczyć powiązania i cytaty.',
                'off_title': 'Poza ścieżką', 'off_sub': 'Powiązane z całą firmą albo bez przypisanego kroku',
                'lane_pain': 'Gdzie boli', 'lane_pain_sub': 'Problemy przypisane do kroków',
                'lane_proc': 'Procesy', 'lane_proc_sub': 'Czynności w tym kroku',
                'lane_people': 'Ludzie i działy', 'lane_people_sub': 'Właściciele i decydenci',
                'lane_behind': 'W tle / cała firma',
                'lane_sys': 'Systemy i dane', 'lane_sys_sub': 'Narzędzia i źródła danych',
                'lane_sys_rest': 'Inne systemy i źródła',
                'lane_money': 'Pieniądze i miary', 'lane_money_sub': 'Przepływy, usługi i wskaźniki',
                'quotes': 'cytaty', 'idea': 'jest pomysł', 'top': 'Najważniejsze problemy',
                'top_sub': 'Posortowane wg rocznej straty, a bez wyceny — wg liczby powiązań i cytatów.',
                'ideas': 'Propozycje rozwiązań', 'ideas_sub': 'Rozwiązania powiązane z problemami w grafie.',
                'step': 'Krok procesu', 'here': 'W tym kroku', 'no_value': 'brak wyceny',
            },
            'types': {'company': 'firma', 'department': 'dział', 'person': 'osoba', 'process': 'proces', 'system': 'system',
                      'service': 'usługa', 'metric': 'wskaźnik', 'money_flow': 'przepływ pieniędzy', 'problem': 'problem',
                      'solution': 'rozwiązanie', 'trial': 'pilotaż', 'DataSource': 'źródło danych'},
            'kinds': {'table': 'tabela', 'column': 'kolumna', 'document': 'dokument', 'join': 'połączenie tabel'},
            'rels': {'part_of': 'część', 'works_in': 'pracuje w', 'owns': 'prowadzi', 'decides_on': 'decyduje o',
                     'uses': 'używa', 'feeds': 'zasila', 'delivers': 'dostarcza', 'measures': 'mierzy',
                     'from': 'z', 'to': 'do', 'affects': 'dotyka', 'caused_by': 'wynika z',
                     'addresses': 'rozwiązuje', 'tests': 'testuje'},
        },
    },
    'en': {
        'title': 'Company map', 'map': 'Map', 'process': 'Process map', 'problems': 'Problems', 'gaps': 'To ask',
        'find': 'Search…', 'fit': 'Fit', 'structure': 'Org structure', 'sections': 'Columns',
        'structure_title': 'Also show organisational links (PART_OF, WORKS_IN)',
        'sections_title': 'Toggle between Obsidian-style force graph and typed columns',
        'filter_all': 'All', 'filter_top3': 'Top 3 problems', 'filter_problems': 'Problems',
        'filter_processes': 'Processes', 'filter_people': 'People', 'filter_systems': 'Systems & data',
        'empty': 'The model is empty. The map appears with the first nodes.', 'no_problems': 'No problems yet.',
        'no_gaps': 'No gaps.', 'loss_unknown': 'unknown', 'whole_company': 'Whole company',
        'gaps_intro': 'What we do not know yet. The agent turns this into questions for the visit.', 'none': 'unknown', 'pending': 'being verified', 'per_year': 'per year',
        'annual_loss': 'Annual loss', 'annual_gain': 'Possible annual gain', 'frequency': 'Frequency',
        'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
        'unit_of_occurrence': 'One occurrence is', 'evidence': 'How we know',
        'basis': {'stated': 'stated', 'document': 'document', 'data': 'data', 'estimate': 'agent estimate'},
        'verdict': {'confirmed': 'confirmed', 'unverified': 'unverified', 'artifact': 'wrong number'},
        'ui': {
            'none': 'no value yet', 'proposed': 'agent proposal', 'close': 'Close', 'values': 'Numbers', 'links': 'Links',
            'data': 'Data', 'said': 'How we know', 'loose': 'Not linked:', 'gaps_label': 'To ask',
            'links_count': 'links', 'show_on_map': 'Show on graph', 'show_on_process': 'Show on process map',
            'sections': {'problems': 'Problems', 'processes': 'Processes', 'people': 'People & departments',
                         'systems': 'Systems & data', 'money': 'Money, metrics & objects'},
            'process': {
                'empty': 'No process steps in the model yet. Add process entities (category: process) with journey_step to see the process flow.',
                'path_label': 'Process path', 'path_sub': 'Linear process steps derived from the Relate graph. Click any tile to inspect links and quotes.',
                'off_title': 'Outside the path', 'off_sub': 'Company-wide or not assigned to a step',
                'lane_pain': 'Where it hurts', 'lane_pain_sub': 'Problems linked to steps',
                'lane_proc': 'Processes', 'lane_proc_sub': 'Activities in this step',
                'lane_people': 'People & depts', 'lane_people_sub': 'Owners and deciders',
                'lane_behind': 'Across the company',
                'lane_sys': 'Systems & data', 'lane_sys_sub': 'Tools and data sources',
                'lane_sys_rest': 'Other systems & sources',
                'lane_money': 'Money & metrics', 'lane_money_sub': 'Flows, services and metrics',
                'quotes': 'quotes', 'idea': 'solution idea', 'top': 'Top problems',
                'top_sub': 'Ranked by annual loss, or by links and citations when unvalued.',
                'ideas': 'Proposed solutions', 'ideas_sub': 'Solutions linked to problems in the graph.',
                'step': 'Process step', 'here': 'In this step', 'no_value': 'no value yet',
            },
            'types': {'company': 'company', 'department': 'department', 'person': 'person', 'process': 'process', 'system': 'system',
                      'service': 'service', 'metric': 'metric', 'money_flow': 'money flow', 'problem': 'problem',
                      'solution': 'solution', 'trial': 'trial', 'DataSource': 'data source'},
            'kinds': {},
            'rels': {r: r.replace('_', ' ') for r in ['part_of', 'works_in', 'owns', 'decides_on', 'uses', 'feeds',
                                                      'delivers', 'measures', 'from', 'to', 'affects', 'caused_by',
                                                      'addresses', 'tests']},
        },
    },
}


def fmt(e, mode, L):
    """One value as plain text: a number with its unit, or why there is none."""
    if (not e or not number(e.get('low')) or not number(e.get('high'))
            or e['low'] > e['high'] or e.get('verdict') == 'artifact'):
        return L['none']
    if mode == 'client' and (e.get('review') != 'approved' or e.get('verdict') != 'confirmed'):
        return L['pending']
    num = (lambda x: f'{x:,.0f}'.replace(',', ' ') if abs(x) >= 1000 else f'{x:g}')
    amount = num(e['low']) if e['low'] == e['high'] else f'{num(e["low"])}–{num(e["high"])}'
    unit = str(e.get('unit', ''))
    if e.get('computed_from'):  # "PLN/visit × visits/year" reads as "PLN per year"
        unit = f'{unit.replace("/", " ").split()[0]} {L["per_year"]}'
    return f'{amount} {unit}'


def render(client, graph, mode, lang):
    """Build presentation collections directly from graph queries; never export a model snapshot."""
    L = {**LABELS.get(lang, LABELS['en'])}
    esc = lambda s: html.escape(str(s), quote=True)
    params = {'work': mode == 'work'}
    shown = {}
    for row in graph.query('''MATCH (n:FdeNode)
            WHERE NOT 'value' IN labels(n) AND n.review <> 'rejected'
            AND ($work OR (n.review = 'approved' AND NOT 'source' IN labels(n)))
            RETURN properties(n) AS node, labels(n) AS labels ORDER BY n.name, n.id''', params):
        node = row['node']
        shown[node['id']] = {**node, 'type': next(label for label in row['labels'] if label != 'FdeNode')}

    values = {}
    for row in graph.query('''MATCH (p:problem)-[r:HAS_VALUE]->(v:value)
            WHERE p.review <> 'rejected' AND v.review <> 'rejected'
            AND (r.review IS NULL OR r.review <> 'rejected')
            AND ($work OR (p.review = 'approved' AND v.review = 'approved' AND v.verdict = 'confirmed'))
            RETURN p.id AS problem, properties(v) AS value ORDER BY v.kind, v.id''', params):
        if row['problem'] in shown:
            values.setdefault((row['problem'], row['value']['kind']), []).append(row['value'])

    displayed = {**shown}
    for components in values.values():
        for value in components:
            displayed[value['id']] = {**value, 'type': 'value'}
    citations = {}
    for row in graph.query('''MATCH (n:FdeNode)-[r:SOURCED_FROM]->(s:source)
            WHERE s.review <> 'rejected' AND (r.review IS NULL OR r.review <> 'rejected')
            RETURN n.id AS id, s.id AS source, s.name AS name, s.kind AS kind,
                   s.date AS date, s.provenance AS provenance, r.quote AS quote'''):
        if row['id'] in displayed and (mode == 'work' or displayed[row['id']]['type'] == 'value'):
            citations.setdefault(row['id'], []).append(dict(row))

    links = []
    for row in graph.query('''MATCH (a:FdeNode)-[r]->(b:FdeNode)
            WHERE r.review IS NULL OR r.review <> 'rejected'
            RETURN a.id AS s, type(r) AS r, b.id AS t'''):
        if row['s'] in displayed and row['t'] in displayed:
            links.append(dict(row))
    def component(problem, kind):
        candidates = values.get((problem, kind), [])
        if len(candidates) != 1:
            return None
        value = candidates[0]
        return value if (number(value.get('low')) and number(value.get('high'))
                         and value['low'] <= value['high'] and value.get('verdict') != 'artifact') else None

    losses = {i: ValueNode.annual_loss({kind: value for kind in VALUE_KEYS if (value := component(i, kind))})
              for i, n in shown.items() if n['type'] == 'problem'}
    problems = sorted((n for n in shown.values() if n['type'] == 'problem'),
                      key=lambda n: (losses[n['id']] is None,
                                     -losses[n['id']]['low'] if losses[n['id']] is not None else 0, n['name']))

    company = next((n['name'] for n in shown.values() if n.get('category') == 'company'), client.name)

    def trust(value):
        return ' · '.join((L['basis'].get(value.get('basis'), '?'), L['verdict'].get(value.get('verdict'), '?')))

    def amount(problem):
        loss = losses[problem]
        return f'<span class="amount">{esc(fmt(loss, mode, L))}</span>' if loss else f'<span class="muted">{L["loss_unknown"]}</span>'

    def card(problem):
        rows = ''
        for kind in VALUE_KEYS:
            for value in values.get((problem['id'], kind), []):
                quotes = ''.join(f'<blockquote>„{esc(c["quote"])}”<small>{esc(c["name"])} · {esc(c["provenance"])}</small></blockquote>'
                                 for c in citations.get(value['id'], []))
                rows += f'<p>{L[kind]}: <b>{esc(fmt(value, mode, L))}</b> <small>{esc(trust(value))}</small></p>{quotes}'
        rows += ''.join(f'<p>{L[key]}: {esc(problem[key])}</p>' for key in ('unit_of_occurrence', 'baseline')
                        if problem.get(key) and not (key == 'baseline' and ProblemNode.missing_baseline(problem)))
        symptom = f'<p>„{esc(problem["symptom"])}”</p>' if problem.get('symptom') else ''
        return (f'<article class="card" data-id="{esc(problem["id"])}"><h2><button type="button" data-node="{esc(problem["id"])}">'
                f'{esc(problem["name"])}</button><span class="loss"><small>{L["annual_loss"]}</small>{amount(problem["id"])}</span></h2>{symptom}'
                + (f'<details><summary>{L["evidence"]}</summary>{rows}</details>' if rows else '') + '</article>')

    tab = lambda view, label, count='': (f'<button type="button" role="tab" data-view="{view}" aria-selected="{str(view == "map").lower()}">'
                                         f'{label}{f" {count}" if count else ""}</button>')
    gap_tab = gap_view = ''
    node_gaps = {}
    if mode == 'work':
        gaps = EngagementWorkflow(graph).gap_items()
        gap_tab = tab('gaps', L['gaps'], len(gaps))
        texts, groups = GAP_TEXT.get(lang, GAP_TEXT['en']), {problem['id']: [] for problem in problems}  # costliest problem first
        for gap in gaps:
            words = {**gap, 'kind': L.get(gap.get('kind'), ''), 'basis': L.get('only', L['basis']).get(gap.get('basis'), '')}
            groups.setdefault(gap['id'], []).append(texts[gap['code']].format(**words))
        node_gaps = {nid: list(items) for nid, items in groups.items() if nid is not None and items}
        groups[None] = groups.pop(None, [])  # the whole company last
        sections = ''
        for node, items in groups.items():
            if items:
                title = (f'<button type="button" data-node="{esc(node)}">{esc(shown[node]["name"])}</button> '
                         f'<small>{L["ui"]["types"].get(shown[node].get("category") or shown[node]["type"], "")}</small>') if node else L['whole_company']
                sections += f'<section class="card"><h2><span>{title}</span></h2><ul>{"".join(f"<li>{esc(item)}</li>" for item in items)}</ul></section>'
        gap_view = f'<div id="gaps" class="view" hidden><div class="page"><p class="muted">{L["gaps_intro"] if gaps else L["no_gaps"]}</p>{sections}</div></div>'

    def record(i, n):
        loss = losses.get(i)
        return {
            'id': i, 'name': n['name'], 'type': n['type'], 'category': n.get('category', ''), 'kind': n.get('kind', ''),
            'review': n.get('review'), 'role': n.get('role', ''), 'summary': n.get('summary', ''),
            'description': n.get('description', ''), 'body': n.get('body', ''), 'on': n.get('on', ''),
            'journey_step': n.get('journey_step'), 'symptom': n.get('symptom', ''),
            'access': n.get('access', ''), 'influence': n.get('influence', ''), 'definition': n.get('definition', ''),
            'amount': fmt(loss, mode, L) if loss else None,
            'loss_low': loss['low'] if loss else None,
            'sources': citations.get(i, []),
            'gaps': node_gaps.get(i, []),
            **({'value': fmt(n, mode, L), 'trust': trust(n), 'basis': n.get('basis', ''), 'verdict': n.get('verdict', '')}
               if n['type'] == 'value' else {}),
        }

    data = {'mode': mode, 'company': company, 'ui': {**L['ui'], 'value_kinds': {kind: L[kind] for kind in VALUE_KEYS}},
            'nodes': [record(i, n) for i, n in displayed.items()], 'edges': links}
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    asset = lambda name: (ASSETS / name).read_text(encoding='utf-8')
    cards = ''.join(card(problem) for problem in problems) or f'<p class="muted">{L["no_problems"]}</p>'
    filters = ''.join(
        f'<option value="{val}">{esc(L[key])}</option>'
        for val, key in (('all', 'filter_all'), ('top3', 'filter_top3'), ('problem', 'filter_problems'),
                         ('process', 'filter_processes'), ('person', 'filter_people'), ('system', 'filter_systems'))
    )
    return f"""<!doctype html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(company)} — {L["title"]}</title><style>
{asset("map.css")}</style></head><body>
<header class="bar"><h1>{esc(company)}</h1><nav role="tablist">{tab("map", L["map"])}{tab("process", L["process"])}{tab("problems", L["problems"], len(problems))}{gap_tab}</nav>
<div class="tools"><input id="find" type="search" placeholder="{L["find"]}" aria-label="{L["find"]}"><select id="filter" aria-label="{L["filter_all"]}">{filters}</select><button type="button" id="layout" aria-pressed="false" title="{esc(L["sections_title"])}">{L["sections"]}</button><button type="button" id="structure" aria-pressed="false" title="{esc(L["structure_title"])}">{L["structure"]}</button><button type="button" id="fit">{L["fit"]}</button></div></header>
<div id="map" class="view"><div id="stage"><svg id="graph"><defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerUnits="userSpaceOnUse" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1.5L9 5L0 8.5z"/></marker></defs></svg>
<div id="legend" class="g-legend" hidden></div><p class="empty" id="nothing" hidden>{L["empty"]}</p><aside id="info" hidden></aside></div><div id="loose" hidden></div></div>
<div id="process" class="view" hidden></div>
<div id="problems" class="view" hidden><div class="page">{cards}</div></div>
{gap_view}
<script id="data" type="application/json">{payload}</script>
<script>
{asset("map.js")}</script>
<script>
{asset("process.js")}</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path)
    ap.add_argument('--mode', choices=['work', 'client'], default='work')
    ap.add_argument('--check', action='store_true', help='print discovery gaps only')
    ap.add_argument('--stage', action='store_true', help='print the work stage and next step (JSON line + sentence), write nothing')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    client = args.client.resolve()
    try:
        cfg = json.loads((client / 'fde.json').read_text(encoding='utf-8')) if (client / 'fde.json').exists() else {}
        if not client.is_dir() or (not (client / 'fde.json').is_file() and not workspace.exists(client)):
            raise ValueError(f'{client} is not an FDE client; create it from templates/client first')
        lang = cfg.get('language', 'pl')
        with workspace.open_graph(client) as graph:
            if args.stage:
                stage = EngagementWorkflow(graph).stage(lang=lang, **workspace.visit_files(client))
                print(json.dumps(stage, ensure_ascii=False))
                print(stage['sentence'])
                return 0
            gaps = EngagementWorkflow(graph).gaps()
            print(f'{len(gaps)} gaps')
            if args.check:
                for gap in gaps:
                    print('GAP    ', gap)
                return 0
            document = render(client, graph, args.mode, lang)
        out = args.out or client / 'view' / ('index.html' if args.mode == 'work' else 'client.html')
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(document, encoding='utf-8')
        print(f'Written {out}')
        return 0
    except Exception as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
