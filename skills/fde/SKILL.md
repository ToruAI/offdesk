---
name: fde
description: Forward deployed engineer work at a client company — "zaczynamy" (where the work stands + the live screen for visits), start a new client (interview, company registry, website, first map and questions), process a visit (recording or notes → transcript → proposals → session → map), or prepare questions for the next visit. Use when the FDE says "zaczynamy", "fde live", "ekran na żywo", "fde start", "nowy klient", "zaczynamy u klienta", "fde after-visit", "po wizycie", "mam nagranie ze spotkania", "fde questions", "o co mam zapytać", "pokaż mapę firmy", or works in a client folder with fde.json.
---

# FDE

The framework root is two folders above this file (resolve the symlink: `readlink -f` on this skill's directory, then `../..`). Read `<root>/AGENTS.md` first and follow it; it holds the cycle and the rules. Open a guideline only when its step comes.

Find the client folder: the current directory if it has `fde.json`; otherwise ask the FDE which client, and look in `<root>/clients/`, where `<root>` is `root` in `~/.config/toru/config.json` (default `~/ToruAI`).

## Commands

- **zaczynamy** / **fde live** — and the start of every session, whatever the first message is (AGENTS.md). Use Python 3.13+ and project dependencies (`uv sync` once). Run these commands from `<root>`:
  0. `uv run python tools/doctor.py` — setup check (Claude Code logged in and recent, ElevenLabs key accepted over HTTPS, uv, ffmpeg, Chrome, access to the client repo). If a line says BŁĄD, help the FDE fix it first, step by step, then run it again; UWAGA lines can wait. Never print the key.
  1. `uv run python tools/render.py <client> --stage` — one JSON line and one sentence: stage (`start`, `before-visit`, `after-visit`, `poc`, `questions`), visit number, next command. Tell the FDE the sentence.
  2. `uv run python tools/live/server.py <client> --background --open` — starts the live screen detached (or finds the one already running), opens it in the browser and prints its link.
  3. Give the FDE the link (`http://localhost:<port>`, open it in Chrome) and say: they can talk to the agent on the page or keep going here in the terminal; both work on the same client folder, so nothing gets out of sync. On the page: tick the consent box before recording; live analysis runs every 3 minutes while recording.
  4. Continue with the step the stage names (start → the interview from start.md, one question at a time; before-visit → the question file; after-visit → after-visit.md; poc → poc.md; questions → questions.md).
  Stop the screen: `kill <pid>` with the pid from `<client>/raw/live/server.json`.
- **fde start** → `<root>/guidelines/start.md`. Copy `<root>/templates/client/` to the new client folder (remove `.gitkeep` files as folders fill). Author the native `<client>/graph/` store through `tools.ontology.graph.Graph`; see `<root>/templates/nodes/README.md`. `<root>/examples/sample-client/` ("Example Windows", fictional) is a working example graph with its `graph.yaml` export, not a template.
- **fde after-visit** → `<root>/guidelines/after-visit.md` (transcription: the `transcribe` skill).
- **fde questions** → `<root>/guidelines/questions.md` (first visit: `<root>/guidelines/first-visit.md`).
- **fde poc** → `<root>/guidelines/poc.md`.
- **show the map** → the "Mapa firmy" tab on the live screen (start it as in **zaczynamy** if it is not running). From `<root>`, `uv run python tools/render.py <client>` refreshes the map; open `view/index.html` directly only if the screen cannot start. Client version: `--mode client` → `view/client.html`.

The graph is authoritative: sources hold full sanitized `body`, `kind`, ISO `date`, `provenance`, and interview `consent`. Create value components with `Graph.add_value`, not nested value blocks. Use UUIDs for citations and uppercase relations with source/quote evidence. People appear by first name and role only. All nodes start proposed; FDE approval is not verification. Read with short-lived read-only connections and parameterized `Graph.query`; there is no `--json` export or Markdown model loader.

## Auto-closing open questions

Whenever new information arrives — from a live transcript, a dictated/typed answer from the question carousel, or a regular chat message from the FDE — check whether it answers any open question in `<client>/questions/*.md` or closes a Relate graph gap:
1. Record the new fact as a graph-native `source` (`review: proposed`) and propose the matching node/value/link update via `Graph` / MCP.
2. Mark the matching question in `<client>/questions/*.md` with `- status: answered — <short summary>` so it drops off the open queue.
3. On the live screen, also emit a `fde-answered` fenced JSON block (`[{"question": "...", "evidence": "..."}]`) so the live question carousel checks it off automatically and advances to the next open question.

Always end a session with: close the writer, render, write the `log.md` entry, commit the whole durable `graph/` directory including metadata but excluding transient leases (and push if the client folder has a remote), and three sentences to the FDE: what changed, what the map shows now, what to ask next.

## Keep it light

The FDE may be on a small subscription. Do not read whole knowledge folders (grep them), do not re-read transcripts you already processed, and send data analysis to `requests/` instead of doing it here.
