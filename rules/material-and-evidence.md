# Material, model and evidence
Implementation: mixed

Material → company model → gaps and questions → conversation → model correction → diagnosis → trial → acceptance. This document covers access, material acquisition, source currency and definition import. Metrics are described in `metrics.md`, the subsequent workflow in `conversation-and-correction.md`. This is a procedure, not a connector or automatic scan. Client names do not belong to the core.

## Access and scope configuration
Implementation: manual

Template: `../templates/sources-and-access.json`. Template implementation: design. It is neither JSON Schema nor a permissions mechanism. `fde.py` does not activate this record as configuration; completed `*.projekt.json` examples are scanned only for portable string values. Client-specific records stay outside this repository.

Resolve relative configuration references against the record's directory; the fragment after `#` identifies a section. External locators in `*.projekt.json`, including `read_roots`, `write_roots` and `path_base`, use names from the client's `roots.yaml`, optionally followed by `:relative/subpath`. For example, `hermes_workspace:fde-framework` explicitly denotes the framework checkout in the named workspace, and `hermes_workspace:CEL.md#granice` denotes a workspace document section. Acquisition-entry paths are relative to their separate named `path_base`. Keep in-repository relative references unchanged. Absolute/tilde paths belong only in `roots.yaml`; `check` scans project-record strings recursively for them, but does not interpret these records as permissions or resolve their locators. Null and empty lists do not produce a configuration ready for operation.

- `client_id`, `revision`: identity and version. Changing a path does not change card or claim ids.
- `purpose`: working goal, scope and source of the finding. An unknown owner goal remains unknown.
- `presentation`: presentation language and time zone. Event and measurement time zones and time boundaries belong to the metric; they do not inherit the screen setting.
- `access`: a reference to current consent and the narrower scope of a subtrial, not a complete list of agent permissions. An action must fit within both. Configuration does not grant consent; reading does not permit code execution; empty lists and `false` do not open access.
- `source_bindings`: source-card id and path, evidence level, dependent claims and a fingerprint reference. Keep the original path and selector in the source card, not in a second independent copy.
- `concept_bindings`: references to the `concept` section in a completed contract following `templates/metric.json`, not to the removed `mapowanie-pojecia.json` or copies of formulas. `semantic_mapping` is a supported legacy alias. `concept_id` and `source` occur only at the metric contract's top level. An empty list means no declared bindings in this configuration, not no knowledge in the company.
- `review_triggers`, `last_review_ref`: change types and review trace, not a schedule or automation.

The template starts without access or facts. Do not carry a previous company's sources into an empty starting point. For the semantic layer, link concepts to definitions, keeping business acceptance, dictionary label and execution evidence separate.

## Three questions about material
Implementation: manual

1. Is it available? Finding a path does not imply reading or archive completeness. Record the permitted area, search method, result and limitations. Do not search the entire account or services when the scope covers local directories.
2. What does it say? Record a narrow excerpt, kind and provenance. Email-like text without headers and metadata is a local document. A filename and signature do not prove sending, delivery, author identity or acceptance. A statement about the largest problem is a declaration until evidence has been compared.
3. Does it apply now? Separate reading date, document date, goal period, acceptance and currency. Q2 without a year does not establish dates. Mtime does not replace the decision date. An older goal and a new symptom may concern different periods and scopes.

## Material from conversation alone

Implementation: manual. Neither an external document nor a recording is required. After the conversation, a starting card without claims is supplemented by a new source: a short note in the card body with date, role, question, answer and limitation. `local_ref.path` may point to the same card relative to the model root, and `selector` to the note's heading. This is not evidence that the declaration is true. Procedure: `conversation-and-correction.md`, “Material from conversation alone” section.

## Recording in five folders
Implementation: manual

- `sources/zrodla-i-dostep.projekt.json`: an existing manual register excerpt, outside the graph. The shared template combines access configuration and the register; previous excerpts may remain separate without copying findings.
- Source card: locator of the fragment read and limitations. A filename alone does not justify a claim.
- `company`: the claim “the document proposes goal X” is separate from the company's current goal. Do not replace an unknown goal with a proposal.
- `problems`: symptom separate from cause. A priority declaration does not confirm scale, cause or the largest obstacle.
- `projects`: acceptance and consent to execution have their own source. A goal, file access and consent to read are not an assignment.

The register has `record_id`, `implementation_status`, `path_base`, `entries`. `record_id` identifies the record, `client_id` the company, and `entries[].id` an individual entry. These are different objects, not extra record ids. The template has one implementation field; reading, sending and acceptance states remain separate substantive findings. Entry: `id`, `local_path`, `discovery_scope`, `discovery_method`, `located_at`, `read_state` (nieodczytane / fragment / całość), `read_at`, `selector`, `source_kind`, `source_date`, `period_label`, `period_year`, `sending_state`, `sending_source`, `acceptance_state`, `acceptance_source`, `current_applicability`, `evidence_source_id`, `limitations`, `next_question`.

`located_at` means finding; `read_at` means reading and remains null for unread material. `sending_state`: nieustalone / potwierdzone / nie dotyczy. Confirmation requires a locator in `sending_source`. Unestablished does not mean unsent. Sending does not prove delivery, acceptance or currency. For an unreviewed directory, do not decide whether its materials were sent, or their kinds and dates. Null is absence of a finding, not absence of an event. `evidence_source_id` points to a card only after reading. Located materials are not a measure of correspondence completeness. Absolute paths remain local; relative entry paths derive from `path_base`.

