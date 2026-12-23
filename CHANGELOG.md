# Changelog

All notable changes to this project. Format: Keep a Changelog; scheme: SemVer.

## [Unreleased]

### Added
- Transcripts can be kept in the client's git repository: with `"commit_transcripts": true` in `fde.json` (or `offdesk init --commit-transcripts`) the live screen commits and pushes each one right after the conversation, retries every minute and shows a red notice while a transcript exists only on this computer. Off by default; audio is never included.

### Fixed
- The logo and the animation in the README load on the PyPI project page too; they were linked by a path that only works on GitHub.

## [0.4.0] - 2026-12-21

### Changed
- Live screen: when a recording ends, its meeting opens at once with the summary of the talk and two ways on: go through the analysis now, or let the agent do it automatically. The automatic way saves the talk (only with the consent noted at the start, and with everything that looks like personal data cut out), prepares proposals for the map, a debrief and questions, and approves nothing; the meeting waits on the list, marked as analysed automatically.
- Live screen: the debrief also lists what was agreed (who does what, by when) and up to three observations on the sales side of the talk, each with its quote.

- A talk recorded on the live screen opens with its transcript at once, at no extra cost: the words heard during the call become the draft, and with two tracks the FDE and the other side are already apart. The paid transcription is a link, "Transcribe more exactly (paid)". Before, every recorded talk asked for a second, paid transcription.
- A recording can be removed from its own screen, and steps with nothing to do yet are not shown.
- A recording can be removed from the library (press and hold) until the map quotes it. Its audio, transcript, notes and analysis are moved to `raw/library/removed-recordings/`, not erased.
- Record is one split button: the arrow opens a menu with what to record, and while recording the bars in the button follow the real sound level.
- The screen shows the offdesk logo (light and dark) instead of the ToruAI one.
- The chat header is one calm block: the title, the audio source as an icon by the record button, the goal as a quiet line, and waiting questions as a small tag that opens them. Today's cost sits by the model, and "Check on the web" is in the + menu of the message box.
- The message box is one rounded field, like Claude's: attached sources on top only when the Sources panel is not on screen, the text grows with what you write, and + (attach), the model and a round send button sit inside it. Suggestions under an answer are quieter.
- Code blocks in answers have a Copy button, wrap long lines, and a block over 12 lines starts folded with "Show more". An answer has Copy by its time and model.
- The chat model is picked by the message box, the way the Claude app does it, with its effort level. The list comes from the tools themselves: Claude Code reports its models (the same list as `/model`, older ones under "More models") and Antigravity lists its own through `agy models`. No model name is typed in or built into offdesk.
- A new **Models** page gives each task its own model (chat, live questions, spotting, web checks), offers ready-made sets (Quality, Balanced, Saving) and shows what each task cost today and how many calls it made. Before, spotting always ran on Haiku and live questions and web checks on Sonnet, set in three unlabelled text fields.
- Settings lost the agent backend list and the free-text model field. The Anthropic key field shows only when Claude Code is not signed in or a key is already saved.

### Fixed

- The "Thinking…" line no longer shows as a wide framed bar; it is a quiet line with the current step and how long it has run.
- Links in answers are clickable: `[text](https://…)` shows the text, a bare address shows its domain, and a link to a local file shows the file name instead of the raw path. `---` draws a line and a numbered list that continues after bullets keeps its numbers.
- Antigravity in the chat may run the same read-only commands as Claude Code (`ls`, `git status`, the render tools). Before, it was denied every command, and a turn that needed one ended with no answer at all.
- A chat turn that ends without an answer now says so, with the blocked command if there was one, instead of showing an empty message.
- The ToruAI logo on the live screen shows again: 0.3.0 left `assets/toruai-logo.svg` out of the Python package.

## [0.3.0] - 2026-12-18

### Added

