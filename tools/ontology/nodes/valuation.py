import math
import re
from typing import Any
from uuid import UUID

from ..enums import TYPES
from .base import Node
from .evidence import SourceNode, quote_found

BASIS = {'stated', 'document', 'data', 'estimate'}
WEAKEST_FIRST = ('estimate', 'stated', 'document', 'data')
VERDICT = {'unverified', 'confirmed', 'artifact'}
VALUE_KEYS = ('frequency', 'cost_per_occurrence', 'annual_loss', 'annual_gain')
PER_YEAR = re.compile(r'year|annual|/\s*yr\b|\brok|rocz', re.IGNORECASE)


def number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


class ProblemNode(Node):
    type = TYPES.PROBLEM

    @staticmethod
    def validate_value_owner(owner):
        if not isinstance(owner, ProblemNode):
            raise ValueError('Value owner must be a problem')

    @staticmethod
    def component_available(count):
        return count <= 1

    @classmethod
    def validate_value_attachment(cls, count):
        if not cls.component_available(count):
            raise ValueError('Problem already has this value component')

    @staticmethod
    def missing_baseline(properties):
        baseline = str(properties.get('baseline') or '').strip().lower()
        return not baseline or baseline.startswith(('unknown', 'nieznan', '?'))


class ValueNode(Node):
    type = TYPES.VALUE
    fixed_type = True

    @classmethod
    def create(cls, kind: str, meta: dict[str, Any], *,
               owner: ProblemNode | None = None,
               source: str | None = None, quote: str | None = None):
        ProblemNode.validate_value_owner(owner)
        if 'kind' in meta:
            raise ValueError('Pass the component kind only as the kind argument')
        return cls(kind, {**meta, 'kind': kind}, source=source, quote=quote)

    @classmethod
    def validate_properties(cls, properties):
        errors = super().validate_properties(properties)
        if properties.get('kind') not in VALUE_KEYS:
            errors.append('unknown value kind')
        low, high = properties.get('low'), properties.get('high')
        if not number(low) or not number(high) or low > high:
            errors.append('value needs finite numeric low <= high')
        for key in ('unit', 'author'):
            if not isinstance(properties.get(key), str) or not properties[key].strip():
                errors.append(f'value {key} must be a nonempty string')
        if not isinstance(properties.get('basis'), str) or properties['basis'] not in BASIS:
            errors.append('unknown value basis')
        if not isinstance(properties.get('verdict'), str) or properties['verdict'] not in VERDICT:
            errors.append('unknown value verdict')
        if properties.get('verdict') == 'confirmed':
            if properties.get('basis') not in ('document', 'data'):
                errors.append('confirmed values require document or data basis')
            author, verifier = properties.get('author'), properties.get('verified_by')
            if (not isinstance(verifier, str) or not verifier.strip()
                    or not isinstance(author, str) or verifier.strip().casefold() == author.strip().casefold()):
                errors.append('confirmation requires verified_by distinct from author')
            try:
                UUID(properties.get('verification_source', ''))
            except (ValueError, TypeError, AttributeError):
                errors.append('confirmation requires a verification_source UUID')
            quote = properties.get('verification_quote')
            if not isinstance(quote, str) or not quote.strip():
                errors.append('confirmation requires a verification_quote')
        return errors

    def updated(self, changes):
        if changes.get('author', self.properties['author']) != self.properties['author']:
            raise ValueError('Value author is immutable')
        return super().updated(changes)

    @staticmethod
    def has_one_owner(count):
        return count == 1

    @classmethod
    def validate_owners(cls, count):
        if not cls.has_one_owner(count):
            raise ValueError('A value component must have exactly one owner')

    def validate_confirmation(self, citations):
        if self.properties.get('verdict') == 'confirmed' and not self.confirmation_valid(self.properties, citations):
            raise ValueError('Confirmation needs its verification citation with matching document/data basis')

    @classmethod
    def verification_matches(cls, properties, source, quote):
        return (cls.is_confirmed(properties)
                and source.get('id') == properties['verification_source']
                and source.get('kind') == properties['basis']
                and quote == properties['verification_quote']
                and quote_found(source.get('body'), quote)
                and not SourceNode.validate_properties(source))

    @classmethod
    def confirmation_valid(cls, properties, citations):
        return any(cls.verification_matches(properties, source, quote) for source, quote in citations)

    @classmethod
    def confirmation_eligible(cls, properties, citations):
        return bool(properties and properties.get('review') != 'rejected' and any(
            row['review'] != 'rejected'
            and row['source'].get('review') != 'rejected'
            and cls.verification_matches(properties, row['source'], row['quote'])
            for row in citations
        ))

    @staticmethod
    def current_components(values):
        """Exclude ambiguous components and values dismissed as artifacts."""
        components, counts = {}, {}
        for value in values:
            kind = value.get('kind')
            if isinstance(kind, str):
                components[kind] = value
                counts[kind] = counts.get(kind, 0) + 1
        return {kind: value for kind, value in components.items()
                if ProblemNode.component_available(counts[kind]) and value.get('verdict') != 'artifact'}

    @staticmethod
    def has_range(properties):
        return bool(properties and number(properties.get('low')) and number(properties.get('high'))
                    and properties['low'] <= properties['high'] and isinstance(properties.get('unit'), str)
                    and properties['unit'].strip() and properties.get('verdict') != 'artifact')

    @classmethod
    def annual_loss(cls, values):
        """Annual loss of one problem from its current components; None when unknown.

        A stored annual_loss (a figure a source gives directly) wins. Otherwise it is
        frequency × cost_per_occurrence, low × low and high × high, never stored.
        """
        if cls.has_range(values.get('annual_loss')):
            return values['annual_loss']
        parts = [values.get('frequency'), values.get('cost_per_occurrence')]
        if not all(cls.has_range(part) and part['low'] >= 0 and part.get('basis') in WEAKEST_FIRST for part in parts):
            return None
        frequency, cost = parts
        # Units are free text: a frequency whose unit names no year is counted over some other period
        # (one event, one month), so the product is a loss for that period, not an annual one.
        per_year = bool(PER_YEAR.search(str(frequency.get('unit', ''))))
        return {
            'kind': 'annual_loss', 'low': frequency['low'] * cost['low'], 'high': frequency['high'] * cost['high'],
            'unit': f'{cost["unit"]} × {frequency["unit"]}',
            'basis': min((part['basis'] for part in parts), key=WEAKEST_FIRST.index),
            'verdict': 'confirmed' if all(part.get('verdict') == 'confirmed' for part in parts) else 'unverified',
            'review': 'approved' if all(part.get('review') == 'approved' for part in parts) else 'proposed',
            'computed_from': [part['id'] for part in parts],
            'per_year': per_year,
        }

    @classmethod
    def is_confirmed(cls, properties):
        return bool(properties and properties.get('verdict') == 'confirmed'
                    and not cls.validate_properties(properties))

    def _creation_properties(self, name, meta):
        if meta.get('verdict', 'unverified') != 'unverified':
            raise ValueError('New values must start unverified')
        return {**super()._creation_properties(name, meta), 'verdict': 'unverified'}


class SolutionNode(Node):
    type = TYPES.SOLUTION


class TrialNode(Node):
    type = TYPES.TRIAL


class ValueOwnershipRelation:
    @staticmethod
    def valid_endpoints(relation, starts, ends):
        return TYPES.PROBLEM in starts and TYPES.VALUE in ends

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        if source_id is not None or quote is not None or first_hand:
            raise ValueError('HAS_VALUE is structural; cite the value itself')
