# Framework structure

## Model and process

Eight stages: material → company model → gaps and questions → conversation → model correction → diagnosis → trial → acceptance. Correction returns to the company model, while diagnosis leads onward to a trial.

Cards are the editable model. The graph and HTML are generated views of the same cards. Sources stay in place. CARD.md is an index, not a document containing all knowledge. Code, manual procedure and design describe implementation, not card state.

```text
fde-framework/
  fde.py                      CLI, model validation and offline rendering
  assets/toruai-logo.svg      Inline view branding
  ontology/                   Shared types, fields, relations and taxonomy contract
  rules/                      Questions and evidence procedures
  templates/                  Empty record templates
  skills/visualize/SKILL.md    Agent instructions for the client view
  tests/                      Synthetic temporary fixtures only
../clients/<name>/            Outside this repository
  CARD.md                     Model index
  roots.yaml                  Named local roots
  taxonomy.yaml               Optional vocabulary in the client's language
  sources/                    Source cards and verdicts.json
  company/                    Company, roles, systems, processes, services, metrics
  problems/                   Problems, evidence and value estimates
  solutions/                  Proposed changes
  projects/                   Trials and acceptance criteria
  view.html                   Generated local view
```

All client materials, private reviews, simulations, generated pages and screenshots
belong outside the framework. The ignore rules are a safety net, not permission
to store private data here. Client-specific importers also remain outside.

## Element and implementation

`code` means execution by the tool, not truth of the knowledge. `manual` means a procedure or view in use. `design` means a contract or feature without implementation. `mixed` means a document with different labels under section headings. A template's implementation is not the state of an answer or claim.

| Element | Implementation | What works or remains outside code |
|---|---|---|
| `fde.py` | code | Reader, validation, questions, graph, search, neighbors, build, init, fingerprint and import-concepts |
| `rules/questions.json` | mixed | The 16-rule mechanism runs in code, as stated in the file's implementation_status. M-01 emits nonempty next_question; its content and updates are manual. The other 15 rules ask about missing fields, including value inputs (P-07), counterfactual baseline (P-08), client-worded symptom (P-09) and separate annual loss/gain (P-10). Optional when_present requires all listed fields to be nonempty before a rule applies; P-02 only checks evidence when annual loss is present |
| `ontology/core.yaml` | code / design | Code enforces card types, declared domain types/enums/records and directed relation pairs. Cardinalities, business truth and Ossie export remain design |
| `ontology/taxonomy.schema.yaml` | code / design | Code checks required records, ontology mappings, hierarchy references and statuses in optional client taxonomy.yaml. SKOS/RDF export, hierarchy cycles and agreement verification remain design |
| `fde.py ontology` | code | Prints concepts, base relation pairs and separate legacy compatibility without requiring a client directory |
| `rules/relations.json` | legacy pointer | Single source is ontology/core.yaml; no independent executable dictionary. Unknown names/pairs are now errors, not warnings |
| `rules/material-and-evidence.md` | mixed | Material, access, currency and definitions are manual; fingerprinting is code; configuration recording is design |
| `rules/metrics.md` | manual | Comparison, contract and usage chain, without automatic execution |
| `rules/conversation-and-correction.md` | mixed | Diagnosis, sales, answer, correction and gate are manual; questions are code; separate sets are design |
| `templates/metric.json` | mixed | Code checks the concept/semantic_mapping section. The full number contract and usage_chain remain design; concept_id and source are at the top level |
| Definition import | code / design | import-concepts: a TS subset, preview and explicit draft writing. Full TS, data adapter, synchronization and acceptance are outside code |
| `templates/sources-and-access.json` | design | One record_id and one implementation_status; client_id identifies the company, entries[].id an entry; does not grant permissions |
| `templates/question-answer.json` | design | Primary record of a question, partial answer and change; outside the graph |
| `templates/conversation.md` | manual | View/index of the above record, without build synchronization |
| `tests/` | code | Checks of the renderer, synthetic loop, relations and synthetic definition import |
| Change history, contract loading, rule separation | design | No active zmiany.jsonl, configuration or separate sets |
| Verified view | design | Deliberately blocked, no full confirmation of metadata and relations |

## Kinds of knowledge

Shared fields: `id`, `type`, `title`, `summary`, `state`, `sources`, `links`, `claims`. Reader details and optional field examples: WORKING-FORMAT.md. Card types and present declared domain fields are checked against `ontology/core.yaml`, with explicit legacy aliases. Domain fields normally live in `knowledge`; source metadata stays at card level. Unknown nested record keys fail; unrelated extensions remain outside the schema. A metric's concept or semantic_mapping section also receives the partial validation below. Source locators require nonempty path/selector strings, but file existence is not checked.