- Pushes and pull requests run the Python suite, build the packages, check the source archive and exercise the live screen in Chromium with synthetic audio.
- Recording stops capturing immediately even if transcription stalls. Hosted audio recovery checks the client identifier as well as the folder name. New clients start with web checks off and the consent dialog explains external processing.
- Follow-up web checks keep their source fact while another job saves its result.
- Background updates leave the mobile menu open. Undo appears after the decision list refreshes. The analysis notification leaves room for decisions on desktop. The source archive includes the npm version manifest required by release tests.

- Client sources: one list of meetings, map sources, files, notes and links, with search, preview and favourites. Each thread with the agent has its own attached sources, and the agent answers from them. Files that only lie in the client folder wait in one folded group.
- A recording belongs to the thread it was started from, also when it ends while another one is open, after a lost connection or a restart.
- While recording the screen shows one question to ask and the most important fact, over the thread, the map and other views. A click on the quote shows its place in the transcript. New lines no longer move a transcript you are reading, and a finished recording moves nobody: its thread shows a link to the analysis.
- A summary of what was decided after a meeting, with a way back to every decision.
- "Undo" of a decision brings back exactly what was there before it: the text, the verification, the numbers and links decided together with it, and the change proposed by the agent. Your correction opens again as a draft. It also works for single links, for several items approved together, and later from the list of decisions. When something changed after the decision, nothing is overwritten and the screen says what changed. Decisions made before this version get only their status back.
- A correction you are writing survives a reload of the page. When the agent changes the proposal in the meantime, you see the new version first and can bring your text back.
- A new layout of the company map, computed from types and links for any company: companies, departments and people as a tree, processes in order, systems and data below. Lines go around the boxes; those that would cross another one wait under "More links" and show when you point at an element. Selecting an element comes closer to it and its links, and closing the details returns to the earlier view. From the details you can ask the agent about the element.
- A link said in several places is drawn once on the map and shown once in a proposal, with all its quotes; rejecting it names every quote it covers and is one decision to undo. A decision shows on the map at once.
- Light and dark theme can be chosen on the screen. A message you have not sent is kept for its thread.
- Analysis of a meeting in the live screen: upload or pick a recording, transcribe it, correct speakers and text, save, run the agent, decide on one proposal at a time with its quote beside it, read the debrief and edit the questions for the next conversation. The agent chat and the map stay beside the open proposal: the agent knows which one is open and can correct it, the map shows where it lands and opens whole with one click. Works on a phone, in Polish and English.
- Backend of the analysis mode (`/api/analysis/`): the work after a conversation without a terminal. Transcription with speaker separation that never pays twice for one recording without confirmation, corrections and removed fragments before saving, consent, an agent run limited to graph tools with progress and stop, decisions on proposals with the quote and its place, debrief, question editing and a list of what waits for a decision.
- Question files without a date in the name (`questions/<who>.md`) count as the next conversation. They get the date when the day is known or the conversation is saved.
- An agent's change to a reviewed node keeps the previous values (`previous_version`), so rejecting the change brings them back. Links have their own review: `Graph.link_node(review=...)` and `Graph.review_link`.
- Online calls are transcribed in two tracks: "Mikrofon" (you) and "Komputer" (the call). The recording keeps them in separate channels, left and right.
- Live screen: the goal of the conversation is visible and editable above the chat. It starts from the visit plan and follows what you type in the chat (with undo); questions and web checks serve it.
- When web checks are enabled, names from the call are checked on the web in the background, for an answer the goal needs: who owns the company, who decides, how big it is, what happened there lately. A check may go one step further, from the thing somebody mentioned to the group or person behind it. Tools and other things that only need a definition are skipped. A fact shows up with its source, confidence and one sentence on why it matters; what does not serve the goal goes to a folded list. "check X" in the chat starts a check, and the chat itself can search the web. One switch turns all of it off. Only a short search phrase goes to the search engine, never the transcript or the goal.
- Settings: separate models for questions, spotting and web checks (default `sonnet`, `haiku`, `sonnet`), and today's estimated cost of this background work on the screen.
- `offdesk serve`: the live screen on your own server, behind a sign-in, with a list of clients and a separate state for each. Comes with a Dockerfile and a Compose file; the agent on the server has no shell and sees only its client's folder. Background web checks there only search and never open a page, so they cannot reach your internal network. Guide: `docs/self-hosting.md`.
- Recording from a phone's browser, with the microphone. Safari versions without WebM record MP4 (`raw/<date>-<hhmm>.m4a`).
- With BlackHole installed and the Mac playing through a Multi-Output Device, the call audio is captured without the browser's share dialog. Without BlackHole the dialog still opens.

