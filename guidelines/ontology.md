# Company graph ontology

Use this reference when you record client knowledge with `tools.ontology.graph.Graph`. The canonical store is the native Relate directory `<client>/graph/`, not Markdown records or a `.rl` file. Optional documents in `evidence/` are artifacts, not graph records.

## Identity and persistence

Every node has the shared `FdeNode` label and exactly one lowercase ontology type label. New nodes receive a UUID `id`; retain that identity when names change. `name` is display text, not an identifier. Resolve existing nodes with `find_nodes` or parameterized `query` before creating another. Names can repeat: never pick a person solely because their name matches.

Create nodes through `add_node`; create value components through `add_value`. These methods and `find_nodes` return concrete subclasses of `Node`, exposing `id`, `name`, `type`, and `properties`. Metadata cannot supply identity fields, `sources`, or `links`. Relationships are native edges, not nested properties. `query` returns eager rows; raw Cypher writes bypass application validation.

Use `GraphReader(graph)` from `tools.ontology.graph` for `search_nodes`, `get_node`, and `get_source`; these methods are not on `Graph`. The reader owns bounded pagination, summaries, and source excerpts and borrows the caller's connection. `find_nodes` and raw `query` remain on Graph.

`tools/ontology/nodes/` owns database-independent domain behavior. The shared `Node` base owns identity and common validation; concrete classes own type-specific rules. Constructors accept `(name, meta, *, source=None, quote=None)` but do not persist objects. `validate_properties(properties)` returns a list of errors, including for invalid raw persisted properties. Graph loads stored facts and delegates validity decisions to nodes and relationship policies. It owns Relate queries, transaction boundaries, and writes. Each authoring operation commits atomically; the graph context is not a multi-operation transaction. `node_from_record(record)`, exported from `tools.ontology.graph`, restores the concrete class without creation defaults or property revalidation; it rejects ambiguous or unknown type labels.

Graph delegates construction to `Node.create(name, meta, *, source=None, quote=None)`. `ValueNode.create(kind, meta, *, owner=None, source=None, quote=None)` requires a `ProblemNode` owner and rejects a second `kind` in metadata. These methods enforce creation rules without database access; Graph loads the owner and persists the node, ownership edge, and citation atomically.

Inspection calls `integrity_errors(properties, facts)` for structural rules separately from `validate_properties`. Nodes receive plain citation and ownership facts, never a database connection. `ModelIntegrity` loads those facts and checks malformed labels and duplicate identities. `ValueNode.matches_verification(source, quote)` supplies the shared confirmation predicate for writes and inspection; review eligibility remains a separate check.

`tools/ontology/relations.py` owns three relationship policies: `CitationRelation`, `ValueOwnershipRelation`, and `DomainRelation`. Domain relations share the endpoint table rather than defining a class per enum. Graph authoring and raw-record inspection reuse these policies; queries, transactions, and relationship writes remain in `Graph`.

All nodes start with `review: proposed`. Use `update_node` for FDE review (`approved` or `rejected`). Review records acceptance into the model; it does not confirm a number. Keep rejected evidence available for audit.

Initialize a client graph through the API when you have real evidence to record. Don't commit empty codec files or create a parallel model tree. Use short-lived `Graph(path, read_only=True)` connections for existing stores. An absent store can be represented by disposable `Graph()` for a start/read operation; a corrupt existing store must surface an error.

Close the writer before committing the complete `graph/` directory. Ignore only transient graph lock/lease files, never the write-ahead log (WAL) or other persistence files. Don't hand-edit Relate's storage files. The historical `sample-client/` is not an import source or a migrated example.

## Public Python API

Use the package exports rather than importing implementation files:

```python
from tools.ontology.graph import Graph, GraphReader, node_from_record
from tools.ontology.inspection import (
    ConfirmationEvidence,
    ModelIntegrity,
    ProblemQualification,
)
```

### Author and query nodes

The following methods belong to `Graph`:

