# FDE POC Evaluation Rubric

Use this rubric when running `/offdesk-eval`. Score each dimension strictly on evidence from `<client>/graph/` and observed POC behavior.

| Dimension | PASS | PARTIAL | FAIL | UNKNOWN |
|---|---|---|---|---|
| **1. Problem-Solution Fit** | Directly addresses the documented `symptom` and primary `CAUSED_BY`/`AFFECTS` mechanism with clear mechanism of value. | Solves only a minor slice or peripheral symptom; main pain remains manual. | Solves a different problem, or introduces friction worse than the original problem. | Problem node lacks symptom/evidence in Relate. |
| **2. Operational & Workflow Fit** | Fits into the actual `journey_step` and `FEEDS` handoffs; usable by the `OWNS` role with realistic effort. | Requires extra manual prep/cleanup at adjacent steps, or owner adoption is risky. | Requires a workflow change or role that contradicts client interviews/quotes. | No `OWNS` / `DECIDES_ON` person confirmed (`first_hand: true`) in Relate. |
| **3. Data & System Grounding** | Uses real `system` (`access`) and `DataSource` formats/fields from Relate; handles documented messy edge cases. | Works on simplified/cleaned mock inputs; real format quirks from quotes are unhandled. | Depends on systems, APIs, or clean data that Relate says do not exist or lack access. | System `access` or `DataSource` format is still undocumented in Relate. |
| **4. KPI & DoD Measurability** | Single metric (numerator/denominator/period), `baseline_value`, `threshold`, and `deadline` are concrete and measurable by the POC. | Metric is named, but baseline or measurement method is vague or unautomated. | No measurable DoD, or metric cannot distinguish success from noise. | Problem has no confirmed frequency/cost or baseline yet in Relate. |
| **5. Functional Verification** | POC executed cleanly on realistic fixtures + quote-derived edge cases; outputs verified. | Runs on happy path only; fails or skips messy real-world cases. | Crashes, produces wrong calculations/hallucinated data, or fails core tests. | POC cannot be executed in this environment (state why). |
| **6. SC & Production Handoff** | Clean boundary to Steering Center (`Entity`/`DataSource`), no leaked PII/secrets, clear path to production. | Works standalone; needs schema mapping or access hardening for SC/prod. | Hardcodes client secrets/PII, or architecturally dead-ends without a migration path. | Steering Center integration not yet scoped. |

## Verdict decision rule
- **`MISALIGNED`**: Any `FAIL` in Dimension 1, 2, or 3.
- **`NEEDS_ITERATION`**: No misalignment, but at least one `FAIL` in Dimension 4–6, or multiple `PARTIAL`s blocking a fair client trial.
- **`READY_FOR_CLIENT_TRIAL`**: Dimensions 1–5 are `PASS` (at most minor `PARTIAL`/`UNKNOWN` documented as explicit client-trial checkpoints).
