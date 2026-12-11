# Reading a Client's Relate Graph (MCP & Python CLI)

Use **MCP** when the `offdesk` MCP server is connected to your agent; otherwise use **Python CLI** (`uv run --project <FRAMEWORK> python -c ...`). Both read the exact same native `<client>/graph/` Relate database.

## Option A: MCP tools (`tools.mcp`)

Start the MCP server for any MCP-capable client (Claude Code, Codex, Antigravity):
```bash
uv run --directory <FRAMEWORK> python -m tools.mcp <CLIENT_DIR>
```

Core read tools:
- `inspect(section='losses')` — all problems ranked by computed lower bound of annual loss
- `inspect(section='poc')` — POC readiness and missing conditions per problem
- `inspect(section='gaps')` — open discovery gaps across the graph
- `find_nodes(type='problem')` / `find_nodes(name='...')` — compact UUID lookup
- `get_context(nodes=['<PROBLEM_UUID>'])` — connected entities, relationships, values, and evidence quotes (follow `next_cursor` if paginated)
- `get_sources(nodes=['<SOURCE_UUID>'])` — full sanitized interview/document body
- `get_sc_ontology()` — Steering Center `Entity`/`DataSource` core + `scContract` (what SC ignores via `fde_only`)

## Option B: Direct read-only Python queries (works in any CLI agent)

Always open `Graph(path, read_only=True)` in a short-lived `with` block and pass values via `$parameters`:

### 1. Ranked problems and POC readiness
```bash
uv run --project <FRAMEWORK> python -c "
import json
from pathlib import Path
from tools import workspace
from tools.workflow import EngagementWorkflow

client = Path('<CLIENT_DIR>').resolve()
with workspace.open_graph(client) as g:
    wf = EngagementWorkflow(g)
    print(json.dumps({'losses': wf.annual_losses(), 'poc': wf.poc_readiness()}, ensure_ascii=False, indent=2))
"
```

### 2. Full impact chain for one problem UUID
```bash
uv run --project <FRAMEWORK> python -c "
import json, sys
from pathlib import Path
from tools import workspace

client, pid = Path('<CLIENT_DIR>').resolve(), '<PROBLEM_UUID>'
with workspace.open_graph(client) as g:
    prob = g.query('MATCH (p:problem {id: \$id}) RETURN properties(p) AS p', {'id': pid})
    vals = g.query('''
        MATCH (p:problem {id: \$id})-[:HAS_VALUE]->(v:value)
        WHERE v.review <> 'rejected'
        OPTIONAL MATCH (v)-[r:SOURCED_FROM]->(s:source)
        RETURN properties(v) AS v, collect({source: s.name, date: s.date, quote: r.quote}) AS quotes
    ''', {'id': pid})
    hop1 = g.query('''
        MATCH (p:problem {id: \$id})-[r]-(n:FdeNode)
        WHERE (r.review IS NULL OR r.review <> 'rejected') AND n.review <> 'rejected'
          AND NOT 'value' IN labels(n)
        RETURN type(r) AS rel, startNode(r).id = \$id AS outgoing,
               labels(n) AS labels, properties(n) AS node, r.quote AS quote, r.first_hand AS first_hand
    ''', {'id': pid})
    hop2 = g.query('''
        MATCH (p:problem {id: \$id})-[:AFFECTS|CAUSED_BY]->(m:Entity)-[r]-(k:FdeNode)
        WHERE m.review <> 'rejected' AND k.review <> 'rejected'
          AND NOT 'source' IN labels(k) AND k.id <> \$id
          AND (r.review IS NULL OR r.review <> 'rejected')
        RETURN m.name AS via, type(r) AS rel, labels(k) AS labels,
               k.id AS id, k.name AS name, k.category AS category, k.kind AS kind, k.access AS access
    ''', {'id': pid})
    print(json.dumps({'problem': prob, 'values': vals, 'hop1': hop1, 'hop2': hop2}, ensure_ascii=False, indent=2, default=str))
"
```

### 3. Steering Center ontology & FDE boundary contract
```bash
uv run --project <FRAMEWORK> python -m tools.sc_sync <CLIENT_DIR> status
uv run --project <FRAMEWORK> python -m tools.sc_sync <CLIENT_DIR> contract
```
Elements marked `extensions.custom.fde_only: true` in `ontology.yaml` (`problem`, `solution`, `trial`, `source`, `value`, FDE operational properties on `Entity`, and FDE discovery relationships) are ignored by Steering Center when reading the shared Relate graph.