### Fixed

- A decision no longer looks undecided, and is no longer missing from the summary, when a list of proposals read before it arrives after it.
- When another client is opened at the address of a running recording, the sound and the transcript lines wait in the browser and go only to their own client, also after the page was closed. Until now the lines could be lost.
- The browser keeps drafts and positions separately for each client. Until now another client opened on the same port could show them, and a page left open could send its message to the other client.
- The server mode no longer tells the browser where the client folders are on the disk.
- The map is made again after an update of offdesk, not only after a change of the data. Until now an old page could stay without the new functions.
- Clearing the live transcript no longer deletes recordings' transcripts and consents. It puts the transcript away from the screen and can be undone.
- A message to the agent carries the text, the thread, its sources and the open proposal from the moment of sending. Switching the thread or typing on during a slow connection no longer changes it, and a message that did not go out comes back to its thread.
- A call recording no longer starts silently with the microphone only: if the call audio is missing, the screen says why and does not record. During a recording the status shows when the call side is silent.
- Words from the speakers picked up by the microphone are removed from the microphone track.
- A recording saved as a source under a different date than its file name no longer keeps the stage at "after visit".
- Audio no longer disappears when the connection breaks during a recording. It is kept in the browser until the server confirms the whole recording, then the rest is sent without repeats, also after a reload.

### Changed

- The Live / Analysis switch is gone: the live view appears with a recording, and an analysis opens from its meeting and returns to the same place in the thread.
- "Record" on the live screen first asks whether the other person agreed to be recorded. The recording starts only after you confirm, and the consent is saved with the time. Until now the screen noted the consent by itself.
- During a recording, one suggested question appears with a quote. Earlier questions remain available in the list.
- Updated the README with threads, meeting review, self-hosting and recording privacy. The video shows an earlier version of the interface.

## [0.2.2] - 2026-12-12

### Fixed

- README screenshots and the demo GIF no longer ship inside the Python package: the download drops from 7.6 MB to 0.7 MB.

## [0.2.1] - 2026-12-12

### Fixed

- Losses on the map, the process view and the problem ranking read as short amounts ($649–721M instead of 649 080 000–721 200 000 USD); the exact value stays in the problem details.

## [0.2.0] - 2026-12-11

### Added

- Demo video (1:50) linked at the top of the README: https://www.youtube.com/watch?v=-GcO0KH9kS8.
- `offdesk init <dir> [--name] [--lang]` (one-command fresh company workspace + empty Relate `graph/` store) and `offdesk install-skills [--target auto|claude|agy|codex|all] [--client <dir>]` (one-command install of the three skills + `.mcp.json`), plus `offdesk demo --copy-only` for pure zero-server CLI inspection.
- `ANTHROPIC_API_KEY` support in Live UI Settings modal (`~/.claude/.env` mode `0600`, used by the local server to start the agent CLI, never logged or returned to the browser) and `tools/doctor.py` (English-first output, `relate-db` check, recognizes `ANTHROPIC_API_KEY` auth without blocking on subscription login).
- `guidelines/start.md` and the discovery skill: batched 3–4 question intake instead of 1-question-per-turn, solo/self-FDE support without external-consultant assumptions, locale-aware optional registry lookup, and `offdesk path` resolution across all three skills .
- Agent entry for a fresh clone: `AGENTS.md` opens with what offdesk is, how to run the demo and which commands need no keys. Skills are also linked under `.agents/skills/`.

