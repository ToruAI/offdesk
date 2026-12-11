<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/offdesk-light.svg">
    <img alt="offdesk" src="assets/logo/offdesk-dark.svg" width="420">
  </picture>
</p>

<p align="center"><b>Evidence-backed company graphs for forward deployed engineers</b></p>

# offdesk

> **Built for the Relate by Neo4j Hackathon 2026 (*"Context, Connected"*)**

An open-source, zero-server workspace, CLI, MCP server, and coding-agent skill suite (`Claude Code`, `Codex`, `Antigravity agy`) that turns messy operational discovery into an **evidence-backed, queryable company graph on embedded [Relate by Neo4j](https://relatedb.ai/)**.

---

## Use case

Forward Deployed Engineers (FDEs) — and founders diagnosing their own operations — spend weeks interviewing operators, reconciling conflicting executive vs. frontline claims, checking real data exports, and scoping Proofs of Concept. Flat Markdown notes and generic vector RAG break down here because:

- **Impact chains span multiple hops, not keywords:** A bottleneck (`problem`) affects specific `process` steps (`journey_step`, `FEEDS`), depends on specific `system`s and `DataSource`s, has a `person` who `OWNS` the workflow and another who `DECIDES_ON` budget, and carries separate `value` nodes (`frequency` × `cost_per_occurrence`) with independent verification status.
- **Provenance must be enforced at write time:** Every claim, link, and numeric estimate in `offdesk` requires a `SOURCED_FROM` citation whose exact quote exists inside a graph-native `source` node's `body`. Spoken claims stay `stated / unverified`; numbers become `confirmed` only after independent document or data verification. Annual losses are always computed in code — never guessed or hand-multiplied.
- **Models evolve, not just append:** Superseded workarounds are marked `review: rejected` and disproven assumptions are preserved with `verdict: artifact` rather than silently overwritten.

---

## How it uses Relate

- **Mode:** `directory` (`<client>/graph/`) — embedded in-process via `relate-db>=1.6.0` (zero database server, zero Docker, zero signup).
- **Why directory mode:**
  - **Git-committable durable snapshots + WAL:** Each company workspace is a self-contained repository whose `graph/` directory (snapshots, WAL, ontology metadata, `.relate.lock`) commits cleanly to Git (excluding transient `.relate.writer` leases) alongside a one-way human-readable `graph.yaml` diff.
  - **Safe multi-tool access without a server:** Short-lived `read_only=True` snapshots power concurrent reads from the stdio MCP server (`tools/mcp`), offline HTML map renderer (`tools/render.py`), workflow gap analyzer (`tools/workflow.py`), and optional Live UI (`tools/live/`), while validated writes serialize atomically through `Graph`.
  - **In-process hybrid search:** Optional local `BAAI/bge-m3` embeddings build a rebuildable Relate `VECTOR INDEX` (`<client>/.search/`) that seeds multi-hop graph traversals inside `AgentContext.get_context(query=...)`.
- **What the graph models ([tools/ontology/ontology.yaml](tools/ontology/ontology.yaml)):**
  - Registered via Relate's `CALL db.ontology.set($ontology)` preview with `NODE KEY` constraints.
  - **7 node types:** `Entity` (`company`, `department`, `person`, `process`, `system`, `service`, `metric`, `money_flow`), `DataSource`, `source`, `problem`, `value`, `solution`, `trial`.
  - **Typed relations:** `FEEDS`, `USES`, `OWNS`, `DECIDES_ON`, `PART_OF`, `WORKS_IN`, `DELIVERS`, `MEASURES`, `FROM`, `TO`, `AFFECTS`, `CAUSED_BY`, `HAS_VALUE`, `SOURCED_FROM`, `STEMS_FROM`, `ADDRESSES`, `TESTS`.

---

## Where the data lives

- **Inspectable persistent Relate `1.6.0` store:** [`examples/demo-en/graph/`](examples/demo-en/graph/) (57 nodes, 211 relationships, 0 quote failures across 98 `SOURCED_FROM` + 105 domain links — **Southwest Airlines Dec 2022 Operations Case**, see [`examples/demo-en/README.md`](examples/demo-en/README.md)).
- **Real public-domain verification CSVs:**
  - [`examples/demo-en/evidence/samples/bts_southwest_dec2022_daily_origin.csv`](examples/demo-en/evidence/samples/bts_southwest_dec2022_daily_origin.csv) (`1,284` rows, official U.S. DOT BTS Dec 20–31, 2022 Southwest flights)
  - [`examples/demo-en/evidence/samples/bts_dec2022_carrier_comparison.csv`](examples/demo-en/evidence/samples/bts_dec2022_carrier_comparison.csv) (`48` rows, `WN` vs `UA`/`DL`/`AA` storm benchmark)
- **Zero-server offline views & Git diff:** [`examples/demo-en/view/index.html`](examples/demo-en/view/index.html), [`examples/demo-en/view/client.html`](examples/demo-en/view/client.html), [`examples/demo-en/graph.yaml`](examples/demo-en/graph.yaml).

---

## Setup and run

**Prerequisites:** Python **3.13+** and [`uv`](https://docs.astral.sh/uv/) (or Node 18+ for `npx offdesk`, which wraps `uvx offdesk`). No Docker, no database server, no frontend build step.

### 1. Try it right now with the included demo (zero API keys required)

**Option A — One-command install via PyPI or npm:**

```bash
uvx offdesk demo                  # copies demo to ./offdesk-demo & opens local UI (http://127.0.0.1:8471)
# or via npm (wraps uvx offdesk):
npx offdesk demo
```

Prefer **pure CLI / zero server** (no browser server at all)?

```bash
uvx offdesk demo --copy-only      # copies demo to ./offdesk-demo without starting any server
uvx offdesk render offdesk-demo --stage
uvx offdesk render offdesk-demo --check
uvx offdesk export offdesk-demo
open offdesk-demo/view/index.html # self-contained offline interactive SVG Company Map & Process Map
```

**Option B — From a git clone:**

```bash
git clone https://github.com/ToruAI/offdesk.git
cd offdesk
uv sync

# Zero-server CLI inspection & offline map (no API keys needed)
uv run offdesk render examples/demo-en --stage
uv run offdesk render examples/demo-en --check
uv run offdesk render examples/demo-en
open examples/demo-en/view/index.html

# Or launch the optional local Live UI
uv run offdesk live examples/demo-en --open
```

Check your environment anytime:

```bash
uvx offdesk doctor                # or: uv run offdesk doctor
```

---

### 2. Start fresh on your own company (without the demo)

Initialize an empty company workspace with a durable Relate `graph/` store in one command:

```bash
uvx offdesk init ./my-company --name "Acme Logistics" --lang en
```

Then choose your workflow:
- **Terminal-first with your coding agent:** run `uvx offdesk install-skills --client ./my-company`, open your coding agent (`claude`, `agy`, or `codex`), and type `/fde` — the agent interviews you in compact 3–4 question batches, writes grounded proposals into `./my-company/graph/`, checks discovery gaps, and renders `./my-company/view/index.html`.
- **Interactive local UI (optional, great for live client calls):** run `uvx offdesk live ./my-company --open`.

---

### 3. Connect coding agents, skills & API keys (for Judges)

#### What works with ZERO API keys
- Inspecting the embedded Relate `1.6.0` store (`examples/demo-en/graph/`), running Cypher/Python queries, checking discovery gaps (`--check`), stage & POC readiness (`--stage`), exporting `graph.yaml`, starting the stdio MCP server (`offdesk mcp`), building the local BGE-M3 vector index (`offdesk search`), opening the offline interactive HTML map (`view/index.html`), browsing the Company Map / Process Map / Problems / To Ask tabs in the Live UI, and running the full 120-test suite.

#### LLM Provider, Model & Where to Enter Your API Key
Interactive AI chat (in the Live UI) and terminal agent skills (`/fde`, `/fde-poc`, `/fde-eval`) run through your local coding agent CLI:

| Feature | Provider & Default Model | Where a judge enters their key |
|---|---|---|
| **Interactive AI Chat & Skills** (default) | **Anthropic Claude** via [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) (`claude`, default model configured by Claude Code, e.g. `claude-sonnet-4-6`; override in Live UI **Settings ⚙** or `FDE_LIVE_MODEL`) | Export `ANTHROPIC_API_KEY=sk-ant-...` in your shell, **or** paste it into Live UI **Settings (⚙) → Anthropic API key** (saved locally to `~/.claude/.env` mode `0600`), **or** sign in via `claude`. |
| **Alternative coding agent CLIs** | **Antigravity** (`agy`, pass `--agent agy` or pick in Settings ⚙) or **OpenAI Codex** (`codex`, `OPENAI_API_KEY`) | Standard CLI auth / env var for that agent. |
| **Optional Live Voice Transcription** (Live UI mic/call panel only) | **ElevenLabs Realtime Scribe** | Export `ELEVENLABS_API_KEY=sk_...` in your shell **or** paste it into Live UI **Settings (⚙) → ElevenLabs API key** (saved locally to `~/.claude/.env` mode `0600`). Not needed for maps, chat, or terminal skills. |

> Never commit API keys to Git. `offdesk` never logs keys or sends them to the browser (for ElevenLabs, the local server issues short-lived single-use STT tokens only).

#### Install all 3 agent skills + `.mcp.json` in one command

```bash
# Auto-detects Claude Code, Antigravity (agy), and Codex; writes ./.mcp.json for your client folder
uvx offdesk install-skills --client ./offdesk-demo

# Or target a specific agent (--target claude|agy|codex|all)
uvx offdesk install-skills --target claude --client ./my-company
```

*(If you cloned this repo directly, `.claude/skills/` and `.mcp.json` are already pre-wired to `examples/demo-en/` for Claude Code.)*

| Skill | Path | What it does |
|---|---|---|
| **`/fde`** | [`skills/fde/SKILL.md`](skills/fde/SKILL.md) | Full headless or live discovery cycle: grouped intake (`start`), gap-driven visit questions (`questions`), grounded graph proposals (`after-visit`), verification, auto-closing answered questions, and optional `fde live`. |
| **`/fde-poc`** | [`skills/fde-poc/SKILL.md`](skills/fde-poc/SKILL.md) | Queries `<client>/graph/` via Relate MCP or Python, ranks problems by computed annual loss & POC readiness, walks the multi-hop impact chain, locks `POC_SPEC.md`, and builds a company-fitted runnable POC + tests. |
| **`/fde-eval`** | [`skills/fde-eval/SKILL.md`](skills/fde-eval/SKILL.md) | Independently audits a built POC in a fresh session against `<client>/graph/` across 6 evidence-backed dimensions, executes the POC/tests, and outputs a verdict citing Relate UUIDs and observed outputs. |

#### Manual MCP server configuration (for any MCP host)

```json
{
  "mcpServers": {
    "fde": {
      "command": "uvx",
      "args": ["offdesk", "mcp", "/ABS/PATH/TO/CLIENT"]
    }
  }
}
```

---

## Included Inspectable Demo (`examples/demo-en/`)

**Southwest Airlines — Dec 2022 Operations Case** ([`examples/demo-en/README.md`](examples/demo-en/README.md)):
- Built **100% organically by the FDE framework** from **unedited, public-domain U.S. Senate Commerce Committee Hearing transcripts** ([`S. Hrg. 118-487` / `CHRG-118shrg57391`](https://www.govinfo.gov/content/pkg/CHRG-118shrg57391/html/CHRG-118shrg57391.htm), Feb 9, 2023 — verbatim testimonies of SWAPA Pilots Union President Casey Murray, Southwest COO Andrew Watterson, Flyers' Rights President Paul Hudson, and live Senate cross-examination Q&A) independently verified against **real U.S. DOT Bureau of Transportation Statistics (BTS) Dec 2022 flight data**.
- **57 Relate `1.6.0` nodes, 211 edges**, 0 quote failures: 6-step `FEEDS`-connected operational backbone (`Schedule Planning & Point-to-Point Network` → `Winter Hub Ramp & De-icing Ops` → `Flight Dispatch & Irregular Ops Recovery` → `Crew Scheduling & Reassignment` → `Flight Execution & Crew Duty` → `Customer Rebooking, Baggage & Refunds`), real systems (`The Baker`, `SkySolver`, `Crew Scheduling Phone System`, `Early Indicator Operational Dashboard`, `Customer Rebooking, Refund & Baggage Portal`), and 6 operational problems.
- **2 POC-ready bottlenecks** with **BTS `data`-confirmed frequency** (`14,424` Carrier Code `A` cancellations = `86.4%` of `16,701` total vs `4.98%` peer storm average across United/Delta/American; `628–2,248` cancellations at DEN + MDW), while honestly keeping per-flight dollar unit cost (`$45k–$50k`) `stated / unverified` pending Finance/10-K verification.
- **Non-append-only model evolution:** 1 disproven assumption (`verdict: artifact` — attributing the full `$820M` meltdown to weather, disproven by BTS cause codes showing `13.3%` Weather `B` vs `86.4%` Carrier `A` and `2,397` Carrier / `0` Weather on Dec 29) and 1 retired workaround (`Manual phone-based crew reassignment workaround`, `review: rejected`), plus 5 follow-up questions (`questions/2023-02-20-follow-up.md`) and 22 open discovery gaps.

---

## Architecture & Relate Capabilities

```text
  Interviews / Transcripts / Documents / Data Exports
                          │
                          ▼
        ┌───────────────────────────────────┐
        │  Embedded Relate Directory Store  │  <client>/graph/
        │  • db.ontology.set (preview)      │  • NODE KEY constraints
        │  • Atomic validated writes        │  • Short-lived read_only=True
        │  • SOURCED_FROM quote checks      │  • Optional BGE-M3 VECTOR INDEX
        └────────┬─────────────────┬────────┘
                 │                 │
      ┌──────────▼──────┐   ┌──────▼─────────────────┐
      │  Stdio MCP      │   │  Python Domain Layer   │
      │  tools/mcp/     │   │  tools/ontology/       │
      │  • find_nodes   │   │  • Graph, AgentContext │
      │  • get_context  │   │  • EngagementWorkflow  │
      │  • get_sources  │   │  • ValueNode.annual_   │
      │  • inspect      │   │    loss (computed)     │
      │  • add/link/    │   └──────┬───────────┬─────┘
      │    update_node  │          │           │
      └────────┬────────┘          ▼           ▼
               │          tools/render.py  tools/live/
               ▼          (zero-server     (optional Live UI:
      Coding Agents        Company Map +    chat, carousel,
      /fde · /fde-poc      Process Map +    mic/call STT,
      /fde-eval            Problems/Gaps)   map & tabs)
```

1. **Embedded Python database (`relate-db>=1.6.0`):** `Graph` ([tools/ontology/graph/graph.py](tools/ontology/graph/graph.py)) owns `relate.connect(path, read_only=...)`, registers our ontology via `CALL db.ontology.set($ontology)`, and enforces `NODE KEY` uniqueness.
2. **Bounded, agent-ready reads ([tools/ontology/context.py](tools/ontology/context.py), [tools/mcp/reads.py](tools/mcp/reads.py)):** Two-hop neighborhood selection (`get_context`) and full-source pagination (`get_sources`) with strict 64 KiB budgets, opaque continuation cursors, retained read-only snapshots, and actionable validation errors.
3. **In-process hybrid vector + graph search ([tools/search.py](tools/search.py)):** Optional pinned `BAAI/bge-m3` embeddings (`uv sync --extra search`, `offdesk search CLIENT`) stored in a rebuildable Relate `VECTOR INDEX` (`<client>/.search/`).
4. **Computed valuation & POC readiness ([tools/workflow.py](tools/workflow.py)):** Annual losses computed in code (`frequency × cost_per_occurrence`) inheriting the weakest evidence basis (`stated` vs. `document`/`data`); prioritized depth + `WIDEN` discovery gaps and POC readiness gates.
5. **Steering Center schema boundary (`fde_only`):** `tools/sc_sync.py` and MCP `get_sc_ontology` separate shared `Entity`/`DataSource` nodes from FDE-only discovery overlays.

---

## Programmatic Python API Example

```python
from tools.ontology.context import AgentContext
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph
from tools.workflow import EngagementWorkflow

with Graph(database=':memory:', read_only=False) as graph:
    source = graph.add_node('Visit 1', TYPES.SOURCE, {
        'kind': 'interview',
        'date': '2026-12-01',
        'provenance': 'Synthetic example',
        'consent': True,
        'body': 'Rework costs us 48000 USD per year.',
    })
    problem = graph.add_node('Manual rework', TYPES.PROBLEM, {
        'baseline': 'Reported annual rework cost',
        'unit_of_occurrence': 'rework order',
    }, source=source.id, quote='Rework costs us 48000 USD per year.')
    value = graph.add_value(problem.id, 'annual_loss', {
        'low': 48000, 'high': 48000, 'unit': 'USD/year',
        'basis': 'stated', 'author': 'Elena',
    }, source=source.id, quote='Rework costs us 48000 USD per year.')

    page = AgentContext(graph).get_context(nodes=[problem.id])
    assert value.id in {node['id'] for node in page['nodes']}
    assert EngagementWorkflow(graph).gaps()  # Valid evidence still reports missing owner & verification.
```

---

## CLI Reference & Tests

```bash
offdesk demo [DIR] [--copy-only]      # copy English demo and open Live UI (or --copy-only for zero-server CLI)
offdesk init DIR [--name N] [--lang]  # create a fresh company workspace with an empty Relate graph/ store
offdesk install-skills [--client DIR] # install /fde, /fde-poc, /fde-eval (+ .mcp.json) for claude/agy/codex
offdesk live CLIENT [--agent claude|agy] [--port 8471] [--open]
offdesk render CLIENT [--check|--stage|--mode client|--lang en|pl]
offdesk export CLIENT                 # write deterministic read-only graph.yaml
offdesk mcp CLIENT                    # start stdio Relate MCP server
offdesk search CLIENT                 # build optional BGE-M3 Relate vector index (requires search extra)
offdesk doctor [--pl]                 # check Python, relate-db, agent CLI, and optional API keys
offdesk path                          # print bundled framework path

# Run the full test suite (from a git clone)
uv run python -m unittest discover -s tests
```

---

## Prior Work, Third-Party Data & AI Use (Contest Disclosure)

- **Prior work:** `offdesk` grew out of our internal FDE framework. Before the contest period (Nov 4–11, 2026) it was a Markdown-based workspace with agent guidelines, a map renderer, and an early live screen; those commits remain in Git history with their original dates. Everything built on Relate was created during the contest period (Nov 13 – Dec 11, 2026): the embedded Relate directory store and ontology, write-time provenance checks, stdio MCP server, hybrid vector search, graph-backed Company Map / Process Map & Live UI, `/fde-poc` and `/fde-eval` skills, the public-domain Southwest Airlines demo, and the `offdesk` PyPI/npm packages.
- **AI use:** Practically all of the code in this repository was written with AI coding agents (Claude Code, Codex, and Antigravity), directed, reviewed, and tested by us; the guidelines and skills were written the same way and refined through test visits. At runtime the framework uses AI in three places: interactive agent chat runs on the user's/judge's own coding agent CLI (`Claude Code` or `Antigravity`), optional live transcription uses ElevenLabs Scribe, and optional semantic search uses the open `BAAI/bge-m3` embedding model running locally. The voice-over in our demo video was generated with ElevenLabs.
- **Third-party data:** `examples/demo-en/` uses U.S. Senate Hearing `S. Hrg. 118-487` (`govinfo.gov`) and U.S. DOT BTS On-Time Reporting Carrier Performance data (`transtats.bts.gov`), both U.S. government works in the public domain.

## Tech Stack & Security Notes

- **Core:** Python 3.13+, `uv`, embedded [Relate by Neo4j](https://relatedb.ai/) (`relate-db>=1.6.0`), `mcp` Python SDK, `PyYAML`, `certifi`, optional `sentence-transformers` (`BAAI/bge-m3`), vanilla HTML/CSS/ES modules + inline SVG (zero frontend build step).
- **Security:** The local live server binds strictly to `127.0.0.1`, validates the `Host` header, requires a per-run CSRF token (`X-FDE-Token`) for writes, and renders maps/tabs inside sandboxed iframes. Raw recordings, transcripts, and client chats stay in gitignored `raw/`; API keys are stored locally (`0600`) and never logged or sent to the browser. Client workspaces belong in separate per-client repositories; only public-domain demo material lives in this repo.
