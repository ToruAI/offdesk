---
name: fde
description: Forward deployed engineer work at a client company — "zaczynamy" (where the work stands + the live screen for visits), start a new client (interview, company registry, website, first map and questions), process a visit (recording or notes → transcript → proposals → session → map), or prepare questions for the next visit. Use when the FDE says "zaczynamy", "fde live", "ekran na żywo", "fde start", "nowy klient", "zaczynamy u klienta", "fde after-visit", "po wizycie", "mam nagranie ze spotkania", "fde questions", "o co mam zapytać", "pokaż mapę firmy", or works in a client folder with fde.json.
---

# FDE

The framework root is two folders above this file (resolve the symlink: `readlink -f` on this skill's directory, then `../..`). Read `<root>/AGENTS.md` first and follow it; it holds the cycle and the rules. Open a guideline only when its step comes.

Find the client folder: the current directory if it has `fde.json`; otherwise ask the FDE which client, and look in `<root>/clients/`, where `<root>` is `root` in `~/.config/toru/config.json` (default `~/ToruAI`).

## Commands

- **zaczynamy** / **fde live** — and the start of every session, whatever the first message is (AGENTS.md). Run both commands from `<root>` exactly as written, so the FDE can allow them once:
  0. `uv run --script tools/doctor.py` — setup check (Claude Code logged in and recent, ElevenLabs key accepted over HTTPS, uv, ffmpeg, Chrome, access to the client repo). If a line says BŁĄD, help the FDE fix it first, step by step, then run it again; UWAGA lines can wait. Never print the key.
  1. `python3 tools/render.py <client> --stage` — one JSON line and one sentence: stage (`start`, `before-visit`, `after-visit`, `poc`, `questions`), visit number, next command. Tell the FDE the sentence.
  2. `uv run --script tools/live/server.py <client> --background --open` — starts the live screen detached (or finds the one already running), opens it in the browser and prints its link.
  3. Give the FDE the link (`http://localhost:<port>`, open it in Chrome) and say: they can talk to the agent on the page or keep going here in the terminal; both work on the same client folder, so nothing gets out of sync. On the page: tick the consent box before recording; live analysis runs every 3 minutes while recording.
  4. Continue with the step the stage names (start → the interview from start.md, one question at a time; before-visit → the question file; after-visit → after-visit.md; poc → poc.md; questions → questions.md).
  Stop the screen: `kill <pid>` with the pid from `<client>/raw/live/server.json`.
- **fde start** → `<root>/guidelines/start.md`. Copy `<root>/templates/client/` to the new client folder (remove `.gitkeep` files as folders fill). Look at `<root>/examples/sample-client/` if unsure how a filled folder looks.
- **fde after-visit** → `<root>/guidelines/after-visit.md` (transcription: the `transcribe` skill).
- **fde questions** → `<root>/guidelines/questions.md` (first visit: `<root>/guidelines/first-visit.md`).
- **fde poc** → `<root>/guidelines/poc.md`.
- **show the map** → the "Mapa firmy" tab on the live screen (start it as in **zaczynamy** if it is not running). `python3 <root>/tools/render.py <client>` refreshes the map; open `view/index.html` directly only if the screen cannot start. Client version: `--mode client` → `view/client.html`.

Always end a session with: render, `log.md` entry, commit (and push if the client folder has a remote), and three sentences to the FDE: what changed, what the map shows now, what to ask next.

## Keep it light

The FDE may be on a small subscription. Do not read whole knowledge folders (grep them), do not re-read transcripts you already processed, and send data analysis to `requests/` instead of doing it here.
