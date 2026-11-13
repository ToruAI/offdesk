# FDE Framework 0.2

A working method for a forward deployed engineer (FDE) and their AI agent. The FDE enters a client company, collects knowledge in conversations and documents, and together with the agent builds a model of the company: departments, people, processes, systems, services and money flows. On that model the FDE diagnoses problems and values them in money. The result is a ranked list of problems — where, why, how much — from which the FDE builds a proof of concept that ToruAI can later implement.

The agent knows the structure, proposes what to add after every visit, and tells the FDE what to ask next. The FDE approves every change. Every number shows where it comes from and how sure we are.

## Install (once)

Each client has its own repository in a private repository on your team's git server (for example `acme`): a copy of this framework, not a fork, with the client folder in `clients/<slug>/`. Clone it and start Claude Code in its root; the skills in `.claude/skills/` load by themselves. You need Claude Code, Python 3.12+, `uv`, `ffmpeg` and Google Chrome (registry financial statements run through `uv run --with playwright`, nothing else to install), and `ELEVENLABS_API_KEY=...` in `~/.claude/.env` (mode 600) for transcription. Claude Code must be logged in in the terminal (`claude`, sign in with the Claude account; the desktop app login does not count). `uv run --script tools/doctor.py` checks all of this and says how to fix what is missing; the agent runs it at the start of every session and the live screen shows its findings.

Commit and push after every session: the client repository is the source of truth that ToruAI processes. Framework updates: `git remote add framework <url of FDE/framework>` once, then `git pull --no-rebase framework main`.

Team members can also use their own team setup script.

## Use: three commands to your agent

- **"fde start"** — new client. The agent interviews you (who, registry number, website, why we are there), pulls the company registry and the website, creates the client folder and gives you the first questions for your visit.
- **"fde after-visit"** with a recording or your notes — the agent transcribes, proposes new nodes and problems with quotes, goes through them with you, refreshes the map and prepares the next questions.
- **"fde questions"** — the list of what is still unknown, turned into questions worth asking, ordered by money at stake.

Open `view/index.html` in the client folder to see the map, the problems and the gaps. `view/client.html` is the version for the client: only what you approved and what is confirmed.

## Live screen

Say **"zaczynamy"** to Claude Code in the client repository. The agent runs `render.py --stage` (where the work stands: `start`, `before-visit` with the visit number, `after-visit`, `poc` or `questions`, and the next step), starts the live screen in the background and gives you a link, `http://localhost:<port>`. Open it in Chrome. You can talk to the agent on the page or keep going in the terminal: both work on the same client folder.

Without the agent: `uv run --script tools/live/server.py clients/<slug>` (add `--open` to open the browser, `--background` to start it detached and get the link back; a running screen is reused). Nothing to install besides `uv`; the server uses only the Python standard library and listens on `127.0.0.1` only.

On the page:

- **Chat with the agent** — your own Claude Code, headless, one session per day, started in the repository root so `.claude/CLAUDE.md` and the skills load. At stage `start` the chat opens with the interview from `guidelines/start.md`, one question at a time. Questions the agent wants you to ask the client appear as cards with **Zadane / Później / Pomiń**.
- **Live transcript** (right; a tab on the phone) — tick "rozmówcy zgodzili się na nagranie" (saved with the time), then **nagrywaj**. Text appears as people speak (ElevenLabs Scribe realtime) until **stop**. The full audio is saved too, so after the visit the `transcribe` skill makes the real transcript with speakers.
- **Live analysis** — every 3 minutes while recording (switch and interval in the top bar) and on **Analizuj teraz**: the new part of the transcript, the stage and the open questions go to a small separate Claude call, which returns at most three cards: questions to ask now (with why and the framework rule: number without a source, a brushed-off topic, a missing step of the order path, widening, a document) and notes. No suggested answers (guidelines/questions.md).
- **Mapa firmy** — `view/index.html`, re-rendered whenever `model/` or `evidence/` change.
- **Agent tabs** — ask "pokaż …" in the chat; the agent writes `view/tabs/<name>.html` and it opens as a tab. Numbers only from the model, each with its quote, source and basis. Tabs are committed; × hides a tab on this computer, "Usuń plik" deletes the file.

