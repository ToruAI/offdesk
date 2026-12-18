<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/offdesk-light.svg">
    <img alt="offdesk" src="assets/logo/offdesk-dark.svg" width="420">
  </picture>
</p>

<p align="center">
  <a href="https://pypi.org/project/offdesk/"><img alt="PyPI" src="https://img.shields.io/pypi/v/offdesk?style=flat-square&label=pypi"></a>
  <a href="https://www.npmjs.com/package/offdesk"><img alt="npm" src="https://img.shields.io/npm/v/offdesk?style=flat-square&label=npm"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-green?style=flat-square"></a>
  <a href="https://relatedb.ai/"><img alt="Built on Relate" src="https://img.shields.io/badge/graph-Relate%20(embedded)-4a3fab?style=flat-square"></a>
  <img alt="Relate by Neo4j Hackathon 2026" src="https://img.shields.io/badge/Relate%20by%20Neo4j-Hackathon%202026-8d6af8?style=flat-square">
</p>

# offdesk

**Building is cheap now; a well-defined problem is not.** offdesk finds where a client loses money and why, in a [Relate](https://relatedb.ai/) graph with every number tied to its source, so you build one fix that pays.

[![offdesk demo: the right key comes from evidence, one Cypher query from quote to owner, one problem from interview to solved](assets/screenshots/demo-key.gif)](https://www.youtube.com/watch?v=hBcfSjxa1Dg)

<p align="center"><a href="https://www.youtube.com/watch?v=hBcfSjxa1Dg"><b>▶ Watch the full demo with sound (1:59)</b></a></p>

```bash
# Python, with uv (https://docs.astral.sh/uv/)
uvx offdesk demo

# Node 18+ (runs uvx for you, so it needs uv too)
npx -y offdesk demo
```

That copies a real case to `./offdesk-demo` and opens the live screen (`http://127.0.0.1:8470`, or the next free port; the server prints the link): the company map, the process map, problems ranked by computed annual loss, and the open questions, all read straight from an embedded Relate graph. **No API key and no database server needed.** Only the agent chat needs a logged-in coding agent CLI ([details](#llm-provider-model-and-where-to-enter-your-key)).

**Prefer to delegate?** Paste this into Claude Code, Codex or Antigravity:

```text
Clone https://github.com/ToruAI/offdesk, read its AGENTS.md and run the demo.
Then show me the most expensive problem in the graph,
with the quotes behind its numbers.
```

> [!NOTE]
> **For AI coding agents.** Read [`AGENTS.md`](AGENTS.md) first: it opens with a section for a fresh clone. Run `uv sync`, then the keyless commands listed there, and explore the demo graph through the `offdesk` MCP server (`.mcp.json`). Start the live server with `--background`, never in the foreground. Do not write to `examples/demo-en/graph/`; copy the demo first.

<p align="center"><img alt="offdesk live screen: agent chat answering from the Relate graph" src="assets/screenshots/agent-chat.png" width="900"></p>

## Get started

| You are | Start with | Then |
|---|---|---|
| A judge with five minutes | `uvx offdesk demo` | Company map → Problems → To ask, then [How it uses Relate](#how-it-uses-relate) |
| Someone who prefers to delegate | the prompt above, pasted into your coding agent | ask it to walk one problem from quote to computed loss |
| An engineer starting on a real company | `uvx offdesk init ./my-company`, then `uvx offdesk install-skills --client ./my-company` | `/offdesk` in your coding agent |
| A contributor | clone, `uv sync`, `uv run python -m unittest discover -s tests` | [`AGENTS.md`](AGENTS.md), [`guidelines/`](guidelines/) |

---

## Use case

A **forward deployed engineer (FDE)** goes into a company, finds where it really loses money, and builds the fix. An in-house IT person can do the same for their own company. The first problem a client names is rarely the real one; the real one shows up after interviews, documents and walking one order from inquiry to invoice. That knowledge usually ends up scattered across notes, and agents working from those notes guess.

Here the relationships are the point, and they span several hops. One chain from the demo (U.S. Senate hearing on the Southwest Airlines December 2022 meltdown, checked against U.S. DOT flight data):

> The problem *Disconnected aircraft and crew scheduling systems* `AFFECTS` the steps *Flight Dispatch & Irregular Ops Recovery* and *Crew Scheduling & Reassignment*, is `CAUSED_BY` the systems *The Baker* and *SkySolver*, and is owned by the COO. Its frequency (14,424 carrier-caused cancellations) is **confirmed by BTS data**; the cost per cancelled flight ($45k–50k) is **our own estimate, still unverified**. Every claim is `SOURCED_FROM` verbatim testimony.

So an agent can answer "which costly problem touches which step, in which system, and who decides?" by walking the graph, not by keyword search. Three rules make the numbers honest:

- **No claim without a quote.** A write is rejected unless its `SOURCED_FROM` quote exists verbatim in the source node's body.
- **Losses are computed, never typed in.** Annual loss = frequency per year × cost per occurrence, calculated in code (when a frequency counts one event instead of a year, the screen says the loss is not annualized), and it inherits the weakest evidence basis of its parts (`estimate` < `stated` < `document`/`data`).
- **The model evolves instead of only growing.** Disproven assumptions keep `verdict: artifact`; retired workarounds keep `review: rejected`.

**Not only interviews.** Anything your coding agent can read is evidence: interview transcripts and notes, documents, spreadsheets (Excel, Google Sheets), database or CRM exports, data from any MCP connector the agent has. Each lands in the graph as a `source` node (`interview`, `fde_note`, `document` or `data`), and where the data lives is modelled as `DataSource` nodes (tables, columns, documents) linked to the problems they can prove. A spoken number is only a lead; it becomes `confirmed` once checked against a document or data. The demo does exactly that: the hearing testimony points at crew scheduling, and the BTS flight-data CSVs confirm 14,424 carrier-caused cancellations.

<p align="center"><img alt="offdesk company map of the Southwest demo graph" src="assets/screenshots/company-map.png" width="900"></p>

---

## How it uses Relate

- **Mode:** Directory
- **Path:** [`examples/demo-en/graph/`](examples/demo-en/graph/)
- **Why this mode:** Each client engagement is its own git repository, so the graph lives as a directory next to the interviews and notes: no server at the client's site, committed together with the work, and every change reviewable as a diff through a deterministic `graph.yaml` export. One writer and several short-lived read-only readers (live screen, map, MCP server) work on the same store.
- **What the graph models** ([`tools/ontology/ontology.yaml`](tools/ontology/ontology.yaml), stored in every client graph with `CALL db.ontology.set`):
  - **The company:** `Entity` nodes (company, department, person, process, system, service, metric, money flow) and `DataSource`s; the order path as process steps linked by `FEEDS`; who `OWNS` a process and who `DECIDES_ON` its budget; which systems a step `USES`.
  - **The problems:** each `problem` `AFFECTS` steps and is `CAUSED_BY` systems; separate `value` nodes (`HAS_VALUE`) hold frequency and cost per occurrence, each with its own basis and verification verdict.
  - **The evidence:** `source` nodes hold the full sanitized interview, document or data text; every node and domain link carries a `SOURCED_FROM` quote checked against that text.
  - **The build:** `solution` `ADDRESSES` a problem, `trial` `TESTS` a solution.

Relate capabilities used, all visible in the code:

1. **Embedded Python database** (`relate-db` 1.6): one `Graph` class ([`tools/ontology/graph/graph.py`](tools/ontology/graph/graph.py)) owns `relate.connect(path, read_only=...)`: a single writer for validated atomic writes, short-lived read-only connections for everything else.
2. **Cypher everywhere:** two-hop neighbourhood reads, gap detection, POC readiness, process order from `journey_step` + `FEEDS`, computed losses.
3. **`NODE KEY` constraints** on node identity, so agents and tools refer to one stable UUID per thing.
4. **Ontology stored in the graph** (`db.ontology.set` / `db.ontology.get` preview), so any agent opening a store can read its schema.
5. **Vector index + graph traversal** (optional): local `BAAI/bge-m3` embeddings in a Relate `VECTOR INDEX` (`<client>/.search/`, git-ignored) seed graph traversals in `get_context(query=...)`.
6. **MCP over the embedded store** ([`tools/mcp/`](tools/mcp/)): 10 tools (`get_schema`, `find_nodes`, `get_context`, `get_sources`, `inspect`, `add_node`, `add_value`, `link_node`, `update_node`, `get_sc_ontology`) with 64 KiB read budgets and cursors over read-only snapshots.

---

## Where the data lives

- **Persistent Relate store:** [`examples/demo-en/graph/`](examples/demo-en/graph/): 57 nodes, 211 relationships, 6 problems (2 ready for a POC), 22 open discovery gaps, 0 quote failures. Case notes: [`examples/demo-en/README.md`](examples/demo-en/README.md).
- **Readable copy for git review:** [`examples/demo-en/graph.yaml`](examples/demo-en/graph.yaml) (written by `offdesk export`, never read back).
- **Offline views:** [`examples/demo-en/view/index.html`](examples/demo-en/view/index.html) (open in any browser, no server).
- **Public-domain evidence:** BTS flight data in [`examples/demo-en/evidence/samples/`](examples/demo-en/evidence/samples/) (1,284 + 48 rows).
- **Your own client:** `offdesk init ./my-company` creates `./my-company/graph/`; raw recordings and chats stay in the git-ignored `raw/`.

---

## Setup and run

**Needs:** Python 3.13+ and [`uv`](https://docs.astral.sh/uv/). `npx offdesk` also needs Node 18+ (it runs `uvx offdesk` for you). No Docker, no database server, no build step.

### From the published package

```bash
uvx offdesk demo                     # copy the demo to ./offdesk-demo and open the live screen
uvx offdesk demo --no-open           # same, without opening a browser (headless machines, agents)
uvx offdesk demo --copy-only         # only copy; then use the terminal commands below
uvx offdesk render offdesk-demo --stage   # where the work stands and the next step
uvx offdesk render offdesk-demo --check   # the 22 discovery gaps
uvx offdesk render offdesk-demo           # write offdesk-demo/view/index.html (open it in a browser)
uvx offdesk doctor                   # check Python, relate-db, agent CLIs and optional keys
```

### From a clone

```bash
git clone https://github.com/ToruAI/offdesk.git && cd offdesk
uv sync
uv run offdesk render examples/demo-en --check
uv run offdesk live examples/demo-en --open        # live screen on http://127.0.0.1:8470 or the next free port
uv run python -m unittest discover -s tests        # Python tests, no keys needed
uv run --with playwright==1.66.0 playwright install chromium --only-shell
uv run --with playwright==1.66.0 python -m unittest -v e2e.live  # isolated Chromium with synthetic audio
```

In Claude Code the clone is pre-wired: `.mcp.json` connects the `offdesk` MCP server to `examples/demo-en` and `.claude/skills/` links the three skills. For Codex or Antigravity, run `uv run offdesk install-skills --target codex --client examples/demo-en` (or `--target agy`) and add the same MCP command to that agent's config.

### Start on your own company

```bash
uvx offdesk init ./my-company --name "Acme Logistics" --lang en
uvx offdesk install-skills --client ./my-company   # skills for claude / agy / codex + ./.mcp.json
```

Then type `/offdesk` in your coding agent (it interviews you in short batches and writes proposals into `./my-company/graph/`), or run `uvx offdesk live ./my-company --open`.

### LLM provider, model and where to enter your key

offdesk calls no LLM API itself. The agent chat and the skills run on **your own coding agent CLI**:

| What | Provider and model | Where a judge enters a key |
|---|---|---|
| Live screen chat and analysis, terminal skills (default) | **Anthropic** through [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (`claude`). Tested with Claude Opus 5.5 (high and medium effort), Claude Sonnet 5.5 and Claude Fable 5.2. The chat uses Claude Code's default model; transcript analysis uses `sonnet`. Override in **Settings ⚙ → Model** or with `FDE_LIVE_MODEL` / `FDE_LIVE_ANALYSIS_MODEL`. | Any one of: `export ANTHROPIC_API_KEY=...`; paste it in the live screen **Settings ⚙ → Anthropic API key** (saved locally to `~/.claude/.env`, mode `0600`, and used by the local server to start the agent CLI); or sign in once with `claude`. |
| Live screen chat, alternative | **Google** through Antigravity (`agy`). Tested with Gemini 4 Neon (high). Pick it in **Settings ⚙ → Agent backend** or run `offdesk live CLIENT --agent agy`; model via `FDE_LIVE_AGY_MODEL`. | One-time Google account sign-in by running `agy`. It does **not** read `GEMINI_API_KEY`; without the sign-in the chat waits. |
| Terminal skills and MCP only | **OpenAI** Codex (`codex`) can use the skills and the MCP server in the terminal. It is not a backend of the live screen chat. | Codex's own sign-in or `OPENAI_API_KEY`. |
| Live transcription (optional) | **ElevenLabs** Scribe realtime. | `export ELEVENLABS_API_KEY=...` or **Settings ⚙ → ElevenLabs API key** (same local file). The browser only gets short-lived single-use tokens. |

**Without any key** you still get: the Relate graph, Cypher/Python queries, the MCP server, maps, problems, gaps, stage and POC readiness, the YAML export and the test suite.

**Semantic search** (optional, no key, runs locally): `uv sync --extra search`, then `uv run --extra search offdesk search examples/demo-en` builds the index. The first run downloads the pinned `BAAI/bge-m3` model (about 2.3 GB); on Linux, PyTorch may also pull several GB of CUDA libraries. Without the index, MCP queries fall back to literal matching and say so.

---

## The three agent skills

Agent-agnostic skills in [`skills/`](skills/) (Claude Code, Codex, Antigravity):

| Skill | What it does |
|---|---|
| [`/offdesk`](skills/offdesk/SKILL.md) | Discovery: first intake (`start`), gap-driven visit questions (`questions`), transcript or notes → graph proposals (`after-visit`), the live screen (`live`). The screen has two modes: **Live** for the conversation itself and **Analysis** for the work after it (transcript, proposals one at a time with their quotes, debrief, next questions). |
| [`/offdesk-poc`](skills/offdesk-poc/SKILL.md) | Ranks problems by computed loss and POC readiness, walks the impact chain, locks `POC_SPEC.md` (scope, KPI, definition of done) and builds a POC fitted to the company. |
| [`/offdesk-eval`](skills/offdesk-eval/SKILL.md) | Audits a built POC against the graph on six evidence-backed dimensions, runs it, and gives a verdict citing Relate UUIDs. |

MCP for any other host:

```json
{ "mcpServers": { "offdesk": { "command": "uvx", "args": ["offdesk", "mcp", "/ABS/PATH/TO/CLIENT"] } } }
```

---

## Terms

- **FDE (forward deployed engineer):** an engineer who works inside the client's company to find the problem worth solving and build the fix.
- **Gap / `WIDEN` gap:** something the graph does not know yet (a missing number, owner, verification), or a department nobody has asked about.
- **Basis:** where a number comes from: `stated` (someone said it), `estimate` (our own derivation), `document` or `data`. Only `document`/`data` can become `confirmed`.
- **Verdict:** `unverified`, `confirmed` (checked by someone other than its author) or `artifact` (disproven, excluded from ranking).
- **POC readiness:** a problem has a valued range, an owner and access to data, so a trial can be judged on numbers.
- **Steering Center:** our deployment platform (not public yet; clients use it). A POC that is accepted moves there. `tools/sc_sync.py` shares `Entity` and `DataSource` nodes with it, while discovery-only nodes stay marked `fde_only`.

---

## Architecture

```text
  Interviews / transcripts / documents / data exports
                        │
                        ▼
      ┌───────────────────────────────────┐
      │  Embedded Relate directory store  │  <client>/graph/
      │  ontology in the graph, NODE KEY  │  one writer, read-only readers
      │  SOURCED_FROM quote checks        │  optional VECTOR INDEX (.search/)
      └────────┬─────────────────┬────────┘
               │                 │
     ┌─────────▼───────┐  ┌──────▼─────────────────┐
     │  stdio MCP      │  │  Python domain layer   │
     │  tools/mcp/     │  │  tools/ontology/,      │
     │  10 tools       │  │  tools/workflow.py     │
     └────────┬────────┘  └──────┬───────────┬─────┘
              ▼                  ▼           ▼
     Coding agents        tools/render.py  tools/live/
     /offdesk, -poc,      offline map,     live screen: chat,
     -eval                gaps, stage      questions, transcript
```

- `tools/ontology/`: `Graph`, node and relation validation, `ontology.yaml`, `AgentContext` (bounded reads).
- `tools/workflow.py`: gaps, computed losses, POC readiness, stage.
- `tools/mcp/`, `tools/search.py`, `tools/render.py` + `tools/map/`, `tools/live/`, `tools/export.py`, `tools/sc_sync.py`.
- `guidelines/`: the agent's handbook (visits, evidence and value, verification, POC). `templates/client/`: a new client workspace.
- `offdesk/`: the CLI (`uvx offdesk`); the wheel bundles the framework. `npm/`: the `npx offdesk` launcher. `tests/`: Python suite. `e2e/`: Chromium tests on disposable data.

### Python API

```python
from tools.ontology.context import AgentContext
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph
from tools.workflow import EngagementWorkflow

with Graph(database=':memory:', read_only=False) as graph:
    source = graph.add_node('Visit 1', TYPES.SOURCE, {
        'kind': 'interview', 'date': '2026-12-01', 'provenance': 'Synthetic example',
        'consent': True, 'body': 'Rework costs us 48000 USD per year.',
    })
    problem = graph.add_node('Manual rework', TYPES.PROBLEM, {
        'baseline': 'Reported annual rework cost', 'unit_of_occurrence': 'rework order',
    }, source=source.id, quote='Rework costs us 48000 USD per year.')
    value = graph.add_value(problem.id, 'annual_loss', {
        'low': 48000, 'high': 48000, 'unit': 'USD/year', 'basis': 'stated', 'author': 'Elena',
    }, source=source.id, quote='Rework costs us 48000 USD per year.')

    page = AgentContext(graph).get_context(nodes=[problem.id])
    assert value.id in {node['id'] for node in page['nodes']}
    assert EngagementWorkflow(graph).gaps()  # valid evidence still reports a missing owner and verification
```

### CLI

```bash
offdesk demo [DIR] [--no-open|--copy-only]   # copy the demo; open the live screen unless told not to
offdesk init DIR [--name N] [--lang en|pl]   # new company workspace with an empty Relate graph
offdesk install-skills [--target auto|claude|agy|codex|all] [--client DIR]
offdesk live CLIENT [--agent claude|agy] [--port 8470] [--open] [--background]
offdesk serve CLIENTS_DIR --url https://...     # the live screen on your own server, with a sign-in: docs/self-hosting.md
offdesk render CLIENT [--check|--stage|--mode client|--lang en|pl]
offdesk export CLIENT                        # deterministic read-only graph.yaml
offdesk mcp CLIENT                           # stdio MCP server
offdesk search CLIENT                        # optional BGE-M3 index (needs the search extra)
offdesk doctor [--pl]
offdesk path                                 # where the bundled framework lives
```

---

## Prior work, third-party data and AI use (contest disclosure)

- **Prior work.** offdesk grew out of our internal FDE toolkit. Before the contest (Nov 4–11, 2026) it was a Markdown-based workspace with agent guidelines, a map renderer and an early live screen, with no database, no graph and no tests; those commits keep their original dates in this history. The repository was developed privately and published on Dec 11, 2026. Everything built on Relate was made during the contest period, from Nov 13, 2026: the embedded graph store and ontology, write-time quote checks, the MCP server, semantic search, the graph-backed live screen and maps, the `/offdesk-poc` and `/offdesk-eval` skills, the public-domain demo and the `offdesk` packages.
- **AI use.** Practically all code was written with AI coding agents (Claude Code, Codex, Antigravity), directed, reviewed and tested by us; the guidelines and skills were written the same way and refined in real client visits. At runtime the framework uses AI in three places: agent chat on your own Claude Code or Antigravity CLI, optional ElevenLabs Scribe transcription, and the optional local `BAAI/bge-m3` embedding model. The demo video voice-over was generated with ElevenLabs.
- **Demo video.** The narration and the pilot's voice are AI-generated (ElevenLabs). The pilot's answer is quoted from public U.S. Senate testimony.
- **Third-party data.** `examples/demo-en/` uses the U.S. Senate hearing *S. Hrg. 118-487* ([govinfo.gov](https://www.govinfo.gov/content/pkg/CHRG-118shrg57391/html/CHRG-118shrg57391.htm)) and U.S. DOT BTS on-time performance data ([transtats.bts.gov](https://www.transtats.bts.gov/)), both U.S. government works in the public domain. Names of witnesses and senators come from that public congressional record.
- **Security.** The live server binds to `127.0.0.1`, checks the `Host` header, requires a per-run token for writes and renders maps in sandboxed iframes. Keys are stored locally with mode `0600` and never logged or sent to the browser. Client data belongs in separate per-client repositories; only the public-domain demo lives here.

*Relate and Neo4j are trademarks of Neo4j, Inc. We use the names only to identify the product. offdesk is an independent open-source project by ToruAI (Apache-2.0) and is not endorsed by Neo4j.*
