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
import re
import sys
from datetime import date
from pathlib import Path

if __package__:
    from . import workspace
    from .workflow import EngagementWorkflow
    from .ontology.nodes.valuation import VALUE_KEYS, ValueNode, number
    from .ontology.relations import RELATION_ENDPOINTS
    from .ontology.enums import RELATIONS
else:
    import workspace
    from workflow import EngagementWorkflow
    from ontology.nodes.valuation import VALUE_KEYS, ValueNode, number
    from ontology.relations import RELATION_ENDPOINTS
    from ontology.enums import RELATIONS

FRAMEWORK = Path(__file__).resolve().parent.parent

LABELS = {
    'pl': {
        'lane_problems': 'Problemy', 'lane_steps': 'Kroki', 'lane_people': 'Kto prowadzi', 'lane_systems': 'Systemy',
        'no_steps': 'Brak procesów: dodaj kroki, żeby narysować mapę.', 'title': 'Mapa firmy',
        'work': 'widok roboczy FDE', 'client': 'widok dla klienta',
        'problems': 'Problemy i ich wartość', 'graph': 'Mapa firmy', 'shared': 'Wspólne / obie spółki',
        'gaps': 'Luki: o to warto zapytać', 'nodes': 'węzłów', 'links': 'powiązań', 'sources': 'źródeł',
        'none': 'nieznane', 'pending': 'w trakcie weryfikacji', 'annual_loss': 'Roczna strata',
        'annual_gain': 'Możliwy zysk rocznie', 'frequency': 'Częstość',
        'cost_per_occurrence': 'Koszt jednego wystąpienia', 'baseline': 'Punkt odniesienia',
        'unit_of_occurrence': 'Jedno wystąpienie to', 'stage': 'etap', 'symptom': 'Objaw słowami klienta',
        'evidence': 'Dowody', 'select': 'Kliknij węzeł na mapie, żeby zobaczyć szczegóły.',
        'no_problems': 'Brak problemów.', 'generated': 'Wygenerowano',
        'legend': 'Ramka ciągła: zatwierdzone przez FDE. Ramka przerywana: propozycja agenta. Najedź lub kliknij węzeł, żeby zobaczyć jego połączenia.',
        'ui': {
            'lanes': {'problem': 'Problemy', 'process': 'Procesy', 'person': 'Ludzie', 'system': 'Systemy',
                      'service': 'Usługi i liczby', 'org': 'Firma', 'entity': 'Pojęcia (SC)',
                      'data': 'Źródła danych', 'sol': 'Rozwiązania'},
            'none': 'brak wyceny', 'structure': 'pokaż połączenia „część / pracuje w”',
            'link': 'Połączenie',
            'rels': {'part_of': 'część', 'works_in': 'pracuje w', 'owns': 'prowadzi', 'decides_on': 'decyduje o',
                     'uses': 'używa', 'feeds': 'zasila', 'delivers': 'dostarcza', 'measures': 'mierzy',
                     'from': 'z', 'to': 'do', 'affects': 'dotyka', 'caused_by': 'przyczyna',
                     'addresses': 'rozwiązuje', 'tests': 'testuje', 'stems_from': 'pochodzi z', 'joins': 'łączy tabele'},
            'v_graph': 'Mapa', 'v_paths': 'Ścieżki zamówień', 'v_matrix': 'Ludzie × systemy',
            'm_problem': 'Od problemu', 'm_all': 'Cała firma',
            'fit': 'Dopasuj', 'full': 'Pełny ekran', 'exit_full': 'Zamknij pełny ekran', 'clear': 'Pokaż wszystko',
            'hint_problem': 'Kliknij problem albo proces, żeby zobaczyć, skąd się bierze: ludzie, systemy, usługi. Przeciągnij, żeby przesunąć; szczypnij albo kółko, żeby przybliżyć.',
            'hint_all': 'Kliknij węzeł, żeby zobaczyć jego połączenia. Przeciągnij, żeby przesunąć; szczypnij albo kółko, żeby przybliżyć.',
            'p_who': 'Kto prowadzi', 'p_proc': 'Proces', 'p_sys': 'Systemy', 'p_svc': 'Dla kogo (usługa)',
            'p_feeds': 'Przepływ danych:', 'p_probs': 'Problemy na tej ścieżce:',
            'unknown': 'nie wiemy', 'none_known': 'model nie zna', 'no_process': 'W modelu nie ma jeszcze procesów.',
            'm_own': 'prowadzi', 'm_use': 'używa', 'm_dec': 'decyduje', 'm_via': 'przez swój proces',
            'm_empty': 'Puste pole = model tego nie wie (nie znaczy „nie używa”).',
        },
    },
    'en': {
        'lane_problems': 'Problems', 'lane_steps': 'Steps', 'lane_people': 'Who runs it', 'lane_systems': 'Systems',
        'no_steps': 'No processes yet: add steps to draw the map.', 'title': 'Company map',
        'work': 'FDE work view', 'client': 'client view',
        'problems': 'Problems and value', 'graph': 'Company map', 'shared': 'Shared / both companies',
        'gaps': 'Gaps: worth asking about', 'nodes': 'nodes', 'links': 'links', 'sources': 'sources',
        'none': 'unknown', 'pending': 'being verified', 'annual_loss': 'Annual loss',
        'annual_gain': 'Possible annual gain', 'frequency': 'Frequency',
        'cost_per_occurrence': 'Cost per occurrence', 'baseline': 'Baseline',
        'unit_of_occurrence': 'One occurrence is', 'stage': 'stage', 'symptom': 'Symptom in client words',
        'evidence': 'Evidence', 'select': 'Click a node on the map to see details.',
        'no_problems': 'No problems yet.', 'generated': 'Generated',
        'legend': 'Solid frame: approved by the FDE. Dashed frame: agent proposal. Hover or click a node to see its links.',
        'ui': {
            'lanes': {'problem': 'Problems', 'process': 'Processes', 'person': 'People', 'system': 'Systems',
                      'service': 'Services and numbers', 'org': 'Company', 'entity': 'Concepts (SC)',
                      'data': 'Data sources', 'sol': 'Solutions'},
            'none': 'unknown', 'structure': 'show "part of / works in" links',
            'link': 'Link',
            'rels': {r: r.replace('_', ' ') for r in ['part_of', 'works_in', 'owns', 'decides_on', 'uses', 'feeds',
                                                      'delivers', 'measures', 'from', 'to', 'affects', 'caused_by',
                                                      'addresses', 'tests', 'stems_from', 'joins']},
            'v_graph': 'Map', 'v_paths': 'Order paths', 'v_matrix': 'People × systems',
            'm_problem': 'From a problem', 'm_all': 'Whole company',
            'fit': 'Fit', 'full': 'Full screen', 'exit_full': 'Exit full screen', 'clear': 'Show all',
            'hint_problem': 'Click a problem or process to see where it comes from. Drag to pan; pinch or wheel to zoom.',
            'hint_all': 'Click a node to see its links. Drag to pan; pinch or wheel to zoom.',
            'p_who': 'Who runs it', 'p_proc': 'Process', 'p_sys': 'Systems', 'p_svc': 'For whom (service)',
            'p_feeds': 'Data flow:', 'p_probs': 'Problems on this path:',
            'unknown': 'unknown', 'none_known': 'none known', 'no_process': 'No processes yet.',
            'm_own': 'owns', 'm_use': 'uses', 'm_dec': 'decides', 'm_via': 'via own process',
            'm_empty': 'Empty = the model does not know (not "does not use").',
        },
    },
}
COLORS = {'company': '#111827', 'department': '#2563eb', 'person': '#7c3aed', 'process': '#0891b2',
          'system': '#64748b', 'service': '#059669', 'metric': '#ca8a04', 'money_flow': '#16a34a',
          'Entity': '#4a3fab', 'object': '#4a3fab', 'DataSource': '#0e8fa5',
          'problem': '#dc2626', 'solution': '#ea580c', 'trial': '#db2777', 'source': '#9ca3af', 'value': '#ca8a04'}

