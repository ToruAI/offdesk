# tools/live — the live screen

One local page for a client visit. User guide: the "Live screen" section of the framework README.

```bash
uv run python tools/live/server.py clients/<slug> [--port 8470] [--agent auto|claude|agy] [--open]
```

Uses project dependencies, including `relate-db`, `certifi`, and the official `mcp` SDK; install them with `uv sync`. Listens on `127.0.0.1`, first free port from 8470; the url and pid go to `clients/<slug>/raw/live/server.json`.

## Files

- `server.py` — HTTP server, Claude Code runner (chat and analysis), ElevenLabs token, file watcher.
- `static/index.html`, `app.css`, `app.js` — the page (no build step; style follows the Steering Center UI).
- `static/analysis.js`, `analysis-i18n.js`, `analysis.css` — the analysis mode of the page (below).
- `static/stt.js` — live transcription in the browser: AudioWorklet → 16 kHz PCM → ElevenLabs `scribe_v2_realtime` over WebSocket with a single-use token. Adapted from an earlier in-house review-capture prototype, without its gap bookkeeping.

## What the server writes (all under the client folder)

| File | What | In git |
|---|---|---|
| `raw/<date>-<hhmm>.webm` | full audio of the recording (for the `transcribe` skill) | no |
| `raw/live/<date>-<hhmm>.jsonl` | consent line, then one line per transcribed span (`t0`, `t1` in ms from the start) | no |
| `raw/live/<date>-<hhmm>.md` | the same, readable | no |
| `raw/live/<date>-<hhmm>.analysis.json` | how far the transcript was analysed | no |
| `raw/live/<date>-cards.json` | question and note cards with their state | no |
| `raw/live/conversations.json` | named conversations (`conv-*`) with title and description | no |
| `raw/live/<date>-chat.jsonl`, `<date>-session.json` | main chat of the day and its CLI session id (`conv-*-chat.jsonl` for named conversations) | no |
| `raw/live/<date>-analysis.jsonl` | one line per analysis: tokens and cost | no |
| `view/index.html` | the map, re-rendered when durable `graph/` data changes | yes |
| `view/tabs/<name>.html` | tabs written by the agent | yes |

## Graph ownership

The canonical store is the native Relate directory `clients/<slug>/graph/`, not a `.rl` bundle. Chat reads and authors through the shared `offdesk` stdio MCP server; never edit storage files. Trusted FDE review uses the existing Python `Graph.update_node` API outside MCP. Only one process owns the writer. MCP writes close their connections before returning and are serialized within the process; conflicts with another writer fail visibly without blanket retries. Paginated MCP reads retain bounded, expiring read-only snapshots until their cursors finish. The screen opens short-lived read-only connections, including while a writer owns the directory. A missing store gives the start workflow without creating files; corrupt stores surface errors, not empty data.

Close writers before rendering, staging, or committing. If a call reports a writer conflict, release the other writer before retrying. Commit the complete durable directory: snapshots, metadata, and write-ahead log (WAL) together. WAL is data, not a disposable cache. Ignore process lease and lock files. Don't switch branches, replace the directory, or merge database files while a writer is open.

The watcher compares durable file metadata, excluding leases, locks, and access times. Read opens don't refresh the map. A failed renderer doesn't count an old HTML file as success; the watcher retries and publishes a map refresh only after success. Stage and analysis errors remain errors, not “no gaps.”

Chat receives an inline `--mcp-config` with `mcpServers.offdesk`: command `uv`, arguments `run --directory FRAMEWORK python -m tools.mcp CLIENT`. The framework and selected client paths are absolute. `--directory` resolves the package from the framework root without changing the chat working directory, so the MCP child can start from any directory. The allowed tools name exactly `mcp__offdesk__get_schema`, `mcp__offdesk__find_nodes`, `mcp__offdesk__get_context`, `mcp__offdesk__get_sources`, `mcp__offdesk__inspect`, `mcp__offdesk__add_node`, `mcp__offdesk__add_value`, `mcp__offdesk__link_node`, and `mcp__offdesk__update_node`; no wildcard MCP permission is granted. Analysis remains a separate tool-free call (`--tools ""` and `--strict-mcp-config` when supported), without the graph MCP configuration.

