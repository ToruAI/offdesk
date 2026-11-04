Implementation: manual

# Metrics: from definition to diagnosis and acceptance

Material → company model → gaps and questions → conversation → model correction → diagnosis → trial → acceptance. This document combines the contract for a number's meaning with its usage chain. Access and definition import are described in `material-and-evidence.md`, conversation and the trial gate in `conversation-and-correction.md`. This is neither an automatic engine check nor an industry-specific rule.

## Contract and comparison

The `../templates/metric.json` template has implementation status: design. It combines the metric definition, concept mapping (`concept`) and `usage_chain`. Two numbers with the same name and period are not automatically equivalent. Compare unit, population and exclusions, time axis, period boundaries, time zone, reading time, formula, quality/confidence filters, missing values and fallbacks.

- A missing field or null: **open**, a question about the definition, not zero. `nie_dotyczy` means, for example, no denominator for a sum; `bez_ograniczenia` a deliberate absence of a lower bound; `brak_deduplikacji` deliberately counting rows. They do not replace missing knowledge. Concept variants have separate `metric_id` values and a shared `concept_id`; do not overwrite one definition with another.
- Different fields: **not comparable without agreement**. A difference does not prove an error or financial loss.
- Before summing parts, check shared filters and unit, disjointness and population completeness. Account for joins, empty values and records without a group. Different predicates require checking but do not prove different results: database constraints or the write process may rule out a counterexample. Name unread elements.
- Identical definitions and different results: look for differences in data, reading time or implementation.
- Attributing a sale to an action does not prove additional sales caused by that action. Causality requires separate evidence.
- A difference between the group exposed to the action and the reference group does not prove an effect without checking selection and exposure time. A sample-size threshold and significance test concern size and noise, not group comparability. This also applies to sentences shown in the interface.

Diagnostic question: what decision does the number support, and what exactly does it count? Separate sales question: who will agree on the definition and trial acceptance criterion?

## Usage chain

Follow one definition or flag: declaration → calculation → data supply → presentation → production execution. Each `usage_chain` stage has sources, selector, observation, a gap (`gap`) and state. The state describes only the scope of the path reading. Record a weak connection and an unconfirmed conclusion in `gap`.

- The calculation reads a different name from the dictionary, connected only by a comment: record a gap in the data-supply stage until you read the code that populates the field.
- Presentation turns a technical condition into a statement about an effect or changes the unit, for example calling buyer rows purchases: check the message-selection conditions and how the calculation supports its meaning.

Check each stage separately: dictionary → code → calculation → message. Reading one stage does not confirm the next.

## Acceptance and updates

The check result identifies contract differences, sources and boundaries, without transferring confirmation of local code to production results. Changing any definition field requires rechecking dependent claims. A claim fingerprint does not automatically track source or contract content. The update procedure is described in `material-and-evidence.md`; diagnosis correction and the separation of mechanical from business acceptance are described in `conversation-and-correction.md`.