### Changed

- A loss computed from a frequency that is not per year (for example one outage) is labelled as not annualized instead of "per year" (`per_year: false` in `inspect` losses); the Southwest demo shows its December 2022 losses that way.
- Skills renamed to `/offdesk`, `/offdesk-poc` and `/offdesk-eval`, and the MCP server to `offdesk` (tools appear as `mcp__offdesk__*`).
- Everything a user sees defaults to English: live-screen errors and startup notes, stage sentences, map labels; Polish stays available through the language switch.
- `relate-db` pinned below 1.7, so a new Relate release cannot break the published package.
- Demo: the $45k–$50k cost per cancelled flight is marked `estimate` (our own $820M ÷ 16,701 derivation), not `stated`.
- README documents provider setup and Codex support for terminal skills and MCP.

### Removed

- Pre-approved `git commit`/`git push` permissions from the repo's `.claude/settings.json`.

### Fixed

- The map's "in N places" label was hardcoded in Polish; it now follows the UI language.

## [0.1.0] - 2026-12-11

First public release under the name **offdesk** (Apache-2.0). Version numbers restart at 0.1.0 for the public package; the sections below it describe internal versions of the FDE framework that offdesk grew from.

### Added

- `offdesk` Python package with one command: `uvx offdesk demo` (copies the English demo client and opens the live screen), `live`, `render`, `export`, `mcp`, `search`, `doctor`, `path` and `--version`. The framework files (tools, guidelines, skills, templates, examples) ship inside the wheel.
- `offdesk` npm package (`npm/`): a thin launcher that runs `uvx offdesk` pinned to the same version and explains how to install uv when it is missing.
- LICENSE (Apache 2.0) and NOTICE.
- README documents AI use and third-party data.

- offdesk wordmark logo (`assets/logo/offdesk-dark.*` for dark backgrounds, `offdesk-light.*` for light; SVG outlined, PNG transparent): "fde" stands on a small desk.
- English demo case `examples/demo-en/` ("Southwest Airlines — Dec 2022 Operations Case") built organically by the FDE framework from verbatim public-domain U.S. Senate Hearing transcripts (`S. Hrg. 118-487` / `CHRG-118shrg57391`) and independently verified against real U.S. DOT BTS Dec 2022 flight datasets (`evidence/samples/bts_southwest_dec2022_daily_origin.csv`, `bts_dec2022_carrier_comparison.csv`), with 57 Relate `1.6.0` nodes, 211 edges, 6-step `FEEDS`-connected operational spine, 6 real systems (`The Baker`, `SkySolver`, etc.), 6 operational problems (2 POC-ready with BTS `data`-confirmed frequency), non-append-only evolution (`verdict: artifact` + `review: rejected`), 5 follow-up questions, `README.md`, `graph.yaml`, and rendered EN views.
- Root `.mcp.json` auto-connecting the `fde` Relate MCP server to `examples/demo-en` for zero-config terminal use in Claude Code, plus terminal-first/zero-server default workflow in `AGENTS.md` and `skills/fde/SKILL.md`, and `EngagementWorkflow.annual_losses()` fix in `skills/fde-poc`.
- Live screen Settings modal (`GET/POST /api/settings`, persisted in `raw/live/settings.json`): EN/PL UI language toggle with live map re-render, agent CLI backend (`claude`/`agy`), model override, live analysis interval, and local ElevenLabs API key storage (`~/.claude/.env`, `0600`).
- Permanent 3-card Open Questions carousel pinned at the top of chat with side-arrow pagination, typed or microphone-dictated Answer popup (`POST /api/questions/answer`), and automatic closing of open questions from live transcript analysis or chat (`fde-answered` blocks, documented in `skills/fde/SKILL.md`).
- Collapsible animated thinking/working trace (`<details class="think">`) streaming agent reasoning and MCP tool steps in real time and collapsing cleanly after reply completion.
- English `README.md` with zero-server quickstart, MCP/skill setup, CLI vs. Live UI workflow guide, architecture overview, and tech stack disclosure.

