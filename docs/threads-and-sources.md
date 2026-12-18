# Threads, meetings and client sources

How the live screen is arranged, and where each part lives in the files and the API. Endpoints in detail: [tools/live/README.md](../tools/live/README.md).

## The model

| Thing | What it is | Files | API |
|---|---|---|---|
| **Thread** | one conversation with the agent, with its own agent session and its own attached sources | `raw/live/conversations.json`; `conv-<id>-chat.jsonl` and `-session.json` (the main thread: `<date>-chat.jsonl`, `<date>-session.json`); attached sources in `raw/library/threads.json` | `/api/conversations`, `/api/chat`, `POST /api/library/attach` |
| **Meeting** | a recording and its transcript; it can belong to many threads | `raw/<stamp>.webm`, `raw/live/<stamp>.jsonl` (the first line: consent and the thread it was started from), `raw/analysis/<recording>/`; after saving, a `source` node of kind `interview` | `/api/recording/*`, `/api/analysis/recordings` |
| **Client sources** | every material of the client in one list: sources of the map, meetings, files, notes, links | computed from the graph, `raw/` and `evidence/`; only what was added on the screen is stored, in `raw/library/` | `/api/library/*` |

Three rules follow from it.

- A recording started in a thread belongs to that thread when it ends, whichever thread is open by then. If the thread was deleted, the meeting stays in the client sources.
- The agent gets the sources attached at the moment of sending, with the text, the thread and whatever was open beside the chat, in one request.
- Adding a file, a note or a link puts nothing on the map. A conversation becomes evidence only through transcription, consent and the check for personal data, as before.

What can be taken away: a source of the map and a recording can only be detached from a thread. Something added on the screen can be deleted (press and hold, undo for a day) unless the map quotes it.

## Where everything is now

| Before | Now |
|---|---|
| Live / Analysis switch | gone. The live view appears when a recording starts; the analysis opens from a meeting and goes back to the same place in the thread |
| Tabs made by the agent | left bar, under Client sources |
| ⌘K | the same shortcut; it also finds meetings, sources and "What is waiting". In the library it goes to the library's search |
| Answer window | the same, from the questions over the chat |
| Goal of the conversation, web checks switch | the line at the top of a thread |
| Questions from a call | while recording: one question with its quote, and the most important fact, over the thread and the map; the second one waits first under "Earlier". Without a recording: one line with their number, opens in place |
| Visit plan and gaps | the same line ("To ask"); during a recording the folded list under the question |
| Earlier, Checked | the folded lists under the question and the fact, during and after a recording |
| Proposals from documents, and those without a source | "What is waiting", and "To decide" at the document in the library; the meetings list holds only meetings |
| What is waiting | left bar, with the number of things to decide |
| Adding a recording | left bar, under Meetings; also a file dropped into "Add a source" |
| Transcript correction, proposals, debrief | steps of an open meeting |
| Questions for the next conversation | left bar, under Meetings; also the last step of a meeting |
| Settings | left bar, at the bottom; three are new and belong to the browser: theme, showing the transcript when a recording starts, size of its text |
| Language | left bar, at the bottom |
| Consent before recording | the same window after "Record"; it also says what will be recorded |
| Choice of sound | next to "Record" |
| "Analyse" during a call | over the transcript, in the right panel |
| Clearing the transcript | over the transcript. It only puts the transcript away from the screen and can be undone; no file is touched |
| Sign-in and the list of clients | unchanged (`offdesk serve`) |