What is saved where (all in the client folder): audio `raw/<date>-<hhmm>.webm`; live transcript `raw/live/<date>-<hhmm>.jsonl` and `.md` (first line: consent); cards, chat and session of the day in `raw/live/`. `raw/` is in the client's `.gitignore`: audio, the raw transcript and the chat never reach git. `view/index.html` and `view/tabs/` are committed with the session. Details: `tools/live/README.md`.

**Permissions of the chat agent.** It runs `claude -p` with `--permission-mode acceptEdits` (file edits inside the repository are accepted) and `--permission-prompts none` (anything not allowed is refused, nothing hangs waiting for a click). Allowed without asking: Read, Glob, Grep, Edit, Write, WebFetch, and in the shell only `python3 tools/render.py …`, the `transcribe` and `krs` skill scripts, `curl -s` to the two public registry APIs (wl-api.mf.gov.pl, api-krs.ms.gov.pl), `git status/diff/log/add/commit`, plain `git push`, `ls`, `date`. Force push, `rm -rf` and `git reset --hard` are denied. `--dangerously-skip-permissions` is never used. If the agent needs more, it says so and you do it in the terminal. Your own Claude Code settings still apply on top. Requires a recent Claude Code (2.1 or later); older versions without `--permission-prompts` work, but a refused tool is then just refused.

