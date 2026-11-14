# Changelog

## [Unreleased]

### Changed

- **Breaking Python API:** import `Graph` and `GraphReader` from `tools.ontology.graph`; import `ModelIntegrity`, `ProblemQualification`, and `ConfirmationEvidence` from `tools.ontology.inspection`. The reader, integrity, qualification, and evidence modules at the ontology root are removed without shims. See [Migrate imports](guidelines/ontology.md#migrate-imports) for replacement imports and verification.
- Use `GraphReader(graph)` for `search_nodes`, `get_node`, and `get_source`, rather than methods on Graph. MCP tool names and response shapes are unchanged; no stored-data migration is required.
- Node classes own creation and update rules; Graph loads facts and coordinates persistence. Value creation requires a problem owner. Updating a missing node reports the lookup failure before validating changes.
- Inspection composes `ModelIntegrity`, `ProblemQualification`, and `ConfirmationEvidence`; `EngagementWorkflow` combines their results with visit artifacts. Constructors borrow a graph. Confirmation validity remains separate from review eligibility.
- Breaking: `<client>/graph/` is the authoritative native Relate directory store. Renderer, inspection, and live workspace query it directly; Markdown model loading, `model.py`, snapshot serialization, and `--json` export are removed. There is no importer or compatibility path; `examples/sample-client/` remains unconverted illustrative history.
- Graph authoring lives in `tools/ontology/`: concrete `Node` subclasses expose stable UUIDs; native relations carry evidence; separate value nodes linked by `HAS_VALUE` hold numeric components. Approval and independent verification remain separate; artifact values do not rank. Close writers before committing the whole durable graph directory, excluding transient leases.
- Use Python 3.13+ and project dependencies with `uv run python`, including `uv run python tools/live/server.py`. Read-only consumers use short-lived connections; missing stores support the start stage without creating client files, while corrupt stores fail visibly. Ontology contracts run with `uv run python -m unittest tools.ontology.test_graph tools.ontology.test_inspection`.
- Start, from the first-run test: every interview point is asked once ("nie wiem jeszcze" moves on, CONTEXT.md holds only given answers); registry scripts from this repository through `uv run --with playwright`; masked board names are taken from the company's pages or left as the role; public sources for group approval named; the start ends with a ready message for the FDE (screen, questions, before and after the visit).
- `tools/doctor.py` checks the FDE's setup (Claude Code logged in and recent, ElevenLabs key accepted, uv, ffmpeg, Chrome, repo access) with a fix for each problem; the agent runs it first in every session and the live screen shows a banner. HTTPS calls use certifi, which fixes the SSL certificate error on Pythons without system certificates.
- Every session starts with the live screen: whatever the FDE writes first, the agent pulls, reads the stage, opens the screen in the browser and gives the link; "show the map" points to the screen's map tab.
- `.claude/settings.json` allows the framework's own commands (render, live screen, transcription, registry, git including a plain push), so "zaczynamy" starts the screen without a permission prompt.
- Live screen for visits (`tools/live/`, "zaczynamy"): one local page with the FDE's own Claude Code chat, live transcription to `raw/live/` with a consent gate, question cards from live analysis every 3 minutes, the company map and tabs the agent writes to `view/tabs/`; `render.py --stage` tells where the work stands and what comes next. Agents query the graph directly for tab data.
- Every copy works right after cloning: the `fde`, `transcribe` and `krs` skills are linked in `.claude/skills/` (Claude Code loads them by itself). `krs` is bundled, so an FDE still gets the registry and financial statements.
- Client repositories: each client is a copy of this framework (on the team's git server, not a fork) with the client folder in `clients/<slug>/`; framework updates come in with `git pull --no-rebase framework main`.
- Questions in two parts: deepen the most valuable problems and widen to what is still unseen; `--check` reports `WIDEN` gaps (unmapped order path, departments nobody asked about, services without a process, no money flows, all problems in one place). Every question carries a follow-up and "closes when", so the file works as the FDE's cheat sheet.
- New `guidelines/first-visit.md`: walk one order from inquiry to payment, at each step who / in what / what goes wrong; steps become processes with `journey_step`.
- After the visit: identity check before adding nodes, contradictions kept as separate quotes, speaker labels checked, short debrief of how the FDE asked (with quotes and techniques), works without a prior start.
- `render.py --check` reports citations whose quotes are absent from the graph source's full `body`. Reviewed request results must become graph-native sources before citation; a request path is provenance, not a source identity.
- The FDE approves `review`, never `verdict`; a finished request gets review before its result is used. Values marked `artifact` do not rank; computed loss takes the basis of its weakest part. Use `CAUSED_BY` only for causes the client named. Unanswered proposals stay proposed; POC trials start only after the client accepts the metric and threshold, with an honest control group.
- Start: identity check (NIP, KRS, name, address vs. website). New `guidelines/poc.md` and the `fde poc` command.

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
