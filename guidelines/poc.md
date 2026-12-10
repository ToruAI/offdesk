# From problems to a proof of concept

Goal: pick one problem worth a POC and describe a trial the client can accept or reject on numbers. Usually month two or three.

## When a problem is ready

All of these hold; otherwise the missing item is the next question or request:

- an approved problem with `baseline` and `unit_of_occurrence`, and approved `value` nodes linked through `HAS_VALUE` for frequency and cost per occurrence, each with a numeric range and source citations; at least frequency or cost has `verdict: confirmed` through independent document/data verification (verification.md),
- an approved person at the client with `OWNS` → the problem and an approved person with `DECIDES_ON` → the problem, each relation carrying a source UUID and quote,
- data access: we know which system holds the numbers and how we can read them (`access` on the system),
- kind is `one_off` or `persistent` (external problems can only be mitigated: say so).

## Choosing

Rank ready problems by lower bound of annual loss, excluding `verdict: artifact` values, then prefer the one where: the data is accessible, the owner wants it, a trial can show a result in weeks, not quarters. Write the comparison in the `log.md` entry; the FDE decides, ToruAI agrees.

## Describing it

1. Create a `solution` UUID node in `graph/` through `Graph.add_node(name, TYPES.SOLUTION, meta, source=source.id, quote=quote)`: what changes and quotes for why we believe it helps. Link `ADDRESSES` → the problem UUID using `Graph.link_node(solution.id, problem.id, RELATIONS.ADDRESSES, source_id=source.id, quote=quote)`. No technology names before the change is clear.
2. Create a `trial` UUID node with `Graph.add_node(name, TYPES.TRIAL, meta, source=source.id, quote=quote)` and an evidenced `TESTS` → the solution relation through `link_node`, with these properties:
   - `metric` — one number, defined (numerator / denominator / period), measured the same way before and after,
   - `baseline_value` — the metric now, from data, with a `SOURCED_FROM` citation to a source node containing the query or document and its date, provenance and applicable consent record,
   - `threshold` — what result counts as success, agreed before the trial,
   - `deadline`, `accepted_by` (the UUID of a person at the client who decides), `status` (planned / running / passed / failed).
3. New solution and trial nodes start with `review: proposed`; obtain the FDE's approval before setting `review: approved` through `update_node`. Keep the problem `diagnosed` and the trial `status: planned` until the person in `accepted_by` agreed to the metric and the threshold (the FDE confirms it); cite the agreement and then set the problem to `in_trial`. `deadline` is the date the result is read.
   Compare honestly: if the trial runs only in part of the company, use the other part as control in the same period, choose the trial part so it is not already the best, and note seasonality and what could leak between groups.
4. After the trial: save the result as a source node with body, date, provenance and applicable consent record, then cite it on the trial through `SOURCED_FROM`; passed → `solved` (or mitigated for persistent ones), failed → back to `diagnosed` with what we learned. A trial outcome is not automatic confirmation of a value: preserve independent verification and FDE review. Corrections to cited source content require a new source, not an overwrite.

The client sees the trial only through the FDE; nothing is promised in the model that the FDE did not agree with the client.
