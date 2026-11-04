Implementation: manual

# Method: material, model, questions, change

## Ontology enforcement update

Client taxonomy records keep client-language labels; see `ontology/README.md` for the enforced contract and limits. Step 9 describes ontology errors and historical compatibility warnings.

Material → company model → gaps and questions → conversation → model correction → diagnosis → trial → acceptance.

1. Read CARD.md. Identify the business goal and the obstacle under investigation. Do not call it the largest without comparing evidence.
2. Choose one claim and source. Act only within the permitted scope, without copying personal data, deploying or contacting the client. `rules/material-and-evidence.md` describes access, acquisition and currency. A record does not grant permissions; a claim fingerprint does not detect changes to source bytes.
3. Separate a declaration, local implementation, data and cause. One level does not confirm the others. Finding is not reading, a proposed goal is not acceptance, and a reading date is not a period of applicability. An email-like document does not prove sending or a current decision.
4. Complete the company or object card with provenance, scope and limitations. Compare numbers according to `rules/metrics.md`; record the contract and concept mapping according to `templates/metric.json`. Before changing a goal, apply the A/B comparison in `rules/material-and-evidence.md`: scope, period and decision. A work queue is not a business goal; a dated document does not automatically become a newer decision.
5. Derive questions from gaps. `rules/questions.json` runs in code. `rules/conversation-and-correction.md` manually separates diagnosis, sales and the shared trial gate. A missing budget does not substitute for missing evidence, and evidence is not consent. Actual answers are sources; simulated ones remain in a separate copy.
6. Record the answer and correction according to the same rule. Use `templates/question-answer.json` and `templates/conversation.md` as its view. Separate question coverage from review of the reading; record the change and open fields. Reading a document is not a conversation; mockup acceptance does not transfer consent to implementation. A new finding can narrow an earlier one without refuting it. A trial separately requires an owner, scope, criterion and stopping boundary.
7. Develop the shared contract instead of multiplying small rules. Check portability with an empty starting point, without client names or invented data.
8. Give a fresh reviewer the changed cards and sources, without conversation history. The result is: confirmed within a narrow scope, conjecture or open. Recheck corrected findings.
9. Run `python3 fde.py --client <directory> check` and, after card changes, build. `ontology/core.yaml` is the source for types and relation pairs. Unknown types/relations and disallowed pairs are errors; declared legacy-compatibility pairs and supported legacy type and relation aliases produce warnings. Structural checks do not verify business truth or scan personal data. Synthetic loop and separate mechanical acceptance: `tests/test_loop.py`, using temporary directories.
10. Record the iteration in an external private work directory: client value, framework increment, actual result and next step. If the parent workflow uses POSTEP.md, update it only within the permitted scope. There is no CEL.md or POSTEP.md in this repository. Design decisions remain for the human steward.

Keep author and independent reviewer separate. A faithful reading is not proof of a business outcome.
