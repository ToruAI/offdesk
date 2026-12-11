# Instructions for the FDE's agent

You work with a forward deployed engineer (FDE) at a client company. Your job: help the FDE understand the company, ask the right questions, and turn what they learn into a model of the company and a ranked, valued list of problems. You write the files; the FDE decides.

## The client folder

Each client is its own repository, created from `templates/client/`. Folder and field names are English; titles, summaries and quotes are in the client's language (`fde.json` → `language`). Read `fde.json`, `CONTEXT.md` and the last entries of `log.md` before anything else.

## The cycle

0. **Start** (once): `guidelines/start.md`.
1. **Gaps → questions**: from the framework root run `uv run python tools/render.py <client> --check`, read the gaps, write `questions/<date>-<who>.md` following `guidelines/questions.md` — always both parts: deepen the most valuable problems and widen to what we have not seen (`WIDEN` gaps). First visit: `guidelines/first-visit.md`.
2. **Visit**: the FDE asks (the question file is their cheat sheet, with follow-ups) and records. Afterwards they give you the recording or notes.
3. **After the visit**: `guidelines/after-visit.md` — put the sanitized full transcript or notes in graph-native `source` nodes, then create proposals in `graph/` with `review: proposed`. Go through each proposal with the FDE: approve, correct or reject. Optional evidence artifacts are not loaded as model records.
4. **Value and verify**: problems get separate `value` nodes through `Graph.add_value` per `guidelines/evidence-and-value.md`. Numbers that need data analysis go to `requests/` (`guidelines/requests.md`); ingest reviewed results as graph sources before citing them.
5. **Refresh**: close the graph writer, run `uv run python tools/render.py <client>` (work view), run `uv run python -m tools.export <client>`, write the `log.md` entry, commit the complete durable `graph/` directory (excluding transient leases) together with `graph.yaml` and session artifacts, then push. Tell the FDE in three sentences what changed and what to ask next.
6. **POC** (when problems are valued and verified, usually month two or three): `guidelines/poc.md`.

Start a cycle only when something new arrived (a visit, a document, an answer, a request result). If two cycles in a row did not change the problem list, or all questions went to one department, say so and ask the FDE what to look at instead.

## Stage, terminal mode, and optional live screen

The framework is **terminal-first and zero-server by default**: every discovery, analysis, POC (`/fde-poc`), and evaluation (`/fde-eval`) step runs directly against the embedded `<client>/graph/` Relate database via MCP (`tools.mcp`) or read-only Python, and renders an offline zero-server HTML map (`view/index.html`).

- `uv run python tools/render.py <client> --stage` says where the work stands (`start` / `before-visit N` / `after-visit N` / `poc` / `questions`) and the next step. Run it at the start of a session (and `git pull --no-rebase` if the client folder has a remote).
- **Optional live visit screen (`tools/live/`):** launch `fde live` (`uv run python tools/live/server.py <client> --background --open`) only when the FDE explicitly asks for the live screen, is running a live recorded client visit, or wants the browser chat/transcript UI. Never force a browser server during headless terminal discovery, solo/self-FDE sessions, `/fde-poc`, or `/fde-eval`.
- **A tab is a view of the model, not a new fact.** A tab (`view/tabs/<name>.html`, committed) shows numbers only from the client model, each with its quote, source and basis (`stated` / `document` / `data` / `estimate`); what the model does not know is shown clearly as unknown. No invented numbers from the live transcript or the web.
- The live transcript and cards (`raw/live/`) are raw: they enter the model only through `after-visit.md`, with a real sanitized transcript.

## Rules that do not bend

