---
name: fde
description: Forward deployed engineer work at a client company — start a new client (interview, company registry, website, first map and questions), process a visit (recording or notes → transcript → proposals → session → map), or prepare questions for the next visit. Use when the FDE says "fde start", "nowy klient", "zaczynamy u klienta", "fde after-visit", "po wizycie", "mam nagranie ze spotkania", "fde questions", "o co mam zapytać", "pokaż mapę firmy", or works in a client folder with fde.json.
---

# FDE

The framework root is two folders above this file (resolve the symlink: `readlink -f` on this skill's directory, then `../..`). Read `<root>/AGENTS.md` first and follow it; it holds the cycle and the rules. Open a guideline only when its step comes.

Find the client folder: the current directory if it has `fde.json`; otherwise ask the FDE which client, and look in `<root>/clients/`, where `<root>` is `root` in `~/.config/toru/config.json` (default `~/ToruAI`).

## Commands

- **fde start** → `<root>/guidelines/start.md`. Copy `<root>/templates/client/` to the new client folder (remove `.gitkeep` files as folders fill). Look at `<root>/examples/sample-client/` if unsure how a filled folder looks.
- **fde after-visit** → `<root>/guidelines/after-visit.md` (transcription: the `transcribe` skill).
- **fde questions** → `<root>/guidelines/questions.md` (first visit: `<root>/guidelines/first-visit.md`).
- **fde poc** → `<root>/guidelines/poc.md`.
- **show the map** → `python3 <root>/tools/render.py <client>` and open `<client>/view/index.html`. Client version: `--mode client` → `view/client.html`.

Always end a session with: render, `log.md` entry, commit (and push if the client folder has a remote), and three sentences to the FDE: what changed, what the map shows now, what to ask next.

## Keep it light

The FDE may be on a small subscription. Do not read whole knowledge folders (grep them), do not re-read transcripts you already processed, and send data analysis to `requests/` instead of doing it here.
