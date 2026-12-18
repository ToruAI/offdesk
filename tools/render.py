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
PROVENANCE = {'SOURCED_FROM', 'HAS_VALUE', 'STEMS_FROM', 'JOINS'}  # links of the record, not of the company

LABELS = {
    'pl': {
        'title': 'Mapa firmy', 'map': 'Mapa', 'process': 'Mapa procesu', 'problems': 'Problemy', 'gaps': 'Do zapytania',
        'find': 'Szukaj…', 'fit': 'Reset widoku', 'zoom_in': 'Przybliż', 'zoom_out': 'Oddal',
        'structure': 'Struktura działów', 'sections': 'Kolumny',
        'structure_title': 'Pokaż też relacje organizacyjne (kto w jakim dziale pracuje)',
        'sections_title': 'Przełącz układ między ścieżką procesu a kolumnami wg typu',
        'filter_all': 'Cały graf', 'filter_top3': 'Top 3 problemy',
        'filter_proc_sys': 'Proces i systemy', 'filter_people_org': 'Ludzie i działy',
        'gap_cats': {'all': 'Wszystkie', 'numbers': 'Brakujące liczby', 'verify': 'Do weryfikacji', 'owner': 'Odpowiedzialność', 'widen': 'Poszerzenie'},
        'ask_agent': 'Zapytaj w czacie →', 'copy_q': 'Kopiuj', 'copied': 'Skopiowano',
        'probs_summary': 'Problemów: {total} · z wyceną: {valued} · bez wyceny: {unvalued}',
        'show_on_map': 'Pokaż na grafie', 'show_on_process': 'Mapa procesu',
        'empty': 'Model jest pusty. Mapa pojawi się po pierwszych węzłach.', 'no_problems': 'Brak problemów.',
        'no_gaps': 'Brak luk.', 'loss_unknown': 'jeszcze nieznana', 'whole_company': 'Cała firma',
        'gaps_intro': 'Tego jeszcze nie wiemy. Agent układa z tego pytania na wizytę.',
        'only': {'stated': 'z rozmowy', 'estimate': 'z szacunku agenta'}, 'none': 'nieznane', 'pending': 'w trakcie weryfikacji', 'per_year': 'rocznie', 'per_period': 'w liczonym okresie', 'period_loss': 'Strata, nie roczna',
        'annual_loss': 'Roczna strata', 'annual_gain': 'Możliwy zysk rocznie', 'frequency': 'Częstość',
        'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
        'unit_of_occurrence': 'Jedno wystąpienie to', 'evidence': 'Skąd to wiemy',
        'basis': {'stated': 'powiedziane', 'document': 'dokument', 'data': 'dane', 'estimate': 'szacunek agenta'},
        'verdict': {'confirmed': 'potwierdzone', 'unverified': 'niepotwierdzone', 'artifact': 'błędna liczba'},
        'ui': {
            'none': 'brak wyceny', 'proposed': 'propozycja agenta', 'in_places': 'w {n} miejscach', 'close': 'Zamknij', 'values': 'Liczby', 'links': 'Powiązania', 'link_sources': 'skąd to wiemy ({n})', 'more_links': 'Więcej powiązań', 'more_links_hint': 'Linie, które przecinają inne. Widać je też po wskazaniu elementu.',
            'ask_agent': 'Zapytaj agenta', 'ask_about': 'Powiedz mi więcej o „{name}”: co wiemy na pewno i o co warto dopytać?',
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
        'find': 'Search…', 'fit': 'Reset view', 'zoom_in': 'Zoom in', 'zoom_out': 'Zoom out',
        'structure': 'Org structure', 'sections': 'Columns',
        'structure_title': 'Also show organisational links (PART_OF, WORKS_IN)',
        'sections_title': 'Toggle between process backbone and typed columns',
        'filter_all': 'Full graph', 'filter_top3': 'Top 3 problems',
        'filter_proc_sys': 'Process & systems', 'filter_people_org': 'People & org',
        'gap_cats': {'all': 'All', 'numbers': 'Missing numbers', 'verify': 'Needs verification', 'owner': 'Ownership', 'widen': 'Widen scope'},
        'ask_agent': 'Ask in chat →', 'copy_q': 'Copy', 'copied': 'Copied',
        'probs_summary': 'Problems: {total} · valued: {valued} · unvalued: {unvalued}',
        'show_on_map': 'Show on graph', 'show_on_process': 'Process map',
        'empty': 'The model is empty. The map appears with the first nodes.', 'no_problems': 'No problems yet.',
        'no_gaps': 'No gaps.', 'loss_unknown': 'unknown', 'whole_company': 'Whole company',
        'gaps_intro': 'What we do not know yet. The agent turns this into questions for the visit.', 'none': 'unknown', 'pending': 'being verified', 'per_year': 'per year', 'per_period': 'for the counted period', 'period_loss': 'Loss, not annualized',
        'annual_loss': 'Annual loss', 'annual_gain': 'Possible annual gain', 'frequency': 'Frequency',
        'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
        'unit_of_occurrence': 'One occurrence is', 'evidence': 'How we know',
        'basis': {'stated': 'stated', 'document': 'document', 'data': 'data', 'estimate': 'agent estimate'},
        'verdict': {'confirmed': 'confirmed', 'unverified': 'unverified', 'artifact': 'wrong number'},
        'ui': {
            'none': 'no value yet', 'proposed': 'agent proposal', 'in_places': 'in {n} places', 'close': 'Close', 'values': 'Numbers', 'links': 'Links', 'link_sources': 'how we know ({n})', 'more_links': 'More links', 'more_links_hint': 'Lines that cross other ones. You also see them when you point at an element.',
            'ask_agent': 'Ask the agent', 'ask_about': 'Tell me more about “{name}”: what do we know for sure and what is worth asking?',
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
        unit = f'{unit.replace("/", " ").split()[0]} {L["per_year"] if e.get("per_year", True) else L["per_period"]}'
    return f'{amount} {unit}'


CURRENCY_SIGNS = {'USD': '$', 'EUR': '€', 'GBP': '£'}
SCALES = {'en': ((1e9, 'B'), (1e6, 'M'), (1e3, 'k')), 'pl': ((1e9, ' mld'), (1e6, ' mln'), (1e3, ' tys.'))}


def fmt_short(e, mode, L, lang):
    """A loss for tight places such as map tiles: $649–721M. The exact value stays in fmt()."""
    full = fmt(e, mode, L)
    if full in (L['none'], L['pending']) or e['low'] < 0:
        return full
    lang = lang if lang in SCALES else 'en'

    def scale(x):
        # 999 600 rounds to 1M, not 1000k
        return next(((size, mark) for size, mark in SCALES[lang] if float(f'{x:.3g}') >= size), (1, ''))

    def num(x, size):
        text = f'{float(f"{x / size:.3g}"):g}'
        return text.replace('.', ',') if lang == 'pl' else text

    (low_size, low_mark), (high_size, high_mark) = scale(e['low']), scale(e['high'])
    if e['low'] and e['low'] / high_size >= 0.1:  # one shared scale reads best: $0.9–1.2M
        low_size, low_mark = high_size, high_mark
    low, high = num(e['low'], low_size), num(e['high'], high_size)
    if low == high and low_mark == high_mark:
        amount = f'{high}{high_mark}'
    else:
        amount = f'{low}{low_mark if low_mark != high_mark and e["low"] else ""}–{high}{high_mark}'
    unit = (str(e.get('unit', '')).replace('/', ' ').split() or [''])[0]
    sign = CURRENCY_SIGNS.get(unit)
    amount = f'{sign}{amount}' if sign and lang == 'en' else f'{amount} {unit}'.strip()
    # a one-off loss must not read as an annual one
    return f'{amount}{"/rok" if lang == "pl" else "/yr"}' if e.get('computed_from') and e.get('per_year', True) else amount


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

    links, said = [], {}
    for row in graph.query('''MATCH (a:FdeNode)-[r]->(b:FdeNode)
            WHERE r.review IS NULL OR r.review <> 'rejected'
            RETURN a.id AS s, type(r) AS r, b.id AS t, r.quote AS quote, r.source_id AS source, r.review AS review'''):
        if row['s'] in displayed and row['t'] in displayed:
            if row['r'] in PROVENANCE:
                links.append({k: row[k] for k in ('s', 'r', 't')})
            else:
                said.setdefault((row['s'], row['r'], row['t']), []).append(row)
    for (s, r, t), rows in said.items():  # said by two people: one link with both sources
        link = {'s': s, 'r': r, 't': t}
        if mode == 'work':
            if all(x['review'] == 'proposed' for x in rows):
                link['review'] = 'proposed'
            quotes = {(x['quote'], x['source']): {'quote': x['quote'], 'name': shown[x['source']]['name']} for x in rows if x['quote'] and x['source'] in shown}
            if quotes:
                link['src'] = list(quotes.values())
        links.append(link)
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
        return f'<span class="amount" title="{esc(fmt(loss, mode, L))}">{esc(fmt_short(loss, mode, L, lang))}</span>' if loss else f'<span class="muted">{L["loss_unknown"]}</span>'

    def loss_label(problem):
        loss = losses[problem]
        return L['annual_loss'] if not loss or loss.get('per_year', True) else L['period_loss']

    def card(problem, rank):
        rows = ''
        for kind in VALUE_KEYS:
            for value in values.get((problem['id'], kind), []):
                quotes = ''.join(f'<blockquote>„{esc(c["quote"])}”<small>{esc(c["name"])} · {esc(c["provenance"])}</small></blockquote>'
                                 for c in citations.get(value['id'], []))
                rows += f'<p>{L[kind]}: <b>{esc(fmt(value, mode, L))}</b> <small>{esc(trust(value))}</small></p>{quotes}'
        rows += ''.join(f'<p>{L[key]}: {esc(problem[key])}</p>' for key in ('unit_of_occurrence', 'baseline')
                        if problem.get(key) and not (key == 'baseline' and ProblemNode.missing_baseline(problem)))
        symptom = f'<blockquote class="symptom-q">„{esc(problem["symptom"])}”</blockquote>' if problem.get('symptom') else ''
        affected = [shown[e['t']]['name'] for e in links if e['s'] == problem['id'] and e['r'] in ('AFFECTS', 'CAUSED_BY') and e['t'] in shown][:4]
        owners = [shown[e['s']]['name'] for e in links if e['t'] == problem['id'] and e['r'] in ('OWNS', 'DECIDES_ON') and e['s'] in shown][:2]
        n_quotes = len(citations.get(problem['id'], []))
        pills = ''.join(f'<span class="pill">{esc(x)}</span>' for x in affected)
        pills += ''.join(f'<span class="pill pill-owner">{esc(x)}</span>' for x in owners)
        if n_quotes:
            pills += f'<span class="pill pill-soft">{n_quotes} {esc(L["ui"]["process"]["quotes"])}</span>'
        has_loss = losses[problem['id']] is not None
        loss_cls = 'loss-pill valued' if has_loss else 'loss-pill empty-val'
        actions = (f'<div class="card-acts">'
                   f'<button type="button" class="mini-btn" data-node="{esc(problem["id"])}">{esc(L["show_on_map"])}</button>'
                   f'<button type="button" class="mini-btn" data-proc-node="{esc(problem["id"])}">{esc(L["show_on_process"])}</button>'
                   f'</div>')
        return (f'<article class="card" data-id="{esc(problem["id"])}">'
                f'<h2><span class="prob-title"><span class="rank">#{rank}</span>'
                f'<button type="button" data-node="{esc(problem["id"])}">{esc(problem["name"])}</button></span>'
                f'<span class="{loss_cls}"><small>{loss_label(problem["id"])}</small>{amount(problem["id"])}</span></h2>'
                f'{symptom}'
                + (f'<div class="pill-row">{pills}</div>' if pills else '')
                + actions
                + (f'<details><summary>{L["evidence"]}</summary>{rows}</details>' if rows else '') + '</article>')

    def gap_category(code):
        if code in ('no_value', 'missing_component', 'unit', 'baseline', 'no_source'):
            return 'numbers'
        if code in ('unverified', 'artifact', 'not_confirmed'):
            return 'verify'
        if code in ('no_owner', 'owner_second_hand', 'no_decider'):
            return 'owner'
        return 'widen'

    tab = lambda view, label, count='': (f'<button type="button" role="tab" data-view="{view}" aria-selected="{str(view == "map").lower()}">'
                                         f'{label}{f" {count}" if count else ""}</button>')
    gap_tab = gap_view = ''
    node_gaps = {}
    if mode == 'work':
        gaps = EngagementWorkflow(graph).gap_items()
        gap_tab = tab('gaps', L['gaps'], len(gaps))
        texts, groups = GAP_TEXT.get(lang, GAP_TEXT['en']), {problem['id']: [] for problem in problems}  # costliest problem first
        cat_counts = {'all': len(gaps), 'numbers': 0, 'verify': 0, 'owner': 0, 'widen': 0}
        for gap in gaps:
            words = {**gap, 'kind': L.get(gap.get('kind'), ''), 'basis': L.get('only', L['basis']).get(gap.get('basis'), '')}
            txt = texts[gap['code']].format(**words)
            cat = gap_category(gap['code'])
            cat_counts[cat] += 1
            groups.setdefault(gap['id'], []).append((txt, cat))
        node_gaps = {nid: [t for t, _ in items] for nid, items in groups.items() if nid is not None and items}
        groups[None] = groups.pop(None, [])  # the whole company last
        cat_bar = ''.join(
            f'<button type="button" class="gcat-btn" data-gcat="{k}" aria-pressed="{str(k == "all").lower()}">'
            f'{esc(L["gap_cats"][k])} <small>{cat_counts[k]}</small></button>'
            for k in ('all', 'numbers', 'verify', 'owner', 'widen') if k == 'all' or cat_counts[k]
        )
        sections = ''
        for node, items in groups.items():
            if items:
                node_name = shown[node]['name'] if node else L['whole_company']
                node_type = L['ui']['types'].get(shown[node].get('category') or shown[node]['type'], '') if node else ''
                title = (f'<button type="button" data-node="{esc(node)}">{esc(node_name)}</button> '
                         f'<span class="pill">{esc(node_type)}</span>') if node else f'<span>{esc(L["whole_company"])}</span>'
                rows_html = ''
                for txt, cat in items:
                    ask_prompt = f'{node_name}: {txt}' if node else txt
                    rows_html += (f'<li class="gap-row" data-cat="{cat}">'
                                  f'<span class="gbadge g-{cat}">{esc(L["gap_cats"][cat])}</span>'
                                  f'<span class="gap-txt">{esc(txt)}</span>'
                                  f'<button type="button" class="ask-btn" data-ask="{esc(ask_prompt)}">{esc(L["ask_agent"])}</button>'
                                  f'</li>')
                cats_attr = ' '.join(sorted({c for _, c in items}))
                sections += (f'<section class="card gap-card" data-cats="{cats_attr}">'
                             f'<h2><span class="gap-head">{title}</span><span class="gap-cnt">{len(items)}</span></h2>'
                             f'<ul class="gap-list">{rows_html}</ul></section>')
        gap_view = (f'<div id="gaps" class="view" hidden><div class="page">'
                    f'<div class="page-head"><p class="muted">{L["gaps_intro"] if gaps else L["no_gaps"]}</p>'
                    + (f'<div class="gcat-bar">{cat_bar}</div>' if gaps else '')
                    + f'</div>{sections}</div></div>')

    def record(i, n):
        loss = losses.get(i)
        return {
            'id': i, 'name': n['name'], 'type': n['type'], 'category': n.get('category', ''), 'kind': n.get('kind', ''),
            'review': n.get('review'), 'role': n.get('role', ''), 'summary': n.get('summary', ''),
            'description': n.get('description', ''), 'body': n.get('body', ''), 'on': n.get('on', ''),
            'journey_step': n.get('journey_step'), 'symptom': n.get('symptom', ''),
            'access': n.get('access', ''), 'influence': n.get('influence', ''), 'definition': n.get('definition', ''),
            'amount': fmt(loss, mode, L) if loss else None,
            'amount_short': fmt_short(loss, mode, L, lang) if loss else None,
            'amount_label': L['annual_loss'] if not loss or loss.get('per_year', True) else L['period_loss'],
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
    valued_count = sum(1 for p in problems if losses[p['id']] is not None)
    probs_head = (f'<div class="page-head"><p class="muted">'
                  f'{esc(L["probs_summary"].format(total=len(problems), valued=valued_count, unvalued=len(problems) - valued_count))}'
                  f'</p></div>') if problems else ''
    cards = probs_head + (''.join(card(problem, idx + 1) for idx, problem in enumerate(problems)) or f'<p class="muted">{L["no_problems"]}</p>')
    return f"""<!doctype html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="offdesk-map" content="{workspace.map_code()}">
<title>{esc(company)} — {L["title"]}</title><style>
{asset("map.css")}</style></head><body>
<header class="bar"><h1>{esc(company)}</h1><nav role="tablist">{tab("map", L["map"])}{tab("process", L["process"])}{tab("problems", L["problems"], len(problems))}{gap_tab}</nav>
<div class="tools"><input id="find" type="search" placeholder="{L["find"]}" aria-label="{L["find"]}"><span class="zoom-grp"><button type="button" id="zoomOut" title="{esc(L["zoom_out"])}" aria-label="{esc(L["zoom_out"])}">−</button><button type="button" id="fit" title="{esc(L["fit"])}" aria-label="{esc(L["fit"])}">⌖</button><button type="button" id="zoomIn" title="{esc(L["zoom_in"])}" aria-label="{esc(L["zoom_in"])}">+</button></span></div></header>
<div id="map" class="view"><div id="stage"><svg id="graph"><defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 1.5L9.5 5L0 8.5L2.2 5z"/></marker><marker id="arrow-on" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" orient="auto"><path d="M0 1L10 5L0 9L2.4 5z"/></marker></defs></svg>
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
    ap.add_argument('--lang', choices=['pl', 'en'], help='override UI language (default: fde.json language)')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    client = args.client.resolve()
    try:
        cfg = json.loads((client / 'fde.json').read_text(encoding='utf-8')) if (client / 'fde.json').exists() else {}
        if not client.is_dir() or (not (client / 'fde.json').is_file() and not workspace.exists(client)):
            raise ValueError(f'{client} is not an FDE client; create it from templates/client first')
        lang = args.lang or cfg.get('language', 'en')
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