For manual stdio setup from any directory, tool parameters, pagination, and evidence rules, see [Agent graph access](../../README.md#agent-graph-access). Compact identity search defaults to 50 entries and caps at 100; follow its `next_offset`. Context and source pages fit a 64 KiB serialized response budget; follow `next_cursor`, and use `coverage.sources_cursor` for incomplete attached source text. Summaries never substitute for full source text. Sources, quotes, and UUID links preserve the evidence behind nodes, relationships, and values.

MCP rejects agent-supplied review, confirmation, and verification identity. Content edits to approved or rejected nodes return them to proposed; material value edits clear verification and return the value to unverified. FDE approval is separate from independent confirmation.

Chat still allows project Python commands (`uv run python` and `uv run --project FRAMEWORK python`, where the server supplies its absolute framework path), plus the listed transcription, registry, Git, and file tools. MCP is not a sandbox while these shell/file permissions remain available; do not bypass its review rules through Python or storage edits. There is no blanket Bash access, raw Cypher MCP tool, separate MCP HTTP service, or new UI. `render.py --json` isn't supported.

Run the local, network-free checks from the framework root:

```bash
uv run python -m unittest tests.test_live
```

## Endpoints

`GET /api/state`, `GET /api/conversations`, `GET /api/events` (server-sent events: chat, cards, conversations, agent, tabs, map, stage, transcript), `POST /api/conversations`, `/api/conversations/<id>`, `/api/agent`, `/api/chat`, `/api/chat/stop`, `/api/analyze`, `/api/cards/<id>`, `/api/stt-token`, `/api/recording/{start,audio,transcript,stop}`, `DELETE /api/tabs/<name>`. Writes need the `X-FDE-Token` header (a random value made at start and put into the page); every request must carry `Host: localhost:<port>` or `127.0.0.1:<port>`. The map and tabs are served with `Content-Security-Policy: sandbox allow-scripts` and shown in sandboxed iframes, so a tab cannot call the API.

## Analysis mode

The switch **Live / Analysis** is in the left bar (on a phone also at the top). Analysis covers the work after a conversation (`guidelines/after-visit.md`):

1. **What is waiting** and the list of conversations; **+ Add recording** uploads a file, recordings made in Live are there already.
2. **Transcript**: transcribe (paid, asks before a repeat), correct speakers and text, cut personal data, name the people, confirm the consent, save.
3. **Proposals**: run the agent, then decide on one proposal at a time: approve, correct or reject with a reason. Minor ones can go together.
4. **Debrief** and **Questions** for the next conversation.

The right panel has three tabs: **Conversation** with the quote marked, **Agent** and **Map**. Agent is the same chat as in Live, with the same threads; before each message the page tells the server what is open (`POST focus`), so "where is this from?" or "rename it" concern the open proposal. The agent corrects the proposal in the graph and the new version waits for a click. Map shows the open proposal with what it touches; **Open the whole map** shows it in the middle, and one click goes back to the same proposal. On a phone the tabs are full screens.

How it is built: `analysis.js` adds its parts to the page of `app.js` and moves the chat nodes between the modes. `app.js` exports a few functions for it and sends two events: `fde:show` (a view was chosen; can be cancelled) and `fde:stream` (a new `EventSource`). The map page reads `#around=<id>` (only this node and its neighbours; two ids: the ends of a link) and the message `{fde: 'focus', id}` from the page around it. All addresses start with `data-base` of `<html>`, so the page also works under a path prefix.

The API is under `/api/analysis/`. Code: `analysis_api.py` (routes; `server.py` only hands requests over), `transcripts.py`, `proposer.py`, `proposals.py`, `question_files.py`. Same checks as the other endpoints: `Host`, and `X-FDE-Token` for `POST`. An error is `{"error": "<English sentence>", "code": "<stable code>", ...}`; the page translates by `code`.

| Endpoint | What |
|---|---|
| `GET overview` | stage and `todo`: recordings, conversations without proposals, proposals by type, questions |
| `GET recordings` | recordings in `raw/` with `status`: `new`, `transcribing`, `interrupted`, `failed`, `draft`, `saved`, `no_audio` |
| `POST recordings/upload?name=` | body = audio file, at most 50 MB; never replaces a file |
| `POST recordings/<id>/transcribe` | `{speakers?, language?, confirm?}`; a repeated request needs `confirm: true` (409 `already_transcribed`) |
| `GET recordings/<id>` | draft: speakers, fragments, `flags` (emails, long numbers, surnames), `rev` |
| `POST recordings/<id>/edit` | `{rev, ops}`: `speaker`, `assign`, `text`, `cut`, `split`, `remove`, `restore`, `reset`, `date`; all or none |
| `POST recordings/<id>/save` | `{rev, consent: true, name?, confirm_flags?, questions_file?}`; creates the `interview` source |
| `GET recordings/<id>/audio` | the recording, with byte ranges |
| `GET sources/<uuid>` | a source with its text |
| `POST run`, `GET run?source=`, `POST run/stop` | agent run for `{source_id, confirm?}`: phase, counts of written proposals, steps, cost |
| `GET proposals?source=` | what waits: value, change (before and after), quotes with their place, links, `minor`, `rev` |
| `POST proposals/decide` | `{decisions: [{id, rev, decision, changes?, reason?}]}`, decision `approve`, `reject` or `reopen`; several at once only approvals of `minor` items |
| `POST proposals/reject-link` | `{id, reason}`: one link shown with a proposal, the node stays |
| `GET decisions` | last decisions |
| `POST focus` | `{scope, source_id?, proposal_id?, recording_id?}`: what is open; added once to the next chat message of this thread, forgotten after 30 s |
| `GET debrief/<uuid>` | debrief of a conversation with places of the quotes, its question files and the next list |
| `GET questions`, `GET questions/<file>`, `POST questions` | question lists; a new one from `{who, date?, goal?}` |
| `POST questions/<file>/edit` | `{rev, ops}`: `edit`, `add`, `remove`, `move`, `document`, `who`; other lines of the file stay as they were |
| `POST questions/<file>/date` | `{date}` or `{date: null}`: renames the file |

Events on `/api/events`: `analysis_changed` (`what`: `recordings` or `proposals`) and `analysis_run` (state of the run).

Rules kept by the code, not by the prompt:

- One paid transcription per recording, recognised by path and by content. The raw answer is written to disk first; an answer left by the `transcribe` skill next to the file is reused. Call recordings with two channels are separated by voice, not by channel (ElevenLabs bills each channel separately).
- No consent, no source. The source holds only what is left after removals and is fixed once something quotes it.
- The agent runs without built-in tools, with `tools.mcp --proposals`: it cannot set review or verification. Its links to reviewed nodes are stored with `review: proposed`. It needs `claude`; `agy` cannot be limited this way.
- Problems, numbers, people and responsibility are decided one at a time. A decision never changes basis or verdict; correcting a confirmed number makes it unverified again.

Files, all in `raw/analysis/` (not in git): `<recording>/response.json`, `draft.json`, `job.json`, `runs/<source>.json`, `decisions.jsonl`.

## Settings (environment)

- `FDE_SCRIBE_MODEL` — transcription model of the analysis mode (default `scribe_v3`).

- `ELEVENLABS_API_KEY` — or a line `ELEVENLABS_API_KEY=...` in `~/.claude/.env`. Read by the server only; never printed, logged or sent to the page.
- `FDE_LIVE_AGENT` — preferred CLI backend: `claude` or `agy` (default: `claude` if installed, else `agy`). Can also be passed via `--agent` or switched in the UI when both are installed.
- `FDE_LIVE_MODEL` — model for `claude` chat (default: the FDE's Claude Code default).
- `FDE_LIVE_AGY_MODEL` — model for `agy` chat/analysis (optional).
- `FDE_LIVE_ANALYSIS_MODEL` — model for `claude` live analysis (default `sonnet`).
