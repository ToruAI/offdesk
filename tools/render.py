#!/usr/bin/env python3
"""Render a client's Relate graph as an offline HTML view.

Usage:
  uv run python tools/render.py <client-dir>                 # FDE work view
  uv run python tools/render.py <client-dir> --mode client   # approved, confirmed values
  uv run python tools/render.py <client-dir> --check         # read-only validation and gaps
  uv run python tools/render.py <client-dir> --stage         # read-only JSON stage + sentence

The graph lives in <client-dir>/graph/. The former --json snapshot export is removed;
use Graph.query() for native Cypher reads.
"""
import argparse
import html
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

if __package__:
    from . import workspace
    from .ontology.integrity import ModelIntegrity
    from .ontology.qualification import ProblemQualification
    from .workflow import EngagementWorkflow
    from .ontology.nodes.value import VALUE_KEYS, number
else:
    import workspace
    from ontology.integrity import ModelIntegrity
    from ontology.qualification import ProblemQualification
    from workflow import EngagementWorkflow
    from ontology.nodes.value import VALUE_KEYS, number

FRAMEWORK = Path(__file__).resolve().parent.parent

LABELS = {
    'pl': {'lane_problems': 'Problemy', 'lane_steps': 'Kroki', 'lane_people': 'Kto prowadzi', 'lane_systems': 'Systemy', 'no_steps': 'Brak procesów: dodaj kroki, żeby narysować mapę.', 'title': 'Mapa firmy', 'work': 'widok roboczy FDE', 'client': 'widok dla klienta',
           'problems': 'Problemy i ich wartość', 'graph': 'Mapa firmy', 'gaps': 'Luki: o to warto zapytać',
           'nodes': 'węzłów', 'links': 'powiązań', 'sources': 'źródeł', 'none': 'nieznane',
           'pending': 'w trakcie weryfikacji', 'annual_loss': 'Roczna strata', 'annual_gain': 'Możliwy zysk rocznie',
           'frequency': 'Częstość', 'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
           'unit_of_occurrence': 'Jedno wystąpienie to', 'stage': 'etap', 'symptom': 'Objaw słowami klienta',
           'evidence': 'Dowody', 'select': 'Kliknij węzeł na mapie, żeby zobaczyć szczegóły.', 'no_problems': 'Brak problemów.',
           'generated': 'Wygenerowano', 'legend': 'Ramka ciągła: zatwierdzone przez FDE. Ramka przerywana: propozycja agenta. Wielkość koła: roczna strata.'},
    'en': {'lane_problems': 'Problems', 'lane_steps': 'Steps', 'lane_people': 'Who runs it', 'lane_systems': 'Systems', 'no_steps': 'No processes yet: add steps to draw the map.', 'title': 'Company map', 'work': 'FDE work view', 'client': 'client view',
           'problems': 'Problems and value', 'graph': 'Company map', 'gaps': 'Gaps: worth asking about',
           'nodes': 'nodes', 'links': 'links', 'sources': 'sources', 'none': 'unknown',
           'pending': 'being verified', 'annual_loss': 'Annual loss', 'annual_gain': 'Possible annual gain',
           'frequency': 'Frequency', 'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
           'unit_of_occurrence': 'One occurrence is', 'stage': 'stage', 'symptom': 'Symptom in client words',
           'evidence': 'Evidence', 'select': 'Click a node on the map to see details.', 'no_problems': 'No problems yet.',
           'generated': 'Generated', 'legend': 'Solid frame: approved by the FDE. Dashed frame: agent proposal. Circle size: annual loss.'},
}
COLORS = {'company': '#111827', 'department': '#2563eb', 'person': '#7c3aed', 'process': '#0891b2',
          'system': '#64748b', 'service': '#059669', 'metric': '#ca8a04', 'money_flow': '#16a34a',
          'problem': '#dc2626', 'solution': '#ea580c', 'trial': '#db2777', 'source': '#9ca3af', 'value': '#ca8a04'}



def fmt(e, mode, L):
    if (not e or not number(e.get('low')) or not number(e.get('high'))
            or e['low'] > e['high'] or e.get('verdict') == 'artifact'):
        return f'<span class="muted">{L["none"]}</span>'
    if mode == 'client' and (e.get('review') != 'approved' or e.get('verdict') != 'confirmed'):
        return f'<span class="muted">{L["pending"]}</span>'
    lo, hi = e['low'], e['high']
    num = (lambda x: f'{x:,.0f}'.replace(',', ' ') if abs(x) >= 1000 else f'{x:g}')
    val = num(lo) if lo == hi else f'{num(lo)}–{num(hi)}'
    tag = '' if mode == 'client' else f' <span class="tag {html.escape(str(e.get("verdict", "unverified")))}">{html.escape(str(e.get("review", "proposed")))} · {html.escape(str(e.get("basis", "?")))} · {html.escape(str(e.get("verdict", "unverified")))}</span>'
    return f'{html.escape(val)} {html.escape(str(e.get("unit", "")))}{tag}'


