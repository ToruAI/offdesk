# Working format: what the engine actually reads

## Ontology enforcement update

The English ontology in `ontology/core.yaml` enforces card types, declared domain fields and relation pairs, resolving explicit legacy aliases. `rules/relations.json` is only a pointer. New types must first be declared in the ontology. Optional `<model>/taxonomy.yaml` follows `ontology/taxonomy.schema.yaml`. See `ontology/README.md` for the strict YAML subset and validation limits.

Implementation: code

`check` returns ok, cards, claims, questions, errors and warnings. `ontology/core.yaml` supplies field types, enums, record shapes and explicit link names/pairs; invalid declared values are errors. Legacy type aliases, relation aliases and pairs, legacy string trial criteria and missing annual monetary loss produce warnings without changing ok or exit status. Missing relation names or targets remain errors. Graph derives `derived_from` from sources; validate checks source existence and type.

A card is a Markdown file with a JSON block between two `---` lines. This is not full YAML support. `fde.py` reads `.md` cards in the client's five folders, skipping `index.md`. `CARD.md` is a human-facing index and does not enter the graph.

Required card fields: `id`, `type`, `title`, `summary`, `state`, `sources`, `links`, `claims`. An id has three segments, `client:type:key`, using only lowercase ASCII letters, digits, underscores and hyphens. Stable ids retain their historical middle segment even after a type migration (for example, `sample:firma:glowna` has type `company`); do not rename them. `sources` contains ids of `source` cards. `links` contains objects with `relation`, `target` pointing to existing cards.

Currently supported states: `z materiału pochodnego`, `hipoteza`, `otwarte`, `propozycja`, `potwierdzone u źródła`, `artefakt danych`. A card's state does not replace assessment of individual claims. Review outcomes “confirmed/conjecture/open” are recorded in a report with a stated scope; a code review is not automatically mapped to the state `potwierdzone u źródła`.

Each claim: `id`, `text`, `kind`, `scope`, `sources`, `limitations`. A source has `local_ref.path` and `local_ref.selector` (optional `root` naming a base in `roots.yaml`). Declared domain fields are checked when present. Unknown fields directly in `knowledge` warn; undeclared top-level metadata is outside this schema. Type design: STRUCTURE.md.

After cloning or running `init`, edit the client's `roots.yaml`, the only machine-specific configuration file. It maps lowercase English names (`[a-z][a-z0-9_]*`) to quoted base paths, for example `client_repo: "~/Documents/client-repository"`; `~` means the current user's home and relative bases are relative to the model directory. Cards use `"local_ref": {"root": "client_repo", "path": "docs/source.md", "selector": "lines 1-10"}`. Without a root (or with null), paths stay relative to the model directory. `usage_chain_root` and taxonomy `source_root` use a name or `name:relative/subpath`, for example `client_repo:steering-center`. `check` rejects absolute/tilde roots, undeclared names and absolute/tilde local paths; it does not open sources or verify their availability. An existing `roots.yaml` must be a nonempty mapping; an absent file is allowed when no roots are referenced. `local_ref.path` with a non-null root, taxonomy `terms[].source.path` relative to its `source_root`, and suffixes of `usage_chain_root` or taxonomy `source_root`, must be relative and must not contain `..` segments (even if they would normalize inside the root). Validation treats `/` and `\` as separators on every host and rejects drive-letter, UNC and `file://` machine paths as well as absolute/tilde paths; names such as `v1..2.md` and `...` remain valid. The renderer shows `root_name/path`, never an expanded base. `import-concepts` emits a model-relative path without a root, preserving read-only preview and avoiding an undeclared placeholder; use a named root when moving that source independently. Locators are not included in claim fingerprints; changing them neither signs nor invalidates a verdict.

Manual `*.projekt.json` records also use names from `roots.yaml`: `path_base: "client_repo"`, or a locator such as `hermes_workspace:fde-framework`. Ordinary in-repository references remain relative to the record's directory. `check` recursively scans every string value in these files, reporting the filename and key/index path for absolute, tilde, drive-letter, UNC or `file://` paths; HTTP(S) URLs and `#` anchors are allowed. Malformed JSON is an error. This is a portability check, not field-specific interpretation, a permissions mechanism or source access.

## Optional domain fields

Put domain fields in `knowledge`, following existing cards. Source metadata stays at card level. Declared fields at either level are checked; conflicting duplicates are errors. Optional fields and nested members may be omitted or null, subject to the estimate, cause, trial and stage requirements below. Unknown keys inside declared records are errors; unknown fields directly in `knowledge` warn, with a spelling suggestion when obvious. Strings, enums, finite numbers, source ids and ISO calendar dates are validated. Unit semantics and business truth are not. `core.yaml` declares rule parameters and the shared evidence enum; Python implements the checks.

These are synthetic metadata fragments, not complete cards. Referenced ids must exist with the indicated source/metric/person types. Keep real card content in the client's language.

**Problem** (`knowledge`):
```json
{"kind":"persistent","lifecycle":"diagnosed","symptom":"Client's own words","metric_impact":"Longer handling time","cause":{"text":"Possible duplicate work","status":"hypothesis","sources":["demo:source:meeting"]},"value":{"baseline":null,"frequency":null,"scale":null,"cost_per_occurrence":null,"annual_value_lost":{"low":1000,"high":2000,"unit":"PLN/year","sources":["demo:source:meeting"],"confidence":"stated"},"annual_value_gain":null}}
```
`observation` (approximately `symptom`) and `impact` still work. Persistent/external problems cannot be `solved`. Each numeric value member uses `{low, high, unit, sources, confidence}`. The separate nullable `value.baseline` string describes what the metric would be without the problem, with population, period and source; a prior year is a reference only when justified as conditions without the problem. The synthetic annual loss above remains ungrounded until that reference is supplied. Setting either bound requires both finite numeric bounds, a nonempty unit, at least one existing source and confidence; `low <= high`. Confidence and source reliability share `stated | company_document | data`. Missing annual loss bounds, including an all-null record, warn; incomplete numbered estimates also fail validation. No monetary conversion or calculation is performed. A `confirmed` cause requires at least one existing source reference; the status and reference do not independently prove causality.