MAP_CSS = '''
.mapbar{display:flex;align-items:center;gap:10px;margin:0 0 10px;min-height:30px;flex-wrap:wrap}
.mapbar button,#detail button{font:inherit;font-size:13px;padding:5px 12px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;cursor:pointer}
.mapbar button.on,#detail button.primary{background:#111827;color:#fff;border-color:#111827}#detail button.danger{border-color:#dc2626;color:#dc2626}
#detail select{font:inherit;font-size:13px;width:100%;padding:5px;margin:6px 0;border-radius:8px;border:1px solid #cbd5e1}
.mapbar .muted{font-size:13px}.bpwrap{max-height:80vh}#detail{position:sticky;top:8px;align-self:start}
svg.bp2{display:block;font-family:Inter,system-ui,-apple-system,Segoe UI,sans-serif}
.bp2 .band{fill:#f8fafc}.bp2 .lane{font-size:12px;font-weight:600;fill:#64748b;letter-spacing:.02em}
.bp2 .nd{cursor:pointer;transition:opacity .15s}.bp2 .nd rect.bx{fill:#fff;stroke:#cbd5e1;stroke-width:1.2}.bp2 .nd.prop rect.bx{stroke-dasharray:5 3}
.bp2 .nd.problem rect.bx{fill:#fef2f2;stroke:#fca5a5}.bp2 .nd:hover rect.bx,.bp2 .nd.on rect.bx{stroke:#111827;stroke-width:1.6}
.bp2 .nd.sel rect.bx{stroke:#111827;stroke-width:2.6}.bp2 .nd.pick rect.bx{stroke:#2563eb;stroke-width:3}
.bp2 .t{font-size:13px;font-weight:600;fill:#111827}.bp2 .s{font-size:11px;fill:#6b7280}.bp2 .a{font-size:12px;font-weight:700;fill:#dc2626}
.bp2 .ed{fill:none;stroke:#cbd5e1;stroke-width:1.3;transition:opacity .15s}.bp2 .ed.affects{stroke:#f87171}.bp2 .ed.caused_by{stroke:#dc2626;stroke-dasharray:4 3}
.bp2 .ed.on{stroke:#111827;stroke-width:2}.bp2 .ed.affects.on{stroke:#dc2626}.bp2 .ed.esel{stroke:#2563eb;stroke-width:3}
.bp2 .hit{fill:none;stroke:transparent;stroke-width:12;cursor:pointer}.bp2 .el{font-size:11px;fill:#111827;paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round;display:none;pointer-events:none}
.bp2 .el.on{display:block}.bp2:not(.all) .st:not(.on):not(.esel){display:none}.mapbar label{font-size:13px;color:#374151;display:flex;gap:5px;align-items:center;cursor:pointer}.bp2.focus .ed:not(.on):not(.esel){opacity:.12}.bp2.focus .nd:not(.on){opacity:.35}
'''

