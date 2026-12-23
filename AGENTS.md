# offdesk: instructions for coding agents

## If you just cloned this repo, start here

**What it is.** offdesk is an open-source framework for forward deployed engineers (FDEs): engineers who go into a company, find where it really loses money and why, and build one fix. Each client engagement lives in one embedded [Relate](https://relatedb.ai/) graph (`<client>/graph/`) where every node and number is tied to a verbatim quote, and losses are computed in code. See `README.md` and the demo video at https://www.youtube.com/watch?v=hBcfSjxa1Dg.

**This checkout is the framework, not a client folder.** The sections below "Working inside a client folder" apply only when the current client folder has `fde.json` and someone is doing discovery. If the user is exploring the repo or wants the demo, stay in this section.

**The demo** is `examples/demo-en/`: the Southwest Airlines December 2022 meltdown, built from public-domain U.S. Senate hearing transcripts and checked against U.S. DOT BTS flight data (57 nodes, 211 relationships, 6 problems, 2 ready for a POC, 22 open gaps). Its notes: `examples/demo-en/README.md`.

**Run it (no API keys):**

```bash
uv sync                                                # first, before the MCP server can start
uv run offdesk render examples/demo-en --stage         # where the work stands, as JSON + one sentence
uv run offdesk render examples/demo-en --check         # the discovery gaps
uv run python -m unittest discover -s tests            # Python suite
uv run --with playwright==1.66.0 playwright install chromium --only-shell
uv run --with playwright==1.66.0 python -m unittest -v e2e.live  # browser tests
uv run offdesk demo ./offdesk-demo --no-open --background      # live screen; its URL and pid go to raw/live/server.json
```

The live server keeps running: start it with `--background` (or in a background shell), read its `url` and `pid` from `offdesk-demo/raw/live/server.json` (the server takes the next free port when 8470 is busy), check it with `curl -s <url>/api/state`, and stop it with that `pid`. Add `--open` only when the user has a browser. Without a clone: `uvx offdesk demo` (copies the demo to `./offdesk-demo`; `--no-open` on headless machines).

**Explore the graph.** `.mcp.json` connects the `offdesk` MCP server to `examples/demo-en` (tools appear as `mcp__offdesk__*`). Start with `get_context` for a connected overview, then `inspect` with `losses`, `gaps` or `poc`, and `get_sources` for full quotes. Without MCP, open the store read-only in Python: `Graph('examples/demo-en/graph', read_only=True)` from `tools.ontology.graph`, then `graph.query(cypher, params)`.

**Optional services.** Chat uses Claude Code or Antigravity. Meeting proposals and web checks require Claude Code. Transcription uses `ELEVENLABS_API_KEY`. Local graph exploration needs no account.

**Skills** (in `skills/`; pre-linked for Claude Code in `.claude/skills/`; other agents: `uv run offdesk install-skills --target codex|agy`): `/offdesk` (discovery: start, questions, after-visit, live), `/offdesk-poc` (pick the problem worth solving and build a POC from the graph), `/offdesk-eval` (audit a POC against the graph).

**Do not write to `examples/demo-en/graph/`** while exploring: it is the committed demo. Work on a copy (`uvx offdesk demo DIR --copy-only` or `cp -r examples/demo-en /tmp/demo`). Writes go through `Graph.add_node`, `add_value`, `link_node`, `update_node` or the MCP write tools, never by editing store files.

**Terms.** *Gap*: something the graph does not know yet; a `WIDEN` gap is a department nobody asked about. *Basis*: `stated` (someone said it), `estimate` (our own derivation), `document` or `data`. *Verdict*: `unverified`, `confirmed` (checked by someone other than the author, needs document or data), `artifact` (disproven). *POC readiness*: a problem with a valued range, an owner and data access. *Steering Center*: our deployment platform (not public yet) that shares `Entity` and `DataSource` nodes with offdesk; discovery-only nodes are marked `fde_only`.

---

# Working inside a client folder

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

The framework is **terminal-first and zero-server by default**: every discovery, analysis, POC (`/offdesk-poc`), and evaluation (`/offdesk-eval`) step runs directly against the embedded `<client>/graph/` Relate database via MCP (`tools.mcp`) or read-only Python, and renders an offline zero-server HTML map (`view/index.html`).

- `uv run python tools/render.py <client> --stage` says where the work stands (`start` / `before-visit N` / `after-visit N` / `poc` / `questions`) and the next step. Run it at the start of a session (and `git pull --no-rebase` if the client folder has a remote).
- **Optional live visit screen (`tools/live/`):** launch `/offdesk live` (`uv run python tools/live/server.py <client> --background --open`) only when the FDE explicitly asks for the live screen, is running a live recorded client visit, or wants the browser chat/transcript UI. Never force a browser server during headless terminal discovery, solo/self-FDE sessions, `/offdesk-poc`, or `/offdesk-eval`.
- **On a server:** `offdesk serve CLIENTS_DIR` is the same screen behind a sign-in, for a computer or a phone: `docs/self-hosting.md`. Only when the FDE asks for it.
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
- **Raw data stays out of git.** Exports, database copies and audio go to ignored `raw/` or the location in `CONTEXT.md`. Commit only sanitized evidence, aggregates and quotes. One exception, chosen by the FDE for a private client repository: with `"commit_transcripts": true` in `fde.json` the transcripts under `raw/` are committed and pushed as soon as a conversation ends (`tools/live/transcript_git.py`). If there is a transcript that is not in git yet and no live screen is running, commit it by path with `git add -f`. Audio, exports and chats stay out.
- **Nothing goes to the client without the FDE.** No emails, no messages, no sharing of views.
- **Mind the FDE's limit.** Read only what the step needs. Heavy analysis goes to `requests/`, not to this session.

## Ontology and files

Types, relations and fields: `guidelines/ontology.md`. Companies, people, processes, systems and the like are `Entity` nodes with a `category`; the same `Entity` and `DataSource` nodes are shared with Steering Center (`tools.sc_sync`, MCP `get_sc_ontology`), so link problems to them instead of creating a second node. Authoring examples: `templates/nodes/README.md`. The only model store is `<client>/graph/`, a native Relate directory. Use `tools.ontology.graph.Graph` and enums from `tools.ontology.enums`; nodes have stable UUID `.id`, display `.name`, and `.properties`. Sources require full `body`, `kind`, `date`, `provenance`, and interview consent. Values use `HAS_VALUE`, not nested dictionaries; `baseline` and `unit_of_occurrence` stay on the problem. Never multiply frequency by cost yourself or store the product as `annual_loss`: code computes it (MCP `inspect` with `losses`). Read through short-lived `Graph(path, read_only=True)` contexts. No Markdown model loading, `--json` export, or legacy importer exists. `uv run python -m tools.export <client>` writes `<client>/graph.yaml`, a read-only YAML copy of all nodes (with source bodies) and relationships for Git review; nothing reads it back, so never edit it by hand. `examples/demo-en/` is a working example graph with its `graph.yaml`, not a template.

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
