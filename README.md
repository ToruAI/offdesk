<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/offdesk-light.svg">
    <img alt="offdesk" src="assets/logo/offdesk-dark.svg" width="420">
  </picture>
</p>

<p align="center"><b>Evidence-backed company graphs for forward deployed engineers</b></p>

# FDE Framework — Evidence-Backed Company Graphs on Relate

> **Built for the Relate by Neo4j Hackathon 2026 (*"Context, Connected"*)**

An open, zero-server workspace and skill suite for **Forward Deployed Engineers (FDEs)** and their coding agents (Claude Code, Codex, Antigravity `agy`).

Instead of scattering interview notes, problem estimates, and system constraints across flat Markdown folders or generic vector RAG, every client engagement lives in a **single embedded [Relate by Neo4j](https://neo4j.com) graph database** (`<client>/graph/`). Every entity, problem, numeric estimate, and relationship is linked to verbatim quotes inside graph-native `source` nodes — so agents traverse the real impact chain before asking the next question, building a Proof of Concept, or auditing whether a POC actually solves the client's bottleneck.

---

## Why an embedded graph (and why Relate)?

Flat notes and vanilla RAG break down during technical discovery and POC engineering:

- **Impact chains span hops, not keywords:** A bottleneck (`problem`) affects specific steps of the order path (`process`), which depend on specific `system`s and `DataSource`s, have a `person` who `OWNS` the workflow and another who `DECIDES_ON` budget, and carry separate `value` nodes (`frequency` × `cost_per_occurrence`) with independent verification status.
- **Provenance must be enforced at write time:** Our Relate graph rejects any claim or number without a `SOURCED_FROM` citation whose exact quote exists inside the source's `body`. Annual loss is never guessed or stored as a hand-multiplied product — code computes it from confirmed vs. unverified components.
- **Zero-server portability:** Because Relate runs embedded in-process inside Python (`relate-db`), each client repository carries its own self-contained, Git-committable `graph/` store — inspectable locally via Cypher, stdio MCP, Python, local BGE-M3 vector search, and a zero-build HTML/SVG map.

---

## Install and try it (one command)

```bash
uvx offdesk demo     # Python package, needs uv: https://docs.astral.sh/uv/
npx offdesk demo     # the same through npm (runs uvx offdesk for you)
```

`offdesk demo` copies the English demo company to `./offdesk-demo` and opens the live screen. Other commands: `offdesk live CLIENT`, `offdesk render CLIENT [--check|--stage]`, `offdesk export CLIENT`, `offdesk mcp CLIENT`, `offdesk doctor`, `offdesk --help`.

---

## Quickstart from a clone (Zero-Server, 2 Commands)

Requires **Python 3.13+** and [`uv`](https://docs.astral.sh/uv/). No Docker, no database server, no build step.

```bash
uv sync
uv run python tools/live/server.py examples/demo-en --open
```

That launches the local **FDE Live Screen** (`http://127.0.0.1:8471`) on the included English demo case (**Southwest Airlines — Dec 2022 Operations Case**, `examples/demo-en/`, built organically by our FDE agent from verbatim public-domain U.S. Senate hearing transcripts + real U.S. DOT BTS flight data):

- **Agent workspace (center):** Multi-conversation chat backed by your local coding agent (`claude -p` or `agy -p`) connected to the client's Relate graph via stdio MCP, collapsible live reasoning/tool steps, Relate-grounded starter prompts, and a permanent **Open Questions carousel** with typed or voice-dictated answers that write proposals back into Relate.
- **Company map & Process map tab:** Interactive, zero-build SVG company graph (wide landscape column-aligned process backbone, directed arrows, boxed nodes, compact capped problem pills with expandable `+N` chips and synchronized multi-place highlighting), linear **Process Map** board derived directly from `journey_step` + `FEEDS`, ranked **Problems** with verified vs. unverified annual loss, and categorized **To Ask** gaps.
- **Live transcript panel (right):** Real-time mic or call-audio capture (`getDisplayMedia` + mic mix) with ElevenLabs Scribe STT (optional — set your API key in Settings) and automatic open-question closing from live transcript analysis.
- **EN / PL UI switch & Settings:** Switch interface language, agent CLI backend (`claude` / `agy`), model override, and live analysis interval directly from the sidebar gear button.

### LLM Provider, Model & API Key Setup (for Judges)

- **Zero API keys needed** to inspect the embedded Relate `1.6.0` store, run Cypher/Python queries, check gaps/losses/POC readiness, export `graph.yaml`, start the stdio MCP server, or open the offline interactive HTML map (`examples/demo-en/view/index.html`).
- **Coding agent & skills (`/fde`, `/fde-poc`, `/fde-eval`) and Live UI chat:** Uses your local coding agent CLI — by default **Claude Code** (`claude`, Anthropic Claude Sonnet / Opus via `ANTHROPIC_API_KEY` or Claude subscription), or **Antigravity** (`agy`), or **Codex** (`OPENAI_API_KEY`). A ready-to-use `.mcp.json` at the repo root auto-connects the `fde` Relate MCP server to `examples/demo-en` as soon as you open the folder in Claude Code.
- **Optional live speech-to-text (Live UI mic panel only):** Powered by **ElevenLabs Scribe** (`ELEVENLABS_API_KEY`). Set it in the Live UI Settings modal (saved locally to `~/.claude/.env`, `0600`) or export `ELEVENLABS_API_KEY=...` in your shell. Not required for chat, maps, or terminal skills.

### Prefer zero UI / pure CLI?

Every workflow also runs headlessly in the terminal with no server at all:

```bash
# 1. Check discovery gaps & workflow stage directly from Relate
uv run python tools/render.py examples/demo-en --check
uv run python tools/render.py examples/demo-en --stage

# 2. Generate a self-contained offline HTML map (open in any browser, zero server)
uv run python tools/render.py examples/demo-en
# -> writes examples/demo-en/view/index.html

# 3. Export a deterministic read-only YAML diff view of the Relate store
uv run python -m tools.export examples/demo-en
# -> writes examples/demo-en/graph.yaml

# 4. Run the Relate MCP server directly for any MCP-compatible coding agent
uv run python -m tools.mcp examples/demo-en

# 5. Optional: build the in-process Relate BGE-M3 vector index for hybrid graph + semantic search
uv sync --extra search
uv run --extra search python -m tools.search examples/demo-en
```

Check your local environment (Python, `uv`, `claude` or `agy`, optional `ffmpeg` / ElevenLabs key):

```bash
uv run python tools/doctor.py
```

---

## Using the Agent Skills (Claude Code, Codex, Antigravity `agy`)

The repository ships three agent-agnostic skills under `skills/` (pre-linked in `.claude/skills/` for Claude Code):

| Skill | Path | What it does |
|---|---|---|
| **`/fde`** | `skills/fde/SKILL.md` | Full discovery cycle: new client interview (`start`), gap-driven visit prep (`questions`), post-visit grounded graph proposals (`after-visit`), auto-closing answered questions, and launching the live screen. |
| **`/fde-poc`** | `skills/fde-poc/SKILL.md` | Reads `<client>/graph/` via Relate MCP or Python, ranks problems by computed annual loss & POC readiness, walks the full impact chain (processes, systems, `DataSource`s, `OWNS`/`DECIDES_ON`, verbatim quotes), locks `POC_SPEC.md` (scope, KPI, DoD), and builds a company-fitted POC. |
| **`/fde-eval`** | `skills/fde-eval/SKILL.md` | Independently audits a built POC against `<client>/graph/` on 6 evidence-backed dimensions (Problem-Solution Fit, Operational Fit, Data/System Grounding, KPI/DoD Measurability, Functional Execution, Production Handoff) and outputs a verdict citing Relate UUIDs and observed test runs. |

### Connect the Relate MCP server to your coding agent

Add the `fde` stdio MCP server pointing at any client folder (works from any working directory):

```bash
# Example: Claude Code
claude mcp add fde -- uv run --directory /ABS/PATH/TO/framework python -m tools.mcp /ABS/PATH/TO/framework/examples/demo-en
```

Or configure the same stdio command in Codex / Antigravity (`agy`) / any MCP host:

```json
{
  "mcpServers": {
    "fde": {
      "command": "uv",
      "args": [
        "run",
        "--directory", "/ABS/PATH/TO/framework",
        "python", "-m", "tools.mcp",
        "/ABS/PATH/TO/framework/examples/demo-en"
      ]
    }
  }
}
```

### Terminal vs. Live UI: when does UI appear?

- **Running `/fde-poc` or `/fde-eval` in a terminal** (e.g., evaluating a client graph, scoping/building a POC, or running an audit): **100% console-native** — no browser or live server is launched automatically. The agent queries Relate directly over MCP or read-only Python. At any time you can open the static `view/index.html` or run `tools/live/server.py` if you want to visually inspect the graph.
- **Running `/fde` ("zaczynamy") for live discovery:** Starts the local live screen (`tools/live/server.py`) so the FDE has live transcription, question carousel, and the company map beside the chat; falls back cleanly to terminal if no browser/server is used.

---

## Architecture & How Relate Powers Everything

```text
  Interviews / Notes / Documents / Live Transcript
                        │
                        ▼
        ┌───────────────────────────────┐
        │  Embedded Relate Graph Store  │  <client>/graph/
        │  • db.ontology.set (preview)  │  • NODE KEY constraints
        │  • Atomic validated writes    │  • Short-lived read_only=True
        │  • SOURCED_FROM quote checks  │  • Optional BGE-M3 VECTOR INDEX
        └───────┬───────────────┬───────┘
                │               │
     ┌──────────▼──────┐  ┌─────▼──────────────────┐
     │  Stdio MCP      │  │  Python Domain Layer   │
     │  tools/mcp/     │  │  tools/ontology/       │
     │  • find_nodes   │  │  • Graph, AgentContext │
     │  • get_context  │  │  • EngagementWorkflow  │
     │  • get_sources  │  │  • ValueNode.annual_   │
     │  • inspect      │  │    loss (computed)     │
     │  • add/link/    │  └─────┬────────────┬─────┘
     │    update_node  │        │            │
     └────────┬────────┘        ▼            ▼
              │          tools/render.py  tools/live/
              ▼          (zero-server     (local Live UI:
     Coding Agents        Company Map +    chat, carousel,
     /fde · /fde-poc      Process Map +    mic/call STT,
     /fde-eval            Problems/Gaps)   map & tabs)
```

### Relate capabilities exercised in this codebase

1. **Embedded Python database (`relate-db`):** `Graph` ([tools/ontology/graph/graph.py](tools/ontology/graph/graph.py)) owns `relate.connect(path, read_only=...)`, registers our ontology via Relate's `CALL db.ontology.set($ontology)` preview, and enforces `NODE KEY` uniqueness constraints.
2. **Evidence-enforced ontology ([tools/ontology/ontology.yaml](tools/ontology/ontology.yaml)):** 7 node types (`Entity` with operational categories `company`/`department`/`person`/`process`/`system`/`service`/`metric`/`money_flow`, `DataSource`, `source`, `problem`, `value`, `solution`, `trial`) and typed domain relations (`FEEDS`, `USES`, `OWNS`, `DECIDES_ON`, `AFFECTS`, `CAUSED_BY`, `HAS_VALUE`, `SOURCED_FROM`, `STEMS_FROM`, `ADDRESSES`, `TESTS`).
3. **Bounded, agent-ready graph reads ([tools/ontology/context.py](tools/ontology/context.py), [tools/mcp/reads.py](tools/mcp/reads.py)):** Two-domain-hop neighborhood selection (`get_context`) and full-source pagination (`get_sources`) with strict 64 KiB serialized budgets, opaque continuation cursors, retained read-only snapshots, and actionable validation errors.
4. **In-process hybrid vector + graph search ([tools/search.py](tools/search.py)):** Local pinned `BAAI/bge-m3` embeddings stored in a rebuildable Relate `VECTOR INDEX` (`<client>/.search/`, gitignored) returning vector candidates that seed graph traversals inside `get_context(query=...)`.
5. **Computed valuation & POC readiness ([tools/workflow.py](tools/workflow.py)):** Annual losses are computed in code (`frequency × cost_per_occurrence`), inheriting the weakest evidence basis (`stated` vs. `document`/`data`); `EngagementWorkflow` surfaces prioritized depth & `WIDEN` discovery gaps and POC readiness gates.
6. **Steering Center schema boundary (`fde_only`):** `tools/sc_sync.py` and MCP `get_sc_ontology` separate shared `Entity`/`DataSource` nodes from FDE-only discovery overlays (`problem`, `value`, `source`, `trial`).

---

## Included Inspectable Relate Examples

- **`examples/demo-en/` — Southwest Airlines Dec 2022 Operations Case (English, recommended for judges — see [`examples/demo-en/README.md`](examples/demo-en/README.md)):**
  - Built **100% organically by the FDE framework** from **unedited, public-domain U.S. Senate Commerce Committee Hearing transcripts** ([`S. Hrg. 118-487` / `CHRG-118shrg57391`](https://www.govinfo.gov/content/pkg/CHRG-118shrg57391/html/CHRG-118shrg57391.htm), Feb 9, 2023 — verbatim testimonies of SWAPA Pilots Union President Casey Murray, Southwest COO Andrew Watterson, Flyers' Rights President Paul Hudson, and live Senate cross-examination Q&A) independently verified against **real U.S. DOT Bureau of Transportation Statistics (BTS) Dec 2022 flight data** (`examples/demo-en/evidence/samples/bts_southwest_dec2022_daily_origin.csv` [1,284 rows] and `bts_dec2022_carrier_comparison.csv` [48 rows]).
  - **57 Relate `1.6.0` nodes, 211 edges**, 0 quote failures across all 98 `SOURCED_FROM` + 105 domain links: 6-step `FEEDS`-connected operational backbone (`Schedule Planning & Point-to-Point Network` → `Winter Hub Ramp & De-icing Ops` → `Flight Dispatch & Irregular Ops Recovery` → `Crew Scheduling & Reassignment` → `Flight Execution & Crew Duty` → `Customer Rebooking, Baggage & Refunds`), real systems (`The Baker`, `SkySolver`, `Crew Scheduling Phone System`, `Crew Hotel Accommodation System`, `Early Indicator Operational Dashboard`, `Customer Rebooking, Refund & Baggage Portal`), and 6 operational problems.
  - **2 POC-ready bottlenecks** with **BTS `data`-confirmed frequency** (`14,424` Carrier Code `A` cancellations = `86.4%` of `16,701` total vs `4.98%` peer storm average across United/Delta/American; `628–2,248` cancellations at DEN + MDW), while honestly keeping per-flight dollar unit cost (`$45k–$50k`) `stated`/`unverified` pending SEC 10-K / Finance audit.
  - Demonstrates **executive vs. frontline contradictions & non-append-only evolution**: 1 disproven assumption (`verdict: artifact` — attributing the full `$820M` meltdown to weather, disproven by BTS cause codes showing only `13.3%` Weather `B` vs `86.4%` Carrier `A` and `2,397` Carrier / `0` Weather on Dec 29) and 1 retired workaround (`Manual phone-based crew reassignment workaround`, `review: rejected`), plus 5 gap-driven follow-up questions in `questions/2023-02-20-follow-up.md` and 22 open discovery gaps.
  - Inspectable durable Relate `1.6.0` store in `examples/demo-en/graph/`, read-only `examples/demo-en/graph.yaml`, and rendered offline `examples/demo-en/view/index.html` & `view/client.html`.

---

## Programmatic Python API Example

Run directly with `uv run python` from the repository root:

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

## Repository Layout

- `tools/ontology/` — Relate `Graph` wrapper, `ontology.yaml`, node/relation policies, `AgentContext`, and SC contract.
- `tools/mcp/` — Stdio MCP server (`python -m tools.mcp <client>`) and bounded snapshot pagination.
- `tools/workflow.py` — Discovery gaps (`WIDEN` + depth), computed annual losses, POC readiness, and stage detection.
- `tools/search.py` — Rebuildable in-process Relate vector index (`BAAI/bge-m3`).
- `tools/render.py` & `tools/map/` — Zero-build interactive HTML/SVG Company Map & Process Map renderer.
- `tools/live/` — Local FDE Live Screen (`server.py` + plain ES-module UI, zero npm build).
- `tools/export.py` & `tools/sc_sync.py` — Read-only `graph.yaml` exporter and Steering Center ontology sync.
- `skills/` — Agent-agnostic skills: `fde/`, `fde-poc/`, `fde-eval/`.
- `guidelines/` — Operating handbook for discovery, evidence/valuation, verification, and POCs.
- `templates/client/` — Clean starter workspace for a new client engagement.
- `offdesk/` — The `offdesk` command (`uvx offdesk`); the wheel bundles the framework files under `offdesk/framework/`.
- `npm/` — Thin npm launcher (`npx offdesk`) that runs `uvx offdesk`.
- `tests/` — Full unit & MCP protocol test suite (`uv run python -m unittest discover -s tests`).

---

## Running Tests

```bash
uv run python -m unittest discover -s tests
```

---

## Prior Work and AI Use (Contest Disclosure)

- **Prior work.** offdesk grew out of our internal FDE framework. Before the contest period (Nov 4–11, 2026) it was a Markdown-based workspace with agent guidelines, a map renderer and a first live screen; those commits are in the history with their original dates. Everything built on Relate was built during the contest period, from Nov 13, 2026 onwards: the embedded graph store and ontology, write-time provenance checks, the MCP server, semantic search, the graph-backed live screen and maps, the English demo on public-domain data, and the `offdesk` packages.
- **AI use.** We used AI coding agents (Claude Code, Codex, Antigravity) throughout development. People designed and reviewed every change and are responsible for the result.
- **Third-party data.** The demo uses U.S. Senate hearing transcripts (govinfo.gov) and U.S. DOT BTS flight data, both U.S. government works in the public domain.

---

## Tech Stack & AI Tools Disclosure

- **Core database:** Embedded [Relate by Neo4j](https://neo4j.com) (`relate-db` Python library), Cypher queries, `db.ontology.set` preview, `NODE KEY` constraints, and in-process `VECTOR INDEX`.
- **Protocol & runtime:** Python 3.13+, `uv`, official `mcp` Python SDK (stdio MCP server), `PyYAML`, `certifi`, optional `sentence-transformers` (`BAAI/bge-m3`) for local semantic search.
- **Frontend:** Vanilla HTML/CSS/ES modules and inline SVG (zero npm dependencies, zero build step).
- **Optional external AI services (user-supplied keys/CLIs):** Local coding agent CLIs (`claude` or `agy`) for live chat/analysis and ElevenLabs Realtime Scribe (`ELEVENLABS_API_KEY`, stored locally in `~/.claude/.env` mode `0600`) for live voice transcription. All core graph, MCP, search, rendering, and inspection workflows run 100% locally with no API keys required.

## Security Notes

- The local live server binds strictly to `127.0.0.1`, validates the `Host` header, requires a per-run CSRF token (`X-FDE-Token`) for writes, and renders maps/tabs inside sandboxed iframes.
- Raw recordings, transcripts, and client chats stay in gitignored `raw/`; ElevenLabs keys are never logged or sent to the browser (only short-lived single-use STT tokens are issued).
- Client data belongs in separate per-client repositories; only fictional examples live in this repo.
