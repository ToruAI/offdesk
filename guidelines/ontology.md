# Ontology: what the company model is made of

One Markdown file per node. The top of the file is a JSON block between two `---` lines; free text below. The path without `.md` is the id (`model/people/marek-kierownik-produkcji`). Folder names are English; titles and text in the client's language.

## Node types and folders

| type | folder | what it is | specific fields |
|---|---|---|---|
| company | model/company | the client (and related companies) | registry: krs, nip, revenue by year |
| department | model/departments | a part of the organisation | |
| person | model/people | first name and role only | role, influence: decider / user / blocker / informant |
| process | model/processes | something people do repeatedly | journey_step (order on the map), steps in the text |
| system | model/systems | software, spreadsheet, tool | kind, access (how we can read it, never credentials) |
| service | model/services | what the client sells | |
| metric | model/metrics | a number the client tracks or should | definition (numerator / denominator / period) |
| money_flow | model/money-flows | money in or out | links from / to |
| problem | model/problems | something that costs money or loses revenue | see evidence-and-value.md |
| solution | model/solutions | a proposed change | |
| trial | model/trials | a test of a solution | metric, baseline_value, threshold, deadline, accepted_by, status |
| source | evidence/... | interview, FDE note, document | kind, date, speakers, consent, reliability |

Common fields on every non-source node: `type`, `title`, `review` (proposed / approved / rejected), `summary`, `sources` (list of `{source, quote}`), `links` (list of `{rel, to}`).

## Relations (closed list)

| rel | from → to | meaning |
|---|---|---|
| part_of | company/department/process/service/system → company/department/process | belongs to (a company → its group or parent company) |
| works_in | person → department/company | |
| owns | person → process/system/problem/service/metric/trial | responsible for |
| decides_on | person → process/system/problem/solution/trial/money_flow | has the final word |
| uses | process/person/department → system | |
| feeds | system/process → system/process | data or work passes on |
| delivers | process/department → service | |
| measures | metric → process/service/problem/department/money_flow/trial | |
| from / to | money_flow → company/service/department/process/system | where money comes from and goes |
| affects | problem → process/department/service/system/money_flow/person/company | where it hurts |
| caused_by | problem → problem/process/system | a cause someone at the client named (with a quote); still a hypothesis unless confirmed. Your own guesses go to the free text and to questions, not to links |
| addresses | solution → problem | |
| tests | trial → solution | |

If something does not fit, write it in the free text and tell the FDE; do not invent a new type or relation. Changes to this list are decided by ToruAI, not per client.

## When to add a node

Add a node when a source names it and it matters for a process, a problem or money. Do not model the whole company on day one: grow it department by department, following the conversations.