# ToruAI theme for the map page (overrides the defaults above).
THEME_CSS = '''
[hidden]{display:none!important}.path header{background:none;border:0;padding:0;color:inherit}
#mapsec{position:relative}.maphead{display:flex;align-items:center;gap:12px 18px;flex-wrap:wrap;margin-bottom:10px}.maphead h2{margin:0}
.seg{display:inline-flex;border:1px solid #d2cdee;border-radius:9px;overflow:hidden;background:#fff}.seg button{font:600 13px Inter,system-ui,sans-serif;border:0;background:none;padding:6px 13px;cursor:pointer;color:#494949}
.seg button+button{border-left:1px solid #e6e3f3}.seg button.on{background:#4a3fab;color:#fff}.seg button:hover:not(.on){background:#f1effa}
.mapbar .zoom{display:inline-flex;gap:4px;margin-left:auto}.mapbar .zoom button{min-width:34px}#clearFocus{border-color:#4a3fab!important;color:#4a3fab}
.legend2{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:#6b6b76;margin:0 0 8px}.legend2 i.ln{display:inline-block;width:22px;height:0;border-top:3px solid #cdc8e4;margin-right:6px;vertical-align:middle}
.mapstage{position:relative;height:clamp(420px,calc(100vh - 210px),1100px);border:1px solid #e6e3f3;border-radius:12px;background:#fff;overflow:hidden;cursor:grab;touch-action:none;user-select:none}
.mapstage.panning{cursor:grabbing}.mapstage svg{display:block;width:100%;height:100%}
.maphint{position:absolute;left:12px;bottom:10px;margin:0;max-width:min(560px,70%);font-size:12.5px;color:#494949;background:rgba(255,255,255,.92);border:1px solid #e6e3f3;border-radius:8px;padding:6px 10px;pointer-events:none}.maphint:empty{display:none}
#detail.drawer{position:absolute;top:10px;right:10px;bottom:10px;width:min(360px,calc(100% - 20px));max-height:none;background:#fff;border:1px solid #d2cdee;border-radius:12px;box-shadow:0 10px 30px rgba(30,24,70,.16);padding:16px 16px 14px;overflow:auto;transform:translateX(calc(100% + 24px));transition:transform .18s ease;cursor:auto;user-select:text;z-index:2}
#detail.drawer.open{transform:none}#detail .x{position:absolute;top:8px;right:8px;border:0;background:#f1effa;border-radius:8px;width:30px;height:30px;font-size:18px;cursor:pointer;color:#494949}
#detail h3{padding-right:34px}
@media(prefers-reduced-motion:reduce){#detail.drawer{transition:none}}
#mapsec.max{position:fixed;inset:0;z-index:50;margin:0;border-radius:0;display:flex;flex-direction:column;overflow:auto}#mapsec.max #graphView{flex:1;display:flex;flex-direction:column;min-height:0}
#mapsec.max .mapstage{flex:1;height:auto}body.mapmax{overflow:hidden}
.bp2 .colbg{fill:#fcfbff;stroke:#ebe8f7}.bp2 .colbg.c1{fill:#f7f6fd}.bp2 .colh{font:700 14px Poppins,Inter,sans-serif;fill:#1d1846;letter-spacing:.01em}
.bp2 .nd.dim{opacity:.28}.bp2 .ed{stroke-opacity:.55}.bp2.focus .ed:not(.on):not(.esel){opacity:.08}
.bp2 .ed.on{stroke-opacity:1;stroke-width:2.4}
.bp2 .ed.uses,.legend2 i.uses{stroke:#0e8174;border-color:#0e8174}.bp2 .ed.owns,.legend2 i.owns{stroke:#7c3aed;border-color:#7c3aed}
.bp2 .ed.decides_on,.legend2 i.decides_on{stroke:#a78bfa;stroke-dasharray:5 3;border-color:#a78bfa}.bp2 .ed.feeds,.legend2 i.feeds{stroke:#0e8fa5;border-color:#0e8fa5}
.bp2 .ed.delivers,.legend2 i.delivers{stroke:#c08a06;border-color:#c08a06}.bp2 .ed.affects,.legend2 i.affects{stroke:#e0123f;border-color:#e0123f}
.bp2 .ed.caused_by,.legend2 i.caused_by{stroke:#9b0e2c;stroke-dasharray:4 3;border-color:#9b0e2c}.bp2 .ed.measures,.legend2 i.measures{stroke:#ca8a04;border-color:#ca8a04}
.bp2 .ed.st{stroke:#c3bedc;stroke-dasharray:2 3}
.bp2 .ed.addresses,.legend2 i.addresses{stroke:#ea580c;border-color:#ea580c}.bp2 .ed.tests,.legend2 i.tests{stroke:#db2777;border-color:#db2777}.bp2 .ed.from,.bp2 .ed.to,.legend2 i.from,.legend2 i.to{stroke:#16a34a;border-color:#16a34a}
.paths{display:grid;gap:14px}.path{border:1px solid #e6e3f3;border-left:4px solid #4a3fab;border-radius:12px;padding:14px 16px;background:#fff}
.path header{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.path h3{margin:0}.path .co{font-size:12px;color:#6b6b76;background:#f1effa;border-radius:999px;padding:2px 10px}
.flow{display:flex;align-items:stretch;gap:8px;flex-wrap:wrap;margin:12px 0 8px}.stp{flex:1 1 160px;background:#fbfaff;border:1px solid #ebe8f7;border-radius:10px;padding:8px 10px}
.arr{align-self:center;color:#4a3fab;font-weight:700;font-size:18px}.lab{display:block;font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#6b6b76;margin-bottom:6px}
.feeds{font-size:13px;color:#494949;margin:4px 0 8px}.feeds .lab{display:inline;margin-right:6px}.pp .chips,.stp .chips{display:flex;flex-wrap:wrap;gap:6px}.unk{font-size:13px;color:#9a96b8;font-style:italic}
.chip{font:600 12.5px Inter,system-ui,sans-serif;border:1px solid #d2cdee;background:#fff;border-radius:999px;padding:3px 10px;cursor:pointer;color:#191919}.chip:hover{border-color:#4a3fab;background:#efebff}
.chip.problem{border-color:#f5b5c2;background:#fff5f7;color:#9b0e2c}.chip.person{border-color:#d6c8fb}.chip.process{border-color:#9fd5de}.path h3 .chip{font-size:14px}
.mlegend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:12.5px;margin-bottom:10px;align-items:center}.mlegend i{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px;vertical-align:-1px}
.mwrap{overflow:auto;border:1px solid #e6e3f3;border-radius:12px;max-height:calc(100vh - 220px)}.mx{border-collapse:separate;border-spacing:0;font-size:13px;min-width:100%}
.mx th,.mx td{border-bottom:1px solid #f1effa;border-right:1px solid #f3f1fb;padding:0}.mx tr:first-child th{position:sticky;top:0;background:#fbfaff;z-index:2;border-bottom:2px solid #d2cdee}.mx tr:first-child th:first-child{left:0;z-index:3}
.mx .sh{height:150px;vertical-align:bottom;cursor:pointer;min-width:42px}.mx .sh span{display:inline-block;writing-mode:vertical-rl;transform:rotate(180deg);padding:8px 10px;font-weight:600;white-space:nowrap}
.mx .ph{position:sticky;left:0;background:#fff;text-align:left;padding:7px 12px;font-weight:600;white-space:nowrap;cursor:pointer;z-index:1}.mx .ph small{display:block;font-weight:400;color:#6b6b76;font-size:11.5px}
.mx .sh:hover span,.mx .ph:hover{color:#4a3fab}.mx td{text-align:center;width:42px;height:38px}.mx td i{display:inline-block;width:13px;height:13px;border-radius:50%}
.mx td.own i,.mlegend i.own{background:#7c3aed}.mx td.use i,.mlegend i.use{background:#0e8174}.mx td.dec i{background:#a78bfa}.mx td.via i,.mlegend i.via{background:#fff;border:2px solid #0e8174;box-sizing:border-box}
.mx tr:hover td,.mx tr:hover .ph{background:#f7f6fd}.mx .grp td{background:#1d1846;color:#f4f2ff;font:700 12px Inter,sans-serif;padding:5px 12px;letter-spacing:.03em;position:sticky;left:0}
@media(max-width:820px){.mapbar .zoom{margin-left:0}.mapstage{height:70vh}}
:root{--ink:#191919;--muted:#6b6b76;--line:#e6e3f3;--bg:#f7f7fb;--card:#fff;--green:#4a3fab;--lime:#8d6af8}
body{font-family:Inter,system-ui,-apple-system,Segoe UI,sans-serif}h1,h2,h3{font-family:Poppins,Inter,system-ui,sans-serif;letter-spacing:-.01em}
header{background:#1d1846;color:#f4f2ff;border-bottom:3px solid var(--lime)}header h1{color:#f4f2ff}header .mode{color:#cfcaf2}
section{border-radius:14px;box-shadow:0 1px 2px rgba(30,24,70,.05),0 4px 14px rgba(30,24,70,.05)}
.stats b{color:var(--green);font-family:Poppins,Inter,sans-serif}
.card{border-left:4px solid var(--green)}.card:hover{background:#f8f7fe}
.mapbar button,#detail button,#detail select{border-color:#d2cdee}.mapbar button:hover,#detail button:hover{background:#f1effa}
.mapbar button.on,#detail button.primary{background:var(--green);border-color:var(--green);color:#fff}
.bpwrap{border-color:var(--line)}.bp2 .band{fill:#f7f6fd}.bp2 .lane{fill:#4a3fab;font-weight:700}
.bp2 .nd rect.bx{stroke:#d2cdee}.bp2 .t{fill:#191919}.bp2 .s{fill:#6b6b76}
.bp2 .nd:hover rect.bx,.bp2 .nd.on rect.bx{stroke:var(--green)}.bp2 .nd.sel rect.bx{stroke:var(--green);stroke-width:2.8}.bp2 .nd.pick rect.bx{stroke:#7e64e7;stroke-width:3.2}
.bp2 .ed{stroke:#cdc8e4}.bp2 .ed.esel{stroke:#7e64e7}.bp2 .el{fill:#191919}
#detail{border-color:var(--line)}#detail blockquote{border-left-color:var(--lime)}
'''