def blueprint(shown, edges, losses, mode, L):
    """Service-blueprint map: problems above the process steps, people and systems in lanes below."""
    esc = lambda s: html.escape(str(s), quote=True)
    procs = [i for i, n in shown.items() if n['type'] == 'process']
    procs.sort(key=lambda i: (shown[i].get('journey_step') is None, shown[i].get('journey_step') or 0, shown[i]['name']))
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
    people, systems = placed('person', 'OWNS', True), placed('system', 'USES', False)
    problems = [a for a in shown if shown[a]['type'] == 'problem']
    width = x0 + max(len(procs), len(people), len(systems), 1) * col + 20
    svg = [f'<svg class="bp" viewBox="0 0 {width} 620" width="{width}" height="620" role="img">',
           '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#1f2937"/></marker></defs>']
    for key, label in (('problem', L['lane_problems']), ('step', L['lane_steps']), ('person', L['lane_people']), ('system', L['lane_systems'])):
        svg.append(f'<text x="8" y="{ly[key] + 36}" class="lane">{esc(label)}</text>')
    def box(i, x, y, sub):
        n = shown[i]; dash = ' prop' if n.get('review') == 'proposed' and mode == 'work' else ''
        t = n['name'] if len(n['name']) <= 28 else n['name'][:27] + '…'
        return (f'<g class="node{dash}" data-id="{esc(i)}"><rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10"/>'
                f'<text x="{x + cw / 2}" y="{y + 27}" class="t">{esc(t)}</text><text x="{x + cw / 2}" y="{y + 46}" class="s">{esc((sub or "")[:34])}</text></g>')
    def curve(x1, y1, x2, y2, cls='ln'):
        m = (y1 + y2) / 2
        return f'<path class="{cls}" d="M{x1},{y1} C{x1},{m} {x2},{m} {x2},{y2}"/>'
    ppos = {p: x0 + k * col for k, p in enumerate(people)}
    spos = {s: x0 + k * col for k, s in enumerate(systems)}
    for a, r, b in edges:
        if r == 'OWNS' and a in ppos and b in pos:
            svg.append(curve(pos[b] + cw / 2, ly['step'] + ch, ppos[a] + cw / 2, ly['person']))
        if r == 'USES' and a in pos and b in spos:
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
    top = max([v['low'] for v in losses.values() if v is not None] + [1])
    slot = {}
    for i in problems:
        tgt = next((b for a, r, b in edges if a == i and r == 'AFFECTS' and b in pos), None)
        if tgt is None:
            continue
        e = losses.get(i)
        known = e is not None
        rad = 10 + 22 * math.sqrt(max(e['low'], 0) / top) if known else 14
        k = slot.get(tgt, 0); slot[tgt] = k + 1
        cx, cy = pos[tgt] + cw / 2 + k * 70, ly['problem'] + 40
        amount = html.unescape(re.sub('<[^>]+>', '', fmt(e, mode, L).split(' <span')[0])) if known else L['none']
        svg.append(curve(cx, cy + rad, pos[tgt] + cw / 2, ly['step'], 'pl'))
        svg.append(f'<g class="bub{"" if known else " unk"}" data-id="{esc(i)}"><circle cx="{cx}" cy="{cy}" r="{rad:.1f}"/>'
                   f'<text x="{cx}" y="{cy - rad - 22}" class="pt">{esc(shown[i]["name"][:30])}</text>'
                   f'<text x="{cx}" y="{cy - rad - 7}" class="pa">{esc(amount)}</text></g>')
    svg.append('</svg>')
    return ''.join(svg)


