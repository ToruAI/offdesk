---
name: offdesk-poc
description: Build a company-fitted Proof of Concept (POC) directly from a client's FDE Relate graph (`<client>/graph/`). Use when the user says "/offdesk-poc", "offdesk-poc", "build a POC", "design a POC", "pick a problem for POC", or wants an agent (Claude Code, Codex, Antigravity/agy) to read a client's Relate graph, clarify scope/KPI/DoD, and build a POC grounded in the company's real processes, systems, data sources, and quotes.
---

# FDE POC — Building from the Relate Graph

Use the client's Relate graph (`<client>/graph/`) as the single source of truth to choose, design, and build a Proof of Concept that fits the real company — its actual workflows, people, systems, data formats, and constraints.

This skill is **agent-agnostic** (works in Claude Code, Codex, and Antigravity `agy`). Read `<client>/graph/` through the `offdesk` MCP server when configured, or via short-lived read-only Python queries using `tools.ontology.graph.Graph` (see [references/relate-queries.md](references/relate-queries.md)).

## Locate the client graph

1. Find `<client>/graph/` (current directory if it contains `fde.json` and `graph/`, otherwise ask which client folder).
2. Find `<framework>` via `offdesk path` (or `uvx offdesk path`), falling back to two directories above this `SKILL.md` file (`readlink -f` → `../..`) in a git checkout.
3. Never read or edit internal files inside `graph/` directly, and never rely on `graph.yaml` if `graph/` is present — always query `graph/` via MCP or `Graph(path, read_only=True)`.

## Workflow

### 1. Inspect problems & readiness
Query the graph for:
- All non-rejected `problem` nodes, ranked by lower bound of annual loss (`inspect('losses')` or `EngagementWorkflow(graph).annual_losses()`). Never multiply frequency by cost yourself; always use the code calculation.
- POC readiness (`inspect('poc')` or `EngagementWorkflow(graph).poc_readiness()`): what is ready vs missing (`baseline`, confirmed `frequency`/`cost_per_occurrence`, `OWNS`, `DECIDES_ON`, system `access`).

Present the top candidates concisely to the user with their annual loss (or `unknown`), readiness gaps, and affected processes. Let the user pick the target problem (or confirm the one they already named).

### 2. Walk the full impact chain in Relate
Before proposing architecture or writing code, pull the complete neighborhood of the chosen problem UUID (see [references/relate-queries.md](references/relate-queries.md)):
- **Problem & valuation:** `symptom`, `kind`, `baseline`, `unit_of_occurrence`, `HAS_VALUE` components (`low`, `high`, `unit`, `basis`, `verdict`), and verbatim `SOURCED_FROM` quotes.
- **Processes & order path:** `AFFECTS` / `CAUSED_BY` → `Entity(category='process')` (`journey_step`, `FEEDS` upstream/downstream steps).
- **Systems & DataSources:** `USES` / `FEEDS` / `STEMS_FROM` → `Entity(category='system')` (`access`) and `DataSource` (`table`, `column`, `join`, `document`, `location`, `on`). Check `get_sc_ontology` if Steering Center tables/entities are already synced.
- **People & authority:** `OWNS` / `DECIDES_ON` → `Entity(category='person')` (`role`, `influence`, and whether the link is `first_hand`).
- **Existing ideas/trials:** any `solution` (`ADDRESSES`) or `trial` (`TESTS`) nodes already in the graph.

Do not invent systems, columns, formats, or numbers not present in the graph. Mark every assumption explicitly as an assumption.

### 3. Scope & lock Definition of Done (DoD)
Before writing POC code, confirm the contract with the user (at most 3–5 focused questions, skipping anything already unambiguous in the graph):
- **Target slice:** Which exact step/input/output does this POC cover, and what is explicitly out of scope?
- **Real data / fixtures:** What real or sanitized client inputs (`DataSource` / sample files) will we test against?
- **Primary KPI & DoD:** One measurable metric (numerator / denominator / period), current `baseline_value`, agreed success `threshold`, and `deadline` (weeks, not quarters — see `<framework>/guidelines/poc.md`).
- **Handoff & user:** Who (`OWNS`) will actually run/use the POC, and who (`DECIDES_ON`) accepts the result?

Write a short `POC_SPEC.md` in the POC workspace capturing:
- Client & target problem UUID (+ verbatim symptom quote)
- Impact chain summary (processes, systems, `DataSource`s, owner, decider)
- Scope (in / out), architecture choice, and real data contract
- Measurable KPI, baseline, threshold, and automated/manual verification checks for `/offdesk-eval`
- Explicit assumptions and open graph gaps

### 4. Build the POC fitted to the company
- Build directly against the real formats, constraints, and workflow steps discovered in Step 2 (e.g. if subcontractors send heterogeneous spreadsheets/PDFs to Gmail + shared drive, handle those exact inputs rather than inventing a clean form nobody will fill out).
- Include runnable verification tests/scripts using realistic fixtures grounded in the client's quotes and `DataSource`s.
- Keep PII rules intact: no real client surnames, emails, phones, or raw client secrets committed to git.

### 5. Record proposals in Relate (optional) & run `/offdesk-eval`
- Only if the user wants the POC recorded back into `<client>/graph/`: create `solution` (`ADDRESSES` → problem) and `trial` (`TESTS` → solution) nodes with `review: proposed` and real `source` citations via MCP or `Graph.add_node`/`link_node`, then re-render and export (`tools/render.py`, `tools.export`). Never self-approve nodes or confirm values.
- Next step: run **`/offdesk-eval`** against the built POC and `<client>/graph/` to verify problem-solution fit, operational fit, data grounding, and DoD before showing anything to the client.