| Type | Location | Content |
|---|---|---|
| source | sources | local_ref, kind, speaker_role, stated_at/processed_at ISO dates, reliability; originals remain at the client |
| company | company | Business model, goal, scope of investigation and gaps |
| person | company | role, department, decision_influence; legacy decision_authority; no personal names required |
| system | company | kind, access, owner; stage required only for owner us; function and data_boundary retained |
| process | company | Trigger, steps, result and owner |
| service | company | Recipient, value and revenue |
| metric | company | Unit, population, time, filters, formula, limitations, concept and usage_chain |
| problem | problems | kind, lifecycle, symptom, metric_impact, cause {text, status, sources}, value estimates and nullable counterfactual value.baseline; observation/impact retained |
| solution | solutions | value_change estimate, mechanism and risk |
| project | projects | trial_status, acceptance_criteria {metric, success_threshold, deadline, signed_off_by}; scope and approval retained |

A claim is an object within a card, not another folder. It has its own id, text, scope, sources and limitations. Evidence and verdict concern a claim version, not the whole client. `kind` distinguishes a sourced fact, statement, hypothesis and simulation. A rule is not a fact about the client. An answer is a new source, not automatic confirmation.

## Relation dictionary consistent with the cards

Executable source: `ontology/core.yaml`; `rules/relations.json` is only a legacy pointer. Relations use English snake_case with one stored direction. `check` rejects unknown names and disallowed directed pairs; supported Polish aliases warn. A valid pair still does not prove its underlying assertion.

| Name | from_types | to_types | Meaning |
|---|---|---|---|
| proposes_goal_for | company | process | Scope of a proposal, not acceptance |
| describes | metric | system, company | The metric describes the indicated object |
| supplements_diagnosis | metric | problem | A reading or definition supplements the diagnosis |
| has_role_in | person | company | Organisational role; role and department stay in person fields |
| concerns_company | service | company | Association, not ownership or consent |
| concerns | problem | process, system, service | Location of the problem |
| may_explain | problem | problem | Hypothesis, not evidence of cause |
| uses | process | system, service | Using a system or service, not delivering the service |
| investigates | project | problem | Subject of the trial, not its result |
| needs_decision_from | project | person | Role needed for a decision |
| considers | project | solution | Solution variant |
| addresses | solution | problem | Proposed response to the problem |
| reads_from | system | system | Reading between systems |
| derived_from | all card concepts | source | Graph projection from sources, including source-to-source provenance |

`supports`/`obsługuje` is removed: use `uses` from the process side. The graph supports reverse navigation without duplicate links. Person links use `has_role_in`; service keeps `concerns_company`.

Historical exceptions remain unchanged in `legacy_compatibility`: `problem -> concerns -> company`, spelling alias `odpowiada-na -> addresses`, and `sprawdza -> tests_solution`. Every use warns without widening the base dictionary. Domain-field warnings are separate.


## Where to put material and how to change it

`rules/material-and-evidence.md` and `templates/sources-and-access.json` combine access, acquisition, currency and definition import. Client-specific records belong alongside the external model. They remain separate manual records, not new sources of permissions. Their external locators use names from `roots.yaml` (`name` or `name:relative/subpath`); machine paths belong only in that nonempty mapping. Named-root card paths and usage-chain suffixes must not contain `..` segments. `check` also scans all `*.projekt.json` string values for absolute/tilde paths, without activating the records or resolving their references. The earlier contract consolidation changed only field names: implementation/schema_status to implementation_status, registry_id to record_id, without changing values; the portability migration changes only locators. `concept_bindings` points to the contract's `concept` section following `templates/metric.json`. For now, a small JSON record beside the index is recommended, without a new engine. The presentation time zone does not replace the metric time zone. A sentence fingerprint does not cover source bytes. Finding a directory, reading a document, acceptance and currency are different findings.

1. Establish access and sensitivity. Raw messages and personal data remain in the permitted source. Record path, fragment and limitations.
2. Extract a narrow claim and choose a company node. If there is no node, create an open card without guessing.
3. A document proves a declaration, code proves local implementation, a query proves data at a specified time. None alone proves causality.
4. Gaps generate questions. Diagnosis and sales are separate; the trial gate jointly covers consent and acceptance, not just sales.
5. Mark actual or simulated answer provenance. Simulations remain in a separate copy.
6. Preserve the changed claim's id. The fingerprint invalidates the old verdict after a sentence change, but history and review of dependent problems, solutions and criteria remain manual.
7. A fresh reviewer receives changed cards and sources. They assess scope, conjecture and open issues; corrections return for checking.
8. The view starts with short content and status, then shows evidence and limitations. A newly declared ontology type without a specialised section goes to “Other cards”; an undeclared type fails validation. The empty-client test checks the absence of inherited history, not the method's full portability.

An A/B comparison of goal and queue distinguishes scope, sequence, contradiction and unresolved status. It stays in the company card. A queue note does not replace the Q2 proposal or establish the current goal. It adds neither automation nor a card type.

