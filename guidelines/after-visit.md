# After the visit

Input: a recording and/or the FDE's notes. If there is no client folder yet (no `fde.json`), do the short version of start.md first: interview the FDE, create the folder, registry check; then continue here.

1. **Transcript**: use the `transcribe` skill on the recording (Polish by default, speakers separated). Save as `evidence/interviews/<date>-<role>.md` with the source front block (kind interview, date, speakers as first name + role, consent). Keep the audio in `raw/` (not committed). Check speaker labels against the content (who introduced themselves, who answered about what); fix them before quoting.
2. **FDE notes**: save as `evidence/notes/<date>-fde.md` (kind fde_note, reliability analyst). Ask the FDE for two minutes of impressions if there are none: what surprised them, what they do not believe, what they would ask next. Notes give leads and questions; they never confirm a number.
3. **Proposals**: read the transcript and notes. For each new or changed thing, create or update a node with `review: proposed` and a quote. Numbers go into problem value blocks with `basis: stated`.
   - **Identity first.** Before creating a node, look for an existing one: the same person under a nickname or role ("kierownik", "Marek"), the same system under two names ("Subiekt", "program do faktur"), the same problem described twice. Merge into one node and keep both quotes. If unsure, ask the FDE in the session.
   - **Contradictions**: two people give different numbers → do not average and do not merge into one range. Keep both as separate quotes in the evidence, use the wider range with `verdict: unverified`, and add a question to resolve it (who counts it, which document).
   - **Future is not present**: "from January we will have a WMS" is not a current system; put it in the free text.
   - **Process path**: steps of the order path become processes with `journey_step` (first-visit.md).
4. **Session with the FDE**: go through the proposals one by one, short: "I propose X because <quote>. Approve, change or reject?" Apply their answers (`approved` / edits / `rejected` with a one-line reason in the free text). This is how the FDE learns the company; do not skip it and do not approve on their behalf.
5. **How the conversation went** (short, from the transcript; skip if there is only a note): three observations for the FDE, each with a quote — one thing that worked, two to improve. Look for: a suggested answer ("to pewnie z 20%?"), an adjective left without a number, a case not asked for, a pitch during diagnosis, a good follow-up worth repeating. Name the technique from `internal/knowledge/` that would fit. Save in the FDE note under "Debrief". Kind and specific; the goal is a better next visit, not a grade.
6. **Questions**: mark last visit's questions answered / partly / not asked; write the next list (questions.md: deepen and widen).
7. **Requests**: if a number needs data the FDE does not want to analyse on their machine, write a request (requests.md).
8. **Refresh**: render the work view, write the `log.md` entry (what came in, added / changed / rejected and why, did the ranking change, next questions), commit and push.