### Changed

- The live screen starts the MCP server and render commands with the current Python interpreter when offdesk is installed as a package, and through the uv project in a checkout.

- Upgraded embedded `relate-db` from `1.1.0` to `1.6.0` (Ontology Graph Spec `1.2.0` canonical comparison in `tools/ontology/graph/graph.py`, `.relate.lock`/`.relate.writer` ignore rules across templates and examples, migrated `examples/demo-en` and `examples/sample-client` stores).
- Live screen conversation management and transcript controls: replaced top rename form with inline sidebar title editing (`✎` or double-click), added conversation delete/clear (`DELETE /api/conversations/<cid>` and `POST /api/conversations/<cid>/delete`) and live transcript reset/clear (`POST /api/transcript/clear`), and cleaned up remaining Polish defaults/strings in skills (`skills/fde*`) and `tools/live/server.py` to English.
- Live screen layout: removed desktop top bar, "+ New view" tab, stage badge, "ETAP PRACY" welcome widget, consent checkbox, and two-letter conversation initials; moved Agent/Company map navigation and large gear icon Settings into the left sidebar, recording controls with mic icon into the right transcript panel, and 3 Relate-grounded AI starter prompts onto the empty chat canvas.
- Company map & Process map (`tools/render.py`, `tools/map/`): added `--lang pl|en` override, zoom controls (`−`, `⌖`, `+`), redesigned Problems and categorized To Ask cards with `Ask in chat →` bridge; removed graph filter dropdown, Columns/Org structure toggles, and click-wires in Process Map for a cleaner default canvas.
- `tools/doctor.py`: localized EN/PL diagnostics, accepts either `claude` or `agy`, treats ElevenLabs as a non-blocking warning, and removed Polish-only KRS requirement.
- `guidelines/after-visit.md` & `guidelines/evidence-and-value.md`: added explicit node granularity/hygiene rules (keep generic utilities, former staff, and passing artifacts out of standalone nodes; target ~40–75 high-signal nodes), stricter `add_value` extraction rules, and non-append-only model evolution rules (updating changed thresholds/rules in place, advancing `problem.stage` to `diagnosed`/`in_trial`/`solved`, and merging/retiring superseded nodes via `review: rejected` or `verdict: artifact`).
- Company map (`tools/map/map.js`, `map.css`): switched graph layout to wide 16:9 landscape row packing (People in 1 row above Process spine; Systems/Money + DataSources in balanced wide rows below) with compact 1-line problem pills capped at 2 visible per anchor plus an interactive `+N` / `−` expand/collapse toggle chip that stays synchronized with problem highlighting.

### Removed

- The Polish sample client `examples/sample-client/`; the English demo `examples/demo-en/` is the working example.
- Internal-only material (sales knowledge notes, internal skills) is not part of the public repository; the `krs` and `transcribe` skills are optional and used when installed.

### Fixed

- Relate MCP `find_nodes` and `get_context` (`tools/ontology/context.py`): handled nodes whose `aliases` property is stored as a plain `STRING` alongside `LIST<STRING>` via Cypher type check, preventing `type error: quantifier needs a list`.
- Live screen CSRF token rotation (`app.js`): automatically refreshes `X-FDE-Token` on `403` and SSE reconnect so open browser tabs survive server restarts without `forbidden` errors.
- Live screen EN/PL consistency (`tools/live/server.py`, `app.js`): localized `kind`/`basis` in gap questions, `sttStatus`, model placeholder, confirmation prompts, and `LIVE_PROMPT`/`SCOPE_PROMPT`/`ANALYSIS_PROMPT`.

## [fde-framework 0.3.0] - 2026-12-10 (internal)

### Added

