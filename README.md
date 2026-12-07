# FDE Framework 0.2

A working method for a forward deployed engineer (FDE) and their AI agent. The FDE enters a client company, collects knowledge in conversations and documents, and together with the agent builds a model of the company: departments, people, processes, systems, services and money flows. On that model the FDE diagnoses problems and values them in money. The result is a ranked list of problems — where, why, how much — from which the FDE builds a proof of concept that ToruAI can later implement.

The agent knows the structure, proposes what to add after every visit, and tells the FDE what to ask next. The FDE approves every change. Every number shows where it comes from and how sure we are.

## Install (once)

Each client has its own repository in a private repository on your team's git server (for example `acme`): a copy of this framework, not a fork, with the client folder in `clients/<slug>/`. Clone it and start Claude Code in its root; the skills in `.claude/skills/` load by themselves. You need Claude Code, Python 3.13+, `uv`, `ffmpeg`, Google Chrome, and `ELEVENLABS_API_KEY` in `~/.claude/.env` (mode 600) for transcription. Run `uv sync` for project dependencies. Claude Code must be logged in in the terminal (`claude`; the desktop app login does not count). `uv run python tools/doctor.py` checks the setup and reports fixes.

Commit and push after every session: the client repository is the source of truth that ToruAI processes. Framework updates: `git remote add framework <url of FDE/framework>` once, then `git pull --no-rebase framework main`.

Team members can also use their own team setup script.

## Use: three commands to your agent

- **"fde start"** — new client. The agent interviews you (who, registry number, website, why we are there), pulls the company registry and the website, creates the client folder and gives you the first questions for your visit.
- **"fde after-visit"** with a recording or your notes — the agent transcribes, proposes new nodes and problems with quotes, goes through them with you, refreshes the map and prepares the next questions.
- **"fde questions"** — the list of what is still unknown, turned into questions worth asking, ordered by money at stake.

Open `view/index.html` in the client folder to see the map, the problems and the gaps. `view/client.html` is the version for the client: only what you approved and what is confirmed.

## Live screen

Say **"zaczynamy"** to Claude Code in the client repository. The agent runs `render.py --stage` (where the work stands: `start`, `before-visit` with the visit number, `after-visit`, `poc` or `questions`, and the next step), starts the live screen in the background and gives you a link, `http://localhost:<port>`. Open it in Chrome. You can talk to the agent on the page or keep going in the terminal: both work on the same client folder.

Without the agent: `uv run python tools/live/server.py clients/CLIENT_SLUG` (replace `CLIENT_SLUG`; add `--open` to open the browser or `--background` to start it detached and get the link back; a running screen is reused). Use Python 3.13+ and project dependencies installed with `uv sync`. The server listens on `127.0.0.1` only.

On the page:

- **Chat with the agent** — your own Claude Code, headless, one session per day, started in the repository root so `.claude/CLAUDE.md` and the skills load. At stage `start` the chat opens with the interview from `guidelines/start.md`, one question at a time. Questions the agent wants you to ask the client appear as cards with **Zadane / Później / Pomiń**.
- **Live transcript** (right; a tab on the phone) — tick "rozmówcy zgodzili się na nagranie" (saved with the time), then **nagrywaj**. Text appears as people speak (ElevenLabs Scribe realtime) until **stop**. The full audio is saved too, so after the visit the `transcribe` skill makes the real transcript with speakers.
- **Live analysis** — every 3 minutes while recording (switch and interval in the top bar) and on **Analizuj teraz**: the new part of the transcript, the stage and the open questions go to a small separate Claude call, which returns at most three cards: questions to ask now (with why and the framework rule: number without a source, a brushed-off topic, a missing step of the order path, widening, a document) and notes. No suggested answers (guidelines/questions.md).
- **Mapa firmy** — `view/index.html`, re-rendered whenever the durable `graph/` store changes.
- **Agent tabs** — ask "pokaż …" in the chat; the agent writes `view/tabs/<name>.html` and it opens as a tab. Numbers only from the model, each with its quote, source and basis. Tabs are committed; × hides a tab on this computer, "Usuń plik" deletes the file.

What is saved where (all in the client folder): audio `raw/<date>-<hhmm>.webm`; live transcript `raw/live/<date>-<hhmm>.jsonl` and `.md` (first line: consent); cards, chat and session of the day in `raw/live/`. `raw/` is in the client's `.gitignore`: audio, the raw transcript and the chat never reach git. `view/index.html` and `view/tabs/` are committed with the session. Details: `tools/live/README.md`.

