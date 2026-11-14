# Company graph ontology

Use this reference when you record client knowledge with `tools.ontology.graph.Graph`. The canonical store is the native Relate directory `<client>/graph/`, not Markdown records or a `.rl` file. Optional documents in `evidence/` are artifacts, not graph records.

## Identity and persistence

Every node has the shared `FdeNode` label and exactly one lowercase ontology type label. New nodes receive a UUID `id`; retain that identity when names change. `name` is display text, not an identifier. Resolve existing nodes with `find_nodes` or parameterized `query` before creating another. Names can repeat: never pick a person solely because their name matches.

Create nodes through `add_node`; create value components through `add_value`. These methods and `find_nodes` return concrete subclasses of `Node`, exposing `id`, `name`, `type`, and `properties`. The `Graph` authoring interface and durable schema are unchanged. Metadata cannot supply identity fields, `sources`, or `links`. Relationships are native edges, not nested properties. `query` returns eager rows; raw Cypher writes bypass application validation.

Use `GraphReader(graph)` from `tools.ontology.reader` for `search_nodes`, `get_node`, and `get_source`; these methods are not on `Graph`. The reader owns bounded pagination, summaries, and source excerpts and borrows the caller's connection. `find_nodes` and raw `query` remain on Graph.

`tools/ontology/nodes/` owns database-independent domain behavior. Its shared `Node` base owns identity and common validation; concrete classes own their type-specific rules. Constructors accept `(name, meta, *, source=None, quote=None)` but do not write to the graph. Class-level `validate_properties(properties)` returns a list of errors and also accepts invalid raw persisted properties for inspection. `Graph` owns Relate queries, transaction boundaries, and checks that require stored nodes or edges. Each authoring operation commits atomically; the graph context is not a multi-operation transaction. The module-level `node_from_record(record)` in `graph.py` restores concrete classes without creation defaults or revalidation.

Graph delegates construction to `Node.create(name, meta, *, source=None, quote=None)`. `ValueNode.create(kind, meta, *, owner=None, source=None, quote=None)` requires a `ProblemNode` owner and rejects a second `kind` in metadata. These methods enforce creation rules without database access; Graph loads the owner and persists the node, ownership edge, and citation atomically.

Inspection calls `integrity_errors(properties, facts)` for structural rules separately from `validate_properties`. Nodes receive plain citation and ownership facts, never a database connection. `ModelIntegrity` loads those facts and checks malformed labels and duplicate identities. `ValueNode.matches_verification(source, quote)` supplies the shared confirmation predicate for writes and inspection; review eligibility remains a separate check.

`tools/ontology/relations.py` owns three relationship policies: `CitationRelation`, `ValueOwnershipRelation`, and `DomainRelation`. Domain relations share the endpoint table rather than defining a class per enum. Graph authoring and raw-record inspection reuse these policies; queries, transactions, and relationship writes remain in `Graph`.

All nodes start with `review: proposed`. Use `update_node` for FDE review (`approved` or `rejected`). Review records acceptance into the model; it does not confirm a number. Keep rejected evidence available for audit.

Initialize a client graph through the API when you have real evidence to record. Don't commit empty codec files or create a parallel model tree. Use short-lived `Graph(path, read_only=True)` connections for existing stores. An absent store can be represented by disposable `Graph()` for a start/read operation; a corrupt existing store must surface an error.

Close the writer before committing the complete `graph/` directory. Ignore only transient graph lock/lease files, never the write-ahead log (WAL) or other persistence files. Don't hand-edit Relate's storage files. The historical `sample-client/` is not an import source or a migrated example.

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
