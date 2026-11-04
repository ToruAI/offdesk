# Questions, conversation, correction and trial
Implementation: mixed

Material → company model → gaps and questions → conversation → model correction → diagnosis → trial → acceptance. Access and evidence are described in `material-and-evidence.md`, the metric contract in `metrics.md`. A technical quality indicator is neither a diagnosis of benefit nor consent to spend money.

## Diagnosis, sales and the shared gate
Implementation: manual

| Layer | Question | Record | What it does not replace |
|---|---|---|---|
| Diagnosis | What is happening, why and with what effect? | Claim, evidence, limitation, gap and question | Consent to act |
| Sales | Who will decide whether it is worth paying, and how? | A person's declaration, role, reason to act now and decision process | Evidence of the problem or benefit |
| Trial execution | What may be done and how will we accept the result? | Scoped consent, acceptance owner, measurable criteria and stop condition | Confirmation of the hypothesis before the trial |

Do not add an aggregate “ready” status. An open diagnosis can coexist with consent to limited reconnaissance, and a confirmed problem does not authorize deployment. Acceptance criteria are investigated and agreed, not derived from the budget. An unknown budget does not block permitted local reading.

Manual mapping of all `questions.json` ids; the layer split is not an engine filter:
- Diagnosis: F-01, F-02, M-01, P-01, P-02, P-03, P-04, P-08, P-09, R-01.
- Sales: P-05, P-07, P-10. P-07 collects value inputs; P-10 asks separately about annual loss and possible gain. P-08 supplies the counterfactual needed for that valuation.
- Shared trial gate: P-06, R-02, J-01. R-02 combines consent, constraints and rollback; it is not exclusively sales-related.

## Question generation
Implementation: code

The engine reads a single `questions.json` list: 16 rules, comprising 15 missing-field rules and M-01. Schema paths are read under `knowledge` or at card level (including F-02 for `business_goal`). P-01 asks who is affected and what the problem takes away. P-07 checks `value.frequency`, `value.scale` and `value.cost_per_occurrence`; P-10 separately checks `value.annual_value_lost` and `value.annual_value_gain` and asks for annual ranges in PLN. Each estimate records a range, sources and confidence. P-08 checks `value.baseline`; P-09 checks `symptom`.

Rules use `id`, `type` and `purpose`, plus either `missing_any` with `question` or `question_field`. A missing value is null, whitespace-only text, an empty list/dict or a dict whose values are recursively all empty; zero and false are present. Optional `when_present` is a list of field paths: all must be nonempty by that same test before either kind of rule applies. P-02 uses `when_present: ["value.annual_value_lost"]` so it does not ask to verify an absent estimate. Optional `satisfied_when` maps paths in `missing_any` to allowed values; a populated but unacceptable value stays in `missing`. P-02 still requires `value.annual_value_lost.confidence=data`, not merely a populated estimate. M-01 emits the metric's nonempty `knowledge.next_question` text. A human chooses M-01's content; code does not derive it from the contract or source. The result has `question_field=next_question` and `missing=[]`, because this is an explicitly recorded gap, not an empty field.

It does not check the state of the manual answer record. Filling a field may clear a question but does not confirm a fact. After an answer, manually correct or clear `next_question` only after assessing the remaining gap. Do not create a fictional problem to trigger a question about a definition. The company goal remains a question even after the business model and scope are filled in.

## Separate question sets
Implementation: design

Separate diagnosis/sales/trial sets, compilation into a common list or explicit set selection are alternatives, not an implemented interface split or existing directories. Stable rule ids are preserved.

## Recording questions and answers
Implementation: manual

The `../templates/question-answer.json` template has implementation status: design. A record in sources is outside the graph. It adds neither a card type nor a sixth folder. The engine neither loads nor validates it.

Fields: `id`, `card_id`, `lane` (diagnoza/sprzedaz/proba), `missing_fact`, `question`, `expected_source`, `status` (otwarte/odpowiedz-zapisana/sprawdzone/nie-dotyczy), `answer_source_id`, `affected_claim_ids`, `next_action`. Also: `answer_mode` (odczyt-dokumentu/wypowiedz/symulacja), `answer_selector`, `answer_summary`, `coverage` (brak/czesciowa/pelna), `remaining_gap`, `model_change` (before/after/unchanged_fields), `review` (verdict/scope/report_path). Paths are relative to the record's directory; ids refer to the client model. Empty fields are not default evidence values.

