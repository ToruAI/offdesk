# Verify numbers independently

Use this procedure when you verify a graph value. A value is `confirmed` only when someone other than its author reproduces it from a document or data. A second pass by the same author isn't independent verification.

## Before you begin

Identify the problem UUID, value UUID, immutable `author`, unit, baseline, and source citations. Agree on a verifier identity distinct from the author. The API compares trimmed, case-insensitive identities; changing capitalization doesn't create independence.

## Reproduce the result

1. Read the primary document or run your own reproducible query. Agreement with a dashboard or analysis based on the same unchecked inputs isn't confirmation.
2. List excluded rows (empty or zero IDs, canceled records, tests, other brands or markets), the unit, period, and dated definition or system changes.
3. At a series boundary, compare totals across all groups by month and day. If the total holds while groups trade volume, treat the apparent change as a collection or definition artifact.
4. Record the complete verification result in a source node with `kind: document` or `kind: data`, full `body`, ISO date, and provenance. Check instructions such as “these rows are test data” as claims too.
5. Add a `SOURCED_FROM` citation from the existing value to this source using `link_node` and a quote found in the body.
6. Update the value with `basis` matching the verification source kind, `verdict: confirmed`, `verified_by`, `verification_source` (source UUID), and `verification_quote` (the exact citation quote). Update bounds or units if the reproduced result corrects them.

The graph rejects confirmation without a matching document/data citation, a valid quote, or a verifier distinct from `author`. New values must start `unverified`; you cannot create them pre-confirmed. `review: approved` is a separate FDE decision and does not substitute for this evidence.

## Preserve artifacts and corrections

If the apparent number comes from definitions or collection rather than the business, set the value's `verdict` to `artifact`, retain the evidence and explanation, and add a question. Artifact values don't enter ranking or readiness. Don't attach an invented per-citation verdict property as a substitute.

Never alter cited source content or provenance. Create a correction source, cite it, and update the existing value of that kind. Keep the original author identity and citations so the correction is auditable.

Confirm that the stored verification properties identify the source and quote you actually checked. See the [Graph API examples](../templates/nodes/README.md) and [request workflow](requests.md).
