"""Map Relate records to ontology objects and body-free metadata."""

from ..enums import TYPES
from ..nodes import NODE_CLASSES, Node


def node_type(labels):
    kinds = [label for label in labels if label != 'FdeNode']
    if len(kinds) != 1:
        raise ValueError('Nodes must have exactly one ontology type')
    return TYPES(kinds[0])


def metadata_projection(variable):
    return (
        f'{{labels: labels({variable}), properties: '
        f"{{key IN [key IN keys({variable}) WHERE key <> 'body'] | key: {variable}[key]}}}}"
    )


def metadata(record):
    properties = dict(record['properties'])
    return {'id': properties['id'], 'type': node_type(record['labels']).value,
            'name': properties['name'], 'properties': properties}


def node_from_record(record) -> Node:
    """Restore a concrete node without creation defaults or revalidation."""
    node_class = NODE_CLASSES[node_type(record.labels)]
    node = node_class.__new__(node_class)
    node.properties = dict(record.properties)
    return node