- Steering Center ignore contract (`fde_only`): `tools/ontology/ontology.yaml` marks FDE-only node types, relationships, and properties via `extensions.custom.fde_only`; `tools/ontology/sc.py`, `tools/sc_sync.py` (`contract`, `export --json-view`, `status`), and MCP `get_sc_ontology` (`scContract`) expose the boundary so Steering Center can safely ignore FDE discovery overlays.
- Process map view ("Mapa procesu") in `tools/render.py` and `tools/map/process.js`: linear step board derived directly from the Relate graph (`category: process`, `journey_step`, `FEEDS`) with sticky step headers, sticky lane labels, interval-packed system bars, quick step navigation, drag-to-pan, SVG connection wires, and details drawer.
- Live screen multi-conversation support (`+ Nowa rozmowa` one-click creation, auto-title from first message, optional description/context in `raw/live/conversations.json`), call audio capture mode (system/tab audio mixed with mic and AEC off via WebAudio), and `agy -p` CLI backend support alongside `claude -p` (`--agent`, `FDE_LIVE_AGENT`, UI switcher).
- Agent-agnostic skills `skills/fde-poc` (exploring Relate + scoping/building a company-fitted POC) and `skills/fde-eval` (evaluating a built POC against Relate evidence, KPI/DoD, and system constraints), linked in `.claude/skills/`.
- `owner_second_hand` gap: an owner known only second-hand is named for confirmation instead of being reported as missing.
- Steering Center sync: `uv run python -m tools.sc_sync CLIENT check|import|export|status` and MCP `get_sc_ontology`. Import keeps UUIDs, categories and FDE links. See [Steering Center](guidelines/ontology.md#steering-center).
- `uv run python -m tools.export CLIENT` writes `<client>/graph.yaml`: all nodes, including source bodies, and all relationships of the client graph as YAML in a stable order, for reading and Git diffs. One-way; the graph remains the only store. Adds PyYAML as a direct dependency. See [YAML export](guidelines/ontology.md#yaml-export).
- Annual loss is computed in code. When a problem has no stored `annual_loss`, `ValueNode.annual_loss` multiplies `frequency` by `cost_per_occurrence` (low × low, high × high); the map, gaps, POC readiness, `EngagementWorkflow(graph).annual_losses()` and the new MCP `inspect(section="losses")` use it. The result carries the weakest basis of the two components and is confirmed only when both are. Agents no longer multiply or store the product; a stored `annual_loss` is only for a figure a source states directly, and it takes precedence. A problem with frequency and cost but a rejected or artifact stored loss now has a value range. See [evidence and value](guidelines/evidence-and-value.md#distinguish-loss-from-spending).
- `examples/sample-client/` ("Example Windows", fictional) is a working example: a `graph/` store, its `graph.yaml` export and rendered views replace the legacy Markdown `model/` and `evidence/` files. Its annual loss (120 000–270 000) is computed, not stored.

### Fixed

- Live chat shows question cards where the agent wrote them, not after the reply; a repeated question points to its existing card. Setup errors are re-checked without restarting the server.
- Live chat permits the current MCP `get_context` and `get_sources` tools instead of removed singular reads. Its instructions describe cursor-based evidence pages and retained read snapshots; the permission regression check compares against the server's advertised tools.
- Selected `get_context` reads resolve seeds once and expand two domain hops with flat, batched queries, avoiding nested-evaluation budget failures. Pagination, evidence, and snapshot continuity remain unchanged; Relate's safety limit is not increased.
- Graph tests use the package exports and absolute imports. Run them with `uv run python -m unittest tests.test_graph`.
- Renderer and workspace integration tests run with `uv run python -m unittest tests.test_render`.

### Changed

- Company map (`tools/map/map.js`, `map.css`): redesigned around a readable process backbone (`1..N`) with boxed nodes, people above and systems/data below, zero-gravity problem satellites duplicated locally per affected node with synchronized multi-place highlighting and sync arcs, hover-only edge labels, Top 3 / category filters, interactive color legend, and typed Columns layout toggle.
- Map redesign (`tools/map/`): gravity layout with fewer line crossings; tabs Mapa, Problemy and Do zapytania; the wheel only zooms, dragging only pans or moves nodes. Counters, lanes, the legend, "Ścieżki zamówień" and "Ludzie × systemy" are removed. Open questions are localized and grouped by node, costliest problem first.
- Live screen: "Agent zakładki" is now "Zmień widok"; "Wszystkie widoki" and the map agent are removed from the screen; the banner shows only blocking errors.
- **Breaking:** one graph shared with Steering Center. `Entity` and `DataSource` replace the `company`, `department`, `person`, `process`, `system`, `service`, `metric` and `money_flow` types, which are now the optional `category` of an `Entity`. `nodes/organisation.py` and its classes are removed; use `EntityNode`. There is no converter for graphs with the old types. See [Node types](guidelines/ontology.md#node-types).
- Links between entities are checked by `category` (`system USES person` is rejected) when every Entity on the edge has one; plain concepts are accepted on either side. MCP `get_schema` lists the rules in `entity_categories`.
- Client graphs carry a Relate ontology document. `tools/ontology/ontology.yaml` describes the node types, relations, and properties; a `Graph` writer stores it in `<client>/graph/` when it differs, and `Graph.ontology()` returns it. It is descriptive and is not applied as constraints. Existing graphs receive it the next time a writer opens them, which changes files in `graph/`; commit them. See [Ontology document](guidelines/ontology.md#ontology-document).
- All six regression suites live in the top-level `tests/` package, separate from production code in `tools/`. Run them with `uv run python -m unittest discover -s tests`, or select a module such as `tests.test_live`.
- MCP code lives in `tools/mcp/`: import `create_server` from `tools.mcp.server` and snapshot helpers from `tools.mcp.reads`. Launch with `uv run python -m tools.mcp CLIENT` from the framework root, or `uv run --directory FRAMEWORK python -m tools.mcp CLIENT` with absolute framework and client paths from elsewhere. Run protocol tests with `uv run python -m unittest tests.test_mcp`. Old top-level modules are removed without wrappers; MCP tool contracts are unchanged.
- **Breaking Python API:** `tools.ontology.graph` exports only `Graph`. Replace `GraphReader(graph)` with `tools.ontology.context.AgentContext(graph)`. `GraphInspector` validation and `tools.ontology.validation.validate_graph` are removed without replacement; remove integrity calls and consumption of stage `model_errors`. Audit-only node and relationship error APIs are removed. `GraphInspector` and `GraphReader` have no wrappers or compatibility exports. See [Migrate imports](guidelines/ontology.md#migrate-imports).
- **Breaking module imports:** `nodes/organisation.py` replaces `nodes/entities.py`; `nodes/evidence.py` replaces `nodes/source.py`; `nodes/valuation.py` replaces `nodes/problem.py` and `nodes/value.py`. Update direct module imports; exports from `tools.ontology.nodes` and its `NODE_CLASSES` registry remain unchanged. See [Migrate imports](guidelines/ontology.md#migrate-imports).
- Nodes own intrinsic validity, not investigation completeness. `EngagementWorkflow(graph).gaps()`, `.poc_readiness()`, and `.stage()` own all depth, discovery, and POC policies and their private fact queries. There are no public replacements for `stage_nodes`, `discovery_facts`, or `qualification_facts`. Value creation still requires a problem owner; updates still report a missing node before validating changes.
- Confirmation decisions belong to `ValueNode.confirmation_valid` and `.confirmation_eligible`, using evidence from `graph.verification_citations(props)`. Validity remains separate from review eligibility. Citation policy lives in `nodes/evidence.py`; value-ownership policy lives in `nodes/valuation.py`; `relations.py` retains endpoints, general domain-relation policy, and dispatch.
- Graph owns connection lifetime, stored-node reads, and atomic writes. Authoring validates writes; arbitrary eager Cypher through `Graph.query` bypasses those checks. Connection and transaction behavior, including database-native `read_only=True`, is unchanged. Record mapping in `tools/ontology/graph/records.py` is private; `node_from_record` is no longer exported from the graph package or recommended for authoring. `AgentContext` and `EngagementWorkflow` borrow an open graph. Keep the same context and graph open for continuation pages; MCP snapshot lifetime and response sizing remain in `tools/mcp/reads.py`.
- **Breaking read API:** `get_context` and `get_sources` replace singular node/source reads without aliases in Python and MCP. Follow opaque cursors through normalized node, relationship, and source pages; compact lookup returns identities rather than full properties. See [migration instructions](guidelines/ontology.md#migrate-imports).
- Connected reads preserve citations, values, review, verification, rejected claims, and contradictory evidence across two-domain-hop selections and exhaustive overview pagination. Context-to-source cursors retain the same snapshot. Default context/source responses fit a 64 KiB serialized budget, measured against the actual MCP result wrapper in MCP and plain UTF-8 JSON in Python. MCP snapshots have finite capacity and expiry.
- Breaking: `<client>/graph/` is the authoritative native Relate directory store. Renderer, inspection, and live workspace query it directly; Markdown model loading, `model.py`, snapshot serialization, and `--json` export are removed. There is no importer or compatibility path.
- Graph authoring lives in `tools/ontology/`: concrete `Node` subclasses expose stable UUIDs; native relations carry evidence; separate value nodes linked by `HAS_VALUE` hold numeric components. Approval and independent verification remain separate; artifact values do not rank. Close writers before committing the whole durable graph directory, excluding transient leases.
- Use Python 3.13+ and project dependencies with `uv run python`, including `uv run python tools/live/server.py`. Read-only consumers use short-lived connections; missing stores support the start stage without creating client files, while corrupt stores fail visibly. Graph and workflow contracts run with `uv run python -m unittest tests.test_graph tests.test_workflow`.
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
- `render.py --check` reports only workflow gaps: `{N} gaps` followed by `GAP` lines, with no integrity counts. `--stage` returns the workflow stage without an audit gate; real database errors still fail. MCP `inspect` accepts only `gaps`, `poc`, and `stage`; the removed `integrity` value is an invalid argument. Authoring checks citation quotes against the source's full `body`. Reviewed request results must become graph-native sources before citation; a request path is provenance, not a source identity.
- The FDE approves `review`, never `verdict`; a finished request gets review before its result is used. Values marked `artifact` do not rank; computed loss takes the basis of its weakest part. Use `CAUSED_BY` only for causes the client named. Unanswered proposals stay proposed; POC trials start only after the client accepts the metric and threshold, with an honest control group.
- Start: identity check (NIP, KRS, name, address vs. website). New `guidelines/poc.md` and the `fde poc` command.

## [fde-framework 0.2.0] - 2026-11-07 (internal)

- Rebuilt as folders of Markdown files plus agent instructions: `AGENTS.md`, seven guidelines (start, ontology, evidence and value, questions, after the visit, requests, verification), client folder template and one example file per node type.
- `tools/render.py`: one script, no dependencies, builds the branded map with the problem ranking and gaps; work view (with proposals and statuses) and client view (approved nodes, confirmed numbers only); `--check` prints errors, warnings and gaps.
- Evidence on every node and number (source + quote, basis, verdict); agent estimates are visible and never confirmed; full problem model (stage, kind, baseline, unit of occurrence, owner).
- Verification rules from a client drill down (whom we do not count, the boundary rule, independent checker).
- `skills/fde` with three commands: start, after-visit, questions.
- `internal/`: sales method notes, transcription skill, FDE model summary. Removed before any public release.
- Removed the 0.1.0 engine (fde.py, ontology enforcement, question rules); it stays in history under tag v0.1.0.

## [fde-framework 0.1.0] - 2026-11-04 (internal)

- First snapshot built by Hermes: card schema, ontology, question rules, offline view.
