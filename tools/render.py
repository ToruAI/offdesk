#!/usr/bin/env python3
"""Render a client folder into one offline HTML view and report gaps.

Usage:
  python3 tools/render.py <client-dir>                 # work view (FDE): everything, with statuses
  python3 tools/render.py <client-dir> --mode client   # client view: approved nodes, confirmed numbers only
  python3 tools/render.py <client-dir> --check         # only print problems and gaps, write nothing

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
    'part_of': ({'department', 'process', 'service', 'system'}, {'company', 'department', 'process'}),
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
    'pl': {'title': 'Mapa firmy', 'work': 'widok roboczy FDE', 'client': 'widok dla klienta',
           'problems': 'Problemy i ich wartość', 'graph': 'Mapa firmy', 'gaps': 'Luki: o to warto zapytać',
           'nodes': 'węzłów', 'links': 'powiązań', 'sources': 'źródeł', 'none': 'brak wyceny',
           'pending': 'w trakcie weryfikacji', 'annual_loss': 'Roczna strata', 'annual_gain': 'Możliwy zysk rocznie',
           'frequency': 'Częstość', 'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
           'unit_of_occurrence': 'Jedno wystąpienie to', 'stage': 'etap', 'symptom': 'Objaw słowami klienta',
           'evidence': 'Dowody', 'select': 'Kliknij węzeł na mapie, żeby zobaczyć szczegóły.', 'no_problems': 'Brak problemów.',
           'generated': 'Wygenerowano', 'legend': 'Kółko pełne: zatwierdzone przez FDE. Kółko przerywane: propozycja agenta.'},
    'en': {'title': 'Company map', 'work': 'FDE work view', 'client': 'client view',
           'problems': 'Problems and value', 'graph': 'Company map', 'gaps': 'Gaps: worth asking about',
           'nodes': 'nodes', 'links': 'links', 'sources': 'sources', 'none': 'no estimate',
           'pending': 'being verified', 'annual_loss': 'Annual loss', 'annual_gain': 'Possible annual gain',
           'frequency': 'Frequency', 'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
           'unit_of_occurrence': 'One occurrence is', 'stage': 'stage', 'symptom': 'Symptom in client words',
           'evidence': 'Evidence', 'select': 'Click a node on the map to see details.', 'no_problems': 'No problems yet.',
           'generated': 'Generated', 'legend': 'Solid circle: approved by the FDE. Dashed circle: agent proposal.'},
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
                if not resolve(nodes, ref or ''):
                    errors.append(f'{nid}: source {ref!r} does not exist')
                if isinstance(s, dict) and not s.get('quote'):
                    warnings.append(f'{nid}: source {ref!r} has no "quote"')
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
        if not v.get('baseline'):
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
.mapwrap{{display:grid;grid-template-columns:1fr 320px;gap:12px}}@media(max-width:820px){{.mapwrap{{grid-template-columns:1fr}}}}
svg#map{{width:100%;height:560px;border:1px solid var(--line);border-radius:10px;background:#fff;touch-action:none}}
#detail{{border:1px solid var(--line);border-radius:10px;padding:12px;font-size:14px;max-height:560px;overflow:auto}}#detail h3{{margin:0 0 6px}}
#detail blockquote{{margin:6px 0;padding-left:8px;border-left:3px solid var(--line);color:#374151}}
.legend{{display:flex;flex-wrap:wrap;gap:10px;font-size:12px;color:var(--muted);margin-top:8px}}.legend i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:middle}}
footer{{color:var(--muted);font-size:12px;text-align:center;padding:16px}}ul{{margin:0;padding-left:20px}}li{{margin:3px 0}}
</style></head><body>
<header>{logo}<h1>{esc(company)}</h1><span class="mode">{L["title"]} · {L[mode]}</span></header><main>
<section><div class="stats"><div><b>{len(graph["nodes"])}</b>{L["nodes"]}</div><div><b>{len(graph["edges"])}</b>{L["links"]}</div><div><b>{len(problems)}</b>{L["problems"].split()[0].lower()}</div><div><b>{n_sources}</b>{L["sources"]}</div></div></section>
<section><h2>{L["problems"]}</h2>{"".join(cards) or f"<p class=muted>{L['no_problems']}</p>"}</section>
<section><h2>{L["graph"]}</h2><div class="mapwrap"><svg id="map"></svg><div id="detail"><p class="muted">{L["select"]}</p></div></div>
<div class="legend">{legend}</div><p class="muted" style="font-size:12px">{L["legend"] if mode == "work" else ""}</p></section>
{gap_html}</main><footer>FDE Framework · ToruAI · {L["generated"]} {date.today().isoformat()}</footer>
<script id="data" type="application/json">{payload}</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),svg=document.getElementById('map'),NS='http://www.w3.org/2000/svg';
const W=()=>svg.clientWidth||900,H=()=>svg.clientHeight||560,byId=new Map(D.nodes.map(n=>[n.id,n]));
D.nodes.forEach((n,i)=>{{const a=i/D.nodes.length*Math.PI*2;n.x=W()/2+Math.cos(a)*200;n.y=H()/2+Math.sin(a)*200;n.vx=0;n.vy=0}});
const E=D.edges.map(e=>({{...e,a:byId.get(e.s),b:byId.get(e.t)}})).filter(e=>e.a&&e.b);
for(let k=0;k<300;k++){{for(const a of D.nodes){{for(const b of D.nodes){{if(a===b)continue;let dx=a.x-b.x,dy=a.y-b.y,d=Math.max(Math.hypot(dx,dy),1),f=2200/(d*d);a.vx+=dx/d*f;a.vy+=dy/d*f}}a.vx+=(W()/2-a.x)*0.004;a.vy+=(H()/2-a.y)*0.004}}
for(const e of E){{let dx=e.b.x-e.a.x,dy=e.b.y-e.a.y,d=Math.max(Math.hypot(dx,dy),1),f=(d-110)*0.02;e.a.vx+=dx/d*f;e.a.vy+=dy/d*f;e.b.vx-=dx/d*f;e.b.vy-=dy/d*f}}
for(const n of D.nodes){{n.x+=n.vx*0.5;n.y+=n.vy*0.5;n.vx*=0.6;n.vy*=0.6;n.x=Math.max(30,Math.min(W()-30,n.x));n.y=Math.max(20,Math.min(H()-20,n.y))}}}}
const el=(t,a)=>{{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e}};
const gE=el('g',{{}}),gN=el('g',{{}});svg.append(gE,gN);
const lines=E.map(e=>{{const l=el('line',{{x1:e.a.x,y1:e.a.y,x2:e.b.x,y2:e.b.y,stroke:'#cbd5e1','stroke-width':e.r==='source'?0.7:1.2,'stroke-dasharray':e.r==='source'?'2 3':''}});const t=el('title',{{}});t.textContent=e.a.title+' — '+e.r+' → '+e.b.title;l.append(t);gE.append(l);return l}});
function esc(s){{return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c])}}
function show(n){{const out=E.filter(e=>e.a===n).map(e=>'<li>'+esc(e.r)+' → '+esc(e.b.title)+'</li>').join(''),inc=E.filter(e=>e.b===n).map(e=>'<li>'+esc(e.a.title)+' — '+esc(e.r)+'</li>').join('');
const src=(n.sources||[]).map(s=>'<blockquote>'+esc(s[1]||'')+'<br><small>'+esc(s[0])+'</small></blockquote>').join('');
document.getElementById('detail').innerHTML='<h3>'+esc(n.title)+'</h3><p class=muted>'+esc(n.type)+(n.review?' · '+esc(n.review):'')+'</p><p>'+esc(n.summary)+'</p>'+(out||inc?'<ul>'+out+inc+'</ul>':'')+src+'<p style="white-space:pre-wrap">'+esc(n.body)+'</p>';
circles.forEach(c=>c.setAttribute('stroke-width',c.__n===n?4:1.5));lines.forEach((l,i)=>l.setAttribute('stroke',E[i].a===n||E[i].b===n?'#111827':'#cbd5e1'))}}
const circles=D.nodes.map(n=>{{const g=el('g',{{transform:'translate('+n.x+','+n.y+')',style:'cursor:pointer'}});const r=n.type==='company'?14:n.type==='problem'?11:8;
const c=el('circle',{{r,fill:n.review==='proposed'?'#fff':n.color,stroke:n.color,'stroke-width':1.5,'stroke-dasharray':n.review==='proposed'?'3 2':''}});c.__n=n;
const t=el('text',{{x:r+4,y:4,'font-size':11,fill:'#111827'}});t.textContent=n.title.length>34?n.title.slice(0,33)+'…':n.title;g.append(c,t);g.onclick=()=>show(n);gN.append(g);return c}});
document.querySelectorAll('.card').forEach(c=>c.onclick=()=>{{const n=byId.get(c.dataset.id);if(n){{show(n);svg.scrollIntoView({{behavior:'smooth'}})}}}});
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path)
    ap.add_argument('--mode', choices=['work', 'client'], default='work')
    ap.add_argument('--check', action='store_true', help='print errors, warnings and gaps only')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    client = args.client.resolve()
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
