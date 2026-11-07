# Evidence and value

## Every node and every number has evidence

`sources` on a node: `[{"source": "<id of a file in evidence/>", "quote": "<exact words>"}]`. The quote is what the person said or the document shows, verbatim, in the original language, copied from that file in `evidence/` (never from raw input or memory). `render.py --check` fails when a quote is not in its source file. No quote — no node.

Each number in a problem's value block has:
- `low`, `high`, `unit` — always a range; one value means low = high,
- `basis` — where it comes from: `stated` (someone said it), `document` (a document shows it), `data` (computed from data), `estimate` (your own estimate — allowed, always visible as such, never confirmed),
- `verdict` — `unverified` (default), `confirmed` (checked against a document or data by someone other than the author, see verification.md), `artifact` (the number comes from how data is defined or collected, not from the business),
- `evidence` — list of `{source, quote}` or `{query, result}`; a request file can be a source (`requests/<date>-<slug>`). An evidence entry can carry its own `"verdict": "artifact"` with a one-line reason when only that piece is an artifact; the number then rests on the remaining entries.

## The problem model

```json
"stage": "open | diagnosed | in_trial | solved | rejected",
"kind": "one_off | persistent | external",
"symptom": "how the client describes it, in their words",
"value": {
  "unit_of_occurrence": "what counts as one occurrence",
  "baseline": "what the number would be without the problem, and why (best period, industry, plan)",
  "frequency": {...}, "cost_per_occurrence": {...},
  "annual_loss": {...}, "annual_gain": {...}
}
```

Plus links: `affects` (where it hurts), `owns` from a person at the client (who is responsible), optionally `caused_by`.

- **Annual loss = frequency × cost per occurrence**, ranges multiplied low×low and high×high. Write the arithmetic in the evidence.
- **Without a baseline there is no loss**, only a cost. Ask for the baseline before you rank.
- **Basis of a computed number is its weakest part.** Annual loss built from one case, from the largest case, or with a baseline you assumed (e.g. zero) is `estimate`, not `stated`, and you say so when you mention it. If you cannot defend the range, leave `annual_loss` null and ask. Never give the FDE a single headline number that rests on one case.
- **Spending is not loss.** A cost is a loss only against a baseline that shows it could be lower.
- **Persistent and external problems** (law, market) cannot be "solved"; they can be mitigated.
- Contradictions between people stay visible: keep both quotes and add a question.

## Ranking

`render.py` ranks problems by the lower bound of annual loss. In the client view only confirmed numbers are shown; the rest reads "being verified". Three valued problems after the first month is a good result.
