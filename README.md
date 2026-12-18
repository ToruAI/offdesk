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
</p>

# offdesk

**Trace a business problem from the interview to its financial impact.** offdesk connects meetings, documents, people and processes in a [Relate](https://relatedb.ai/) graph. Follow an estimate back to the original quote, check who owns the process and decide what to test first.

[![offdesk demo: the right key comes from evidence, one Cypher query from quote to owner, one problem from interview to solved](assets/screenshots/demo-key.gif)](https://www.youtube.com/watch?v=hBcfSjxa1Dg)

<p align="center"><a href="https://www.youtube.com/watch?v=hBcfSjxa1Dg"><b>▶ Watch the case study with sound (earlier interface)</b></a></p>

```bash
# Python, with uv (https://docs.astral.sh/uv/)
uvx offdesk demo

# Node 18+ (runs uvx for you, so it needs uv too)
npx -y offdesk demo
```

The demo copies a public case to `./offdesk-demo` and opens the live screen on port 8470 or the next free port. Open **Company map** to explore the processes, losses and unanswered questions. The demo needs no API key or database server. [Agent chat, analysis and transcription](#llm-provider-model-and-where-to-enter-your-key) use optional services.

**Prefer to delegate?** Paste this into Claude Code, Codex or Antigravity:

```text
Clone https://github.com/ToruAI/offdesk, read its AGENTS.md and run the demo.
Then show me the most expensive problem in the graph,
with the quotes behind its numbers.
```

> [!NOTE]
> **For AI coding agents.** Read [`AGENTS.md`](AGENTS.md) first: it opens with a section for a fresh clone. Run `uv sync`, then the keyless commands listed there, and explore the demo graph through the `offdesk` MCP server (`.mcp.json`). Start the live server with `--background`, never in the foreground. Do not write to `examples/demo-en/graph/`; copy the demo first.

## From a call to a decision

1. **Start a thread.** Use **New thread** for a question or a project. Attach existing meetings, files, notes or links from **Client sources**. Each thread keeps its own selection.
2. **Record when you need to.** Choose microphone or call audio and confirm the participants agreed. A recording stays with the thread where it started, even if you switch threads during the call. With live transcription enabled, follow the text and jump from a suggested question to the words behind it.
3. **Review a meeting.** Open it from the sidebar, check the transcript and review proposals alongside the evidence. Approve, correct or reject each proposal. Use **Undo** to reverse a decision.
4. **Explore the map.** Select an item to see its connections and sources. **More links** reveals lines hidden to reduce crossings. Ask the agent about an item or return to your thread.

See [threads and sources](docs/threads-and-sources.md) for the workflow and [self-hosting](docs/self-hosting.md) for sign-in, client folders and mobile recording.

## Get started

| You are | Start with | Then |
|---|---|---|
| Exploring the demo | `uvx offdesk demo` | Company map → Problems → To ask, then [How it uses Relate](#how-it-uses-relate) |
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

Local use requires Python 3.13+ and [uv](https://docs.astral.sh/uv/). The npm launcher also needs Node 18+. Docker is optional for [self-hosting](docs/self-hosting.md).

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
uv run offdesk demo ./offdesk-demo  # open a writable copy of the bundled example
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

The live screen runs a coding agent CLI for chat and analysis. You can also use the skills in your terminal.

| Feature | Provider | Setup |
|---|---|---|
| Local chat, live questions and meeting proposals | Claude Code (`claude`). Chat uses the CLI default. Live analysis defaults to `sonnet`. | Sign in with `claude` or set `ANTHROPIC_API_KEY`. Local **Settings** also accepts the key. |
| Alternative local chat | Antigravity (`agy`) | Sign in with Google using `agy`, then select it under **Settings** or pass `--agent agy`. Meeting proposals require Claude Code. |
| Terminal skills and MCP only | **OpenAI** Codex (`codex`) can use the skills and the MCP server in the terminal. It is not a backend of the live screen chat. | Codex's own sign-in or `OPENAI_API_KEY`. |
| Optional transcription | ElevenLabs Scribe | Set `ELEVENLABS_API_KEY` or use local **Settings**. The browser uses a short-lived token for live audio. |

### Recording and privacy

Get consent before recording. Live transcription sends audio to ElevenLabs. Agent features can send conversation content and attached evidence to the selected provider. **Web checks** are off for new clients. When enabled, they can send short phrases from the call to a search provider. Upgrades keep saved preferences.

The local server listens on the loopback interface. Local keys entered in Settings are saved in `~/.claude/.env`. Keep client folders private. Recordings and chat logs under `raw/` are ignored by Git, but saved sources, quotes and generated maps can contain sensitive information. Back up the entire workspace separately.

When upgrading a hosted server, finish pending uploads first and reload browser tabs before recording. See the [hosting guide](docs/self-hosting.md) for upload recovery and authentication.

**Without any key** you still get: the Relate graph, Cypher/Python queries, the MCP server, maps, problems, gaps, stage and POC readiness, the YAML export and the test suite.

**Semantic search** (optional, no key, runs locally): `uv sync --extra search`, then `uv run offdesk search ./offdesk-demo` builds the index. The first run downloads the pinned `BAAI/bge-m3` model (about 2.3 GB); on Linux, PyTorch may also pull several GB of CUDA libraries. Without the index, MCP queries fall back to literal matching and say so.

---

## The three agent skills

Agent-agnostic skills in [`skills/`](skills/) (Claude Code, Codex, Antigravity):

| Skill | What it does |
|---|---|
| [`/offdesk`](skills/offdesk/SKILL.md) | Start discovery, plan a visit, work through a conversation and review evidence after the meeting. Recording starts the live view. Open a meeting to review it. |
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

## Demo sources and credits

- **Demo video.** The narration and the pilot's voice are AI-generated (ElevenLabs). The pilot's answer is quoted from public U.S. Senate testimony.
- **Third-party data.** `examples/demo-en/` uses the U.S. Senate hearing *S. Hrg. 118-487* ([govinfo.gov](https://www.govinfo.gov/content/pkg/CHRG-118shrg57391/html/CHRG-118shrg57391.htm)) and U.S. DOT BTS on-time performance data ([transtats.bts.gov](https://www.transtats.bts.gov/)), both U.S. government works in the public domain. Names of witnesses and senators come from that public congressional record.

*Relate and Neo4j are trademarks of Neo4j, Inc. We use the names only to identify the product. offdesk is an independent open-source project by ToruAI (Apache-2.0) and is not endorsed by Neo4j.*
