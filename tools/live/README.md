# tools/live — the live screen

One local page for a client visit. User guide: the "Live screen" section of the framework README.

```bash
uv run python tools/live/server.py clients/<slug> [--port 8470] [--open]
```

Uses project dependencies, including `relate-db`, `certifi`, and the official `mcp` SDK; install them with `uv sync`. Listens on `127.0.0.1`, first free port from 8470; the url and pid go to `clients/<slug>/raw/live/server.json`.

## Files

- `server.py` — HTTP server, Claude Code runner (chat and analysis), ElevenLabs token, file watcher.
- `static/index.html`, `app.css`, `app.js` — the page (no build step; style follows the Steering Center UI).
- `static/stt.js` — live transcription in the browser: AudioWorklet → 16 kHz PCM → ElevenLabs `scribe_v2_realtime` over WebSocket with a single-use token. Adapted from an earlier in-house review-capture prototype, without its gap bookkeeping.

## What the server writes (all under the client folder)

| File | What | In git |
|---|---|---|
| `raw/<date>-<hhmm>.webm` | full audio of the recording (for the `transcribe` skill) | no |
| `raw/live/<date>-<hhmm>.jsonl` | consent line, then one line per transcribed span (`t0`, `t1` in ms from the start) | no |
| `raw/live/<date>-<hhmm>.md` | the same, readable | no |
| `raw/live/<date>-<hhmm>.analysis.json` | how far the transcript was analysed | no |
| `raw/live/<date>-cards.json` | question and note cards with their state | no |
| `raw/live/<date>-chat.jsonl`, `<date>-session.json` | chat of the day and its Claude session id | no |
| `raw/live/<date>-analysis.jsonl` | one line per analysis: tokens and cost | no |
| `view/index.html` | the map, re-rendered when durable `graph/` data changes | yes |
| `view/tabs/<name>.html` | tabs written by the agent | yes |

## Graph ownership

The canonical store is the native Relate directory `clients/<slug>/graph/`, not a `.rl` bundle. Chat reads and authors through the shared `fde` stdio MCP server; never edit storage files. Trusted FDE review uses the existing Python `Graph.update_node` API outside MCP. Only one process owns the writer. Each MCP call opens and closes its connection; calls are serialized within that process, and conflicts with another writer fail visibly without blanket retries. The screen opens short-lived read-only connections, including while a writer owns the directory. A missing store gives the start workflow without creating files; corrupt stores surface errors, not empty data.

Close writers before rendering, staging, or committing. If a call reports a writer conflict, release the other writer before retrying. Commit the complete durable directory: snapshots, metadata, and write-ahead log (WAL) together. WAL is data, not a disposable cache. Ignore process lease and lock files. Don't switch branches, replace the directory, or merge database files while a writer is open.

The watcher compares durable file metadata, excluding leases, locks, and access times. Read opens don't refresh the map. A failed renderer doesn't count an old HTML file as success; the watcher retries and publishes a map refresh only after success. Stage and analysis errors remain errors, not “no gaps.”

Chat receives an inline `--mcp-config` with `mcpServers.fde`: command `uv`, arguments `--project FRAMEWORK python FRAMEWORK/tools/mcp_server.py CLIENT`. The framework, script, and selected client paths are absolute, so the child does not depend on the chat working directory. The allowed tools name exactly `mcp__fde__get_schema`, `mcp__fde__find_nodes`, `mcp__fde__get_node`, `mcp__fde__get_source`, `mcp__fde__inspect`, `mcp__fde__add_node`, `mcp__fde__add_value`, `mcp__fde__link_node`, and `mcp__fde__update_node`; no wildcard MCP permission is granted. Analysis remains a separate tool-free call (`--tools ""` and `--strict-mcp-config` when supported), without the graph MCP configuration.

For manual stdio setup from any directory, tool parameters, pagination, and evidence rules, see [Agent graph access](../../README.md#agent-graph-access). Search/detail pages default to 50 entries and cap at 100; source body slices default to 4000 characters and cap at 16000. Follow `next_offset`; summaries never substitute for full source text. Sources, quotes, and UUID links preserve the evidence behind nodes, relationships, and values.

MCP rejects agent-supplied review, confirmation, and verification identity. Content edits to approved or rejected nodes return them to proposed; material value edits clear verification and return the value to unverified. FDE approval is separate from independent confirmation.

Chat still allows project Python commands (`uv run python` and `uv run --project FRAMEWORK python`, where the server supplies its absolute framework path), plus the listed transcription, registry, Git, and file tools. MCP is not a sandbox while these shell/file permissions remain available; do not bypass its review rules through Python or storage edits. There is no blanket Bash access, raw Cypher MCP tool, separate MCP HTTP service, or new UI. `render.py --json` isn't supported.

Run the local, network-free checks from the framework root:

```bash
uv run python -m unittest tools.test_live
```

## Endpoints

`GET /api/state`, `GET /api/events` (server-sent events: chat, cards, tabs, map, stage, transcript), `POST /api/chat`, `/api/chat/stop`, `/api/analyze`, `/api/cards/<id>`, `/api/stt-token`, `/api/recording/{start,audio,transcript,stop}`, `DELETE /api/tabs/<name>`. Writes need the `X-FDE-Token` header (a random value made at start and put into the page); every request must carry `Host: localhost:<port>` or `127.0.0.1:<port>`. The map and tabs are served with `Content-Security-Policy: sandbox allow-scripts` and shown in sandboxed iframes, so a tab cannot call the API.

## Settings (environment)

- `ELEVENLABS_API_KEY` — or a line `ELEVENLABS_API_KEY=...` in `~/.claude/.env`. Read by the server only; never printed, logged or sent to the page.
- `FDE_LIVE_MODEL` — model for the chat (default: the FDE's Claude Code default).
- `FDE_LIVE_ANALYSIS_MODEL` — model for the live analysis (default `sonnet`).
