# Requests to the ThinkPad agents

Heavy work (data exports, many queries, verification of numbers) does not run on the FDE's machine. It goes to ToruAI agents on the ThinkPad through the client repository.

1. Write `requests/<date>-<slug>.md`:

```markdown
---
{"status": "new", "asked_by": "FDE", "date": "2026-11-12"}
---
## Question
Is the return rate really ~20%? (model/problems/powroty-na-poprawki → frequency)
## Data
Export of orders and service visits 2025, in raw/ on the FDE's machine → to be uploaded by: <how>
## Expected result
Return rate per month with the query, verdict for value.frequency.
```

2. Commit and push. Tell the FDE that the request is waiting; ToruAI picks it up (for now an engineer starts the worker by hand).
3. The worker sets `status: in_progress`, then writes the result into the same file, updates the problem's value block (`basis: data`, verdict), sets `status: done` and pushes. Next session, read `requests/` first and add a `## Review` section to each finished request: do you accept the result, is any part an artifact (verification.md), what changed in the model. A worker writing "confirmed" is a claim like any other.

Raw data never goes through git. The request says where the data is and how the worker gets it.
