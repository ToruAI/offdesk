# Graph API examples

Use these examples to record evidence, domain nodes, relations, and values. They are entirely fictional and run in memory; never copy the quotations or people into an actual client graph.

## Create and confirm a value

From the framework root, run this example with project dependencies:

```sh
uv run python - <<'PY'
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph

with Graph() as graph:
    interview = graph.add_node("Fictional interview", TYPES.SOURCE, {
        "kind": "interview",
        "date": "2026-11-10",
        "consent": True,
        "provenance": "Synthetic teaching example; no real interview.",
        "body": (
            "Ada: I own the rework problem. "
            "We repeat 10 to 12 jobs a year. "
            "A repeat costs 100 units compared with a correct first pass."
        ),
    })
    person = graph.add_node(
        "Ada — fictional operations lead", TYPES.PERSON,
        {"role": "operations lead", "influence": "decider"},
        source=interview.id, quote="I own the rework problem.",
    )
    problem = graph.add_node("Fictional rework", TYPES.PROBLEM, {
        "stage": "open",
        "kind": "persistent",
        "symptom": "We repeat 10 to 12 jobs a year.",
        "unit_of_occurrence": "one repeated job",
        "baseline": "Correct first pass, with no repeat cost.",
    }, source=interview.id, quote="We repeat 10 to 12 jobs a year.")
    graph.link_node(
        person.id, problem.id, RELATIONS.OWNS,
        source_id=interview.id, quote="I own the rework problem.",
        first_hand=True,
    )
    value = graph.add_value(problem.id, "frequency", {
        "low": 10, "high": 12, "unit": "jobs/year",
        "basis": "stated", "author": "fictional-analyst-a",
    }, source=interview.id, quote="We repeat 10 to 12 jobs a year.")
    verification = graph.add_node("Fictional recount", TYPES.SOURCE, {
        "kind": "data",
        "date": "2026-11-11",
        "provenance": "Synthetic verifier B recount; no client data.",
        "body": (
            "Teaching dataset: jobs 1 through 11, each marked repeated. "
            "Period: 2025; no exclusions; unit: distinct repeated job. "
            "Independent count: 11 repeated jobs in 2025."
        ),
    })
    quote = "Independent count: 11 repeated jobs in 2025."
    graph.link_node(
        value.id, verification.id, RELATIONS.SOURCED_FROM, quote=quote,
    )
    graph.update_node(value.id, {
        "low": 11, "high": 11, "basis": "data", "verdict": "confirmed",
        "verified_by": "fictional-verifier-b",
        "verification_source": verification.id,
        "verification_quote": quote,
    })
    graph.update_node(problem.id, {"review": "approved"})
    rows = graph.query(
        "MATCH (p:problem {id: $id})-[:HAS_VALUE]->(v:value) "
        "RETURN v.low AS low, v.verdict AS verdict",
        {"id": problem.id},
    )
    print(rows[0]["low"], rows[0]["verdict"])
PY
```

Expected output: `11 confirmed`. The value's review remains `proposed`; confirming a number doesn't approve it for the model.

## Use a client store

For real evidence, replace `Graph()` with `Graph(client / "graph")`, where `client` is the actual client's `pathlib.Path`. Initialize through the API when recording the first real source; don't create codec files by hand. Close the writer before committing the complete directory, including WAL files if present. Only transient lock/lease files are ignored.

Readers open `Graph(client / "graph", read_only=True)` for an existing store and close it promptly. Don't turn a corrupt existing store into an empty graph. `Graph()` is suitable only for a disposable example or a genuinely absent store at start.

## Apply the same contracts to other types

Use `add_node(name, TYPES.TYPE, meta, source=source.id, quote=quote)` for company, department, process, system, service, metric, money flow, solution, and trial nodes. Use source UUIDs returned by the API, not invented IDs or file paths. Source nodes themselves have no citation.

`find_nodes(type=TYPES.PROBLEM)` returns graph nodes; inspect identity and evidence before deciding whether a match is the same entity. Keep references in requests and questions as UUIDs. Renaming through `update_node(node.id, {"name": name})` preserves identity.

Add domain relations with `link_node` using uppercase `RELATIONS` members and separate edge evidence. Create only one value of each kind per problem; update that value as evidence changes. Never construct nested `value`, `sources`, or `links` records.

See [ontology](../../guidelines/ontology.md) for allowed endpoints, [evidence and value](../../guidelines/evidence-and-value.md) for source requirements, and [verification](../../guidelines/verification.md) for independent confirmation.