**Source** (card-level metadata, also emitted as null placeholders by `init`):
```json
{"kind":"meeting","speaker_role":"Operations lead","stated_at":"2026-11-01","processed_at":"2026-11-02","reliability":"stated"}
```
When both dates are set, `stated_at <= processed_at` is required. The original stays at the client; the framework retains only the locator and extracted claims, not raw messages or personal data.

**Solution** (`knowledge`):
```json
{"value_change":{"low":500,"high":900,"unit":"PLN/year","sources":["demo:source:meeting"],"confidence":"stated"}}
```
`knowledge.system` is an optional card reference to the implementing `system` (decision 11); `check` verifies existence and target type. This is not a relation edge in the current graph, nor evidence of acceptance. `value_change` is the expected change in the problem's value, not a measured result.

**Project / trial** (`knowledge`):
```json
{"trial_status":"proposed","acceptance_criteria":{"metric":"demo:metric:handling-time","success_threshold":"At most 10 minutes","deadline":"2026-12-01","signed_off_by":"demo:person:sponsor"}}
```
`started`/`accepted` require all four criteria members, valid metric/person references and a valid date: **no criteria, no trial**. A legacy string `acceptance_criteria` warns but remains accepted for drafts, not active/accepted trials. A structurally valid sign-off does not verify actual consent.

**Person** (`knowledge`):
```json
{"role":"Sponsor","department":"Operations","decision_influence":"decision_maker"}
```
Keep personal data minimal: names are not required. Legacy `decision_authority` remains supported. Link the person to a company with `has_role_in`, not `concerns_company`; role, department and decision influence stay in fields.

All new links use English snake_case and one stored direction. Use `process -> uses -> system/service`; the graph supports navigation in reverse without storing a second relation. `supports` and `obsługuje` are errors with migration guidance. `service -> concerns_company -> company` stays unchanged. Supported Polish aliases still resolve with a warning; example cards use only base English names.

**System** (`knowledge`):
```json
{"kind":"database","access":"direct_db","owner":"us","stage":"poc"}
```
`owner: us` (trimmed and lowercased for comparison) requires `stage: poc | mvp | production | maintenance`; any other owner requires stage to be omitted/null. All enum choices and rule parameters are declared in `ontology/core.yaml`.

## Evidence and presentation

`sources/verdicts.json` stores records keyed by claim id. Confirmation requires a matching fingerprint of the text, scope, kind, source list and limitations, and the fields `source_locator`, `query`, `evidence`, `verifier`, `author`, `skeptic`, `checked_at`, `valid_until`. The three role identities must differ; dates must have time zones and cover the time of the check. The engine checks the record, not actual independence or the truth of evidence. It does not track changes in source-file contents when the id is unchanged.

Presentation resolves canonical and Polish aliases to the same sections and questions. Metric and building appear in the company section. Unknown types fail validation; future declared types without a specialised section use the fallback. `tests/test_render.py` checks generated HTML, card ids, section placement and link targets, not browser interaction. The shared warning does not inherit a client's history.

`knowledge` or card-level fields generate questions according to `rules/questions.json`: 16 rules, comprising 15 missing-field rules and M-01. Each rule has `id`, `type` and `purpose`, plus either `missing_any` with `question` or `question_field`. A missing value in any path named by `missing_any` generates one question listing only the missing paths. Missing means null, whitespace-only text, an empty list/dict or a dict whose values are recursively all empty; zero and false are present. Optional `when_present` lists field paths that must all be nonempty by the same test before the rule applies. P-02 uses `["value.annual_value_lost"]` to avoid checking evidence for an absent estimate. Optional `satisfied_when` maps paths to allowed values; a present but unacceptable value remains missing. F-02 asks about `business_goal`, independently of the business model. M-01 has `question_field=next_question` instead of `missing_any`: it emits nonempty text manually recorded in the metric. The result has `question_field` and an empty `missing` list. It does not automatically read the semantic contract or answers; a human updates or removes the question after review. The graph is a projection of relations and sources, not a separate editable database. `build --mode verified` is deliberately blocked.

The `concept` section in `templates/metric.json` describes a definition's provenance, source label and mapping. The supported legacy alias is `semantic_mapping`. `check` validates this section's required fields, card identity, source and selector. It does not check the full number contract, truth or source currency. `import-concepts` creates drafts from an explicitly limited TS subset without granting acceptance. Scope and commands: STRUCTURE.md, Definition import section. The renderer does not display the section separately; the imported definition is also in summary. This is neither a connector nor an executable data adapter.

The new `templates/metric.json` is a proposed contract, not a card for direct import or JSON Schema. Until implemented, its validation is manual. This description is based on the local `fde.py`, functions cards, validate, confirmed, fingerprint, questions, graph, render.

Simulation output belongs outside this repository, under a named external work root. Record the root explicitly and keep result paths relative to it; do not copy client scenarios into the framework. The engine checks only legacy result-file aliases, not the semantics of arbitrary result records. The result file belongs in the scenario directory, one level above its model folders. A model named `model`, `before` or `after` with a sibling `../PRZEBIEG.md` has `../result.json` / `../wynik.json` alias and conflict checks. Other models do not inherit parent-directory result diagnostics.