| Method | Result and contract |
|---|---|
| `add_node(name, type, meta, *, source=None, quote=None)` | Creates and returns a concrete node. Non-source nodes require evidence. Values require `add_value`. |
| `add_value(problem, kind, meta, *, source, quote)` | Creates and returns a `ValueNode`, its citation, and its problem ownership edge atomically. Pass the owner's UUID; do not repeat `kind` in `meta`. |
| `link_node(source, target, relation, *, quote=None, source_id=None, first_hand=False)` | Creates or merges an edge and returns the starting node. `source` and `target` are endpoint UUIDs; `source_id` identifies evidence, not the starting node. |
| `update_node(node, changes)` | Returns an updated concrete node with the same UUID. `None` removes a property if the resulting node remains valid. A missing node raises a lookup error before changes are validated. |
| `find_nodes(*, name=None, type=None, relation=None, related_to=None)` | Returns full node objects ordered by name and UUID. Name matching is exact. `related_to` filters nodes with outgoing paths to that UUID; `relation` requires `related_to` and restricts every edge in the path. |
| `query(statement, params=None)` | Returns eager Cypher rows. Supply values as parameters; raw writes bypass model validation. |
| `close()` | Closes the connection. A `with Graph(...)` context closes it automatically. |

Authoring methods raise `ValueError` for invalid domain inputs or missing
referenced nodes. Writes through a read-only Graph raise
`relate.OperationalError`; other database failures propagate. A failed
authoring transaction rolls back its writes, not earlier successful operations.
`find_nodes` can include full source bodies; use GraphReader for bounded output.

### Read bounded results

Create `GraphReader(graph)` while its borrowed graph is open. These methods
return dictionaries, not domain node objects:

| Method | Result | Bounds |
|---|---|---|
| `search_nodes(*, name=None, type=None, limit=50, offset=0)` | `nodes`, `next_offset`; case-insensitive name or alias substring search | 1–100 nodes |
| `get_node(node, *, limit=50, offset=0)` | `node`, `relationships`, `next_offset`; incident edges with endpoint metadata and evidence | 1–100 edges |
| `get_source(node, *, offset=0, limit=4000)` | `node`, `body`, `offset`, `next_offset`; a source excerpt | 1–16000 Unicode characters |

Offsets are nonnegative integers. Booleans are not valid limits or offsets.
`next_offset` is `None` when there is no further page. Summaries contain `id`,
`type`, `name`, and `properties`, excluding `body`. Only `get_source` returns
source text. Invalid bounds, malformed UUIDs, missing nodes, or a non-source
passed to `get_source` raise `ValueError`.

### Inspect the model

Inspection classes borrow the graph and do not change review or verification:

| API | Result |
|---|---|
| `ModelIntegrity(graph).validate()` | `(errors, warnings)` lists, including malformed raw records and rejected evidence |
| `ProblemQualification(graph).gaps()` | Discovery questions and missing model information as strings |
| `ProblemQualification(graph).poc_readiness()` | Missing proof-of-concept conditions per active, open problem |
| `ConfirmationEvidence(graph).is_valid(value)` | Boolean: a value's properties select structurally valid confirmation evidence |
| `ConfirmationEvidence(graph).is_eligible(value)` | Boolean: confirmation is valid and the value, citation, and source are not rejected |

Pass a value's `properties` dictionary to the evidence methods, not a
`ValueNode` object. A rejected citation can remain structurally valid without
qualifying a problem. Database errors propagate rather than becoming empty
inspection results.

### Migrate imports

To update Python callers without changing stored data:

1. Replace imports from `tools.ontology.reader` with
   `from tools.ontology.graph import GraphReader`.
2. Replace imports from `tools.ontology.evidence`, `.integrity`, and
   `.qualification` with the corresponding exports from
   `tools.ontology.inspection`. The old modules have no compatibility shims.
