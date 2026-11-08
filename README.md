# FDE Framework 0.2

A working method for a forward deployed engineer (FDE) and their AI agent. The FDE enters a client company, collects knowledge in conversations and documents, and together with the agent builds a model of the company: departments, people, processes, systems, services and money flows. On that model the FDE diagnoses problems and values them in money. The result is a ranked list of problems — where, why, how much — from which the FDE builds a proof of concept that ToruAI can later implement.

The agent knows the structure, proposes what to add after every visit, and tells the FDE what to ask next. The FDE approves every change. Every number shows where it comes from and how sure we are.

## Install (once)

Each client has its own repository in a private repository on your team's git server (for example `acme`): a copy of this framework, not a fork, with the client folder in `clients/<slug>/`. Clone it and start Claude Code in its root; the skills in `.claude/skills/` load by themselves. You need Claude Code, Python 3.10+, `uv`, `ffmpeg` and Chrome (for registry financial statements), and `ELEVENLABS_API_KEY=...` in `~/.claude/.env` (mode 600) for transcription.

Commit and push after every session: the client repository is the source of truth that ToruAI processes. Framework updates: `git remote add framework <url of FDE/framework>` once, then `git pull framework main`.

Team members can also use their own team setup script.

## Use: three commands to your agent

- **"fde start"** — new client. The agent interviews you (who, registry number, website, why we are there), pulls the company registry and the website, creates the client folder and gives you the first questions for your visit.
- **"fde after-visit"** with a recording or your notes — the agent transcribes, proposes new nodes and problems with quotes, goes through them with you, refreshes the map and prepares the next questions.
- **"fde questions"** — the list of what is still unknown, turned into questions worth asking, ordered by money at stake.

Open `view/index.html` in the client folder to see the map, the problems and the gaps. `view/client.html` is the version for the client: only what you approved and what is confirmed.

## What is where

- `AGENTS.md` — instructions for the agent: the cycle and the rules.
- `guidelines/` — one page per step: start, first visit, questions, after the visit, evidence and value, verification of numbers, requests to the ThinkPad, POC, ontology.
- `templates/client/` — the empty client folder. `templates/nodes/` — one example file per node type.
- `examples/sample-client/` — a fictional company to look at first.
- `tools/render.py` — builds the map from the client folder. Python 3, no dependencies.
- `internal/` — ToruAI-only resources (sales knowledge, skills). Removed before any public release.
- `skills/fde/` — the skill your agent runs.

Client data never goes into this repository. Each client has its own repository.
