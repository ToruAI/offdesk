# tools/live — the live screen

One local page for a client visit. User guide: the "Live screen" section of the framework README.

```bash
uv run python tools/live/server.py clients/<slug> [--port 8470] [--agent auto|claude|agy] [--open]
```

Uses project dependencies, including `relate-db`, `certifi`, and the official `mcp` SDK; install them with `uv sync`. Listens on `127.0.0.1`, first free port from 8470; the url and pid go to `clients/<slug>/raw/live/server.json`.

## Files

- `server.py` — HTTP server, Claude Code runner (chat and analysis), ElevenLabs token, file watcher.
- `static/index.html`, `app.css`, `app.js` — the page (no build step; style follows the Steering Center UI).
- `static/stt.js` — live transcription in the browser: AudioWorklet → 16 kHz PCM → ElevenLabs `scribe_v2_realtime` over WebSocket with a single-use token. Adapted from an earlier in-house review-capture prototype, without its gap bookkeeping.

- `hosted.py`, `hosted_auth.py` — `offdesk serve`: one process for many clients behind a sign-in ([guide](../../docs/self-hosting.md)). The gateway checks host, origin and session, cuts `/c/<folder>` from the path and hands the request to that client's own handler from `server.py`, so a new endpoint there is covered without extra work.
- `audio_chunks.py`, `static/audio-buffer.js` — recorded audio over a connection that can break: pieces wait in IndexedDB and are sent with their byte offset.
- `static/login.html`, `clients.html`, `pages.js`, `hosted.js`, `hosted.css`, `hosted-i18n.js` — the hosted pages. `hosted.js` adds the client prefix to `fetch` and `EventSource`; an iframe address needs `BASE` from `app.js`. A new static module must be listed in `statics` in `server.py`.

## What the server writes (all under the client folder)

| File | What | In git |
|---|---|---|
| `raw/<date>-<hhmm>.webm` (`.m4a` from older iPhones) | full audio of the recording (for the `transcribe` skill) | no |
| `raw/live/<date>-<hhmm>.audio.json` | type of the audio and, once all of it arrived, its length in bytes | no |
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

## Settings (environment)

- `ELEVENLABS_API_KEY` — or a line `ELEVENLABS_API_KEY=...` in `~/.claude/.env`. Read by the server only; never printed, logged or sent to the page.
- `FDE_LIVE_AGENT` — preferred CLI backend: `claude` or `agy` (default: `claude` if installed, else `agy`). Can also be passed via `--agent` or switched in the UI when both are installed.
- `FDE_LIVE_MODEL` — model for `claude` chat (default: the FDE's Claude Code default).
- `FDE_LIVE_AGY_MODEL` — model for `agy` chat/analysis (optional).
- `FDE_LIVE_ANALYSIS_MODEL` — model for `claude` live analysis (default `sonnet`).
