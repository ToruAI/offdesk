# Changelog

## [Unreleased]
- Separated company rules from storage: `tools/model.py` owns the domain vocabulary, validation, gaps, POC readiness and stage decisions without file access. `tools/workspace.py` owns Markdown loading, request references, visit artifacts and change detection; the renderer and live server use it. Records no longer carry `_path`, and quote checks use the source's `_body`. Client files and their authoring format are unchanged.
- Replaced the graph CLI and module-level functions with the `Graph` context manager: stable UUID application IDs, plain dictionary records, evidence/link reconstruction and nested value conversion. Client data migration remains separate. Added pure-rule checks and extended the existing graph and application contracts. String-enum membership requires Python 3.12+ for the standalone model/live tools; the project environment requires Python 3.13+.
- Start, from the first-run test: every interview point is asked once ("nie wiem jeszcze" moves on, CONTEXT.md holds only given answers); registry scripts from this repository through `uv run --with playwright`; masked board names are taken from the company's pages or left as the role; public sources for group approval named; the start ends with a ready message for the FDE (screen, questions, before and after the visit).
- `tools/doctor.py` checks the FDE's setup (Claude Code logged in and recent, ElevenLabs key accepted, uv, ffmpeg, Chrome, repo access) with a fix for each problem; the agent runs it first in every session and the live screen shows a banner. HTTPS calls use certifi, which fixes the SSL certificate error on Pythons without system certificates.
- Every session starts with the live screen: whatever the FDE writes first, the agent pulls, reads the stage, opens the screen in the browser and gives the link; "show the map" points to the screen's map tab.
- `.claude/settings.json` allows the framework's own commands (render, live screen, transcription, registry, git including a plain push), so "zaczynamy" starts the screen without a permission prompt.
- Live screen for visits (`tools/live/`, "zaczynamy"): one local page with the FDE's own Claude Code chat, live transcription to `raw/live/` with a consent gate, question cards from live analysis every 3 minutes, the company map and tabs the agent writes to `view/tabs/`; `render.py --stage` tells where the work stands and what comes next, `render.py --json` gives the whole model in one read.
- Every copy works right after cloning: the `fde`, `transcribe` and `krs` skills are linked in `.claude/skills/` (Claude Code loads them by itself). `krs` is bundled, so an FDE still gets the registry and financial statements.
- Client repositories: each client is a copy of this framework (on the team's git server, not a fork) with the client folder in `clients/<slug>/`; framework updates come in with `git pull --no-rebase framework main`.
- Questions in two parts: deepen the most valuable problems and widen to what is still unseen; `--check` reports `WIDEN` gaps (unmapped order path, departments nobody asked about, services without a process, no money flows, all problems in one place). Every question carries a follow-up and "closes when", so the file works as the FDE's cheat sheet.
- New `guidelines/first-visit.md`: walk one order from inquiry to payment, at each step who / in what / what goes wrong; steps become processes with `journey_step`.
- After the visit: identity check before adding nodes, contradictions kept as separate quotes, speaker labels checked, short debrief of how the FDE asked (with quotes and techniques), works without a prior start.
- `render.py --check` fails when a quote is not found in its source file (catches quotes copied from raw input, e.g. surnames from the registry); request files can be sources.
- Rules from two end-to-end tests: the FDE approves `review`, never `verdict`; a finished request gets a review before its result is used; artifact can mark a single evidence entry; computed loss takes the basis of its weakest part; `caused_by` only for causes the client named; unanswered proposals stay proposed; POC trial starts only after the client accepts metric and threshold, with an honest control group.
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
