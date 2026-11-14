"""Confirmation validity is independent of whether its evidence is eligible for use."""
from .enums import TYPES
from .node import quote_found, validate_properties


class ConfirmationEvidence:
    def __init__(self, graph):
        self.graph = graph

    def _citations(self, value):
        if (not value or value.get('verdict') != 'confirmed'
                or validate_properties(TYPES.VALUE, value)):
            return []
        rows = self.graph.query('MATCH (v:value {id: $id})-[r:SOURCED_FROM]->(s:source)\n            WHERE s.kind = $basis AND s.id = $source AND r.quote = $quote\n            RETURN properties(s) AS source, r.quote AS quote, r.review AS review', {
                'id': value['id'], 'basis': value['basis'],
                'source': value['verification_source'], 'quote': value['verification_quote'],
            })
        return [row for row in rows
                if not validate_properties(TYPES.SOURCE, row['source'])
                and quote_found(row['source'].get('body'), row['quote'])]

    def is_valid(self, value):
        """Check selected verification evidence, including rejected records."""
        return bool(self._citations(value))

    def is_eligible(self, value):
        """Require valid confirmation with no rejected value, citation, or source."""
        return bool(value and value.get('review') != 'rejected' and any(
            row['review'] != 'rejected' and row['source'].get('review') != 'rejected'
            for row in self._citations(value)))
