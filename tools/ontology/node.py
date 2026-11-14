import math
import re
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from .enums import RELATIONS, TYPES


REVIEW = {'proposed', 'approved', 'rejected'}
BASIS = {'stated', 'document', 'data', 'estimate'}
VERDICT = {'unverified', 'confirmed', 'artifact'}
VALUE_KEYS = ('frequency', 'cost_per_occurrence', 'annual_loss', 'annual_gain')
SOURCE_KINDS = {'interview', 'fde_note', 'document', 'data'}
RESERVED = {'id', 'name', 'type', 'labels', 'sources', 'links', 'source', 'source_id', 'quote', 'first_hand'}
SOURCE_CONTENT = {'body', 'provenance', 'date', 'kind', 'consent'}
_MONEY_ENDS = {TYPES.COMPANY, TYPES.SERVICE, TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.SYSTEM}
RELATION_ENDPOINTS = {
    RELATIONS.PART_OF: ({TYPES.COMPANY, TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.SERVICE, TYPES.SYSTEM},
                        {TYPES.COMPANY, TYPES.DEPARTMENT, TYPES.PROCESS}),
    RELATIONS.WORKS_IN: ({TYPES.PERSON}, {TYPES.DEPARTMENT, TYPES.COMPANY}),
    RELATIONS.OWNS: ({TYPES.PERSON},
                    {TYPES.PROCESS, TYPES.SYSTEM, TYPES.PROBLEM, TYPES.SERVICE, TYPES.METRIC, TYPES.TRIAL}),
    RELATIONS.DECIDES_ON: ({TYPES.PERSON},
                          {TYPES.PROCESS, TYPES.SYSTEM, TYPES.PROBLEM, TYPES.SOLUTION, TYPES.TRIAL, TYPES.MONEY_FLOW}),
    RELATIONS.USES: ({TYPES.PROCESS, TYPES.PERSON, TYPES.DEPARTMENT}, {TYPES.SYSTEM}),
    RELATIONS.FEEDS: ({TYPES.SYSTEM, TYPES.PROCESS}, {TYPES.SYSTEM, TYPES.PROCESS}),
    RELATIONS.DELIVERS: ({TYPES.PROCESS, TYPES.DEPARTMENT}, {TYPES.SERVICE}),
    RELATIONS.MEASURES: ({TYPES.METRIC},
                        {TYPES.PROCESS, TYPES.SERVICE, TYPES.PROBLEM, TYPES.DEPARTMENT, TYPES.MONEY_FLOW, TYPES.TRIAL}),
    RELATIONS.FROM: ({TYPES.MONEY_FLOW}, _MONEY_ENDS),
    RELATIONS.TO: ({TYPES.MONEY_FLOW}, _MONEY_ENDS),
    RELATIONS.AFFECTS: ({TYPES.PROBLEM}, {TYPES.PROCESS, TYPES.DEPARTMENT, TYPES.SERVICE, TYPES.SYSTEM,
                                      TYPES.MONEY_FLOW, TYPES.PERSON, TYPES.COMPANY}),
    RELATIONS.CAUSED_BY: ({TYPES.PROBLEM}, {TYPES.PROBLEM, TYPES.PROCESS, TYPES.SYSTEM}),
    RELATIONS.ADDRESSES: ({TYPES.SOLUTION}, {TYPES.PROBLEM}),
    RELATIONS.TESTS: ({TYPES.TRIAL}, {TYPES.SOLUTION}),
    RELATIONS.SOURCED_FROM: (set(TYPES) - {TYPES.SOURCE}, {TYPES.SOURCE}),
    RELATIONS.HAS_VALUE: ({TYPES.PROBLEM}, {TYPES.VALUE}),
}


def number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def normalize_quote(text):
    text = re.sub(r'[„”“"«»]', '"', text).replace('’', "'").replace('–', '-').replace('—', '-')
    return ' '.join(text.replace('|', ' ').split()).casefold()


def quote_found(body, quote):
    return (isinstance(body, str) and isinstance(quote, str)
            and bool(normalize_quote(quote)) and normalize_quote(quote) in normalize_quote(body))


def validate_properties(type, properties):
    """Return property errors; graph-dependent evidence checks belong to Graph."""
    errors = []
    try:
        UUID(properties.get('id', ''))
    except (ValueError, TypeError, AttributeError):
        errors.append('id must be a UUID')
    if not isinstance(properties.get('name'), str) or not properties['name'].strip():
        errors.append('name must be a nonempty string')
    if not isinstance(properties.get('review'), str) or properties['review'] not in REVIEW:
        errors.append('review must be proposed, approved or rejected')
    if type == TYPES.SOURCE:
        if not isinstance(properties.get('kind'), str) or properties['kind'] not in SOURCE_KINDS:
            errors.append('source kind must be interview, fde_note, document or data')
        for key in ('body', 'provenance'):
            if not isinstance(properties.get(key), str) or not properties[key].strip():
                errors.append(f'source {key} must be a nonempty string')
        try:
            value = properties.get('date')
            if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
                raise ValueError()
        except (ValueError, TypeError):
            errors.append('source date must be YYYY-MM-DD')
        if properties.get('kind') == 'interview' and properties.get('consent') is not True:
            errors.append('interview consent must be true')
    if type == TYPES.VALUE:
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


class GraphNode:
    def __init__(
        self,
        name: str,
        type: TYPES,
        meta: dict[str, Any],
        *,
        source: str | None = None,
        quote: str | None = None,
    ):
        self.type = TYPES(type)
        if RESERVED.intersection(meta):
            raise ValueError('Metadata cannot set reserved identity or evidence fields')
        if meta.get('review', 'proposed') != 'proposed':
            raise ValueError('New nodes must start with review proposed')
        if self.type == TYPES.SOURCE:
            if source is not None or quote is not None:
                raise ValueError('Sources cannot cite other nodes')
        elif not isinstance(source, str) or not source or not isinstance(quote, str) or not quote.strip():
            raise ValueError('Model nodes need a source and quote')
        if self.type == TYPES.VALUE and meta.get('verdict', 'unverified') != 'unverified':
            raise ValueError('New values must start unverified')
        self.properties = {**meta, 'id': str(uuid4()), 'name': name, 'review': 'proposed'}
        if self.type == TYPES.VALUE:
            self.properties['verdict'] = 'unverified'
        errors = validate_properties(self.type, self.properties)
        if errors:
            raise ValueError('; '.join(errors))

    @classmethod
    def from_record(cls, record):
        labels = [label for label in record.labels if label != 'FdeNode']
        if len(labels) != 1:
            raise ValueError('Nodes must have exactly one ontology type')
        node = cls.__new__(cls)
        node.type = TYPES(labels[0])
        node.properties = dict(record.properties)
        return node

    @property
    def id(self) -> str:
        return self.properties['id']

    @property
    def name(self) -> str:
        return self.properties['name']

    def __eq__(self, other):
        if other.__class__ is not self.__class__:
            return NotImplemented
        return self.type == other.type and self.properties == other.properties

    def __repr__(self):
        return f'{self.__class__.__qualname__}(type={self.type!r}, properties={self.properties!r})'