1. Record the question before reading. Name the answer's provenance: a statement, document or simulation. These are not levels of truth.
2. Name the covered part of the question. For a partial answer, retain `status=odpowiedz-zapisana`, `coverage=czesciowa` and a specific `remaining_gap`. Reading alone does not close a question.
3. Checking an answer is not completeness. `review.verdict=potwierdzone` can mean a faithful document reading while consent remains unestablished. `sprawdzone` requires full coverage and scope review, not just syntax. `nie-dotyczy` requires justification in `remaining_gap`.
4. In `model_change`, record added/corrected claims and deliberately unchanged fields. Mockup acceptance, definition acceptance, consent to implementation and deployment acceptance are different events. Do not transfer consent without a source for the same action. Lack of evidence of consent is not refusal.
5. Follow `affected_claim_ids`, the source and dependent cards. Apply the correction procedure below and give the change to a fresh reviewer. Run check/build; manually check coverage and make sure consent has not been falsely inferred. The record describes rather than executes the change.

`affected_claim_ids` may indicate rereading without a change; `model_change` must record this explicitly. A proposed result without a tolerance and checking procedure is not a ready acceptance criterion. Keep answer records outside this repository.

## Conversation index
Implementation: manual

`../templates/conversation.md` is a manual view of the record; `ROZMOWA.md` sits beside CARD.md. Keep it in the external client directory. At the top: one question, the answer read, the gap and the next step. In the details: primary record, status, coverage, source and review scope. This is a manual selection, not the engine's full question set. `build` does not synchronize the index. Refresh it after changing the record and check links relative to the index file. HTML `details` sections require an HTML-capable reader; in another reader this is a document, not a tested interface.

A data source and recipient do not imply an assigned implementer. Separate the system owner from the person authorized to consent. Mentioning a name does not assign a role. A historically unassigned proposal does not establish today's work status.

## Correction after a new source
Implementation: manual

Goal: absence of a guarantee does not become evidence of an error, and one correct path does not prove system completeness.

1. Preserve the question, id and previous claim version. Separate observation, hypothesis and unknowns.
2. Record the answer as a source with scope and provenance. A statement is a declaration, not a measurement. Code proves local implementation. Mark synthetic material at input, in every card and view.
3. Check the call, entry conditions, relevant returns, helpers and conflicts. The absence of a table constraint does not say what a particular path writes. A correct path does not prove the correctness of old data or other writers.
4. A narrowing finding need not refute the old one: keep separate claims and explain their scopes. Changing the content of the same claim preserves its id and a record of the previous version, and requires verification. History and dependency propagation are manual.
5. Update the diagnosis and proposals. A bug hypothesis does not become an implementation merely because a project exists. Consent, scope and acceptance owner are separate gaps.
6. Separate mechanical from business acceptance. A question disappearing after a field is filled confirms the question rule, not the answer, consent or financial effect.
7. In a synthetic copy, record input → model → questions → answer → correction → diagnosis → proposal → mechanical acceptance. Business acceptance remains open. Simulated answers do not enter the actual model.

Trial layout outside the repository: `../fde-work/simulations/<scenario>/PRZEBIEG.md`, `before/`, `after/` (separate sets of five folders), `result.json` (the result of the executed test). This is a private workshop, not additional company card types. Regression tests generate invented scenarios in temporary directories; they neither use client data nor execute client code.

## Material from conversation alone
Implementation: manual

An external document, recording or database is not a prerequisite for entry. Before the conversation, an organizational `sources/start.md` without company claims is enough. After the conversation, create a `sources/rozmowa-<date>.md` card. Its body can contain a short note without personal data: date, interlocutor's role, question, answer, scope and what was not confirmed. `local_ref.path` points to this file relative to the model root, and `local_ref.selector` to the note's heading. This is a note locator, not evidence that a recording exists. Do not use a future meeting date as the date of a conversation that has taken place.

Company/process/service cards refer to this source card; the claim has `kind=wypowiedź` and an explicit “declaration, not measurement” limitation. The note itself can be checked for faithful recording, not for the truth of a business outcome. No measurement is not zero. An initial trial may simply be agreed reconnaissance and establishing a baseline, without a forced promise of percentage improvement. Lack of data does not mean consent to collect it.

## Starting without knowledge
Implementation: manual

1. Create an empty company without stockpiling problems and solutions. Lack of sources does not prove lack of a problem.
2. The first conversation establishes the business model, goal and one slice of a process, not every possible cost and system.
3. Record sales separately and bring it in when addressing the trial's rationale and procedure. Do not invent a budget or decision-maker.
4. Answers and sources justify new cards. Without answers, the result is open, not “no benefit”.
5. Keep the agenda in the external model. Synthetic regression scenarios are generated by tests/test_loop.py.
