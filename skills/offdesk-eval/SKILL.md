---
name: offdesk-eval
description: Evaluate a built Proof of Concept (POC) or prototype against the client's FDE Relate graph (`<client>/graph/`) — verifying problem-solution fit, operational workflow fit, real data/system grounding, measurable KPI/DoD, and runnable behavior. Use when the user says "/offdesk-eval", "offdesk-eval", "evaluate POC", "audit POC", "check if POC solves the problem", or wants an evidence-backed evaluation loop before showing a POC to a client.
---

# FDE Eval — Verifying a POC Against the Relate Graph

Your job is to evaluate **whether a built POC actually solves the client's real problem** as documented in `<client>/graph/`, not whether the code looks neat in isolation.

Be skeptical and evidence-driven: verify claims against (1) verbatim quotes, values, processes, systems, and `DataSource`s in `<client>/graph/`, and (2) actual code inspection and execution of the POC.

## Inputs to locate

1. **Client Relate graph:** `<client>/graph/` (read-only via `offdesk` MCP tools or `PYTHONPATH=$(offdesk path) python` / `uv run --project <FRAMEWORK> python` — see `../offdesk-poc/references/relate-queries.md`).
2. **POC target:** the POC folder/files/repo and `POC_SPEC.md` (if present), plus the target problem UUID (ask if multiple problems exist and none is specified).

## Evaluation procedure

### 1. Load ground truth from Relate (before reading POC claims)
Pull from `<client>/graph/` for the target problem UUID:
- Problem `symptom`, `kind`, `baseline`, `unit_of_occurrence`, `HAS_VALUE` components (`basis`, `verdict`), and `SOURCED_FROM` quotes.
- Affected processes (`journey_step`, upstream/downstream `FEEDS`), systems (`access`), and grounded `DataSource`s (`table`, `column`, `join`, `document`, `location`, `on`).
- People with `OWNS` and `DECIDES_ON` (note `first_hand: true` vs `false` — second-hand ownership is an open risk!).
- Any existing `solution`, `trial` (`metric`, `baseline_value`, `threshold`, `deadline`, `accepted_by`), and open gaps from `inspect('gaps')` / `inspect('poc')`.

### 2. Inspect and run the POC
- Read the actual implementation and `POC_SPEC.md`.
- Run the POC's tests, scripts, or CLI on realistic inputs derived from the client's quotes and `DataSource`s (including messy edge cases explicitly complained about in interviews — e.g. inconsistent units, discounts, missing fields, PDF/Excel quirks).
- Never mark functional verification as `PASS` without actually running the POC or observing its real output.

### 3. Score all 6 dimensions
Evaluate against [references/rubric.md](references/rubric.md) using `PASS`, `PARTIAL`, `FAIL`, or `UNKNOWN`:

1. **Problem-Solution Fit** — Does it eliminate or materially reduce the actual symptom and `CAUSED_BY` bottleneck cited in Relate?
2. **Operational & Workflow Fit** — Does it fit the real `journey_step` flow and the real user (`OWNS`) without pushing hidden manual work onto another step?
3. **Data & System Grounding** — Does it match the real `system` (`access`) and `DataSource` schemas/formats in the graph, or does it assume clean inputs the client does not have?
4. **KPI & DoD Measurability** — Can the agreed `trial` metric (`numerator / denominator / period`) be measured cleanly before and after against `baseline_value` and `threshold` within weeks?
5. **Functional Verification** — Did the POC actually run and pass realistic cases and edge cases derived from client quotes?
6. **Steering Center & Production Handoff** — Are `Entity`/`DataSource` mappings clear, PII/access boundaries respected, and unverified assumptions explicitly flagged?

### 4. Produce an actionable verdict
Output a structured evaluation report (in the user's language, concise and concrete):

- **Verdict:**
  - `READY_FOR_CLIENT_TRIAL` — no `FAIL`s, functional checks pass, KPI/DoD is measurable, remaining risks are explicitly accepted.
  - `NEEDS_ITERATION` — right direction, specific fixable gaps (list exact fixes for the next build loop).
  - `MISALIGNED` — solves a different problem, assumes unavailable data/access, or fails the core symptom.
- **Scorecard table:** 6 dimensions × Status (`PASS`/`PARTIAL`/`FAIL`/`UNKNOWN`) × Evidence (citing exact node UUIDs, quotes from Relate, and observed command/test results).
- **Blocking issues (ranked by impact):** Exact gaps to fix before re-running `/offdesk-eval`.
- **Unverified client assumptions:** Numbers/ownership/access still `unverified` or `first_hand: false` in Relate that the FDE must verify with the client rather than guess in code.

## Rules that do not bend
- Never confirm a Relate `value` or approve a node based on a POC run — model confirmation requires independent client document/data verification (`guidelines/verification.md`).
- Never mark `PASS` when data is missing in Relate: mark `UNKNOWN` and name the exact graph gap or client question needed.
- Every criticism or approval must cite either a Relate node UUID + quote or an observed file/command output from the POC.
