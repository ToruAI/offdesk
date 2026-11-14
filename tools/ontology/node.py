from typing import Any
from uuid import uuid4

from .enums import TYPES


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

        if 'review' in meta and meta['review'] != 'proposed':
            raise ValueError('New nodes must start with review proposed')

        needs_evidence = self.type != TYPES.SOURCE or source is not None or quote is not None
        if needs_evidence and (not source or not quote or not quote.strip()):
            raise ValueError('Model nodes need a source and quote')

        self.properties = {**meta, 'id': uuid4().hex, 'name': name}

        if self.type != TYPES.SOURCE:
            self.properties['review'] = 'proposed'

    @classmethod
    def from_record(cls, record):
        node = cls.__new__(cls)
        node.type = TYPES(record.labels[0])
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