MAP_JS = r'''
(()=>{
const svg=document.getElementById('bp');if(!svg)return;
const NS='http://www.w3.org/2000/svg',U=D.ui,W=176,H=58,G=18,CG=60,LX=118,LANE=H+72,TOP=58;
const LANES=[['problem',['problem']],['process',['process']],['person',['person']],['system',['system']],['service',['service','money_flow','metric']],['org',['company','department']],['entity',['Entity','object']],['data',['DataSource']],['sol',['solution','trial']]];
const rk=r=>String(r||'').toLowerCase();
const STRUCT=new Set(['part_of','works_in']);
const ls={get(k,d){try{const v=localStorage.getItem(k);return v===null?d:v}catch(_){return d}},set(k,v){try{localStorage.setItem(k,v)}catch(_){}}};
const kindOf=n=>n.lane_type||n.type;
const nodes=D.nodes.filter(n=>n.type!=='source'&&n.type!=='value'),ids=new Set(nodes.map(n=>n.id)),byN=new Map(nodes.map(n=>[n.id,n]));
const edges=D.edges.filter(e=>e.r!=='SOURCED_FROM'&&e.r!=='HAS_VALUE'&&ids.has(e.s)&&ids.has(e.t)).map(e=>({...e,k:rk(e.r)}));
const cols=(D.cols&&D.cols.length?D.cols:[{id:'shared',label:''}]).filter(c=>nodes.some(n=>(n.co||'shared')===c.id));
if(!cols.length)cols.push({id:'shared',label:''});
const colOf=n=>{const i=cols.findIndex(c=>c.id===(n.co||'shared'));return i<0?0:i};
const nb=new Map(nodes.map(n=>[n.id,[]]));edges.forEach(e=>{nb.get(e.s).push(e.t);nb.get(e.t).push(e.s)});
const el=(tag,attrs,parent)=>{const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);(parent||svg).appendChild(e);return e};
const ctx=document.createElement('canvas').getContext('2d');
function fit(s,max){if(ctx.measureText(s).width<=max)return s;while(s&&ctx.measureText(s+'…').width>max)s=s.slice(0,-1);return s.trimEnd()+'…'}
function wrap(t,font,max,n){ctx.font=font;const out=[];let cur='';
  for(const w of String(t||'').split(/\s+/).filter(Boolean)){const x=cur?cur+' '+w:w;if(ctx.measureText(x).width<=max||!cur)cur=x;else{out.push(cur);cur=w}}
  if(cur)out.push(cur);const r=out.slice(0,n);if(out.length>n)r[n-1]=fit(r[n-1]+'…',max).replace(/……$/,'…');return r.map(s=>fit(s,max))}
// ---------- layout + drawing of the visible part only ----------
let X=new Map(),laneOf=new Map(),width=400,height=300,nodeEls=new Map(),edgeEls=[],shownEdges=[];
function draw(vis){
  svg.textContent='';X=new Map();laneOf=new Map();nodeEls=new Map();edgeEls=[];
  const vn=nodes.filter(n=>vis.has(n.id));
  const vcols=cols.filter(c=>vn.some(n=>(n.co||'shared')===c.id));const vc=n=>Math.max(0,vcols.findIndex(c=>c.id===(n.co||'shared')));
  const lanes=LANES.map(([k,t])=>({k,lab:U.lanes[k],items:vn.filter(n=>t.includes(kindOf(n)))})).filter(l=>l.items.length);
  if(!lanes.length){width=400;height=200;return}
  lanes.forEach((l,i)=>{l.i=i;l.y=TOP+i*LANE;l.items.forEach(n=>laneOf.set(n.id,l))});
  const cell=(l,ci)=>l.items.filter(n=>vc(n)===ci);
  let x0=LX;vcols.forEach((c,ci)=>{const m=Math.max(1,...lanes.map(l=>cell(l,ci).length));c.w=m*(W+G)-G;c.x=x0;x0+=c.w+CG});
  width=x0-CG+24;height=TOP+lanes.length*LANE-LANE+H+28;
  const pack=(it,c)=>{const w=it.length*(W+G)-G,s=c.x+(c.w-w)/2;it.forEach((n,i)=>X.set(n.id,s+W/2+i*(W+G)))};
  lanes.forEach(l=>vcols.forEach((c,ci)=>pack(cell(l,ci).sort((a,b)=>((a.step??1e9)-(b.step??1e9))||a.name.localeCompare(b.name)),c)));
  for(let pass=0;pass<4;pass++)lanes.forEach(l=>vcols.forEach((c,ci)=>{
    const want=n=>{const xs=nb.get(n.id).filter(id=>X.has(id)).map(id=>X.get(id));return xs.length?xs.reduce((a,b)=>a+b)/xs.length:X.get(n.id)};
    const it=cell(l,ci).map(n=>({n,w:want(n)})).sort((a,b)=>a.w-b.w||a.n.name.localeCompare(b.n.name)).map(o=>o.n);pack(it,c)}));
  const defs=el('defs',{});const mk=el('marker',{id:'ah2',viewBox:'0 0 10 10',refX:'9',refY:'5',markerWidth:'6',markerHeight:'6',orient:'auto-start-reverse'},defs);
  el('path',{d:'M0,0 L10,5 L0,10 z',fill:'#9591b0'},mk);
  const gBg=el('g',{});
  if(vcols.length>1)vcols.forEach(c=>{const ci=cols.indexOf(c);el('rect',{class:'colbg c'+(ci%3),x:c.x-14,y:8,width:c.w+28,height:height-12,rx:14},gBg);
    const t=el('text',{class:'colh',x:c.x+c.w/2,y:34,'text-anchor':'middle'},gBg);t.textContent=c.label});
  lanes.forEach((l,i)=>{if(i%2===0)el('rect',{class:'band',x:0,y:l.y-12,width,height:H+24},gBg);const t=el('text',{class:'lane',x:12,y:l.y+H/2+4},gBg);t.textContent=l.lab});
  const gE=el('g',{}),gN=el('g',{}),gL=el('g',{});
  shownEdges=edges.filter(e=>vis.has(e.s)&&vis.has(e.t)&&(!STRUCT.has(e.k)||showStruct));
  const ports=new Map();const port=(id,side,e,ox)=>{const k=id+'|'+side;if(!ports.has(k))ports.set(k,[]);ports.get(k).push({e,ox})};
  const geo=shownEdges.map(e=>{const a=laneOf.get(e.s),b=laneOf.get(e.t);let sa,sb;
    if(a.i<b.i){sa='b';sb='t'}else if(a.i>b.i){sa='t';sb='b'}else{sa=sb='t'}
    port(e.s,sa,e,X.get(e.t));port(e.t,sb,e,X.get(e.s));return{e,sa,sb}});
  ports.forEach(list=>{list.sort((p,q)=>p.ox-q.ox);list.forEach((p,i)=>{p.dx=list.length===1?0:(i/(list.length-1)-.5)*W*.7})});
  const dxOf=(id,side,e)=>{const p=(ports.get(id+'|'+side)||[]).find(p=>p.e===e);return p?p.dx:0};
  geo.forEach(({e,sa,sb},k)=>{const a=laneOf.get(e.s),b=laneOf.get(e.t);
    const x1=X.get(e.s)+dxOf(e.s,sa,e),x2=X.get(e.t)+dxOf(e.t,sb,e),y1=sa==='b'?a.y+H:a.y,y2=sb==='b'?b.y+H:b.y;let d,mx,my,dir=-1;
    if(a===b){const h=26+Math.min(40,Math.abs(x2-x1)*.08);d=`M${x1},${y1} C${x1},${y1-h} ${x2},${y2-h} ${x2},${y2}`;mx=(x1+x2)/2;my=y1-h*.75}
    else{const m=(y1+y2)/2;d=`M${x1},${y1} C${x1},${m} ${x2},${m} ${x2},${y2}`;mx=x2;if(sb==='t')my=y2-8;else{my=y2+16;dir=1}}
    const st=STRUCT.has(e.k)?' st':'';const p=el('path',{class:'ed '+e.k+st,d,'marker-end':'url(#ah2)'},gE);const h=el('path',{class:'hit'+st,d},gE);
    const t=el('text',{class:'el',x:mx,y:my,'text-anchor':'middle'},gL);t.textContent=U.rels[e.k]||e.r;
    h.addEventListener('click',ev=>{ev.stopPropagation();if(dragged)return;pickEdge(k)});edgeEls.push({e,p,h,t,mx,my,dir})});
  vn.forEach(n=>{const l=laneOf.get(n.id),x=X.get(n.id)-W/2,y=l.y;
    const g=el('g',{class:'nd '+kindOf(n)+(n.review==='proposed'&&D.mode==='work'?' prop':''),'data-node':n.id},gN);
    el('title',{},g).textContent=n.name+(n.summary?'\n'+n.summary:'');
    el('rect',{class:'bx',x,y,width:W,height:H,rx:10},g);el('rect',{x:x+1,y:y+8,width:4,height:H-16,rx:2,fill:n.color},g);
    const isP=n.type==='problem',label=isP?n.name:(n.short||n.name);
    const sub=isP?(n.amount||U.none):(n.sub||n.role||n.summary||'');
    const tl=wrap(label,'600 13px Inter,system-ui,sans-serif',W-24,sub?2:3);
    const y0=y+H/2-((tl.length-1)*16+(sub?15:0))/2+4;
    tl.forEach((s,i)=>{const t=el('text',{class:'t',x:x+14,y:y0+i*16},g);t.textContent=s});
    if(sub){ctx.font=isP?'700 12px Inter,system-ui,sans-serif':'11px Inter,system-ui,sans-serif';const t=el('text',{class:isP?'a':'s',x:x+14,y:y0+tl.length*16+1},g);t.textContent=fit(String(sub).split('\n')[0],W-24)}
    g.addEventListener('click',ev=>{ev.stopPropagation();if(dragged)return;clearEdge();show(n.id)});
    g.addEventListener('mouseenter',()=>{if(!sel)hover(n.id)});g.addEventListener('mouseleave',()=>{if(!sel)hover(null)});
    nodeEls.set(n.id,g)});
}
// ---------- view, focus, chain ----------
let view=ls.get('fde-map-view','problem'),showStruct=false,sel=null,esel=null,focus=null,dragged=false;
function chain(id){const n=byN.get(id),out=new Set([id]);if(!n)return out;
  if(n.type==='problem'){let front=[id];
    for(let d=0;d<2;d++){const nx=[];front.forEach(a=>edges.forEach(e=>{if(STRUCT.has(e.k))return;const o=e.s===a?e.t:e.t===a?e.s:null;if(!o||out.has(o))return;
      const on=byN.get(o);if(kindOf(on)==='company'){if(d===0)out.add(o);return}if(on.type==='problem'&&d>0)return;out.add(o);nx.push(o)}));front=nx}}
  else edges.forEach(e=>{if(STRUCT.has(e.k)&&!showStruct)return;if(e.s===id)out.add(e.t);if(e.t===id)out.add(e.s)});
  return out}
const baseVisible=n=>view==='all'||n.type==='problem'||kindOf(n)==='process';
function visibleSet(){return new Set(nodes.filter(n=>baseVisible(n)||(focus&&focus.has(n.id))).map(n=>n.id))}
function apply(){const vis=visibleSet();draw(vis);
  nodeEls.forEach((g,id)=>{g.classList.toggle('dim',!!focus&&!focus.has(id));g.classList.toggle('on',!!focus&&focus.has(id));g.classList.toggle('sel',id===sel)});
  edgeEls.forEach(o=>{const on=!!focus&&focus.has(o.e.s)&&focus.has(o.e.t);o.p.classList.toggle('on',on);o.t.classList.toggle('on',on)});
  svg.classList.toggle('focus',!!focus);labels();
  document.querySelectorAll('#viewMode [data-m]').forEach(b=>b.classList.toggle('on',b.dataset.m===view));
  const hintEl=document.getElementById('mapHint');if(hintEl)hintEl.textContent=focus?'':(view==='problem'?U.hint_problem:U.hint_all);
  const cl=document.getElementById('clearFocus');if(cl)cl.hidden=!focus}
function hover(id){if(!id){restyle();return}const on=new Set([id]);edgeEls.forEach(o=>{const x=o.e.s===id||o.e.t===id;o.p.classList.toggle('on',x);o.t.classList.toggle('on',x);if(x){on.add(o.e.s);on.add(o.e.t)}});
  nodeEls.forEach((g,k)=>{g.classList.toggle('on',on.has(k));g.classList.toggle('dim',!on.has(k))});svg.classList.add('focus');labels()}
function labels(){const rects=[...nodeEls.keys()].map(id=>byN.get(id)).map(n=>({x:X.get(n.id)-W/2,y:laneOf.get(n.id).y,w:W,h:H}));
  const hit=b=>rects.some(r=>b.x<r.x+r.w&&r.x<b.x+b.width&&b.y<r.y+r.h&&r.y<b.y+b.height);const seen=new Set();
  edgeEls.forEach(o=>{if(!o.t.classList.contains('on'))return;const key=o.e.t+'|'+o.e.k;if(seen.has(key)){o.t.classList.remove('on');return}seen.add(key);
    o.t.setAttribute('x',o.mx);o.t.setAttribute('y',o.my);let k=0;for(;k<5&&hit(o.t.getBBox());k++)o.t.setAttribute('y',+o.t.getAttribute('y')+o.dir*13);
    if(hit(o.t.getBBox())){o.t.classList.remove('on');return}const b=o.t.getBBox();rects.push({x:b.x-2,y:b.y,w:b.width+4,h:b.height})})}
function restyle(){nodeEls.forEach((g,id)=>{g.classList.toggle('dim',!!focus&&!focus.has(id));g.classList.toggle('on',!!focus&&focus.has(id))});
  edgeEls.forEach(o=>{const on=!!focus&&focus.has(o.e.s)&&focus.has(o.e.t);o.p.classList.toggle('on',on);o.t.classList.toggle('on',on)});svg.classList.toggle('focus',!!focus);labels()}
window.mapFocus=id=>{sel=id||null;focus=id?chain(id):null;apply();fitTo(focus||visibleSet());if(!id)closeDet()};
// ---------- zoom and pan (viewBox) ----------
const stage=document.getElementById('mapstage');
svg.setAttribute('preserveAspectRatio','xMidYMid meet');svg.removeAttribute('width');svg.removeAttribute('height');
let vb={x:0,y:0,w:1000,h:600};
const setVB=()=>svg.setAttribute('viewBox',`${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
const sz=()=>{const r=stage.getBoundingClientRect();return{w:Math.max(r.width,50),h:Math.max(r.height,50)}};
function fitTo(set){const list=[...(set||[])].filter(id=>X.has(id));let x1,y1,x2,y2;
  if(!list.length){x1=0;y1=0;x2=width;y2=height}
  else{x1=1e9;y1=1e9;x2=-1e9;y2=-1e9;list.forEach(id=>{const x=X.get(id),y=laneOf.get(id).y;x1=Math.min(x1,x-W/2);x2=Math.max(x2,x+W/2);y1=Math.min(y1,y);y2=Math.max(y2,y+H)});
    const pad=40;x1=x1<LX+W?0:x1-pad;x2+=pad;y1=Math.min(y1-pad,4);y2+=pad}
  const s=sz(),dEl=document.getElementById('detail'),open=dEl&&dEl.classList.contains('open'),aw=open?Math.max(220,s.w-390):s.w;
  const k=Math.min(aw/(x2-x1),s.h/(y2-y1),1.35);
  vb={w:s.w/k,h:s.h/k,x:x1-(aw/k-(x2-x1))/2,y:y1-(s.h/k-(y2-y1))/2};setVB()}
function zoomAt(f,px,py){const s=sz();const nw=Math.min(Math.max(vb.w*f,W*1.5),width*3);const k=nw/vb.w;const cx=vb.x+px/s.w*vb.w,cy=vb.y+py/s.h*vb.h;
  vb={x:cx-(cx-vb.x)*k,y:cy-(cy-vb.y)*k,w:vb.w*k,h:vb.h*k};setVB()}
stage.addEventListener('wheel',ev=>{ev.preventDefault();const r=stage.getBoundingClientRect();
  const wheel=ev.deltaMode!==0||(ev.deltaX===0&&Math.abs(ev.deltaY)>=40&&Number.isInteger(ev.deltaY));
  if(ev.ctrlKey||wheel)zoomAt(Math.exp(ev.deltaY*(ev.ctrlKey?.01:.002)),ev.clientX-r.left,ev.clientY-r.top);
  else{const s=sz();vb.x+=ev.deltaX*vb.w/s.w;vb.y+=ev.deltaY*vb.h/s.h;setVB()}},{passive:false});
let drag=null;
stage.addEventListener('pointerdown',ev=>{if(ev.button!==0||ev.target.closest('#detail'))return;drag={x:ev.clientX,y:ev.clientY,vb:{...vb}};dragged=false});
window.addEventListener('pointermove',ev=>{if(!drag)return;const dx=ev.clientX-drag.x,dy=ev.clientY-drag.y;if(!dragged&&Math.hypot(dx,dy)<5)return;
  if(!dragged){dragged=true;stage.classList.add('panning')}const s=sz();vb.x=drag.vb.x-dx*vb.w/s.w;vb.y=drag.vb.y-dy*vb.h/s.h;setVB()});
window.addEventListener('pointerup',()=>{if(!drag)return;drag=null;stage.classList.remove('panning');setTimeout(()=>{dragged=false},0)});
const btn2=(id,fn)=>{const b=document.getElementById(id);if(b)b.addEventListener('click',fn)};
btn2('zIn',()=>{const s=sz();zoomAt(1/1.3,s.w/2,s.h/2)});btn2('zOut',()=>{const s=sz();zoomAt(1.3,s.w/2,s.h/2)});btn2('zFit',()=>fitTo(focus||visibleSet()));
const sec=document.getElementById('mapsec');
btn2('zMax',()=>{const on=!sec.classList.contains('max');sec.classList.toggle('max',on);document.body.classList.toggle('mapmax',on);
  document.getElementById('zMax').textContent=on?U.exit_full:U.full;requestAnimationFrame(()=>fitTo(focus||visibleSet()))});
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'){if(sec.classList.contains('max'))document.getElementById('zMax').click();else if(sel)window.mapFocus(null)}});
if(window.ResizeObserver)new ResizeObserver(()=>fitTo(focus||visibleSet())).observe(stage);
document.querySelectorAll('#viewMode [data-m]').forEach(b=>b.addEventListener('click',()=>{view=b.dataset.m;ls.set('fde-map-view',view);window.mapFocus(sel)}));
btn2('clearFocus',()=>window.mapFocus(null));
// legend of relations present
const lg=document.getElementById('relLegend');if(lg){const used=[...new Set(edges.map(e=>e.k))].filter(r=>!STRUCT.has(r));
  lg.innerHTML=used.map(r=>'<span><i class="ln '+r+'"></i>'+(U.rels[r]||r)+'</span>').join('')}
// ---------- detail drawer ----------
const det=document.getElementById('detail');
function closeDet(){det.classList.remove('open')}
window.openDet=()=>{det.classList.add('open');if(!det.querySelector('.x')){const x=document.createElement('button');x.className='x';x.type='button';x.setAttribute('aria-label','Zamknij');x.textContent='×';x.onclick=()=>window.mapFocus(null);det.prepend(x)}};
const allB=document.getElementById('allLinks');if(allB)allB.addEventListener('change',()=>{showStruct=allB.checked;svg.classList.toggle('all',showStruct);window.mapFocus(sel)});
const title=id=>(byN.get(id)||{}).name||id,esc2=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
function clearEdge(){esel=null;edgeEls.forEach(x=>x.p.classList.remove('esel'))}
svg.addEventListener('click',()=>{if(dragged)return;clearEdge();window.mapFocus(null)});
function pickEdge(k){const{e,p}=edgeEls[k];clearEdge();esel=k;p.classList.add('esel');svg.classList.add('focus');
  det.innerHTML='<h3>'+esc2(U.link)+'</h3><p><b>'+esc2(title(e.s))+'</b> — '+esc2(U.rels[e.k]||e.r)+' → <b>'+esc2(title(e.t))+'</b></p>';
  window.openDet()}
// ---------- extra views: order paths, people x systems ----------
const nm=n=>esc2(n.short||n.name);
const chip=(n,cls)=>'<button type="button" class="chip '+(cls||n.type)+'" data-go="'+esc2(n.id)+'" title="'+esc2(n.name)+'">'+nm(n)+'</button>';
const rel=(r,s,t)=>edges.filter(e=>e.k===r&&(s==null||e.s===s)&&(t==null||e.t===t));
function paths(){const box=document.getElementById('pathsView');if(!box)return;
  const procs=nodes.filter(n=>kindOf(n)==='process').sort((a,b)=>colOf(a)-colOf(b)||a.name.localeCompare(b.name));
  if(!procs.length){box.innerHTML='<p class="muted">'+esc2(U.no_process)+'</p>';return}
  box.innerHTML=procs.map(p=>{
    const owners=rel('owns',null,p.id).map(e=>byN.get(e.s));
    const sys=rel('uses',p.id,null).map(e=>byN.get(e.t));const sysIds=new Set(sys.map(s=>s.id));
    const feeders=edges.filter(e=>e.k==='feeds'&&(sysIds.has(e.t)||sysIds.has(e.s)));
    const svc=rel('delivers',p.id,null).map(e=>byN.get(e.t));
    const touched=new Set([p.id,...sysIds,...svc.map(s=>s.id)]);
    const probs=[...new Set(edges.filter(e=>(e.k==='affects'||e.k==='caused_by')&&touched.has(e.t)).map(e=>e.s))].map(id=>byN.get(id));
    const co=cols[colOf(p)];
    const step=(lab,items,empty)=>'<div class="stp"><span class="lab">'+esc2(lab)+'</span><div class="chips">'+(items.length?items.join(''):'<span class="unk">'+esc2(empty||U.unknown)+'</span>')+'</div></div>';
    return '<article class="path"><header><h3>'+chip(p)+'</h3>'+(co&&co.label?'<span class="co">'+esc2(co.label)+'</span>':'')+'</header><div class="flow">'+
      step(U.p_who,owners.map(n=>chip(n)))+'<span class="arr">→</span>'+step(U.p_proc,[chip(p)])+'<span class="arr">→</span>'+
      step(U.p_sys,sys.map(n=>chip(n)))+'<span class="arr">→</span>'+step(U.p_svc,svc.map(n=>chip(n)))+'</div>'+
      (feeders.length?'<p class="feeds"><span class="lab">'+esc2(U.p_feeds)+'</span> '+feeders.map(e=>nm(byN.get(e.s))+' → '+nm(byN.get(e.t))).join(' · ')+'</p>':'')+
      '<div class="pp"><span class="lab">'+esc2(U.p_probs)+'</span><div class="chips">'+(probs.length?probs.map(n=>chip(n)).join(''):'<span class="unk">'+esc2(U.none_known)+'</span>')+'</div></div></article>'}).join('')}
function matrix(){const box=document.getElementById('matrixView');if(!box)return;
  const people=nodes.filter(n=>kindOf(n)==='person').sort((a,b)=>colOf(a)-colOf(b)||a.name.localeCompare(b.name));
  const syss=nodes.filter(n=>kindOf(n)==='system').sort((a,b)=>colOf(a)-colOf(b)||a.name.localeCompare(b.name));
  if(!people.length||!syss.length){box.innerHTML='<p class="muted">'+esc2(U.unknown)+'</p>';return}
  const val=(p,s)=>{if(rel('owns',p.id,s.id).length)return['own',U.m_own];if(rel('uses',p.id,s.id).length)return['use',U.m_use];if(rel('decides_on',p.id,s.id).length)return['dec',U.m_dec];
    const viaP=rel('owns',p.id,null).some(e=>rel('uses',e.t,s.id).length);return viaP?['via',U.m_via]:null};
  const head='<tr><th></th>'+syss.map(s=>'<th class="sh" data-go="'+esc2(s.id)+'" title="'+esc2(s.name)+'"><span>'+nm(s)+'</span></th>').join('')+'</tr>';
  let lastCo=null;const rows=people.map(p=>{const co=colOf(p);const sep=co!==lastCo&&cols.length>1?'<tr class="grp"><td colspan="'+(syss.length+1)+'">'+esc2(cols[co].label)+'</td></tr>':'';lastCo=co;
    return sep+'<tr><th class="ph" data-go="'+esc2(p.id)+'" title="'+esc2(p.name)+'">'+nm(p)+'<small>'+esc2(p.sub||p.role||'')+'</small></th>'+syss.map(s=>{const v=val(p,s);return '<td class="'+(v?v[0]:'')+'" title="'+esc2(nm(p)+' · '+nm(s)+(v?' · '+v[1]:''))+'">'+(v?'<i></i>':'')+'</td>'}).join('')+'</tr>'}).join('');
  box.innerHTML='<div class="mlegend"><span><i class="own"></i>'+esc2(U.m_own)+'</span><span><i class="use"></i>'+esc2(U.m_use)+'</span><span><i class="via"></i>'+esc2(U.m_via)+'</span><span class="muted">'+esc2(U.m_empty)+'</span></div><div class="mwrap"><table class="mx">'+head+rows+'</table></div>'}
function setSub(v){document.querySelectorAll('#mapViews [data-v]').forEach(b=>b.classList.toggle('on',b.dataset.v===v));
  ['graph','paths','matrix'].forEach(k=>{const e=document.getElementById(k+'View');if(e)e.hidden=k!==v});
  ls.set('fde-map-sub',v);if(v==='graph')requestAnimationFrame(()=>fitTo(focus||visibleSet()));if(v==='paths')paths();if(v==='matrix')matrix()}
document.querySelectorAll('#mapViews [data-v]').forEach(b=>b.addEventListener('click',()=>setSub(b.dataset.v)));
document.addEventListener('click',ev=>{const g=ev.target.closest('[data-go]');if(!g||!sec.contains(g)||g.closest('#graphView'))return;setSub('graph');show(g.dataset.go)});
apply();setSub(ls.get('fde-map-sub','graph'));
})();
'''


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
    lane_type = lambda n: (n.get('category') or 'Entity') if n['type'] == 'Entity' else n['type']
    company = next((n['name'] for n in shown.values() if lane_type(n) == 'company'), client.name)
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

    losses = {i: ValueNode.annual_loss({kind: value for kind in VALUE_KEYS if (value := component(i, kind))})
              for i, n in shown.items() if n['type'] == 'problem'}
    problems = sorted((n for n in shown.values() if n['type'] == 'problem'),
                      key=lambda n: (losses[n['id']] is None,
                                     -losses[n['id']]['low'] if losses[n['id']] is not None else 0, n['name']))

    def amount(n):
        if n['type'] != 'problem':
            return None
        e = losses.get(n['id'])
        if e is None:
            return None
        return html.unescape(re.sub('<[^>]+>', '', fmt(e, mode, L).split(' <span')[0])).strip()

    # company column per node: via PART_OF / WORKS_IN up to a company; problems by what they affect
    comps = sorted(i for i, n in shown.items() if lane_type(n) == 'company')
    up = {}
    for a, r, b in edges:
        if r in ('PART_OF', 'WORKS_IN'):
            up.setdefault(a, []).append(b)

    def comp_of(i, seen=None):
        seen = seen if seen is not None else set()
        if i in comps:
            return {i}
        out = set()
        for b in up.get(i, []):
            if b not in seen:
                seen.add(b)
                out |= comp_of(b, seen)
        return out

    co = {i: comp_of(i) for i in shown}
    for i, n in shown.items():
        if n['type'] == 'problem' and not co[i]:
            hit = set()
            for a, r, b in edges:
                if a == i and r == 'AFFECTS':
                    hit |= co.get(b, set())
            co[i] = hit
    col = {i: (next(iter(c)) if len(c) == 1 else 'shared') for i, c in co.items()}
    short_co = lambda t: re.sub(r'\s+(sp\. z o\.o\.|S\.A\.|sp\.k\.|s\.c\.)$', '', t).strip()
    cols = [{'id': c, 'label': short_co(shown[c]['name'])} for c in comps]
    if any(v == 'shared' for v in col.values()):
        cols.insert(len(cols) // 2 if len(cols) > 1 else len(cols), {'id': 'shared', 'label': L.get('shared', 'Wspólne / obie spółki')})

    def short(n):
        t = n['name']
        if lane_type(n) in ('person', 'system', 'service') and ' — ' in t:
            a, b = t.split(' — ', 1)
            return a.strip(), b.strip()
        return t, ''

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
            if kind == 'annual_loss' and not components and losses[n['id']]:
                estimates = (f'<div>{fmt(losses[n["id"]], mode, L)}'
                             f'<p class="muted">= {L["frequency"]} × {L["cost_per_occurrence"]}</p></div>')
            rows += f'<div><dt>{L[kind]}</dt><dd>{estimates or fmt(None, mode, L)}</dd></div>'
        extra = ''.join(f'<p><b>{L[k]}:</b> {esc(n.get(k) or L["none"])}</p>'
                        for k in ('unit_of_occurrence', 'baseline', 'symptom'))
        status = '' if mode == 'client' else f'<span class="tag {esc(n.get("review"))}">{esc(n.get("review"))}</span> '
        cards.append(f'<article class="card" data-id="{esc(n["id"])}"><h3>{status}{esc(n["name"])} <small>{L["stage"]}: {esc(n.get("stage", "open"))}</small></h3><dl>{rows}</dl>{extra}</article>')

    domain_rels = {
        r.value.lower(): [sorted(t.value for t in a), sorted(t.value for t in b)]
        for r, (a, b) in RELATION_ENDPOINTS.items()
        if r not in (RELATIONS.SOURCED_FROM, RELATIONS.HAS_VALUE)
    }
    data = {
        'mode': mode, 'ui': L['ui'], 'cols': cols, 'rels': domain_rels,
        'nodes': [
            {'id': i, 'name': n['name'], 'title': n['name'], 'type': n['type'],
             'lane_type': lane_type(n), 'category': n.get('category', ''), 'kind': n.get('kind', ''),
             'review': n.get('review'),
             'summary': n.get('summary') or n.get('description', ''), 'body': n.get('body', ''),
             'role': n.get('role', ''), 'step': n.get('journey_step'), 'amount': amount(n),
             'sources': citations.get(i, []), 'color': COLORS.get(lane_type(n), COLORS['Entity']),
             'co': col.get(i, 'shared'), 'short': short(n)[0], 'sub': short(n)[1],
             'value': fmt(n, mode, L) if n['type'] == 'value' else '',
             'basis': n.get('basis', ''), 'verdict': n.get('verdict', '')}
            for i, n in displayed.items()],
        'edges': links,
    }
    payload = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    gap_html = ''
    if mode == 'work':
        gaps = EngagementWorkflow(graph).gaps()
        gap_html = f'<section><h2>{L["gaps"]} ({len(gaps)})</h2><ul>' + ''.join(f'<li>{esc(x)}</li>' for x in gaps) + '</ul></section>'
    n_sources = len({c['source'] for entries in citations.values() for c in entries})
    return f'''<!doctype html><html lang="{esc(lang)}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(company)} — {L["title"]}</title><style>
:root{{--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--bg:#f8fafc;--card:#fff;--accent:#dc2626}}
*{{box-sizing:border-box}}body{{margin:0;font:15px/1.5 Inter,system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}}
header{{display:flex;align-items:center;gap:16px;padding:16px 24px;background:#fff;border-bottom:1px solid var(--line);flex-wrap:wrap}}
header svg{{height:28px;width:auto}}header h1{{font-size:20px;margin:0}}header .mode{{margin-left:auto;font-size:13px;color:var(--muted)}}
main{{max-width:1680px;margin:0 auto;padding:16px}}section{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:16px 0}}
h2{{font-size:17px;margin:0 0 12px}}.stats{{display:flex;gap:24px;color:var(--muted);font-size:14px}}.stats b{{color:var(--ink);font-size:20px;display:block}}
.card{{border:1px solid var(--line);border-radius:10px;padding:12px;margin:10px 0;cursor:pointer}}.card h3{{margin:0 0 8px;font-size:15px}}.card small{{color:var(--muted);font-weight:400}}
dl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;margin:0}}dt{{font-size:12px;color:var(--muted)}}dd{{margin:0;font-weight:600}}
.card p{{margin:6px 0 0;font-size:14px}}.muted{{color:var(--muted);font-weight:400}}
.tag{{display:inline-block;font-size:11px;font-weight:500;padding:1px 6px;border-radius:6px;background:#f3f4f6;color:#374151}}
.tag.confirmed,.tag.approved{{background:#dcfce7;color:#166534}}.tag.artifact,.tag.rejected{{background:#fee2e2;color:#991b1b}}.tag.proposed,.tag.unverified{{background:#fef3c7;color:#92400e}}
#detail{{border:1px solid var(--line);border-radius:10px;padding:12px;font-size:14px;max-height:560px;overflow:auto}}#detail h3{{margin:0 0 6px}}
#detail blockquote{{margin:6px 0;padding-left:8px;border-left:3px solid var(--line);color:#374151}}
footer{{color:var(--muted);font-size:12px;text-align:center;padding:16px}}ul{{margin:0;padding-left:20px}}li{{margin:3px 0}}
{MAP_CSS}
{THEME_CSS}
</style></head><body>
<header>{logo}<h1>{esc(company)}</h1><span class="mode">{L["title"]} · {L[mode]}</span></header><main>
<section><div class="stats"><div><b>{len(data["nodes"])}</b>{L["nodes"]}</div><div><b>{len(data["edges"])}</b>{L["links"]}</div><div><b>{len(problems)}</b>{L["problems"].split()[0].lower()}</div><div><b>{n_sources}</b>{L["sources"]}</div></div></section>
<section id="mapsec"><div class="maphead"><h2>{L["graph"]}</h2><div class="seg" id="mapViews" role="tablist"><button type="button" data-v="graph">{L["ui"]["v_graph"]}</button><button type="button" data-v="paths">{L["ui"]["v_paths"]}</button><button type="button" data-v="matrix">{L["ui"]["v_matrix"]}</button></div></div>
<div id="graphView"><div class="mapbar"><div class="seg" id="viewMode"><button type="button" data-m="problem">{L["ui"]["m_problem"]}</button><button type="button" data-m="all">{L["ui"]["m_all"]}</button></div>
<button type="button" id="clearFocus" hidden>{L["ui"]["clear"]}</button><label><input type="checkbox" id="allLinks"> {L["ui"]["structure"]}</label>
<span class="zoom"><button type="button" id="zOut" aria-label="−">−</button><button type="button" id="zIn" aria-label="+">+</button><button type="button" id="zFit">{L["ui"]["fit"]}</button><button type="button" id="zMax">{L["ui"]["full"]}</button></span></div>
<div class="legend2" id="relLegend"></div>
<div class="mapstage" id="mapstage"><svg id="bp" class="bp2" role="img"></svg><div id="detail" class="drawer"></div><p class="maphint" id="mapHint"></p></div>
<p class="muted" style="font-size:12px;margin:8px 0 0">{L["legend"] if mode == "work" else ""}</p></div>
<div id="pathsView" class="paths" hidden></div><div id="matrixView" hidden></div></section>
<section><h2>{L["problems"]}</h2>{"".join(cards) or f"<p class=muted>{L['no_problems']}</p>"}</section>
{gap_html}</main><footer>FDE Framework · ToruAI · {L["generated"]} {date.today().isoformat()}</footer>
<script id="data" type="application/json">{payload}</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent),byId=new Map(D.nodes.map(n=>[n.id,n]));
function esc(s){{return String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c])}}
function show(id){{const n=byId.get(id);if(!n)return;const RL=(D.ui&&D.ui.rels)||{{}},nmx=x=>(x&&(x.short||x.name))||'';
const rel=D.edges.filter(e=>(e.s===id||e.t===id)&&e.r!=='SOURCED_FROM'&&e.r!=='HAS_VALUE').map(e=>{{const k=String(e.r||'').toLowerCase();return '<li>'+(e.s===id?esc(RL[k]||e.r)+' → <b>'+esc(nmx(byId.get(e.t)))+'</b>':'<b>'+esc(nmx(byId.get(e.s)))+'</b> — '+esc(RL[k]||e.r))+'</li>'}}).join('');
const src=(n.sources||[]).map(s=>'<blockquote>„'+esc(s.quote)+'”<br><small>'+esc(s.name)+' · '+esc(s.kind)+' · '+esc(s.date)+' · '+esc(s.provenance)+'</small></blockquote>').join('');
document.getElementById('detail').innerHTML='<h3>'+esc(n.name)+'</h3><p class=muted>'+esc(n.type)+(n.review?' · '+esc(n.review):'')+'</p><p>'+esc(n.summary)+'</p>'+(n.value?'<p>'+n.value+'</p><p>'+esc(n.basis)+' · '+esc(n.verdict)+'</p>':'')+(rel?'<ul>'+rel+'</ul>':'')+src+(n.body?'<p style="white-space:pre-wrap">'+esc(n.body)+'</p>':'');
document.querySelectorAll('[data-id]').forEach(x=>x.classList.toggle('sel',x.dataset.id===id));window.openDet&&openDet();window.mapFocus&&mapFocus(id)}}
document.querySelectorAll('[data-id]').forEach(x=>x.addEventListener('click',event=>{{event.stopPropagation();show(x.dataset.id);document.getElementById('mapsec').scrollIntoView({{behavior:'smooth'}})}}));
</script><script>{MAP_JS}</script></body></html>'''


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