3. Replace `graph.search_nodes(...)`, `graph.get_node(...)`, and
   `graph.get_source(...)` with calls on `GraphReader(graph)`. Keep the graph
   open for the reader's lifetime.
4. Run the [Graph API examples](../templates/nodes/README.md) and confirm their
   expected output.

`from tools.ontology.graph import Graph` remains valid. MCP tool names and
response shapes are unchanged. No store conversion is required.


## Node types

These are the closed set of ontology types. All classes are explicit subclasses of `Node` exported by `tools.ontology.nodes`; `NODE_CLASSES` maps `TYPES` members to them. Domain fields describe the workflow; source and value requirements are enforced by the API.

| Type | Class | Meaning | Domain fields |
|---|---|---|---|
| `company` | `CompanyNode` | Client or related company | Registry identifiers and sourced business context |
| `department` | `DepartmentNode` | Part of an organization | `summary` |
| `person` | `PersonNode` | First name and role only | `role`, `influence`: decider / user / blocker / informant |
| `process` | `ProcessNode` | Repeated work | `journey_step`, `summary` |
| `system` | `SystemNode` | Software, spreadsheet, or tool | `kind`, `access` (never credentials) |
| `service` | `ServiceNode` | What the client sells | `summary` |
| `metric` | `MetricNode` | A tracked number | `definition` with numerator, denominator, and period |
| `money_flow` | `MoneyFlowNode` | Money entering or leaving | `FROM` and `TO` edges |
| `problem` | `ProblemNode` | Cost or lost revenue | `stage`, `kind`, `symptom`, `baseline`, `unit_of_occurrence` |
| `solution` | `SolutionNode` | Proposed change | `summary`, `ADDRESSES` edge |
| `trial` | `TrialNode` | Test of a solution | `metric` UUID, `baseline_value`, `threshold`, `deadline`, `accepted_by` UUID, `status` |
| `source` | `SourceNode` | Evidence body | `kind`, `body`, `date`, `provenance`, interview `consent` |
| `value` | `ValueNode` | One problem's numeric component | `kind`, `low`, `high`, `unit`, `author`, `basis`, `verdict` |

## Relations

Relation names are uppercase; `tools/ontology/relations.py` owns the allowed endpoint types. Each domain edge requires `source_id` and a quote from that source's body. Set `first_hand=True` only for direct testimony; owner and decider readiness requires first-hand evidence.

| Relation | From → to | Meaning |
|---|---|---|
| `PART_OF` | company/department/process/service/system → company/department/process | Organizational membership |
| `WORKS_IN` | person → department/company | Workplace |
| `OWNS` | person → process/system/problem/service/metric/trial | Responsibility |
| `DECIDES_ON` | person → process/system/problem/solution/trial/money_flow | Decision authority |
| `USES` | process/person/department → system | Tool use |
| `FEEDS` | system/process → system/process | Data or work flow |
| `DELIVERS` | process/department → service | Service delivery |
| `MEASURES` | metric → process/service/problem/department/money_flow/trial | Measurement target |
| `FROM`, `TO` | money_flow → company/service/department/process/system | Money endpoints |
| `AFFECTS` | problem → process/department/service/system/money_flow/person/company | Impact |
| `CAUSED_BY` | problem → problem/process/system | Cited causal claim, not proof |
| `ADDRESSES` | solution → problem | Proposed remedy |
| `TESTS` | trial → solution | Trial target |
| `SOURCED_FROM` | Any non-source node → source | Citation with `quote` |
| `HAS_VALUE` | problem → value | Structural ownership; cite the value itself |

Sources cannot cite other nodes. `HAS_VALUE` carries no evidence properties; `add_value` creates the ownership edge and the value's citation together.

## Add knowledge deliberately

Add a node when evidence names it and it matters for a process, problem, or money. Grow the graph department by department. Keep unsupported guesses as questions, not causal edges. Don't invent types or relations per client.

See [evidence and value](evidence-and-value.md), [verification](verification.md), and the [Graph API examples](../templates/nodes/README.md).
