"""Structural and evidence integrity, regardless of review eligibility."""
from .enums import RELATIONS, TYPES
from .nodes import NODE_CLASSES
from .nodes.source import quote_found
from .relations import RELATION_ENDPOINTS
from .evidence import ConfirmationEvidence


class ModelIntegrity:
    def __init__(self, graph):
        self.graph = graph
        self.evidence = ConfirmationEvidence(graph)

    def validate(self):
        """Return errors and warnings, including malformed writes made outside Graph's API."""
        errors, warnings = [], []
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
            if kind != TYPES.SOURCE and not self.graph.query(
                    'MATCH (n {id: $id})-[:SOURCED_FROM]->(:source) RETURN 1 AS found LIMIT 1',
                    {'id': nid}):
                errors.append(f'{nid}: no sources — every node needs at least one source with a quote')
            if kind == TYPES.VALUE and props.get('verdict') == 'confirmed' and not self.evidence.is_valid(props):
                errors.append(f'{nid}: confirmed value needs matching document or data evidence with a valid quote')
        for row in self.graph.query('MATCH (n) WITH n.id AS id, count(*) AS total WHERE total > 1 RETURN id, total'):
            errors.append(f'{row["id"]}: duplicate identity ({row["total"]} nodes)')
        for row in self.graph.query('''MATCH (a)-[r]->(b)
                OPTIONAL MATCH (s:source) WHERE s.id = r.source_id
                RETURN a.id AS id, labels(a) AS start, labels(b) AS end,
                    type(r) AS relation, properties(r) AS properties, b.body AS body,
                    b.id AS target, s.id AS source, s.body AS source_body'''):
            nid, relation, props = row['id'], row['relation'], row['properties']
            if props.get('review', 'proposed') not in ('proposed', 'approved', 'rejected'):
                errors.append(f'{nid}: invalid relationship review for {relation}')
            if relation == RELATIONS.SOURCED_FROM:
                if TYPES.SOURCE not in row['end'] or TYPES.SOURCE in row['start']:
                    errors.append(f'{nid}: invalid SOURCED_FROM endpoints')
                if not quote_found(row['body'], props.get('quote')):
                    errors.append(f'{nid}: quote not found in {row["target"]}: {str(props.get("quote"))[:60]!r}')
            elif relation == RELATIONS.HAS_VALUE:
                if TYPES.PROBLEM not in row['start'] or TYPES.VALUE not in row['end']:
                    errors.append(f'{nid}: invalid HAS_VALUE endpoints')
            elif relation in RELATION_ENDPOINTS:
                starts, ends = RELATION_ENDPOINTS[relation]
                if not starts.intersection(row['start']) or not ends.intersection(row['end']):
                    errors.append(f'{nid}: invalid endpoints for {relation}')
                if not isinstance(props.get('first_hand'), bool):
                    errors.append(f'{nid}: {relation} needs boolean first_hand')
                if row['source'] is None:
                    errors.append(f'{nid}: {relation} evidence source does not exist')
                elif not quote_found(row['source_body'], props.get('quote')):
                    errors.append(f'{nid}: {relation} quote not found in {row["source"]}')
            else:
                errors.append(f'{nid}: unknown relation {relation!r}')
        for row in self.graph.query('''MATCH (p:problem)-[:HAS_VALUE]->(v:value)
                WITH p.id AS id, v.kind AS kind, count(*) AS total
                WHERE total > 1 RETURN id, kind'''):
            errors.append(f'{row["id"]}: duplicate value component {row["kind"]}')
        for row in self.graph.query('''MATCH (v:value) OPTIONAL MATCH (p:problem)-[r:HAS_VALUE]->(v)
                WITH v.id AS id, count(r) AS total WHERE total <> 1 RETURN id, total'''):
            errors.append(f'{row["id"]}: value must belong to exactly one problem (found {row["total"]})')
        return errors, warnings
