"""Unified Steering Center + FDE core nodes: Entity and DataSource."""
from typing import Any

from ..enums import TYPES
from .base import Node

ENTITY_KINDS = ('thing', 'relationship')
ENTITY_CATEGORIES = (
    'company',
    'department',
    'person',
    'process',
    'system',
    'service',
    'metric',
    'money_flow',
    'object',
)
DATA_SOURCE_KINDS = ('table', 'column', 'document', 'join')


class EntityNode(Node):
    """Business concept (thing or relationship); optional FDE category for operational roles."""

    type = TYPES.ENTITY

    @classmethod
    def validate_properties(cls, properties):
        errors = super().validate_properties(properties)
        kind = properties.get('kind')
        if not isinstance(kind, str) or kind not in ENTITY_KINDS:
            errors.append(f'Entity kind must be one of {", ".join(ENTITY_KINDS)}')
        category = properties.get('category')
        if category is not None and (not isinstance(category, str) or category not in ENTITY_CATEGORIES):
            errors.append(f'Entity category must be one of {", ".join(ENTITY_CATEGORIES)}')
        description = properties.get('description')
        if description is not None and not isinstance(description, str):
            errors.append('Entity description must be a string')
        return errors

    def _creation_properties(self, name: str, meta: dict[str, Any]):
        return {'kind': 'thing', **super()._creation_properties(name, meta)}


class DataSourceNode(Node):
    """Factual basis in client data or documents: table, column, document, or join."""

    type = TYPES.DATA_SOURCE

    @classmethod
    def validate_properties(cls, properties):
        errors = super().validate_properties(properties)
        kind = properties.get('kind')
        if not isinstance(kind, str) or kind not in DATA_SOURCE_KINDS:
            errors.append(f'DataSource kind must be one of {", ".join(DATA_SOURCE_KINDS)}')
        description = properties.get('description')
        if description is not None and not isinstance(description, str):
            errors.append('DataSource description must be a string')
        if kind == 'join':
            on = properties.get('on')
            if not isinstance(on, str) or not on.strip():
                errors.append('join DataSource requires a non-empty "on" condition')
        return errors
