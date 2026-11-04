# Ontology and client taxonomy

`core.yaml` is the **single executable source of truth** for card types, declared domain fields, record shapes, enums, relation pairs and aliases. `rules/relations.json` is a legacy pointer, not another dictionary.

```sh
python3 fde.py ontology
python3 fde.py --client ../clients/sample check
python3 -m unittest discover -s tests
```

The ontology command prints JSON with concept definitions, **base** relation pairs, separate `legacy_compatibility` exceptions and draft Ossie mapping hints. It needs no client directory. There is no Ossie exporter or claim of schema validation.

## Layers and validation

- **Ontology:** company, person (organisational role, not personal data), system, process, service, metric and building. A building is a physical object, not a system or service.
- **FDE:** source, problem, solution and project reference ontology concepts. Claim is embedded, not a card type.
- **Taxonomy:** client words, synonyms, hierarchy and system terms map to canonical ontology-layer concepts. Labels stay in the client's language; this is not another set of card types.

Each concept declares its fields and outgoing relations. `target` lists alternative target types, not multiple roles in one relationship. `card_fields` applies to every card. New domain fields and their record members are optional/nullable unless a conditional rule below requires them; existing required metadata and source locators stay required. `field_types` names scalar/list types and reusable records in `embedded_records`; `unit_field` names a sibling field, not a unit literal. Card `state` remains the workflow/evidence state, distinct from problem `lifecycle`, project `trial_status` and taxonomy `status`.

`check` enforces card types, explicit relation names and directed pairs after alias resolution, plus declared domain fields when present:

- Strings, finite JSON numbers (not booleans), declared enums, ISO `YYYY-MM-DD` calendar dates, and nested record shapes. Unknown keys **inside declared records** are errors. Unknown fields directly in `knowledge` warn, with a nearest-name suggestion when sufficiently similar; undeclared top-level metadata is not checked.
- Source-id lists in causes/estimates, and metric/person ids in trial criteria, must resolve to existing cards of the declared type. A `confirmed` cause requires a nonempty source list; this does not prove causality. `local_ref` requires a nonempty relative path and a nonempty selector, and permits an optional `root` name declared in the client's `roots.yaml`; it does not read the original.
- If either estimate bound is set, both bounds, a nonempty unit, nonempty source list and confidence are required. Bounds must be finite numbers with `low <= high`. Source `reliability` and estimate `confidence` reference one `enums.evidence`: `stated | company_document | data`.
- Persistent/external problems cannot be `solved` (monitor and mitigate instead). `owner: us`, after trimming and lowercasing, requires a system stage; other owners cannot set one. Source dates must satisfy `stated_at <= processed_at` when both are set.
- Trials `started`/`accepted` require a complete `acceptance_criteria` record: metric, success_threshold, deadline, signed_off_by. Legacy strings still work with a warning, but cannot satisfy this gate: **no criteria, no trial**.
- `value.annual_value_lost` warns unless both bounds are finite numbers, including for an all-null record. An incomplete numbered estimate also produces errors as above. Warnings preserve `ok` and exit status 0 when there are no errors.

`problem_value` contains five estimates (`frequency`, `scale`, `cost_per_occurrence`, `annual_value_lost`, `annual_value_gain`) and one nullable string, `baseline`. The baseline states what the metric would be without the problem, including population, period and source. A year-over-year comparison qualifies only with an explanation of why the prior period represents conditions without the problem; otherwise the decline remains an observation. Annual loss and possible gain are separate PLN/year estimates, each with a range, sources and confidence. P-07 asks for value inputs, P-08 for this reference, P-09 for the symptom in the client's own words and P-10 for separate annual loss/gain ranges in PLN. The question list has 16 rules: 15 missing-field rules plus M-01. Optional `when_present` requires all listed paths to be nonempty; P-02 uses it to check evidence only when annual loss is present, and still requires confidence `data`. Nulls, whitespace-only strings, empty lists/dicts and recursively empty dicts count as missing; zero and false do not. These questions do not validate the counterfactual or calculate annual value.

Business-rule parameters live in `core.yaml` under `rules`; Python implements their checks. Tests check enum-valued rule parameters against their corresponding enums, and estimate keys against the record fields. The system owner rule uses free text, not an enum.

Domain fields normally live in `knowledge`; source metadata including `local_ref` stays at card level. Declared fields at either level are validated, and conflicting duplicates are errors. Existing `observation` (approximately `symptom`), `impact` and `decision_authority` remain supported; no cards are rewritten. Examples: `WORKING-FORMAT.md`.

Errors have nonzero exit status. Existing metadata/source/claim/concept checks still run. Unit semantics, monetary conversion, derivation formulas, cardinalities, actual sign-off and business truth remain outside validation. Annual value is a derived/composite metric: an Ossie derivation will need an explicit formula, time basis, units and data bindings, not a new engine here. Cardinalities express possible links, not required links or consent.

External legacy cards are not rewritten by validation. Validation, questions and renderer section selection resolve supported aliases in memory. Question rules use canonical English types; supported Polish aliases still resolve, and legacy card types emit warnings naming the English replacement. Known company concepts, including building, appear in the company section; a future declared type without a specialised section has a fallback. Example links and graph-derived provenance labels now use English relation names; this does not translate client content.

## Relation meanings and historical compatibility

Descriptions on each relation retain the evidence boundaries: `investigates` does not imply consent or result; `addresses` means a proposed solution; `derived_from` projects `sources`, including source-to-source provenance.

