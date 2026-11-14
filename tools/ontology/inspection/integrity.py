"""Structural and evidence integrity, regardless of review eligibility."""
from collections import defaultdict

from ..enums import TYPES
from ..nodes import NODE_CLASSES, ProblemNode, ValueNode
from ..relations import relation_errors


class ModelIntegrity:
    def __init__(self, graph):
        self.graph = graph

    def validate(self):
        """Return errors and warnings, including malformed writes made outside Graph's API."""
        errors, warnings = [], []
        sourced = set()
        citations = defaultdict(list)
        for row in self.graph.query('''MATCH (n)-[r:SOURCED_FROM]->(s:source)
                RETURN n.id AS id, labels(n) AS labels, properties(s) AS source, r.quote AS quote'''):
            # Raw IDs may be unhashable; retain their citations while reporting invalid identity.
            key = repr(row['id'])
            sourced.add(key)
            if TYPES.VALUE in row['labels']:
                citations[key].append((row['source'], row['quote']))
        for row in self.graph.query('MATCH (n) RETURN labels(n) AS labels, properties(n) AS properties'):
            props, labels = row['properties'], row['labels']
            nid = props.get('id', '<missing id>')
            kinds = [label for label in labels if label != 'FdeNode']
            if 'FdeNode' not in labels:
                errors.append(f'{nid}: missing FdeNode identity label')
            if len(kinds) != 1 or kinds[0] not in TYPES:
                errors.append(f'{nid}: unknown or ambiguous node type {kinds!r}')
                continue
            kind = TYPES(kinds[0])
            errors.extend(f'{nid}: {error}' for error in NODE_CLASSES[kind].validate_properties(props))
            facts = {'has_source': repr(nid) in sourced, 'citations': citations.get(repr(nid), ())}
            errors.extend(f'{nid}: {error}' for error in NODE_CLASSES[kind].integrity_errors(props, facts))
        for row in self.graph.query('MATCH (n) WITH n.id AS id, count(*) AS total WHERE total > 1 RETURN id, total'):
            errors.append(f'{row["id"]}: duplicate identity ({row["total"]} nodes)')
        for row in self.graph.query('''MATCH (a)-[r]->(b)
                OPTIONAL MATCH (s:source) WHERE s.id = r.source_id
                RETURN a.id AS id, labels(a) AS start, labels(b) AS end,
                    type(r) AS relation, properties(r) AS properties, b.body AS body,
                    b.id AS target, s.id AS source, s.body AS source_body'''):
            errors.extend(f'{row["id"]}: {error}' for error in relation_errors(row))
        # These label-based scans also inspect nodes whose ontology labels are malformed.
        for row in self.graph.query('''MATCH (p:problem)-[:HAS_VALUE]->(v:value)
                WITH p.id AS id, v.kind AS kind, count(*) AS total
                RETURN id, kind, total'''):
            facts = {'components': [(row['kind'], row['total'])]}
            errors.extend(f'{row["id"]}: {error}' for error in ProblemNode.integrity_errors({}, facts))
        for row in self.graph.query('''MATCH (v:value) OPTIONAL MATCH (p:problem)-[r:HAS_VALUE]->(v)
                WITH v.id AS id, count(r) AS total RETURN id, total'''):
            facts = {'owner_count': row['total']}
            errors.extend(f'{row["id"]}: {error}' for error in ValueNode.integrity_errors({}, facts))
        return errors, warnings
