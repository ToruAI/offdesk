# tools/live — the live screen

One local page for a client visit. User guide: the "Live screen" section of the framework README.

```bash
uv run python tools/live/server.py clients/<slug> [--port 8470] [--agent auto|claude|agy] [--open]
```

Uses project dependencies, including `relate-db`, `certifi`, and the official `mcp` SDK; install them with `uv sync`. Listens on `127.0.0.1`, first free port from 8470; the url and pid go to `clients/<slug>/raw/live/server.json`.

## Files

- `server.py` — HTTP server, Claude Code runner (chat and analysis), ElevenLabs token, file watcher.
- `copilot.py` — what the screen suggests during a call: goal, current questions, web checks in the background. Prompts and limits are constants at the top.
- `static/copilot.js`, `copilot.css` — the goal bar, earlier questions and facts.
- `static/index.html`, `app.css`, `app.js` — the page (no build step; style follows the Steering Center UI).
- `static/analysis.js`, `analysis-i18n.js`, `analysis.css` — the analysis of a meeting (below).
- `library.py`, `static/ux-library.js`, `ux-library.css` — client sources (below).
- `static/ux-shell.js`, `ux-shell.css`, `ux-i18n.js`, `ux-theme.js` — the bar over the middle column, the right panel, the theme. Every `static/ux-*` file is served without listing it.
- `static/stt.js` — live transcription in the browser: AudioWorklet → 16 kHz PCM → ElevenLabs `scribe_v2_realtime` over WebSocket with a single-use token. Adapted from an earlier in-house review-capture prototype, without its gap bookkeeping.

- `hosted.py`, `hosted_auth.py` — `offdesk serve`: one process for many clients behind a sign-in ([guide](../../docs/self-hosting.md)). The gateway checks host, origin and session, cuts `/c/<folder>` from the path and hands the request to that client's own handler from `server.py`, so a new endpoint there is covered without extra work.
- `audio_chunks.py`, `static/audio-buffer.js` — recorded audio over a connection that can break: pieces wait in IndexedDB and are sent with their byte offset.
- `static/storage.js` — everything the browser remembers. `store` and `tabStore` are kept under the identifier of the client (`raw/live/client-id` and the folder, hashed); `screen` is common to all clients and holds only how the screen looks.
- `static/login.html`, `clients.html`, `pages.js`, `hosted.js`, `hosted.css`, `hosted-i18n.js` — the hosted pages. `hosted.js` adds the client prefix to `fetch` and `EventSource`; an iframe address needs `BASE` from `app.js`. A new static module must be listed in `statics` in `server.py` (except `ux-*`).

## What the server writes (all under the client folder)

| File | What | In git |
|---|---|---|
| `raw/<date>-<hhmm>.webm` (`.m4a` from older iPhones) | full audio of the recording (for the `transcribe` skill) | no |
| `raw/live/<date>-<hhmm>.audio.json` | type of the audio and, once all of it arrived, its length in bytes | no |
| `raw/live/<date>-<hhmm>.jsonl` | consent line with its time and the thread the recording was started from, then one line per transcribed span (`t0`, `t1` in ms from the start) | no |
| `raw/live/<date>-<hhmm>.md` | the same, readable | no |
| `raw/live/<date>-<hhmm>.analysis.json` | how far the transcript was analysed and the running summary of the call | no |
| `raw/live/screen.json` | up to which recording the live transcript is put away from the screen | no |
| `raw/library/` | `items.json` and `files/`: files, notes and links added on the screen; `threads.json`: sources of each thread, favourites | no |
| `raw/live/goal.json` | goal of the conversation, who changed it last, the previous one for undo | no |
| `raw/live/<date>-research.json` | checked terms: status, fact, source, confidence, cost, and the words that raised them | no |
| `raw/live/<date>-research.jsonl` | one line per background call (goal, spot, check, judge): cost and time | no |
| `raw/live/<date>-cards.json` | question and note cards with their state | no |
| `raw/live/conversations.json` | named conversations (`conv-*`) with title and description | no |
| `raw/live/<date>-chat.jsonl`, `<date>-session.json` | main chat of the day and its CLI session id (`conv-*-chat.jsonl` for named conversations) | no |
| `raw/live/<date>-analysis.jsonl` | one line per analysis: tokens and cost | no |
| `view/index.html` | the map, re-rendered when durable `graph/` data changes or the code of the map does (`workspace.map_is_old` compares the fingerprint written in the page) | yes |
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

## Consent before recording