| Original relation | Canonical relation | From | To |
|---|---|---|---|
| obszar-proponowanego-celu | proposes_goal_for | company | process |
| opisuje | describes | metric | system, company |
| uzupelnia-diagnoze | supplements_diagnosis | metric | problem |
| dotyczy_firmy | concerns_company | service | company |
| none | has_role_in | person | company |
| dotyczy | concerns | problem | process, system, service |
| może_wyjaśniać | may_explain | problem | problem |
| korzysta_z | uses | process | system, service |
| bada | investigates | project | problem |
| potrzebuje_decyzji | needs_decision_from | project | person |
| rozważa | considers | project | solution |
| odpowiada_na | addresses | solution | problem |
| czyta_z | reads_from | system | system |
| pochodzi_z | derived_from | all card concepts, including building | source |

Names use English snake_case and one stored direction; graph navigation shows the inverse. `supports` and `obsługuje` are removed and fail with `obsługuje/supports removed: use uses from the process side`. Move unmatched links onto the process as `uses`; drop a support link only if the reverse uses link already exists. Person-company links use `has_role_in`, with role/department/decision influence still in fields. External person links using `concerns_company` or `dotyczy_firmy` must be migrated explicitly; the alias still means `concerns_company` for services.

Historical links must not silently widen the base dictionary. `legacy_compatibility` separately records:

- `problem -> concerns -> company`, also entered as `dotyczy`.
- Spelling alias `odpowiada-na -> addresses`, only for the existing `solution -> problem` pair.
- `sprawdza -> tests_solution`, only for `project -> solution`, not merged into `considers` or `investigates`.

Every use emits a **WARNING naming the canonical pair and input name** in `check.warnings`. Supported base aliases also emit `WARNING legacy relation alias`; legacy type aliases separately emit `WARNING legacy type` with the English replacement. Invalid pairs remain errors even with an alias. Warnings do not change `ok` or exit status. `relation_warnings()` reports both categories without duplicating a compatibility warning. No model-path exemptions or historical simulation card edits are used. The base pairs returned by `ontology_relations()` exclude compatibility; callers must explicitly request `include_legacy=True` for the combined diagnostic set.

The offline client view is generated by `fde.py build`.

## Taxonomy contract

Optional `<model>/taxonomy.yaml` follows `taxonomy.schema.yaml`. Required document fields are `concept_scheme`, `language`, `terms`; optional `source_root` names the root for relative source paths and `notes` holds explanatory strings. Each term requires `id`, `prefLabel`, `altLabel`, `broader`, `narrower`, `system_terms`, `maps_to`, `source`, `status`. Optional `definition` and `scope_note` preserve source meaning and limits.

Unknown keys are errors at document, term, system-term and source levels. The schema lists all accepted keys. Validation checks required fields, collection shapes, nonempty strings, unique term ids, canonical ontology-layer mappings, hierarchy references, source path/entry_id, optional revision/selector, and status `agreed`, `draft` or `open`. It does not verify reciprocal hierarchy, cycles, source existence, speech attribution or actual agreement.

Keep terms, source selectors and scope notes with the external client model.
A system label from a dictionary is not automatically the client's own wording.
Mapping a term to a metric does not prove a measured result or acceptance.

## Strict YAML subset (stdlib only)

`fde.load_yaml(text)` is deliberately not general YAML. It accepts:

- Block mappings/sequences at column one; exactly two spaces per nesting level, including `- name: value`.
- Plain strings, single-quoted strings (`''` escapes an apostrophe), and double-quoted strings with JSON escapes.
- Single-line scalar flow lists such as `[company, 'person', "system"]` and `[]`.
- Decimal integers without leading zeros, lowercase `true`/`false`, and `null`/`~`. An empty value is null unless followed by a nested block.
- A UTF-8 BOM at the start, blank lines, and comments starting with `#` at column one or after whitespace.

Only a quote **starting a scalar value or flow-list item** protects a hash. Thus `a: "b # c"` preserves the hash, but `a: it 'b # c'` reads as `it 'b`; embedded quotes are plain characters. Ambiguous plain values containing colon-space, including `a: x "b: c"`, fail with `unsupported scalar or flow mapping`; quote the whole value instead.

Unsupported: anchors/aliases, merge keys, tags, directives, document markers, flow mappings, nested flow collections, empty/trailing flow entries, multiline strings, tabs, duplicate keys, inconsistent indentation and implicit floats/dates/numeric-looking scalars. Quote versions/dates and YAML-like words (`yes`, `on`, `False`). Compact nested sequence markers (`- - value`) are rejected. Keys must be nonempty strings. Failures are `ValueError` with a one-based `YAML line N` and a specific diagnostic. Card metadata remains JSON between `---`, not this YAML subset.

## Apache Ossie mapping: draft, not validated

Ossie mappings below are provisional design hints, not validated exports.

A future exporter must provide each concept's required `concept` and **`type`** (normally `EntityType`) and each relationship's required `name` and **`verbalizes`**. Typed fields can become `ValueType` relationships extending appropriate built-ins.

Ossie identifies a relationship as **`Concept.name`**. One FDE relation with multiple alternative targets must therefore become several differently named binary relationships, not duplicate names under one concept. Proposed deterministic naming rule: append `_<target>` to each relation name, e.g. `problem.concerns_process`, `problem.concerns_system`, `problem.concerns_service`. A future exporter must detect naming collisions and supply verbalization patterns. Many-to-many has no multiplicity constraint; many-to-one maps to `ManyToOne`.

`custom_extensions` belongs in **mapping documents or core-spec**, not arbitrary ontology-concept fields. It is a list of records shaped `{vendor_name, data}`, with `data` an opaque **string**, not an object or additional fields. Future FDE metadata (status/evidence/limits, preserving legacy state/sources/limitations) would use `vendor_name: FDE` and a serialized string payload. The hints in `core.yaml` are design notes, not such an export. Concrete expressions and dataset bindings are still required for core-spec metrics. Workflow concepts remain a separate FDE layer. No schema validation or export has been performed.
