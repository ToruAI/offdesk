# FDE Framework 0.1.0

An evidence-led workflow: source material → company model → questions → conversation → correction → diagnosis → trial → acceptance.

**This repository is an empty framework, never a client knowledge store.** Keep all client models, source material, reviews, generated views and screenshots outside it, for example in `../clients/<name>` and `../fde-work`. Ignore rules are a safety net, not a substitute for this boundary. Tests use invented data generated in temporary directories.

## Quick setup

Python 3.10 or newer. The CLI uses only the standard library.

```sh
git clone https://github.com/ToruAI/offdesk.git
cd fde-framework
python3 fde.py --client ../clients/sample init --slug sample --name "Sample Company"
python3 fde.py --client ../clients/sample check
python3 fde.py --client ../clients/sample build
```

Open `../clients/sample/view.html` locally. The initial model is intentionally empty: add source-backed cards rather than guessing facts. `--client` precedes the command; without it the current directory is used.

## Offline client view

`build` renders the ToruAI-branded HTML page with a relationship graph, a problem-value ranking and expandable cards. The framework interface is English; card titles, statements and labels stay in the client's language. Select any object in the graph to explore its incoming and outgoing neighbors. All relationships remain available in the expandable list.

The problem list shows frequency, scale, cost per occurrence and annual loss/gain ranges when recorded. Ranking uses the lower bound of annual loss, descending, with unknown values last. Compare matching units only: no currency conversion or calculation is implied. Missing estimates display **brak wyceny**, not zero. Estimate evidence and confidence remain inspectable. The view is a working model, not a confirmed diagnosis.

```sh
python3 fde.py --client ../clients/sample build --output ../clients/sample/view.html
python3 fde.py --client ../clients/sample questions
python3 fde.py --client ../clients/sample graph
python3 fde.py --client ../clients/sample search "term"
python3 fde.py --client ../clients/sample neighbors sample:firma:glowna --depth 1
python3 fde.py ontology
python3 -m unittest discover -s tests
```

Agent workflow: `skills/visualize/SKILL.md`. Refresh the view after processing a conversation or changing a model. For browser verification, open a generated view and run `tests/visualization_browser_checks.js` in the browser console at desktop and phone widths; it checks every graph neighborhood, labels and navigation. `failures` must be empty.

## Boundaries

- The ontology describes durable company objects. Problems, solutions, projects, sources and embedded claims form the FDE layer.
- `check` validates structure, types, references and selected business constraints. It does not read original sources or prove claims, production results, consent or monetary value.
- Humans approve ontology changes and trial acceptance. Claim fingerprints invalidate stale verdicts after claim changes; source changes and dependent claims require manual review.
- A missing answer remains a question. Spending is not automatically loss. A proposed solution is not a deployed outcome.
- `build --mode verified` is deliberately blocked: complete metadata and relationship verification is not implemented.
- Legacy Polish ids, type aliases and evidence states remain supported for compatibility. New canonical types and relation names are English.
- Definition import is a constrained, non-executing TS reader, not a connector. See `STRUCTURE.md` before use.

## Documentation

- `METHOD.md`: operating procedure and evidence discipline.
- `STRUCTURE.md`: files, implemented behavior and design boundaries.
- `WORKING-FORMAT.md`: Markdown cards with JSON metadata.
- `ontology/README.md`: schema, taxonomy, legacy compatibility and draft export hints.
- `rules/` and `templates/`: shared procedures and empty record contracts.

Client-specific importers, presentations and historical case tests do not belong in this repository. Do not add private histories or push local archive branches. Release history starts with the clean 0.1.0 snapshot.
