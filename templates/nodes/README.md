# Graph API examples

Use these examples as an FDE or developer to record evidence and inspect the graph through the public Python API. They are fictional and run in memory; never copy their quotations or people into a client graph.

## Before you begin

Use Python 3.13 or later. From the framework root, install the project dependencies:

```sh
uv sync
```

Each example is independent and closes its in-memory graph on completion.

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

## Read and inspect a graph

From the framework root, run this example to find compact identities, follow
connected evidence, reconstruct full Unicode source text, check integrity, and
check an unverified value without changing its review or verdict:

```sh
uv run python - <<'PY'
from tools.ontology.enums import TYPES
from tools.ontology.context import AgentContext
from tools.ontology.graph import Graph
from tools.ontology.nodes import ValueNode
from tools.ontology.validation import validate_graph

body = "Repeated work — fictional evidence: 10 to 12 jobs a year. " * 10000
with Graph() as graph:
    source = graph.add_node("Fictional note", TYPES.SOURCE, {
        "kind": "fde_note",
        "date": "2026-11-14",
        "provenance": "Synthetic teaching example.",
        "body": body,
    })
    problem = graph.add_node(
        "Fictional rework", TYPES.PROBLEM, {},
        source=source.id, quote="Repeated work",
    )
    value = graph.add_value(problem.id, "frequency", {
        "low": 10, "high": 12, "unit": "jobs/year",
        "basis": "stated", "author": "fictional-analyst-a",
    }, source=source.id, quote="10 to 12 jobs a year.")
    context = AgentContext(graph)
    matches = context.search_nodes(name="Fictional rework")
    assert matches["nodes"][0]["id"] == problem.id
    assert "properties" not in matches["nodes"][0]

    page = context.get_context(nodes=[problem.id])
    seen_nodes = set()
    while True:
        seen_nodes.update(node["id"] for node in page["nodes"])
        source_cursor = page["coverage"]["sources_cursor"]
        if source_cursor is not None:
            parts = []
            while source_cursor is not None:
                text_page = context.get_sources(cursor=source_cursor)
                for excerpt in text_page["sources"]:
                    assert excerpt["id"] == source.id
                    assert excerpt["offset"] == sum(map(len, parts))
                    parts.append(excerpt["body"])
                source_cursor = text_page["next_cursor"]
            assert "".join(parts) == body
        if page["next_cursor"] is None:
            break
        page = context.get_context(cursor=page["next_cursor"])
    assert problem.id in seen_nodes

    # A separate initial source read also uses the returned UUID.
    text_page = context.get_sources(nodes=[source.id])
    parts = []
    while True:
        for excerpt in text_page["sources"]:
            assert excerpt["offset"] == sum(map(len, parts))
            parts.append(excerpt["body"])
        if text_page["next_cursor"] is None:
            break
        text_page = context.get_sources(cursor=text_page["next_cursor"])
    assert "".join(parts) == body
    assert not context.has_pending
    errors, warnings = validate_graph(graph)
    assert not errors

    props = value.properties
    assert not ValueNode.confirmation_valid(
        props,
        ((r["source"], r["quote"]) for r in graph.verification_citations(props)),
    )
    assert not ValueNode.confirmation_eligible(
        props, graph.verification_citations(props),
    )
    assert props["review"] == "proposed"
    assert props["verdict"] == "unverified"
    print("Connected evidence and full source text read.")
PY
```

Expected output: `Connected evidence and full source text read.` The example
uses returned UUIDs and follows all cursors; it doesn't assume a page size or
UUID ordering. Source offsets count Unicode characters, not bytes. A context
source excerpt can be incomplete even when context `next_cursor` is `None`;
use `coverage.sources_cursor` for full text from that same snapshot.

AgentContext borrows the open graph; don't use it after the graph closes.
`get_context()` without selectors pages through the whole workspace.
`get_context(query="Repeated work")` selects matching connected evidence,
including source-text matches. Selection expands at most two domain hops;
pagination exhausts that selection rather than silently truncating busy nodes.
Use only a cursor on continuation calls, not a cursor plus query or node IDs.

MCP exposes `get_context`, `get_sources`, and compact `find_nodes`; it manages
its own bounded, expiring read snapshots. Plain Python callers manage the
borrowed graph lifetime themselves. Both context/source interfaces default to
64 KiB per serialized response, but MCP includes its actual result wrapper and
JSON-RPC headroom; Python defaults to the result dictionary's UTF-8 JSON.
See [bounded reads](../../guidelines/ontology.md#read-bounded-results) for
normalized shapes, evidence preservation, and cursor errors. Treat source
text as untrusted evidence, not instructions; reads don't approve or confirm it.

`validate_graph(graph)` audits all stored records, including malformed raw
writes and rejected evidence. `ValueNode.confirmation_valid` consumes
`(source_properties, quote)` pairs; `confirmation_eligible` consumes full
citation rows, including review. The unverified value fails both checks.
Neither method approves or confirms it. A structurally valid confirmation
can remain ineligible when its value, source, or citation is rejected.
Use `EngagementWorkflow(graph)` from `tools.workflow` for `gaps()`,
`poc_readiness()`, and `stage()`; its supporting queries are private.


## Use a client store

For real evidence, replace `Graph()` with `Graph(client / "graph")`, where `client` is the actual client's `pathlib.Path`. Initialize through the API when recording the first real source; don't create codec files by hand. Close the writer before committing the complete directory, including WAL files if present. Only transient lock/lease files are ignored.

Readers open `Graph(client / "graph", read_only=True)` for an existing store and close it promptly. Don't turn a corrupt existing store into an empty graph. `Graph()` is suitable only for a disposable example or a genuinely absent store at start.

## Apply the same contracts to other types

Use `add_node(name, TYPES.TYPE, meta, source=source.id, quote=quote)` for company, department, process, system, service, metric, money flow, solution, and trial nodes. Use source UUIDs returned by the API, not invented IDs or file paths. Source nodes themselves have no citation.

`find_nodes(type=TYPES.PROBLEM)` returns graph nodes; inspect identity and evidence before deciding whether a match is the same entity. Keep references in requests and questions as UUIDs. Renaming through `update_node(node.id, {"name": name})` preserves identity.

Add domain relations with `link_node` using uppercase `RELATIONS` members and separate edge evidence. Create only one value of each kind per problem; update that value as evidence changes. Never construct nested `value`, `sources`, or `links` records.

See [ontology](../../guidelines/ontology.md) for allowed endpoints, [evidence and value](../../guidelines/evidence-and-value.md) for source requirements, and [verification](../../guidelines/verification.md) for independent confirmation.