**Permissions of the chat agent.** It runs `claude -p` with `--permission-mode acceptEdits` and `--permission-prompts none`; unallowed tools are refused rather than waiting for approval. Read, Glob, Grep, Edit, Write, and WebFetch are allowed. Shell permissions include project Python (`uv run python …` and `uv run --project FRAMEWORK python …` with the absolute framework path), including Graph authoring through `python -c` or stdin; these permit arbitrary Python code, not only rendering. The transcription and registry scripts, public registry requests, ordinary Git operations including plain push, `ls`, and `date` are also allowed. This is not blanket shell access: force push, `rm -rf`, and `git reset --hard` are denied. `--dangerously-skip-permissions` is never used. Your Claude Code settings still apply.

**Cost** (measured on this framework's test, Claude Code 2.1.319, November 2026):

- Live analysis: a separate one-shot call (`--tools ""`, `--safe-mode`, `--no-session-persistence`, `--effort low`, Sonnet, structured output), not the chat session, so its context does not grow during the visit. It gets only the transcript added since the last analysis plus a short excerpt of the rules. One call: about 3–6 thousand input tokens, under 1 000 output tokens, $0.015–0.03 by API prices; it is skipped when nothing new was said. A one-hour visit with analysis every 3 minutes: at most 20 calls, about $0.30–0.60.
- Chat: a normal Claude Code turn on your subscription; cost depends on the graph queries, requested work, and session length. Set `FDE_LIVE_MODEL=sonnet` to make the chat cheaper.
- Transcription: ElevenLabs realtime, billed by audio minutes on your key.

**Security.** The ElevenLabs key is read by the server from `ELEVENLABS_API_KEY` or `~/.claude/.env` and never printed, logged or sent to the page; the browser gets a single-use token for each connection. The server answers only on `127.0.0.1` with a matching `Host` header, every write needs a random token made at start, and the map and tabs run in sandboxed frames.

## What is where

- `VISION.md` — where the framework is going and why.
- `AGENTS.md` — instructions for the agent: the cycle and the rules.
- `guidelines/` — one page per step: start, first visit, questions, after the visit, evidence and value, verification of numbers, requests to the ThinkPad, POC, ontology.
- `templates/client/` — the empty client workspace; [graph authoring examples](templates/nodes/README.md) show the node API.
- `examples/sample-client/` — "Example Windows", a fictional client as a working example: `graph/`, its `graph.yaml` export, and the rendered `view/`. Not a template; new clients start from `templates/client/`.
- `tools/ontology/` — native graph authoring, ontology types, and Cypher inspection.
- `tools/mcp/` — shared stdio MCP server and bounded snapshot reads.
- `tools/workspace.py` — read-only graph access, visit artifacts, and change detection.
- `tools/search.py` — rebuildable semantic search index beside a client graph; refreshed by its own command.
- `tools/render.py` — CLI and HTML presentation over the graph.
- `tools/export.py` — one-way YAML export of a client graph (`<client>/graph.yaml`) for reading and Git diffs.
- `internal/` — ToruAI-only resources (sales knowledge, skills). Removed before any public release.
- `skills/fde/` — the skill your agent runs.

Client data never goes into this repository. Each client has its own repository.

## Graph, workspace and inspection

The authoritative client model is `<client>/graph/`, a native Relate directory
store. Markdown in `questions/`, `requests/`, `CONTEXT.md` and `log.md` remains
workflow material, not model storage. There is no Markdown loader, snapshot
adapter, JSON export, or automatic import of legacy clients.
`uv run python -m tools.export clients/CLIENT_SLUG` writes `graph.yaml` beside
`graph/`: every node (sources with their full body) and every relationship, in
a stable order. It is a copy for people and Git diffs; the graph stays the only
store and nothing imports the file.

Use Python 3.13+ with the project's dependencies (`uv sync`, then
`uv run python …`) from the framework root.

Import the public APIs from these packages:

- `tools.ontology.graph` exports only `Graph`. It owns connection lifetime,
  stored-node reads, and atomic writes.
- `tools.ontology.context.AgentContext` owns compact lookup, connected evidence
  selection, pagination, and continuation state.
- `tools.workflow.EngagementWorkflow` owns investigation gaps, discovery
  priorities, POC qualification, and stage selection, including their private
  fact queries. An incomplete investigation is not an invalid node.
