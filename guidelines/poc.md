# From problems to a proof of concept

Goal: pick one problem worth a POC and describe a trial the client can accept or reject on numbers. Usually month two or three.

## When a problem is ready

All of these hold; otherwise the missing item is the next question or request:

- value as a range with a baseline, frequency and cost per occurrence; at least frequency or cost `confirmed` (verification.md),
- a person at the client who `owns` it and a person who `decides_on` it,
- data access: we know which system holds the numbers and how we can read them (`access` on the system),
- kind is `one_off` or `persistent` (external problems can only be mitigated: say so).

## Choosing

Rank ready problems by lower bound of annual loss, then prefer the one where: the data is accessible, the owner wants it, a trial can show a result in weeks, not quarters. Write the comparison in the `log.md` entry; the FDE decides, ToruAI agrees.

## Describing it

1. `model/solutions/<slug>.md`: what changes, `addresses` → the problem, quotes for why we believe it helps. No technology names before the change is clear.
2. `model/trials/<slug>.md`: `tests` → the solution, and the fields:
   - `metric` — one number, defined (numerator / denominator / period), measured the same way before and after,
   - `baseline_value` — the metric now, from data, with the query or document,
   - `threshold` — what result counts as success, agreed before the trial,
   - `deadline`, `accepted_by` (a person at the client who decides), `status` (planned / running / passed / failed).
3. Keep the problem `diagnosed` and the trial `status: planned` until the person in `accepted_by` agreed to the metric and the threshold (the FDE confirms it); then set the problem to `in_trial`. `deadline` is the date the result is read.
   Compare honestly: if the trial runs only in part of the company, use the other part as control in the same period, choose the trial part so it is not already the best, and note seasonality and what could leak between groups.
4. After the trial: result with evidence; passed → `solved` (or mitigated for persistent ones), failed → back to `diagnosed` with what we learned.

The client sees the trial only through the FDE; nothing is promised in the model that the FDE did not agree with the client.