**Cost** (measured on this framework's test, Claude Code 2.1.319, November 2026):

- Live analysis: a separate one-shot call (`--tools ""`, `--safe-mode`, `--no-session-persistence`, `--effort low`, Sonnet, structured output), not the chat session, so its context does not grow during the visit. It gets only the transcript added since the last analysis plus a short excerpt of the rules. One call: about 3–6 thousand input tokens, under 1 000 output tokens, $0.015–0.03 by API prices; it is skipped when nothing new was said. A one-hour visit with analysis every 3 minutes: at most 20 calls, about $0.30–0.60.
- Chat: a normal Claude Code turn on your subscription. Opening the day's session costs most (it reads AGENTS.md and the guidelines); the first "zaczynamy" turn measured $0.50, a "pokaż ścieżkę zamówienia" tab in a fresh session $0.80 and 2 minutes (it reads the model once with `render.py --json`; before that hint it read file by file: $1.85, 5 minutes); later turns grow with the day's session (three question cards after two earlier tasks: $1.05). Set `FDE_LIVE_MODEL=sonnet` to make the chat cheaper.
- Transcription: ElevenLabs realtime, billed by audio minutes on your key.

**Security.** The ElevenLabs key is read by the server from `ELEVENLABS_API_KEY` or `~/.claude/.env` and never printed, logged or sent to the page; the browser gets a single-use token for each connection. The server answers only on `127.0.0.1` with a matching `Host` header, every write needs a random token made at start, and the map and tabs run in sandboxed frames.

## What is where

- `AGENTS.md` — instructions for the agent: the cycle and the rules.
- `guidelines/` — one page per step: start, first visit, questions, after the visit, evidence and value, verification of numbers, requests to the ThinkPad, POC, ontology.
- `templates/client/` — the empty client folder. `templates/nodes/` — one example file per node type.
- `examples/sample-client/` — a fictional company to look at first.
- `tools/model.py` — the company model as pure domain rules: node types and relations, validation, gaps, POC readiness and the work stage. No file access, no storage, no dependency on the renderer or live server.
- `tools/workspace.py` — reads the client folder for the model: Markdown records in `model/` and `evidence/`, request files, recordings and question files, change detection.
- `tools/graph.py` — the Relate graph storage API. Not yet used for client data.
- `tools/render.py` — CLI and HTML presentation over the model and workspace modules. Python 3, no dependencies.
- `internal/` — ToruAI-only resources (sales knowledge, skills). Removed before any public release.
- `skills/fde/` — the skill your agent runs.

Client data never goes into this repository. Each client has its own repository.

## Model, workspace and graph

`tools/model.py` holds the domain and never touches files. The renderer and live server use these contracts:

- `TYPES` and `RELATIONS` are string enums (lowercase values, e.g. `company`, `part_of`, `sourced_from`); `RELATION_ENDPOINTS` maps each domain link to its allowed source and target types. Import them from `model`, not from `graph`.
- `validate(nodes, requests=())` returns `(errors, warnings, edges)`, where each edge is `(from_id, relation, to_id)`. `requests` lists the existing request files (`requests/…`, with or without `.md`) that may be cited as sources; quotes are checked against the source record's `_body`.
- `gaps(nodes, edges)` and `poc_readiness(nodes, edges)` inspect the graph without rendering it.
- `stage(nodes, edges, recordings=(), questions=(), load_errors=(), lang='pl')` returns the work stage, pending artifacts and next action. Recordings and questions are sorted `(ISO date, client-relative path)` pairs; the stage itself decides which recordings already have an interview and which question files already had a visit.

`tools/workspace.py` is the storage adapter. Client data still lives in Markdown files with a JSON front block; nothing has been migrated.

- `load(client)` returns `(nodes_by_id, load_errors)`. Records are plain dictionaries with stable client-relative IDs (`model/problems/returns`), their metadata and full `_body` text; loading never changes approval or verification.
- `request_refs(client)` and `visit_files(client)` list the request files, recordings (audio in `raw/`, live transcripts in `raw/live/`) and question files for `validate` and `stage`. `stage(client, lang)` composes load, validate and `model.stage`.
- `exists(client)`, `revision(client)` and `last_modified(client)` hide storage availability and change detection from callers. The revision is an opaque comparison token; modification time is seconds since the epoch.

`tools/graph.py` is the graph store for a later migration of client data; the renderer and live server still read the Markdown workspace. Its API:

- `Graph(database=':memory:', read_only=False)` is a context manager. It opens an existing Relate store or creates one in Relate's native format; it does not import the legacy JSON-frontmatter client files. Each mutation commits independently; exiting the context closes the connection, not a multi-operation transaction.
- `load()` returns `(nodes_by_id, errors)`, like the workspace. `add_node(name, type, meta, source=..., quote=...)`, `link_node(source_id, target_id, relation, quote=...)` and `update_node(node_id, changes)` return the node as a plain dictionary; `find_nodes(name=None, type=None, relation=None, related_to=None)` returns a list of them, where `related_to` is the target's name. Sources, link ends and updated nodes are addressed by their application ID, an opaque string. Records hold `id`, `type`, `name`, `_body`, `sources`, `links` and, for problems, `value`.
- New nodes get a UUID as their ID. The ID stays the same when you rename a node, change its type or reopen the store; it is neither Relate's `elementId` nor a file path.
- `sources` and `links` are rebuilt from graph edges. Inside the store, relations are uppercase edge types (`RELATIONS.PART_OF` is stored as `PART_OF`), and the nested `value` is flattened: amounts and basis become `value_<key>_<field>`, scalar fields become `value_baseline` and similar, and each evidence list is kept as JSON so request and query entries and per-entry verdicts survive.
- The graph keeps the model's rules: a model node needs a source and a quote, and starts as `proposed`.

Import `TYPES` and `RELATIONS` from `model`; `graph` has no CLI.

For an in-memory graph, use the same domain rules after closing the connection:

```python
from tools.graph import Graph
from tools.model import TYPES, validate

with Graph() as graph:
    source = graph.add_node(
        'visit-1',
        TYPES.SOURCE,
        {'title': 'Interview', '_body': 'We use a shared spreadsheet.'},
    )

    graph.add_node(
        'schedule',
        TYPES.SYSTEM,
        {'title': 'Scheduling spreadsheet'},
        source=source['id'],
        quote='We use a shared spreadsheet.',
    )

    nodes, load_errors = graph.load()

errors, warnings, edges = validate(nodes)
assert not load_errors and not errors
```

Run the focused checks from the framework root:

```bash
uv run python -m unittest tools.test_graph
uv run python tools/test_model_rules.py
uv run python tools/test_model.py
```

The graph checks use real temporary Relate stores. The pure rule checks need only ordinary Python records. The application contract drives `render.py` over temporary Markdown folders and covers evidence, references, value verification, work/client visibility, stage precedence and model-change detection.