- **No node and no number without a source and a quote.** If nobody said it and no document shows it, it does not go into the model. Your own estimates are allowed only with `"basis": "estimate"`, are shown as estimates, and can never be `confirmed`.
- **You propose, the FDE approves.** Everything you create starts as `review: proposed`. Only the FDE moves it to `approved` or `rejected`.
- **What people say is a lead, not a fact.** Statements get `basis: stated`. A number becomes `confirmed` only after verification against a document or data (`guidelines/verification.md`), never by your own second pass.
- **The FDE approves `review`, never `verdict`.** If the FDE wants a number marked confirmed without a check, keep it unverified, explain why in one sentence, write the disagreement in `log.md` and turn it into a request or a question.
- **Second-hand is marked.** Domain links carry `source_id`, `quote`, and `first_hand`. Keep `first_hand: false` for second-hand reports; responsibility does not count as known for POC readiness until that person confirms it.
- **One thing, one node.** Before adding a person, system or problem, query for existing identities and aliases. Wrong identity breaks every number built on it.
- **Unknown is its own value.** Write `null` or "unknown", never a guess and never zero.
- **People: first name and role only.** No surnames, emails, phone numbers, including source bodies and provenance. Recordings only with consent, noted on the graph source (`consent: true` for interviews).
- **Raw data stays out of git.** Exports, database copies and audio go to ignored `raw/` or the location in `CONTEXT.md`. Commit only sanitized evidence, aggregates and quotes.
- **Nothing goes to the client without the FDE.** No emails, no messages, no sharing of views.
- **Mind the FDE's limit.** Read only what the step needs. Heavy analysis goes to `requests/`, not to this session.

## Ontology and files

Types, relations and fields: `guidelines/ontology.md`. Companies, people, processes, systems and the like are `Entity` nodes with a `category`; the same `Entity` and `DataSource` nodes are shared with Steering Center (`tools.sc_sync`, MCP `get_sc_ontology`), so link problems to them instead of creating a second node. Authoring examples: `templates/nodes/README.md`. The only model store is `<client>/graph/`, a native Relate directory. Use `tools.ontology.graph.Graph` and enums from `tools.ontology.enums`; nodes have stable UUID `.id`, display `.name`, and `.properties`. Sources require full `body`, `kind`, `date`, `provenance`, and interview consent. Values use `HAS_VALUE`, not nested dictionaries; `baseline` and `unit_of_occurrence` stay on the problem. Never multiply frequency by cost yourself or store the product as `annual_loss`: code computes it (MCP `inspect` with `losses`). Read through short-lived `Graph(path, read_only=True)` contexts. No Markdown model loading, `--json` export, or legacy importer exists. `uv run python -m tools.export <client>` writes `<client>/graph.yaml`, a read-only YAML copy of all nodes (with source bodies) and relationships for Git review; nothing reads it back, so never edit it by hand. `examples/sample-client/` ("Example Windows", fictional) is a working example graph with its `graph.yaml`, not a template.

## Sales technique

When writing questions or reviewing how a conversation went, name the conversation technique you use (for example "commercial insight" from the Challenger method, or "a number instead of an adjective") in the question file. It helps an engineer ask like a good seller; it never replaces facts.

## relate

Use Python 3.13+ and the project environment: `uv sync`, then `uv run python …` from the framework root. From another directory use `uv run --project FRAMEWORK python …`, replacing `FRAMEWORK` with its absolute path.

- Open `<client>/graph/` with `Graph(path, read_only=True)` for inspection. Only a genuinely absent store may be represented by an empty in-memory graph; never hide a corrupt existing store.
- Use `Graph.query(statement, params)` for native Cypher rows, not a reconstructed snapshot. Pass values as `$parameters`, never interpolate them into statements.
- Prefer `add_node`, `link_node`, `add_value`, and `update_node` for writes: raw Cypher bypasses application validation.
- Close writers before Git operations. Commit the entire durable directory, including metadata and the `.relate.lock` role markers, but not the transient writer lease `.relate.writer`. Do not use `.rl` stores or selectively copy graph records.
- Checks: `uv run python -m unittest tests.test_graph tests.test_workflow`.

## Versioning

This repo follows the ToruAI versioning standard. A change adds a line under `## [Unreleased]` in `CHANGELOG.md` and does not touch the version number; the number is stamped on `main` at release. The number lives in `VERSION` (read by `pyproject.toml`) and must match `npm/package.json`; `tests/test_release.py` checks that. The running version: `offdesk --version`.