## Core and acceptance

Shared: ids, relations, evidence schema, conversation separation, metric contract
and updates. Client-specific: vocabulary, processes, source locations, metric
definitions, permissions and trial goals. These never enter the framework repo.

Tests generate populated and empty synthetic models in temporary directories.
They exercise all eight stages, claim correction, old-verdict invalidation,
questions about evidence/consent and preservation of the input model. A passing
test demonstrates software mechanics, never business acceptance.

## Definition import

**Code, minimal scope.** `python3 fde.py import-concepts <file.ts_or_directory> <existing_model>` prints JSON to stdout. Without `--write`, it changes no files. With `--write`, it creates new metric cards in `company/` and one source card in `sources/`. The input directory must contain one TS file after excluding index.ts, types.ts and *.test.ts. If there are several files, specify one. There is no recursion, TS execution or reading of imported modules.

Example: `python3 fde.py import-concepts ../inputs/dictionary.ts ../clients/sample`.

Supported subset:
- One UTF-8 file with one explicit `const NAME: Entry[] = [...];` array, optionally `export`, declaration starting at the beginning of a line. This reads an array declaration, not its value after program execution.
- Entries are objects with named `key: value` fields, without spreads, methods, computed keys or duplicate fields. Only `section: 'measures'` qualifies.
- Imported fields: `id`, `term`, `summary`, `status` and optional `statusNote`. Required values are nonempty string literals. Ids only `[a-z0-9_-]+`. Status only `agreed`, `demo`, `open`.
- Strings in single quotes, double quotes and simple backticks; standard n/r/t escapes, quotation marks, backslash and backtick. Interpolation only `${NAME}` from a standalone local `const NAME = 'text';` declaration before the array, on one line. The sequence `\${NAME}` in backticks yields literal `${NAME}`, without substitution or requiring the constant to exist. Imported constants, functions, concatenation and complex interpolations are not guessed.
- Other dictionary fields, including `population`, `calculation`, `source`, `limits`, `keys` and `appears`, are neither imported nor interpreted. In particular, External system field names do not automatically become mapping.field. Summary is a draft definition, not a full measure contract. Numbers from limits do not enter the model.
- Every array element is recognized or skipped with a selector and reason. The skipped entry's label is given if it can be read safely. A dynamic element may represent multiple entries in a running program; the count concerns declaration elements, not their result. Ambiguous or malformed whole-file syntax and duplicate ids end in an error without writing.

The draft preserves the label in `concept.source_status`, while `agreement_evidence` is always `nie_sprawdzono`, without a consent source. `review.verdict` and card state remain open. `provenance: import` describes record provenance, while `data_origin: nie_sprawdzono` does not pretend to know about actual data. `concept_id` and `source` are at the card's top level. The reading source is the dictionary file: a path relative to the model directory (no `local_ref.root`), a selector for the element and local constants, and SHA-256 of its bytes. If the source will move independently of the model, replace that relative locator with a named base in `roots.yaml`; the importer never writes an absolute path or changes root declarations. The source is not the optional business field `Entry.source`.

Writing requires an existing valid model with one company id namespace. New ids and filenames contain the first 12 characters of the source-content SHA-256 and the entry id. Moving or renaming an identical file does not create a new identity. `check` rejects duplicate `concept_id` values, including across concept and semantic_mapping; changing source content does not bypass this protection. `--write` never overwrites existing cards, including on reimport of a changed file; a collision requires a manual decision. It does not automatically merge differently named concepts. Check does not read the source, recompute its fingerprint or detect later file changes.

**Partial validation in code.** For a metric with `concept` or its alias `semantic_mapping`, keys from the template's concept section are required, except descriptive conventions. `metric_card_id` must match the card id. Definition, separate acceptance state, source label, evidence level, data provenance and review state are required. Mapping and review fields with unknown values may remain null. The source must be a source-type card also listed in sources, with a selector and version or fingerprint; import requires SHA-256. Acceptance other than otwarte/nie_sprawdzono requires a separate source (a different id from the definition source) and selector. An imported draft cannot declare acceptance: import is also recognized through source-card provenance, so changing metric provenance alone does not remove the block. This checks the consistency of an editable record, not protection against deliberate falsification of both cards. The full number contract, usage_chain, execution evidence and truth of decisions still require manual checking. Metrics without these optional sections remain compatible with the earlier format.

## Alternatives and decisions

A thin custom record with future export is recommended for the trial. Basic Memory or OKF reduce the custom format but require checking preservation of evidence scope and relations. Ontology can organize stable concepts without turning every sentence into a node. These require an owner decision. Cost of a custom record: validator and migration. Cost of full modeling: more volume and risk of apparent certainty. External tools were not reassessed.
