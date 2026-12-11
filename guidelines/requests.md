# Requests for heavy analysis

Heavy work (data exports, many queries, verification of numbers) does not run in the FDE's live session. It goes as a written request through the client repository to a separate worker: another agent session, a teammate, or a scheduled job.

1. Write `requests/<date>-<slug>.md`:

```markdown
---
{"status": "new", "asked_by": "FDE", "date": "2026-11-12"}
---
## Question
Is the return rate really ~20%? (PROBLEM_UUID → HAS_VALUE → VALUE_UUID, kind: frequency)
## Data
Export of orders and service visits 2025, in raw/ on the FDE's machine → to be uploaded by: <how>
## Expected result
Return rate per month with the query, a data source UUID and quoted result, and an independently reviewed verdict for VALUE_UUID.
```

Replace `PROBLEM_UUID` and `VALUE_UUID` with the actual graph UUIDs. If the component does not exist yet, identify the problem UUID and missing kind instead.

2. Commit and push. Tell the FDE that the request is waiting; whoever runs the worker picks it up (today an engineer starts it by hand).
3. The worker sets `status: in_progress`, then writes the result summary and its graph UUIDs into the request. Store the reproducible result and query in a new `source` node through `Graph.add_node(name, TYPES.SOURCE, meta)` with `kind: data`, `body`, ISO `date`, `provenance` identifying the dataset, period and query, and the applicable `consent` record. A request file is coordination, not a source citation. Create the value with `Graph.add_value(problem_id, "frequency", meta, source=source.id, quote=quote)` or cite the result on the existing value using `Graph.link_node(value_id, source.id, RELATIONS.SOURCED_FROM, quote=quote)` and update it with `Graph.update_node`. Keep numeric `low`/`high`, `unit`, `author`, `basis: data`, and `verdict: unverified`; new nodes stay `review: proposed`. `HAS_VALUE` connects the problem to its component. The worker sets `status: done` and pushes.
4. Next session, read `requests/` first and add a `## Review` section to each finished request: do you accept the result, is any part an artifact (verification.md), what changed in the graph. A worker writing "confirmed" is a claim like any other. Obtain FDE approval separately from verification; do not approve on their behalf. Only an independent verifier distinct from the immutable value `author` can confirm it after checking the underlying document/data and artifact risks. Record `verified_by`, `verification_source` (source UUID) and `verification_quote`, add that exact `SOURCED_FROM` citation, then set `verdict: confirmed` with matching `basis: document` or `data`. Mark artifacts as `verdict: artifact`; they are excluded from ranking.
5. Corrections to a cited result require a new source node and reviewed citations. Do not overwrite its body, kind, date, provenance or consent, or append the request review to that body.

Raw data never goes through git. The request says where the data is and how the worker gets it.
