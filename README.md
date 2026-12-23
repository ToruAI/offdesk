<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/ToruAI/offdesk/main/assets/logo/offdesk-light.svg">
    <img alt="offdesk" src="https://raw.githubusercontent.com/ToruAI/offdesk/main/assets/logo/offdesk-dark.svg" width="290">
  </picture>
</p>

<p align="center"><strong>Ask better questions in the meeting. Leave with a costed, evidence-backed map your coding agent can build from.</strong></p>

<p align="center">
  <a href="#install-and-start-a-new-project"><strong>Install and start a new project</strong></a> &nbsp; · &nbsp;
  <a href="https://www.youtube.com/watch?v=hBcfSjxa1Dg">▶ Watch the video</a> &nbsp; · &nbsp;
  <a href="#try-the-demo">Explore the demo</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/offdesk/"><img alt="PyPI" src="https://img.shields.io/pypi/v/offdesk?style=flat-square&label=pypi"></a>
  <a href="https://www.npmjs.com/package/offdesk"><img alt="npm" src="https://img.shields.io/npm/v/offdesk?style=flat-square&label=npm"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-green?style=flat-square"></a>
  <a href="https://relatedb.ai/"><img alt="Built on Relate" src="https://img.shields.io/badge/graph-Relate%20(embedded)-4a3fab?style=flat-square"></a>
</p>

You spend days interviewing people at a company. Everyone has a different idea of what is broken, few know what it costs, and what was said is gone by the next meeting. offdesk sits in the call with you, then turns what it heard into a map of the company where every problem has a price and a quote behind it.