def render(client, graph, mode, lang):
    """Build presentation collections directly from graph queries; never export a model snapshot."""
    L = LABELS.get(lang, LABELS['en'])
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
    edges = [(edge['s'], edge['r'], edge['t']) for edge in links]
    company = next((n['name'] for n in shown.values() if n['type'] == 'company'), client.name)
    logo_path = FRAMEWORK / 'assets' / 'toruai-logo.svg'
    logo = logo_path.read_text(encoding='utf-8') if logo_path.exists() else ''
    if '<svg' in logo:
        logo = logo[logo.index('<svg'):]

    def component(problem, kind):
        candidates = values.get((problem, kind), [])
        if len(candidates) != 1:
            return None
        value = candidates[0]
        return value if (number(value.get('low')) and number(value.get('high'))
                         and value['low'] <= value['high'] and value.get('verdict') != 'artifact') else None

    losses = {i: component(i, 'annual_loss') for i, n in shown.items() if n['type'] == 'problem'}
    problems = sorted((n for n in shown.values() if n['type'] == 'problem'),
                      key=lambda n: (losses[n['id']] is None,
                                     -losses[n['id']]['low'] if losses[n['id']] is not None else 0, n['name']))

    def evidence(value):
        items = ''.join(f'<blockquote>{esc(c["quote"])}<br><small>{esc(c["name"])}'
                        f' · {esc(c["kind"])} · {esc(c["date"])} · {esc(c["provenance"])}</small></blockquote>'
                        for c in citations.get(value['id'], []))
        return f'<p class="muted">{esc(value.get("basis", "unknown"))} · {esc(value.get("verdict", "unverified"))}</p>{items}'

    cards = []
    for n in problems:
        rows = ''
        for kind in VALUE_KEYS:
            components = values.get((n['id'], kind), [])
            estimates = ''.join(f'<div data-id="{esc(v["id"])}">{fmt(v, mode, L)}{evidence(v)}</div>' for v in components)
            rows += f'<div><dt>{L[kind]}</dt><dd>{estimates or fmt(None, mode, L)}</dd></div>'
        extra = ''.join(f'<p><b>{L[k]}:</b> {esc(n.get(k) or L["none"])}</p>'
                        for k in ('unit_of_occurrence', 'baseline', 'symptom'))
        status = '' if mode == 'client' else f'<span class="tag {esc(n.get("review"))}">{esc(n.get("review"))}</span> '
        cards.append(f'<article class="card" data-id="{esc(n["id"])}"><h3>{status}{esc(n["name"])} <small>{L["stage"]}: {esc(n.get("stage", "open"))}</small></h3><dl>{rows}</dl>{extra}</article>')
    data = {'nodes': [
        {'id': i, 'name': n['name'], 'type': n['type'], 'review': n.get('review'),
         'summary': n.get('summary', ''), 'body': n.get('body', ''),
         'sources': citations.get(i, []), 'color': COLORS[n['type']],
         'value': fmt(n, mode, L) if n['type'] == 'value' else '',
         'basis': n.get('basis', ''), 'verdict': n.get('verdict', '')}
        for i, n in displayed.items()], 'edges': links}
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    gap_html = ''
    if mode == 'work':
        gaps = ProblemQualification(graph).gaps()
        gap_html = f'<section><h2>{L["gaps"]} ({len(gaps)})</h2><ul>' + ''.join(f'<li>{esc(x)}</li>' for x in gaps) + '</ul></section>'
    n_sources = len({c['source'] for entries in citations.values() for c in entries})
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
<section><div class="stats"><div><b>{len(data["nodes"])}</b>{L["nodes"]}</div><div><b>{len(data["edges"])}</b>{L["links"]}</div><div><b>{len(problems)}</b>{L["problems"].split()[0].lower()}</div><div><b>{n_sources}</b>{L["sources"]}</div></div></section>
<section><h2>{L["problems"]}</h2>{"".join(cards) or f"<p class=muted>{L['no_problems']}</p>"}</section>
<section><h2>{L["graph"]}</h2><div class="mapwrap"><div class="bpwrap">{blueprint(shown, edges, losses, mode, L)}</div><div id="detail"><p class="muted">{L["select"]}</p></div></div>
<p class="muted" style="font-size:12px">{L["legend"] if mode == "work" else ""}</p></section>
{gap_html}</main><footer>FDE Framework · ToruAI · {L["generated"]} {date.today().isoformat()}</footer>
<script id="data" type="application/json">{payload}</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),byId=new Map(D.nodes.map(n=>[n.id,n]));
function esc(s){{return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c])}}
function show(id){{const n=byId.get(id);if(!n)return;const rel=D.edges.filter(e=>(e.s===id||e.t===id)&&e.r!=='SOURCED_FROM').map(e=>'<li>'+(e.s===id?esc(e.r)+' → '+esc((byId.get(e.t)||{{}}).name):esc((byId.get(e.s)||{{}}).name)+' — '+esc(e.r))+'</li>').join('');
const src=(n.sources||[]).map(s=>'<blockquote>„'+esc(s.quote)+'”<br><small>'+esc(s.name)+' · '+esc(s.kind)+' · '+esc(s.date)+' · '+esc(s.provenance)+'</small></blockquote>').join('');
document.getElementById('detail').innerHTML='<h3>'+esc(n.name)+'</h3><p class=muted>'+esc(n.type)+(n.review?' · '+esc(n.review):'')+'</p><p>'+esc(n.summary)+'</p>'+(n.value?'<p>'+n.value+'</p><p>'+esc(n.basis)+' · '+esc(n.verdict)+'</p>':'')+(rel?'<ul>'+rel+'</ul>':'')+src+(n.body?'<p style="white-space:pre-wrap">'+esc(n.body)+'</p>':'');
document.querySelectorAll('[data-id]').forEach(x=>x.classList.toggle('sel',x.dataset.id===id))}}
document.querySelectorAll('[data-id]').forEach(x=>x.addEventListener('click',event=>{{event.stopPropagation();show(x.dataset.id)}}));
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path)
    ap.add_argument('--mode', choices=['work', 'client'], default='work')
    ap.add_argument('--check', action='store_true', help='print errors, warnings and gaps only')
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
                return 1 if stage['model_errors'] else 0
            errors, warnings = ModelIntegrity(graph).validate()
            gaps = ProblemQualification(graph).gaps()
            print(f'{len(errors)} errors, {len(warnings)} warnings, {len(gaps)} gaps')
            for error in errors:
                print('ERROR  ', error)
            for warning in warnings:
                print('WARNING', warning)
            if args.check:
                for gap in gaps:
                    print('GAP    ', gap)
                return 1 if errors else 0
            if errors:
                return 1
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
