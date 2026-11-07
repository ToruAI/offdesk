# Changelog

## [0.2.0] — 2026-11-07

- Rebuilt as folders of Markdown files plus agent instructions: `AGENTS.md`, seven guidelines (start, ontology, evidence and value, questions, after the visit, requests, verification), client folder template and one example file per node type.
- `tools/render.py`: one script, no dependencies, builds the branded map with the problem ranking and gaps; work view (with proposals and statuses) and client view (approved nodes, confirmed numbers only); `--check` prints errors, warnings and gaps.
- Evidence on every node and number (source + quote, basis, verdict); agent estimates are visible and never confirmed; full problem model (stage, kind, baseline, unit of occurrence, owner).
- Verification rules from a client drill down (whom we do not count, the boundary rule, independent checker).
- `skills/fde` with three commands: start, after-visit, questions.
- `internal/`: sales method notes, transcription skill, FDE model summary. Removed before any public release.
- Removed the 0.1.0 engine (fde.py, ontology enforcement, question rules); it stays in history under tag v0.1.0.

## [0.1.0] — 2026-11-04

- First snapshot built by Hermes: card schema, ontology, question rules, offline view.