[![A client call on the offdesk live screen: both sides transcribed, a suggested question, an answer from the agent with a web check. Then the proposal beside its quote, the debrief, the problem with its cost on the company map, and a coding agent answering from the same map.](https://raw.githubusercontent.com/ToruAI/offdesk/main/assets/screenshots/bakery.gif)](https://www.youtube.com/watch?v=hBcfSjxa1Dg)

*Northline Bakery is a fictional example. The call in the animation is staged on the real screen with prepared lines, and the terminal at the end is an illustration. Your new project starts empty.*

- **Know what to ask during the meeting.** offdesk listens to both sides of the call, shows the transcript live and suggests the next question from what was just said and from what the map still lacks.
- **Ask your agent and check facts while you talk.** Write to the agent mid-call, or let it look up a name or a claim on the web and show the source.
- **Turn the conversation into proposals and agreed actions.** After every meeting: proposals for the map, each beside its quote, and a debrief with who agreed to do what, by when. Go through it right away or let the agent prepare it while you are in the next call. Nothing enters the map until you approve it.
- **See the company and what its problems cost.** Processes in order, who owns them, which systems they use. Losses are computed in code from how often something happens and what one occurrence costs, and each number shows whether someone said it or a document confirms it.
- **Build the fix with your own coding agent.** The map is open to Claude Code, Codex and Antigravity through MCP and skills: pick the problem worth solving, build a proof of concept and audit it against the evidence.

Your client folder stays on your computer. The map, the gaps and the MCP server work without any API key.

## Install and start a new project

Install [uv](https://docs.astral.sh/uv/), then run these commands from the directory where you want to keep your project.

```bash
uv tool install offdesk
offdesk init ./my-company --name "My Company" --lang en
offdesk live ./my-company --open
```

Choose your own folder and company name. Use `--lang pl` for Polish. Run `init` once. To reopen the project, run only the last command.

In **Client sources**, add a note or a document. Start a **New thread** and attach the source. You can add a meeting later.

[Configure AI and transcription](#llm-provider-model-and-where-to-enter-your-key) · [Connect a coding agent](#connect-a-coding-agent) · [Self-host](docs/self-hosting.md) · [Contribute](#from-a-clone)

## From a call to a decision

1. **Start a thread.** Attach meetings, files, notes or links from **Client sources**. Each thread keeps its own selection. You can start without a meeting and add one later.
2. **Record a conversation.** Press **Record** after the other side agrees; the arrow next to it picks a microphone or call audio. With call audio, you and the other side are transcribed on two separate tracks. Follow the live transcript with [transcription enabled](#recording-and-privacy).
3. **After the meeting.** When you stop, the meeting opens with a summary of the talk. Go through the analysis now, or let the agent prepare it while you go into the next meeting. The live transcript is already the draft, so nothing has to be transcribed again.
4. **Review the evidence.** Under **Proposals**, compare each suggestion with the highlighted passage. Approve, correct or reject it. **Undo** reverses a decision. Nothing reaches the map without your approval. The **Debrief** lists what was agreed (who, what, by when), what worked in the conversation and what to do better, each with its quote.
5. **Explore the map.** Select an item to inspect its connections and sources. **More links** reveals hidden connections. Ask the agent about an item or return to your thread.

Read more about [threads and sources](docs/threads-and-sources.md).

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

### Connect a coding agent

```bash
offdesk install-skills --client ./my-company
```

Run `/offdesk` in your coding agent to start an interview and save proposals to `./my-company/graph/`.

### LLM provider, model and where to enter your key

The live screen runs a coding agent CLI for chat and analysis. You can also use the skills in your terminal.

| Feature | Provider | Setup |
|---|---|---|
| Local chat, live questions and meeting proposals | Claude Code (`claude`). Pick the chat model by the message box; the list comes from Claude Code itself. The **Models** page sets a model per task (chat, live questions, web checks) and shows today's cost. | Sign in with `claude` or set `ANTHROPIC_API_KEY`. Local **Settings** asks for the key only when Claude Code is not signed in. |
| Alternative local chat | Antigravity (`agy`) | Sign in with Google using `agy`; its models then appear in the model picker. You can also pass `--agent agy`. Meeting proposals require Claude Code. |
| Terminal skills and MCP only | **OpenAI** Codex (`codex`) can use the skills and the MCP server in the terminal. It is not a backend of the live screen chat. | Codex's own sign-in or `OPENAI_API_KEY`. |
| Optional transcription | ElevenLabs Scribe | Set `ELEVENLABS_API_KEY` or use local **Settings**. The browser uses a short-lived token for live audio. |

### Recording and privacy

Get consent before recording. Live transcription sends audio to ElevenLabs. Agent features can send conversation content and attached evidence to the selected provider. **Web checks** are off for new clients. When enabled, they can send short phrases from the call to a search provider. Upgrades keep saved preferences.

The local server listens on the loopback interface. Local keys entered in Settings are saved in `~/.claude/.env`. Keep client folders private. Recordings and chat logs under `raw/` are ignored by Git, but saved sources, quotes and generated maps can contain sensitive information. Back up the entire workspace separately.

**Keep transcripts in the client's repository.** Set `"commit_transcripts": true` in `fde.json` (or run `offdesk init` with `--commit-transcripts`). The live screen then commits and pushes each transcript right after the conversation, and shows a red notice while one exists only on your computer. It is off by default: a transcript is raw and names people, so turn it on only for a private repository. Audio is not included; back it up yourself.

When upgrading a hosted server, finish pending uploads first and reload browser tabs before recording. See the [hosting guide](docs/self-hosting.md) for upload recovery and authentication.

**Without any key** you still get: the Relate graph, Cypher/Python queries, the MCP server, maps, problems, gaps, stage and POC readiness, the YAML export and the test suite.

**Semantic search** (optional, no key, runs locally): `uv sync --extra search`, then `uv run offdesk search ./offdesk-demo` builds the index. The first run downloads the pinned `BAAI/bge-m3` model (about 2.3 GB); on Linux, PyTorch may also pull several GB of CUDA libraries. Without the index, MCP queries fall back to literal matching and say so.

## Try the demo

With [uv](https://docs.astral.sh/uv/) installed, run

```bash
uvx offdesk demo
```

With Node 18+ and uv, you can also run `npx -y offdesk demo`. Both commands open a local copy of the **Southwest Airlines** case in `./offdesk-demo`. Exploring it requires no API key or database server.

Open **Company map** and find **Disconnected aircraft and crew scheduling systems**. Follow the links to the affected teams, then check the evidence behind the loss estimate. Flight records confirm the cancellation count. The cost per cancellation is still an estimate.

<details>
<summary>Run the demo with a coding agent</summary>

Paste this into Claude Code, Codex or Antigravity.

```text
Clone https://github.com/ToruAI/offdesk and read AGENTS.md.
Run the demo in the background. Show me the most expensive problem,
the quotes behind its numbers and what still needs verification.
```

For agent setup, see [AGENTS.md](AGENTS.md). Use a writable copy of the demo and leave `examples/demo-en/graph/` unchanged.

</details>

## How to read a loss estimate

The [Southwest case](examples/demo-en/README.md) combines U.S. Senate testimony with U.S. Department of Transportation flight records. The sources answer different questions.

| Question | Evidence | What it tells you |
| --- | --- | --- |
| Where did scheduling break down? | Senate testimony | Aircraft and crew scheduling relied on separate systems, affecting dispatch and crew reassignment. |
| How many cancellations were coded as carrier-related? | BTS flight records | BTS lists 14,424 cancellations under carrier code A for the event. It does not attribute every cancellation to this one problem. |
| What did each cancellation cost? | Analyst estimate | $45,000–$50,000 per flight, pending verification. |

Offdesk checks each supporting quote against the source text. It multiplies frequency by cost per occurrence and gives the result the confidence of its weakest input. An event total stays separate from an annual loss. Here, verifying the cancellation count still leaves the cost per flight open.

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
- **Your own client:** `offdesk init ./my-company` creates `./my-company/graph/`; raw recordings and chats stay in the git-ignored `raw/` unless you choose `--commit-transcripts`.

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
