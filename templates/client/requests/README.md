# Analysis and verification requests

Use one file per request, named `YYYY-MM-DD-SLUG.md` with the request date and a descriptive slug. Record `status: new | in_progress | done`, the question, external data location, and expected result. See the framework's `guidelines/requests.md`.

Include the problem UUID and value UUID, value kind, immutable author identity, units, baseline, period, and source UUIDs. Requests aren't graph sources merely because they are files.

The worker records the method and result in the request, creates a graph source with the full reproducible result and provenance, and cites it from the existing value. Confirmation requires an independent `verified_by`, matching document/data `basis`, `verification_source` UUID, and `verification_quote`. Mark artifacts explicitly; don't create a duplicate value of the same kind. Set the request to `done` after recording the result and remaining uncertainty.
