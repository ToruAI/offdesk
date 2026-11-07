# After the visit

Input: a recording and/or the FDE's notes.

1. **Transcript**: use the `transcribe` skill on the recording (Polish by default, speakers separated). Save as `evidence/interviews/<date>-<role>.md` with the source front block (kind interview, date, speakers as first name + role, consent). Keep the audio in `raw/` (not committed).
2. **FDE notes**: save as `evidence/notes/<date>-fde.md` (kind fde_note, reliability analyst). Ask the FDE for two minutes of impressions if there are none: what surprised them, what they do not believe, what they would ask next. Notes give leads and questions; they never confirm a number.
3. **Proposals**: read the transcript and notes. For each new or changed thing, create or update a node with `review: proposed` and a quote. Numbers go into problem value blocks with `basis: stated`. Contradictions: keep both quotes and add a question. Things said about the future ("from January we will have a WMS") are not current systems: put them in the free text.
4. **Session with the FDE**: go through the proposals one by one, short: "I propose X because <quote>. Approve, change or reject?" Apply their answers (`approved` / edits / `rejected` with a one-line reason in the free text). This is how the FDE learns the company; do not skip it and do not approve on their behalf.
5. **Questions**: mark last visit's questions answered / partly / not asked; write the next list (questions.md).
6. **Requests**: if a number needs data the FDE does not want to analyse on their machine, write a request (requests.md).
7. **Refresh**: render the work view, write the `log.md` entry (what came in, added / changed / rejected and why, did the ranking change, next questions), commit and push.
