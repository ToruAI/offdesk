---
name: offdesk
description: offdesk discovery for forward deployed engineers (FDEs) at a client company — "/offdesk live" (check stage + launch the live screen for visits), "/offdesk start" (new client interview, registry lookup, website, first map and questions), "/offdesk after-visit" (recording or notes → transcript → graph proposals → review session → map), "/offdesk questions" (gap-driven visit questions), or working in any client folder with fde.json. Also use when someone asks what offdesk is or how to run its demo.
---

# offdesk

The framework root is returned by `offdesk path` (or `uvx offdesk path`), or two folders above this file when running from a checkout (`readlink -f` on this skill's directory, then `../..`). Read `<root>/AGENTS.md` first and follow it; it holds the cycle and the rules. Open a guideline only when its step comes.

Find the client folder: the current directory if it has `fde.json`; otherwise ask the FDE which client folder to use (any folder containing `fde.json`). No client yet? Try the bundled demo (`offdesk demo`, or `examples/demo-en/` in a checkout) or create one with `offdesk init <dir>`.

## Commands

- **/offdesk live** — launch the interactive live screen for client discovery and visits. Use Python 3.13+ and project dependencies (`uv sync` once). Run these commands from `<root>`:
  0. `uv run python tools/doctor.py` — setup check (`claude` or `agy` CLI, Python/uv, optional ElevenLabs key, ffmpeg, Chrome). If a line says `ERROR`, help fix it first; `WARN` lines can wait. Never print API keys.
  1. `uv run python tools/render.py <client> --stage` — one JSON line and one sentence: stage (`start`, `before-visit`, `after-visit`, `poc`, `questions`), visit number, next command. Share that summary with the FDE.
  2. `uv run python tools/live/server.py <client> --background --open` — starts the live screen detached (or reuses the running one), opens it in the browser and prints its link.
  3. Give the FDE the link (`http://localhost:<port>`) and note they can work on the page or stay in the terminal — both operate on the same Relate graph store.
  4. Continue with the step the stage names (`start` → `start.md`; `before-visit` → question file; `after-visit` → `after-visit.md`; `poc` → `poc.md`; `questions` → `questions.md`).
  Stop the screen: `kill <pid>` with the pid from `<client>/raw/live/server.json`.
- **/offdesk start** → `<root>/guidelines/start.md`. Copy `<root>/templates/client/` to the new client folder (remove `.gitkeep` files as folders fill). Author the native `<client>/graph/` store through `tools.ontology.graph.Graph`; see `<root>/templates/nodes/README.md`. `<root>/examples/demo-en/` ("Southwest Airlines — Dec 2022 Operations Case", built from public-domain U.S. Senate hearing transcripts + U.S. DOT BTS data) is a working example graph with its `graph.yaml` export, not a template.
- **/offdesk after-visit** → `<root>/guidelines/after-visit.md` (transcription: a `transcribe` skill, if installed).
- **/offdesk questions** → `<root>/guidelines/questions.md` (first visit: `<root>/guidelines/first-visit.md`).
- **/offdesk poc** → `<root>/guidelines/poc.md` (or run `/offdesk-poc` and `/offdesk-eval` directly from the terminal).
- **show the map** → the "Company map" tab on the live screen (or refresh static HTML with `uv run python tools/render.py <client>` → `view/index.html`; client version: `--mode client` → `view/client.html`).

When the user invokes discovery commands purely from the terminal without asking for the live visit UI (including **solo / self-FDE sessions** where the agent acts as the FDE helping the user map their own or a target company), stay completely headless in the console:
- Ask intake and discovery questions in **compact grouped batches of 3–4 short questions** (never drag out trivial intake 1-question-per-turn, and never assume an external "who invited us in?" consultant frame unless the user is onboarding a client).
- Record user answers, pasted notes, transcripts, or exports as graph-native `source` nodes (`kind: "fde_note"`, `"interview"`, or `"data"`), propose nodes/values/links via MCP or `Graph`, and review proposals inline.
- Show ranked problems (`inspect(section="losses")`) and open gaps (`inspect(section="gaps")`) right in the terminal; generate the static offline HTML map (`offdesk render <client>` or `uv run python tools/render.py <client>` → `view/index.html`) whenever the user wants a visual map with zero server.

The graph is authoritative: sources hold full sanitized `body`, `kind`, ISO `date`, `provenance`, and interview `consent`. Create value components with `Graph.add_value`, not nested value blocks. Use UUIDs for citations and uppercase relations with source/quote evidence. People appear by first name and role only. All nodes start proposed; FDE approval is not verification. Read with short-lived read-only connections and parameterized `Graph.query`; there is no `--json` export or Markdown model loader.

## Auto-closing open questions

Whenever new information arrives — from a live transcript, a dictated/typed answer from the question carousel, or a regular chat message from the FDE — check whether it answers any open question in `<client>/questions/*.md` or closes a Relate graph gap:
1. Record the new fact as a graph-native `source` (`review: proposed`) and propose the matching node/value/link update via `Graph` / MCP.
2. Mark the matching question in `<client>/questions/*.md` with `- status: answered — <short summary>` so it drops off the open queue.
3. On the live screen, also emit a `fde-answered` fenced JSON block (`[{"question": "...", "evidence": "..."}]`) so the live question carousel checks it off automatically and advances to the next open question.

Always end a session with: close the writer, render, write the `log.md` entry, commit the whole durable `graph/` directory including metadata but excluding transient leases (and push if the client folder has a remote), and three sentences to the FDE: what changed, what the map shows now, what to ask next.

## Keep it light

The FDE may be on a small subscription. Do not read whole knowledge folders (grep them), do not re-read transcripts you already processed, and send data analysis to `requests/` instead of doing it here.
