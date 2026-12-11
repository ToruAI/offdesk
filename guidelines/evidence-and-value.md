# Evidence and value

Use this guide to record claims and numeric ranges in the client graph. It covers evidence and valuation, not the independent verification procedure; see [verification](verification.md).

## Preserve evidence

Create a `source` node before citing it. Required properties are `kind` (`interview`, `fde_note`, `document`, or `data`), a nonempty full `body`, `date` in `YYYY-MM-DD` form, and nonempty `provenance`. Provenance identifies origin and capture method; for data, include the query, filters, period, units, and reproducible result in the source body. Keep raw personal data and credentials outside Git.

An interview requires boolean `consent: True`, not a descriptive string. Record the consent context in the body or provenance. A note supplies leads and estimates, not independent confirmation.

Every non-source node, including each value, needs a `SOURCED_FROM` edge to an existing source with a quote found in its body. Copy the original words, not a paraphrase from memory. Matching normalizes whitespace, case, and selected punctuation; that tolerance isn't permission to invent quotations. Domain edges separately carry `source_id`, `quote`, and boolean `first_hand`.

Once cited by a node or domain edge, a source's `body`, `provenance`, `date`, `kind`, and `consent` are immutable through the API. Record corrections as a new source and cite it explicitly. Retain contradictions and ask a question rather than silently rewriting evidence.

Request files and optional `evidence/` documents aren't citation identities. Capture their relevant complete result as a source node and cite its UUID.

## Record value components

A problem stores `baseline` and `unit_of_occurrence` directly. It owns separate `value` nodes through `HAS_VALUE`. Use `Graph.add_value(problem_id, kind, meta, source=source_id, quote=quote)`.

The four component kinds are `frequency`, `cost_per_occurrence`, `annual_loss`, and `annual_gain`. A problem has at most one component of each kind, including rejected or artifact components. Each value belongs to exactly one problem. Update the existing value rather than adding duplicates; omit an unknown component instead of fabricating a range.

Do not bury concrete stated numbers solely inside `Entity` or `problem` prose summaries. Whenever a source states a frequency, recurring volume, time cost, unit cost, or direct annual spend/loss linked to a problem, record it through `add_value` (`basis: "stated"`, `verdict: "unverified"`). When a stated number is spend-at-risk or lacks a confirmed baseline yet, keep the `ValueNode`, note the caveat explicitly in `note`, and raise the baseline/verification gap as a question — never silently drop the number.

Each value has these properties:

| Property | Contract |
|---|---|
| `low`, `high` | Finite numbers with `low <= high`; use equal bounds for a point measurement |
| `unit` | Nonempty unit, including period where needed |
| `author` | Nonempty author identity, immutable after creation |
| `basis` | `stated`, `document`, `data`, or `estimate` |
| `verdict` | Starts `unverified`; later `confirmed` or `artifact` |
| `review` | Starts `proposed`; FDE acceptance is separate from verification |

`stated` means testimony; `document` means documentary evidence; `data` means a reproducible calculation; `estimate` means an explicit assumption or estimate. Confirmation additionally requires `verified_by`, `verification_source`, and `verification_quote`; see [verification](verification.md).

## Distinguish loss from spending

Problem workflow fields are `stage` (`open`, `diagnosed`, `in_trial`, `solved`, or `rejected`), `kind` (`one_off`, `persistent`, or `external`), and `symptom` in the client's words. Connect the problem through `AFFECTS`, ownership through an incoming `OWNS`, and supported causal claims through `CAUSED_BY`.

- Annual loss = annual frequency × loss per occurrence. Code computes it; never multiply it yourself and never store the product. Record `frequency` (per year) and `cost_per_occurrence`; `ValueNode.annual_loss`, shown by the map, `EngagementWorkflow(graph).annual_losses()` and MCP `inspect(section="losses")`, multiplies low × low and high × high for nonnegative ranges. The result takes the weakest `basis` of the two and is `confirmed` only when both are. When the frequency unit names no year (one outage, one month), the result carries `per_year: false` and the views label it as a loss for that period, not an annual one; ask how often the event recurs per year.
- Store an `annual_loss` value only when a source gives that annual figure directly, with its own quote. A stored figure is used instead of the computed one.
- Without a defensible baseline, there is cost, not demonstrated loss. Ask before ranking.
- A computed number inherits the weakest assumption. A single case, largest case, or assumed zero baseline makes extrapolated loss an `estimate`, not `stated`.
- If you cannot defend the range, omit `annual_loss` and ask. Don't headline a single-case extrapolation.
- Persistent and external problems can be mitigated, not assumed permanently solved.
- Preserve contradictory citations and identify the uncertainty explicitly.

## Rank defensible problems

Rank by the lower bound of annual loss, excluding `artifact` values and rejected records. Client-facing numeric claims require confirmation; unverified values remain visibly under verification. FDE review approval alone never makes an estimate confirmed.