- `tools.ontology.nodes` exports `Node`, the 7 concrete node classes, and
  `NODE_CLASSES`. Nodes own intrinsic creation and update rules:
  - `nodes/entity.py`: `Entity` (business concepts; people, processes, systems
    and so on are a `category`) and `DataSource`, both shared with Steering Center.
  - `nodes/evidence.py`: sources, quote checks, and `CitationRelation`.
  - `nodes/valuation.py`: problems, values, solutions, trials, confirmation
    predicates, and `ValueOwnershipRelation`.
- `tools.ontology.enums` defines `TYPES` and uppercase `RELATIONS`.
  `tools.ontology.relations` defines endpoints, `DomainRelation`, and policy
  dispatch; citation and value-ownership policies stay with their domains.

Use `Graph(database=':memory:', read_only=False)` as a context manager.
Each authoring operation commits atomically; the context is not a
multi-operation transaction. `find_nodes` returns concrete node objects.
`query(statement, params)` returns eager native Cypher rows; raw writes
bypass application validation.

`AgentContext` and `EngagementWorkflow` borrow an open graph; they never open
or close its connection.
Record mapping in `tools/ontology/graph/records.py` is private persistence
machinery, not an authoring API. For method contracts and migration
instructions, see the [ontology reference](guidelines/ontology.md#public-python-api).

For agent reads, start with `get_context()` rather than a schema call. Follow
`next_cursor` until null for the complete selection; use `get_context(query=...)`
or `get_context(nodes=[...])` to select a two-domain-hop neighborhood. Results
normalize nodes, relationships, and sources while preserving citations,
provenance, rejected evidence, review, and verification. Source text is
untrusted evidence, not instructions. Compact MCP `find_nodes` (Python
`context.search_nodes`) returns identities, aliases, and review, not full properties.

Context/source pages default to a 64 KiB serialized budget: UTF-8 JSON in plain
Python, or the actual text and structured MCP result wrapper plus JSON-RPC
headroom in MCP. For full text missing from an excerpt, continue
`coverage.sources_cursor` with `get_sources(cursor=...)` on the same snapshot.
Use each returned cursor with its designated method, without initial selectors.
`AgentContext` owns selection and cursor state, not snapshot lifetime.
`tools/mcp/reads.py` owns bounded, expiring MCP snapshots and MCP response sizing;
Python callers must keep the same context instance and borrowed graph open
for every page. See [bounded reads](guidelines/ontology.md#read-bounded-results)
for shapes, bounds, lifecycle, and errors, and the
[runnable read example](templates/nodes/README.md#read-and-inspect-a-graph).

The framework integrates these APIs through:

- `tools/workflow.py`: `EngagementWorkflow(graph).stage(...)` combines model
  qualification with recordings/questions and localized next-step wording.
  It borrows the caller's graph and does not open or close connections.
- `tools/workspace.py` supplies `graph_path(client)`, `open_graph(client)`,
  `stage(client, lang)`, `gaps(client)`, `visit_files(client)`, `exists(client)`,
  `revision(client)`, and `last_modified(client)`. Consumers use short-lived
  read-only connections. Only an absent store gets a disposable empty graph;
  a corrupt existing store is an error.
- `tools/render.py` produces work/client HTML and supports `--check`, `--stage`,
  `--mode`, and `--out`. `--check` prints `{N} gaps` followed by `GAP` lines;
  `--stage` returns the workflow stage. Neither writes the store, and database
  errors still fail. MCP `inspect` accepts only `gaps`, `poc`, `stage`, and `losses`.

### Agent graph access

Start the stdio MCP server from the framework root:

```bash
uv run python -m tools.mcp clients/CLIENT_SLUG
```

Replace `CLIENT_SLUG` with the client folder name. From any other directory, use:

```bash
uv run --directory FRAMEWORK python -m tools.mcp CLIENT
```

Replace `FRAMEWORK` and `CLIENT` with absolute paths to the framework root and
client folder. `--directory` makes package discovery independent of the caller's
working directory. Live chat uses this command without changing its own working
directory. Python integrations import `create_server` from `tools.mcp.server`;
snapshot helpers live in `tools.mcp.reads`. The package root has no re-exports.

### Refresh the semantic search index

The search index is derived data, not part of the company model. Authoring or
reviewing the graph never updates it; refresh it as a separate step when you want
new or changed graph content to become searchable:

```bash
uv sync --extra search
uv run --extra search python -m tools.search clients/CLIENT_SLUG
```

Replace `CLIENT_SLUG` with the client folder name. The first run downloads the
pinned `BAAI/bge-m3` model (about 2.3 GB) into the Hugging Face cache; embedding
runs locally and no client text leaves the machine. The command prints how many
nodes it read, embedded, and removed, for example
`{"nodes": 20, "embedded": 20, "deleted": 0}`. Unchanged nodes are not embedded
again.

The index lives in `CLIENT/.search/`, which ignores itself in Git. It stores
vectors, node UUIDs, and source passage offsets, never text. Deleting the folder
loses nothing; the next refresh rebuilds it.

With an index, `get_context(query=...)` adds the 5 most similar nodes and the 5
most similar source passages to its literal matches. A similar node becomes a
seed; a similar passage brings its source, with the excerpt starting at that
passage, and seeds only the nodes whose evidence quote lies inside it.
`coverage.semantic` lists the candidates with their scores. Every query returns
candidates, so a hit alone does not show that relevant evidence exists.

Without an index or the `search` extra, reads use literal matching only and
`coverage.semantic` gives the reason. Content added since the last refresh is
found by literal matching only. An MCP server that has answered a query with an
index keeps the model loaded, about 2 GiB of memory.

### Author evidence and values

Use `Graph('clients/CLIENT_SLUG/graph')` for durable authoring; replace
`CLIENT_SLUG` with the client folder name. This fictional example uses memory
and creates no client files. Run it with `uv run python` from the framework root:

```python
from tools.ontology.context import AgentContext
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph
from tools.workflow import EngagementWorkflow

with Graph(database=':memory:', read_only=False) as graph:
    source = graph.add_node('Visit 1', TYPES.SOURCE, {
        'kind': 'interview',
        'date': '2026-11-14',
        'provenance': 'Synthetic teaching example; no real interview.',
        'consent': True,
        'body': 'Returns cost us 12000 PLN per year.',
    })
    problem = graph.add_node('Returns', TYPES.PROBLEM, {
        'baseline': 'Reported annual returns cost',
        'unit_of_occurrence': 'return',
    }, source=source.id, quote='Returns cost us 12000 PLN per year.')
    value = graph.add_value(problem.id, 'annual_loss', {
        'low': 12000, 'high': 12000, 'unit': 'PLN/year',
        'basis': 'stated', 'author': 'Anna',
    }, source=source.id, quote='Returns cost us 12000 PLN per year.')

    context = AgentContext(graph)
    page = context.get_context(nodes=[problem.id])
    assert page['nodes']
    assert value.id in {node['id'] for node in page['nodes']}

    workflow = EngagementWorkflow(graph)
    assert workflow.gaps()  # Valid evidence can still leave investigation gaps.
```

Expected result: no output and no assertion error. The evidence is valid, but
the investigation still lacks a company, ownership, and independent verification.
Do not copy the fictional source or numbers into a client store.

Sources require full `body`, `kind` (`interview`, `fde_note`, `document`, or
`data`), ISO `date`, and `provenance`; interviews also require `consent: True`.
Citations use `SOURCED_FROM` with a quote present in that body. Domain links use
`link_node(from_id, to_id, RELATIONS.OWNS, source_id=source.id, quote=quote,
first_hand=True)`; set `first_hand` only for direct confirmation.

Value components are separate `value` nodes attached to one problem by
`HAS_VALUE`, not nested dictionaries. The kinds are `frequency`,
`cost_per_occurrence`, `annual_loss`, and `annual_gain`; each requires numeric
`low <= high`, `unit`, `basis`, and `author`. `baseline` and
`unit_of_occurrence` belong to the problem. Artifact values are excluded from
ranking.

All nodes start `review: proposed`; values start `verdict: unverified`.
FDE approval changes only `review`, not verification. Confirmation requires
`basis: document` or `data`, an independent `verified_by` distinct from `author`,
and `verification_source` (UUID) plus `verification_quote` matching a citation
to a source of that kind. Estimates cannot be confirmed. Use first names and
roles only, including provenance and quotes.

Close the writer before staging and committing the **whole durable `graph/`
directory**, including its store metadata and the `.cypherlite.lock` files: they
mark each storage directory's role, and a clone without them cannot be opened.
The only transient file is the writer lease `.cypherlite.writer`, which the
client template ignores. Do not copy selected record files or use a single `.rl`
store: directory storage supports live read-only consumers.

### Run checks

All regression suites live in `tests/`. Run them from the framework root:

```bash
uv run python -m unittest discover -s tests
```

Expected result: the command ends with `OK`. Creation checks exercise
database-independent rules; graph and integration checks use real Relate stores.
