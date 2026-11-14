from typing import Any
from uuid import UUID, uuid4

from ..enums import TYPES


REVIEW = {'proposed', 'approved', 'rejected'}
RESERVED = {'id', 'name', 'type', 'labels', 'sources', 'links', 'source', 'source_id', 'quote', 'first_hand'}


class Node:
    type: TYPES
    fixed_type = False

    def __init__(self, name: str, meta: dict[str, Any], *,
                 source: str | None = None, quote: str | None = None):
        if RESERVED.intersection(meta):
            raise ValueError('Metadata cannot set reserved identity or evidence fields')
        if meta.get('review', 'proposed') != 'proposed':
            raise ValueError('New nodes must start with review proposed')
        self._creation_evidence(source, quote)
        self.properties = self._creation_properties(name, meta)
        errors = self.validate_properties(self.properties)
        if errors:
            raise ValueError('; '.join(errors))

    @classmethod
    def create(cls, name: str, meta: dict[str, Any], *,
               source: str | None = None, quote: str | None = None):
        return cls(name, meta, source=source, quote=quote)

    @classmethod
    def validate_properties(cls, properties):
        errors = []
        try:
            UUID(properties.get('id', ''))
        except (ValueError, TypeError, AttributeError):
            errors.append('id must be a UUID')
        if not isinstance(properties.get('name'), str) or not properties['name'].strip():
            errors.append('name must be a nonempty string')
        if not isinstance(properties.get('review'), str) or properties['review'] not in REVIEW:
            errors.append('review must be proposed, approved or rejected')
        return errors

    @classmethod
    def integrity_errors(cls, properties, facts):
        """Inspect supplied structural facts; validate_properties checks record fields separately."""
        if facts.get('has_source') is False:
            return ['no sources — every node needs at least one source with a quote']
        return []

    @staticmethod
    def validate_changes(changes):
        if (RESERVED - {'name', 'type'}).intersection(changes):
            raise ValueError('Cannot update immutable identity or reserved evidence fields')

    def updated(self, changes):
        from . import NODE_CLASSES

        self.validate_changes(changes)
        node_class = NODE_CLASSES[TYPES(changes.get('type', self.type))]
        if node_class.type != self.type and (self.fixed_type or node_class.fixed_type):
            raise ValueError('Cannot convert source or value types')
        properties = {**self.properties, **{key: value for key, value in changes.items() if key != 'type'}}
        properties = {key: value for key, value in properties.items() if value is not None}
        errors = node_class.validate_properties(properties)
        if errors:
            raise ValueError('; '.join(errors))
        node = node_class.__new__(node_class)
        node.properties = properties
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

    @staticmethod
    def _creation_evidence(source, quote):
        if not isinstance(source, str) or not source or not isinstance(quote, str) or not quote.strip():
            raise ValueError('Model nodes need a source and quote')

    def _creation_properties(self, name, meta):
        return {**meta, 'id': str(uuid4()), 'name': name, 'review': 'proposed'}