## Conflict, change over time or different scope?
Implementation: manual

Before changing a goal, compare two claim ids. For each, record subject, level (business goal / execution queue / proposal), scope, applicability period, source kind and decision evidence. Keep reading date separate. A heading date does not date every paragraph; describe later additions without guessing the editing date.

| Outcome | Condition | Effect on the model |
|---|---|---|
| Different scope | Business goal versus queue, or different processes/populations | Keep both. Different subjects do not create replacement or conflict. |
| Change over time | Comparable scope, established sequence and evidence of the changing decision | Preserve history, change source and periods. Do not delete the older claim. |
| Content contradiction | Comparable scope, overlapping period and content that cannot be accepted together | Keep both sources and the unresolved state. Conflicting documents do not prove conflicting accepted decisions. |
| Open | Missing date, scope, connection or decision | Name the gap and question. Do not choose a goal by filename or mtime. |

Assess scope and sequence separately: the former may be established while the latter remains open. A later document, completed task or new symptom does not automatically revoke a goal. Selecting a task does not confirm the largest economic obstacle. A proposal to organize the backlog does not approve every assignment.

The A/B record fits in the company card: ids, scopes, periods, decision statuses, classification, missing evidence, effect. Both claims' sources must be reachable from the cards. We do not create a separate engine register. The comparison does not authorize execution of historical instructions in a source.

## Questions arising from gaps
Implementation: manual

- Was the proposal accepted, for what period and scope? What source shows this?
- Does it still apply, or is there a later change? Who can confirm this?
- What evidence is needed to consider the declared problem the most economically important?

This prepares a conversation or permitted reading; it is not an instruction to make contact. Do not force a decision from the framework owner when the gap can be investigated locally. Raw messages and personal data remain at the source; the register contains references and minimal findings, without headers, addresses or copies of correspondence.

## Importing definitions without importing certainty
Implementation: manual

Three independent findings:

1. What was recorded? A document or code declaration can confirm a recorded definition, field mapping and local label. Record the file, selector and fingerprint.
2. Who agreed? `agreed`, `demo`, `open` are source labels. Preserve them with an explanation, not as a framework verdict. Actual consent requires a separate decision source. No source means “not checked”, not “not agreed”.
3. What does it run on? Separate the definition, schema declaration, code, synthetic test and production measurement. A dictionary is not an adapter. A comment is not a database constraint. A schema declaration is not a reading of the deployed schema.

The source card points to a local file. The metric records a narrow claim about the reading and its limitations. The vocabulary and field identifiers belong to the client. In the `concept` section of `../templates/metric.json`, preserve `source_status`, `agreement_evidence`, `evidence_level`, `data_origin`, `mapping`, `review`. Unknown data provenance is neither zero nor production.

Located text does not confirm the whole card. The review names the sentence and scope. For a proposed definition, ask about acceptance before diagnosing the result; for a declared decision, locate its record. For joins, read keys, nulls, constraints, migrations and the write process. Unread stages remain open. Schema permissibility does not prove actual records. The declaration → calculation → data → presentation → production chain is described in `metrics.md`.

Import acceptance: the reviewer reconstructs concept → definition → field/formula, names the source label without promoting its standing, and identifies unread execution/acceptance elements. Without a source, the result is open. Client examples are kept outside the framework.

## Source changes and rechecking
Implementation: manual

1. Check current consent before reading. Reduced access stops reading. Do not test lost access by opening the file; record that checking is not possible.
2. For a permitted source, record the path, selector, time and whole-file fingerprint, including dependent helpers and queries. A fingerprint without comparison to the previous one does not prove no change.
3. Separate changes in location, content, selector, definition and permissions. Moving an identical file requires locator correction and link checking. A fingerprint change requires reading the fragment and dependencies; it does not itself imply changed meaning.
4. Identify dependent claims and manually review problems, solutions and acceptance. The configuration list is selective and does not guarantee complete dependencies. Until review, do not use an old confirmation as current, even when the sentence is unchanged.
5. Preserve ids. Record old and new versions and the reason for correction. When the conclusion is unchanged, record that lack of change, the new fingerprint and review. Correct limitations and source description if needed.
6. A fresh reviewer checks the changed cards and sources. Run check/build, and tests after engine behavior changes. Change the configuration version only when its record changes.

## Claim fingerprinting in the engine
Implementation: code

The `fingerprint` and `confirmed` functions in `fde.py` check a fingerprint of the claim's text, kind, scope, source ids and limitations. It does not cover source bytes, source-card content or configuration. Matching fingerprints do not confirm source currency.

## Manual currency review
Implementation: manual

Change checking, dependency review and withdrawal of old confirmation after a source change remain manual. A report with a fingerprint does not trigger invalidation. The view remains a working view.

Record check: a clean template without a client, goal or access; the excerpt contains source and claim ids and references to consent and review. A JSON parser checks only syntax. A helper change without a sentence change requires review even if the claim fingerprint is unchanged. Without executing a controlled change, we do not claim a detection test.

## Recommended configuration record
Implementation: design

For now, a small JSON record beside the index is proposed, without a new engine or changing the accepted boundaries. Alternative: settings only in CARD.md. Simpler for a human, harder for version comparison and machine checking. A shared record template does not imply implemented configuration loading or access control.