"Record" opens a question: did the other person agree to be recorded? Only "yes" opens the microphone, calls `/api/recording/start` and writes the consent line with the time. After "cancel", Esc or a failed microphone there is no recording and no consent line. The server refuses to start without `consent: true` and refuses audio for a recording without that line.

## Questions and web checks during a call

**Questions.** An analysis returns zero, one or two new questions and says which current ones still hold. The code, not the prompt, enforces the rest: at most two `open` questions, each with a quote found in the part of the call that is new since the last analysis (and, with two tracks, in the other person's lines), none similar to earlier or answered ones; a question leaves the screen after two more analyses at the latest. Questions that leave get the state `earlier`. Once the FDE sets a goal (by hand or in the chat), the stage, the visit plan and the graph gaps no longer go into the analysis. A repetition is a question with the same answer as an earlier one; a new matter that comes up in the same area is a new thread and may bring a question, also near the end of the call. Remarks about how the FDE runs the conversation are possible only when the goal asks for them.

On the page (`renderLiveQuestions` in `app.js`): while recording, only the most important of them and one fact are open; the rest is folded. A quote leads to its line of the transcript (`saidAt`, the same rule as `is_quote`: one run of words inside one line). Without a recording everything is folded to one line with a number.

**Web checks** start off for new clients. Existing saved settings are respected. Turn them on only if short search phrases from the conversation may go to the search provider. The switch does not disable AI processing or transcription. Three processes limit what reaches the search engine:

1. *spot* (no tools, cheap model) reads the goal and the new fragment about every 45 seconds of conversation. It returns up to two names and, for each, what the goal needs to know about it, picked from a fixed list (`ASKS`: who owns it, who decides, how big it is, what happened lately and so on). Tools, common products and other things that only need a definition are skipped;
2. *check* (web tools only, an empty working folder, no MCP servers, no user instructions, no other API keys in its environment) gets the phrase, its kind and the points picked from that list, nothing else. A description of what a thing is does not count as an answer;
3. *judge* (no tools, the model of the check) reads the goal, the summary of the call and the fact and decides whether it goes above the chat. The same news twice does not.

**One step further.** A check may name the company or person behind the thing it found, for example the group that owns it. When the judge lets the first fact through, the code starts one more check with that name (`follow`), never a third. The second check gets only what the first one found on the web, and its name passes the same filter. A name already known from another fact is not checked again.

`Copilot.clean_term` drops phrases that repeat six words of the transcript or four of the goal, name the client, call somebody a client, hold an e-mail or a phone number, give a person without a surname, or contain a word known only from the goal or the FDE's chat and never said aloud. With two audio tracks only the other person's words start an automatic check, not the FDE's. It is a filter for form, not for meaning: the choice of the phrase itself is the model's. A phrase the FDE asks for ("check X") may name the client. A fact counts only when its address appeared in the search results or was opened by that process; a page known only from search results is at most "fairly certain".

**On a server** (`offdesk serve`) the check has `WebSearch` only. `WebFetch` runs on the machine itself and the CLI has no way to keep it, its redirects and DNS answers away from private addresses, so it is not given at all. A page is then never opened and no fact is more than "fairly certain".

Limits: 3 checks at once, 6 waiting, 90 seconds and 0.25 USD each, no repeated phrases, and no automatic checks after 2 USD a day (`FDE_LIVE_RESEARCH_BUDGET`). The switch on the screen kills running checks and also takes web tools away from the chat. Checks need `claude` with `--safe-mode`, `--strict-mcp-config` and `--tools`; without them they stay off.

**The cost on the screen** is today's (local date) sum of `total_cost_usd` reported by the CLI, in USD at list prices: question analysis (`<date>-analysis.jsonl`) plus goal, spot, check and judge (`<date>-research.jsonl`). Chat is not in it: each chat reply shows its own cost. A killed process reports no cost: the screen adds "+", and the daily limit counts it as 0.25 USD (a check) or 0.02 USD (other calls).

## Endpoints

`GET /api/state`, `GET /api/conversations`, `GET /api/events` (server-sent events: chat, cards, conversations, agent, tabs, map, stage, transcript), `POST /api/conversations`, `/api/conversations/<id>`, `/api/agent`, `/api/chat`, `/api/chat/stop`, `/api/analyze`, `/api/cards/<id>`, `/api/goal`, `/api/research`, `/api/research/<id>`, `/api/stt-token`, `/api/recording/{start,audio,transcript,stop}`, `/api/transcript/clear`, `DELETE /api/tabs/<name>`. Writes need the `X-FDE-Token` header (a random value made at start and put into the page); every request must carry `Host: localhost:<port>` or `127.0.0.1:<port>`. The map and tabs are served with `Content-Security-Policy: sandbox allow-scripts` and shown in sandboxed iframes, so a tab cannot call the API.

`POST /api/chat` carries one whole message: `{text, scope, msg_id, sources, context}`. `sources` is the list of references attached to the thread when the FDE pressed send; `context` is `{scope, source_id?, recording_id?, proposal_id?}`, what was open beside the chat. All of it is checked before anything is written: a source or a proposal that is gone, or a context of another thread, is refused with 409 (`source_gone`, `context_gone`, `context_scope`) and the page puts the text back into the draft of its own thread. The same `msg_id` sent twice starts one answer. `POST /api/questions/answer` takes the same fields.

`POST /api/recording/start` takes `{consent, who, scope}`. `scope` is the thread open when "Record" was pressed; an unknown one is refused (409 `thread_gone`), a missing one means the main thread. `POST /api/transcript/clear` only puts the live transcript away from the screen (`{undo: true}` brings it back); it never deletes a file.

## Client sources

Every material of the client in one list, and which thread uses which. The model and the place of everything on the page: [docs/threads-and-sources.md](../../docs/threads-and-sources.md). Code: `library.py`.

A reference names a material for good: `rec:<stamp>` a recording with its transcript, also after it becomes a source; `source:<uuid>` a source of the map; `item:<id>` something added on the screen; `file:<path>` a file of the client folder. The list shows meetings, map sources, added things and whatever is attached or a favourite. Other files of the folder are counted in `folder` and read only on request; hidden files, browser profiles and working directories never appear.

| Endpoint | What |
|---|---|
| `GET /api/library/list` | `{rev, items, folder, favourites, threads}` |
| `GET /api/library/folder` | files of the client folder nobody used yet, by subfolder |
| `GET /api/library/item?ref=` | preview: beginning of the text, or that it is an image or a PDF |
| `GET /api/library/file?ref=` | the file itself; only images and PDF open in the browser, HTML and SVG never run |
| `POST /api/library/files?name=&scope=` | body = the file, at most 50 MB; audio goes to `raw/` as a recording |
| `POST /api/library/notes`, `links` | `{title, text}` or `{title, url}`, `scope?`; the server never opens the address |
| `POST /api/library/attach`, `favourite` | `{scope, ref, on}`, `{ref, on}` |
| `POST /api/library/remove`, `restore` | only things added on the screen that the map does not quote; undo for a day |

The agent gets the text of attached materials in the message (12,000 characters each, 36,000 together; longer ones with the path or the id to read the rest), marked as material, not instructions. A material given once in a session is only named in the next messages. Event `library` on `/api/events`: something changed.

## Analysis of a meeting

It opens from a meeting in the left bar, in the sources of a thread or in the library, and from the notice after a recording. **Back to the thread** returns to the thread and the place in the chat it was opened from. It covers the work after a conversation (`guidelines/after-visit.md`):

1. **What is waiting** and the list of conversations; **+ Add recording** uploads a file, recordings made on the screen are there already.
2. **Transcript**: transcribe (paid, asks before a repeat), correct speakers and text, cut personal data, name the people, confirm the consent, save.
3. **Proposals**: run the agent, then decide on one proposal at a time: approve, correct or reject with a reason. Minor ones can go together.
4. **Debrief** and **Questions** for the next conversation.

The right panel has three tabs: **Conversation** with the quote marked, **Agent** and **Map**. Agent is the same chat, with the same threads; a message says what is open, so "where is this from?" or "rename it" concern the open proposal. The agent corrects the proposal in the graph and the new version waits for a click. Map shows the open proposal with what it touches; **Open the whole map** shows it in the middle, and one click goes back to the same proposal. On a phone the tabs are full screens.

How it is built: `analysis.js` adds its parts to the page of `app.js` and moves the chat nodes into its panel and back. `app.js` exports a few functions for it and sends two events: `fde:show` (a view was chosen; can be cancelled) and `fde:stream` (a new `EventSource`); `fde:leave` closes the analysis. The map page reads `#around=<id>` (only this node and its neighbours; two ids: the ends of a link) and the message `{fde: 'focus', id}` from the page around it; `#theme=` and `{fde: 'theme', theme}` set light or dark. All addresses start with `data-base` of `<html>`, so the page also works under a path prefix.

The API is under `/api/analysis/`. Code: `analysis_api.py` (routes; `server.py` only hands requests over), `transcripts.py`, `proposer.py`, `proposals.py`, `question_files.py`. Same checks as the other endpoints: `Host`, and `X-FDE-Token` for `POST`. An error is `{"error": "<English sentence>", "code": "<stable code>", ...}`; the page translates by `code`.

| Endpoint | What |
|---|---|
| `GET overview` | stage and `todo`: recordings, conversations without proposals, proposals by type, questions |
| `GET recordings` | recordings in `raw/` with `status`: `new`, `transcribing`, `interrupted`, `failed`, `draft`, `saved`, `no_audio`; `audio_complete: false` while the browser still has a part of the audio |
| `POST recordings/upload?name=` | body = audio file, at most 50 MB; never replaces a file |
| `POST recordings/<id>/transcribe` | `{speakers?, language?, confirm?}`; a repeated request needs `confirm: true` (409 `already_transcribed`), and so does one whose audio is still arriving (409 `audio_incomplete`) |
| `GET recordings/<id>` | draft: speakers, fragments, `flags` (emails, long numbers, surnames), `rev` |
| `POST recordings/<id>/edit` | `{rev, ops}`: `speaker`, `assign`, `text`, `cut`, `split`, `remove`, `restore`, `reset`, `date`; all or none |
| `POST recordings/<id>/save` | `{rev, consent: true, name?, confirm_flags?, questions_file?}`; creates the `interview` source |
| `GET recordings/<id>/audio` | the recording, with byte ranges |
| `GET sources/<uuid>` | a source with its text |
| `POST run`, `GET run?source=`, `POST run/stop` | agent run for `{source_id, confirm?}`: phase, counts of written proposals, steps, cost |
| `GET proposals?source=` | what waits: value, change (before and after), quotes with their place, links, `minor`, `rev` |
| `POST proposals/decide` | `{decisions: [{id, rev, decision, changes?, reason?}]}`, decision `approve`, `reject` or `reopen`; several at once only approvals of `minor` items |
| `POST proposals/reject-link` | `{id, reason}`, or `{ids, reason}` for the same link said in several places: one link shown with a proposal, the node stays |
| `GET decisions` | last decisions |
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

Files, all in `raw/analysis/` (not in git, except `response*.json` when `commit_transcripts` is on): `<recording>/response.json`, `draft.json`, `job.json`, `runs/<source>.json`, `decisions.jsonl`. A decision is written there with the state before it, in the same step as the change in the graph, and `proposals/undo` brings that state back.

## Transcripts in git

With `"commit_transcripts": true` in `fde.json`, `transcript_git.py` keeps these files in the client's repository: `raw/live/<stamp>.md` and `.jsonl`, `raw/*-TRANSKRYPCJA*.txt` and `raw/analysis/<recording>/response*.json` (the paid transcription). It runs when the screen starts, when a recording ends and every minute until everything is on the remote, so older talks and late lines are picked up too.

- Saved means the same content is on the remote branch. Until then the screen shows a red notice with the reason from git.
- Files are added by exact path; your staged and unsaved work is left alone. No pull, merge or force. When the remote is ahead, the transcripts go on top of the remote branch and your next `git pull` joins the two. When it is not, the current branch is pushed, with your own unpushed commits on it.
- A recording removed on the screen is removed from the branch as well; git history keeps it.
- Audio, chats and other working files are never added. On a shared server (`offdesk serve`) this is off.

## Settings (environment)

- `FDE_SCRIBE_MODEL` — transcription model of the analysis (default `scribe_v3`).
- `ELEVENLABS_API_KEY` — or a line `ELEVENLABS_API_KEY=...` in `~/.claude/.env`. Read by the server only; never printed, logged or sent to the page.
- `FDE_LIVE_AGENT` — preferred CLI backend: `claude` or `agy` (default: `claude` if installed, else `agy`). Can also be passed via `--agent` or switched in the UI when both are installed.
- Models: the chat model is picked by the message box, the others on the **Models** page (default: Claude Code's recommended model for every task). The lists come from the tools: Claude Code's answer to the SDK `initialize` request and `agy models`, asked once the page opens and on "Refresh". To pin one task, set its variable: `FDE_LIVE_MODEL` (chat and meeting proposals), `FDE_LIVE_ANALYSIS_MODEL` (live questions and the goal), `FDE_LIVE_SPOT_MODEL` (what to check), `FDE_LIVE_RESEARCH_MODEL` (web checks). A variable wins over the screen.
- `FDE_LIVE_AGY_MODEL` — `agy` model id that wins over the one picked on the screen. Spotting and web checks always run on Claude Code.
- `FDE_LIVE_RESEARCH_BUDGET` — daily USD limit of automatic checks (default `2`).

In `offdesk serve` the variables hold for the whole server; what is changed on the screen (the agent, the web switch, the goal), the daily cost and the limit are separate for each client.
