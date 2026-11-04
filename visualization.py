"""Small, dependency-free projections for the offline client view."""
import html
import json
import math
from pathlib import Path


def overview(data, model_graph, ontology):
    """Return a branded header, ranked value cards and a neighborhood graph."""
    def esc(value):
        return html.escape(str(value), quote=True)

    def kind(card):
        return ontology['legacy_aliases']['types'].get(card['type'], card['type'])

    def value(card):
        return card.get('knowledge', {}).get('value') or card.get('value') or {}

    def bounds(estimate):
        if not isinstance(estimate, dict):
            return None
        pair = [estimate.get('low'), estimate.get('high')]
        if all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in pair):
            return pair
        return None

    def display(estimate):
        pair = bounds(estimate)
        if pair is None:
            return '<span class="unknown">brak wyceny</span>'
        return esc(f'{pair[0]:g} - {pair[1]:g} {estimate.get("unit", "")}')

    def rank(card):
        pair = bounds(value(card).get('annual_value_lost'))
        return (pair is None, -(pair[0] if pair else 0), -(pair[1] if pair else 0), card['title'])

    logo = (Path(__file__).parent / 'assets/toruai-logo.svg').read_text(encoding='utf-8')
    logo = logo[logo.index('<svg'):].replace('id="Warstwa_1"', 'id="toruai-logo" role="img" aria-label="ToruAI"')
    company = next((c['title'] for c in data if kind(c) == 'company'), 'Client model')
    header = f'<header><div class="brand">{logo}<span>FDE Framework <small>0.1.0</small></span></div><h1>{esc(company)}</h1><p>Evidence, open questions and possible changes.</p></header>'
    fields = [('frequency', 'Frequency'), ('scale', 'Scale'), ('cost_per_occurrence', 'Cost per occurrence'),
              ('annual_value_lost', 'Annual value lost'), ('annual_value_gain', 'Annual value gain')]
    rows = []
    for card in sorted((c for c in data if kind(c) == 'problem'), key=rank):
        estimates = value(card)
        cells = ''.join(f'<div><dt>{label}</dt><dd>{display(estimates.get(key))}</dd></div>' for key, label in fields)
        baseline = f'<p class="baseline">Baseline: {esc(estimates["baseline"])}</p>' if estimates.get('baseline') else ''
        evidence = []
        for key, label in fields:
            estimate = estimates.get(key)
            if bounds(estimate) is not None:
                evidence.append(f'<li>{label}: {esc(estimate.get("confidence"))}; sources: {esc(", ".join(estimate.get("sources", [])))}</li>')
        notes = '<details><summary>Estimate evidence</summary><ul>' + ''.join(evidence) + '</ul></details>' if evidence else ''
        rows.append(f'<article class="value-card"><h3><a href="#{esc(card["id"])}">{esc(card["title"])}</a></h3><dl>{cells}</dl>{baseline}{notes}</article>')
    values = '<section id="problem-values"><h2>Problems and value</h2><p>Highest annual loss first, using the lower bound. Compare like units only; no currency conversion or inferred values. Unknown is not zero.</p>' + (''.join(rows) or '<p>No problem cards yet.</p>') + '</section>'
    # JSON is text data, not executable client content. Escape HTML parser terminators.
    graph = {'nodes': [{**n, 'type': kind(n)} for n in model_graph['nodes']], 'edges': model_graph['edges']}
    payload = json.dumps(graph, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    options = ''.join(f'<option value="{esc(c["id"])}">{esc(c["title"])}</option>' for c in data)
    graph_html = '''<section id="model-map"><h2>Model graph</h2><p>Select an object to see its incoming and outgoing relationships. Labels come from the cards. Click a neighbor to explore.</p><label for="graph-focus">Object</label><select id="graph-focus">''' + options + '''</select><div class="graph-scroll"><svg id="model-graph" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Client model relationships"></svg></div><details><summary>All relationships</summary><ul>'''
    byid = {c['id']: c for c in data}
    for edge in graph['edges']:
        graph_html += '<li>' + esc(byid[edge['source']]['title']) + ' → ' + esc(edge['relation']) + ' → ' + esc(byid[edge['target']]['title']) + '</li>'
    graph_html += '</ul></details></section><script id="model-data" type="application/json">' + payload + '</script>' + GRAPH_SCRIPT
    return header, graph_html + values


STYLE = '''
.brand{display:flex;align-items:center;gap:24px;font-size:20px;font-weight:650;margin-bottom:22px}.brand svg{width:160px;height:54px}.brand small{color:#ccd7e1;margin-left:8px}header{background:#172b3a}header p{margin-bottom:0}.value-card{background:#fff;border:1px solid #ccd6d8;border-radius:12px;padding:16px 20px;margin:12px 0}.value-card h3{margin:0 0 12px;font-size:17px}.value-card dl{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px;margin:0}.value-card dt{font-size:12px;color:#5d6c77}.value-card dd{margin:4px 0 0;font-size:14px;font-weight:600;overflow-wrap:anywhere}.unknown{color:#806332;font-weight:400}.baseline{font-size:13px}.graph-scroll{max-height:420px;overflow:auto;background:white;border:1px solid #ccd6d8;border-radius:12px;margin-top:16px}#model-graph{display:block;width:100%;min-width:900px}#graph-focus{width:100%;padding:12px;font:inherit;border:1px solid #98aaa0;border-radius:8px;background:white}.graph-node{cursor:pointer}.graph-node:hover rect,.graph-node:focus rect{stroke:#7865dd;stroke-width:3}#model-graph text{font-family:system-ui,sans-serif}.value-card details{font-size:13px}.value-card summary{padding:8px}@media(max-width:650px){.value-card dl{grid-template-columns:repeat(2,minmax(0,1fr))}.brand{gap:12px;font-size:16px}.brand svg{width:120px}body{padding:14px}}
'''

GRAPH_SCRIPT = '''<script>
(()=>{
const data=JSON.parse(document.getElementById('model-data').textContent),svg=document.getElementById('model-graph'),select=document.getElementById('graph-focus');
const nodes=new Map(data.nodes.map(n=>[n.id,n])),ns='http://www.w3.org/2000/svg';
function el(tag,attrs={},text=null){const n=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));if(text!==null)n.textContent=text;return n;}
function lines(text,width=29){const result=[];let line='';for(const word of String(text).split(/\\s+/)){if(line.length+word.length+1>width&&line){result.push(line);line='';}let rest=word;while(rest.length>width){if(line){result.push(line);line='';}result.push(rest.slice(0,width));rest=rest.slice(width);}line+=(line?' ':'')+rest;}if(line)result.push(line);return result;}
function draw(id){
select.value=id;svg.replaceChildren();
const groups={incoming:new Map(),outgoing:new Map()};
for(const e of data.edges){let side,key;if(e.target===id){side='incoming';key=e.source;}else if(e.source===id){side='outgoing';key=e.target;}else continue;if(!groups[side].has(key))groups[side].set(key,[]);groups[side].get(key).push(e.relation);}
const maxLines=Math.max(1,...data.nodes.map(n=>lines(n.title).length));const box=Math.max(96,maxLines*17+50),step=box+32;
const rows=Math.max(1,groups.incoming.size,groups.outgoing.size),height=rows*step+40,centerY=20;
svg.setAttribute('viewBox',`0 0 1080 ${height}`);
const defs=el('defs'),marker=el('marker',{id:'graph-arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:7,markerHeight:7,orient:'auto-start-reverse'});marker.append(el('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:'#91a2ad'}));defs.append(marker);svg.append(defs);
function node(n,x,y,relations=[],central=false){const group=el('g',{'class':'graph-node',tabindex:0,role:'button','aria-label':n.title,'data-node':n.id});group.append(el('rect',{x,y,width:280,height:box,rx:10,fill:central?'#ece8ff':'#f5f8fa',stroke:central?'#7865dd':'#cbd5df'}));group.append(el('title',{},n.title+(relations.length?' | '+relations.join(', '):'')));lines(n.title).forEach((line,i)=>group.append(el('text',{x:x+14,y:y+25+i*17,'font-size':13,fill:'#213543'},line)));const label=central?n.type:relations.join(', ');group.append(el('text',{x:x+14,y:y+box-14,'font-size':10,fill:'#596a7a'},label.length>42?label.slice(0,39)+'...':label));group.addEventListener('click',()=>draw(n.id));group.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();draw(n.id);}});svg.append(group);}
for(const [side,map] of Object.entries(groups)){let i=0;for(const [key,rels] of map){const y=20+i++*step,x=side==='incoming'?20:780;const sx=side==='incoming'?300:680,tx=side==='incoming'?400:780,sy=side==='incoming'?y+box/2:centerY+box/2,ty=side==='incoming'?centerY+box/2:y+box/2;const path=el('path',{d:`M${sx},${sy} C${(sx+tx)/2},${sy} ${(sx+tx)/2},${ty} ${tx},${ty}`,fill:'none',stroke:'#91a2ad','stroke-width':1.5,'marker-end':'url(#graph-arrow)','data-from':side==='incoming'?key:id,'data-to':side==='incoming'?id:key});path.append(el('title',{},rels.join(', ')));svg.append(path);node(nodes.get(key),x,y,rels);}}
node(nodes.get(id),400,centerY,[],true);
}
select.addEventListener('change',()=>draw(select.value));if(data.nodes.length)draw((data.nodes.find(n=>n.type==='company')||data.nodes[0]).id);
})();
</script>'''
