import json

VALUE_KEYS = ['frequency', 'cost_per_occurrence', 'annual_loss', 'annual_gain']


def _properties(metadata):
    properties = {}

    for key, value in metadata.items():
        if key in {'id', 'type', 'sources', 'links', '_path'} or key.startswith('value_'):
            raise ValueError(f'{key!r} is managed by the graph API')

        if key == '_body':
            if 'body' in metadata:
                raise ValueError('Use _body or body, not both')

            properties['body'] = value
            continue

        if key != 'value':
            properties[key] = value
            continue

        if value is None:
            continue

        if not isinstance(value, dict):
            raise TypeError('value must be a mapping or null')

        for name, entry in value.items():
            if name not in VALUE_KEYS:
                properties[f'value_{name}'] = entry
                continue

            if entry is None:
                continue

            if not isinstance(entry, dict):
                raise TypeError(f'value.{name} must be a mapping or null')

            for field, item in entry.items():
                if field == 'evidence':
                    if not isinstance(item, list):
                        raise ValueError(f'value.{name}.evidence must be a list')

                    # Request/query evidence is not necessarily a graph node.
                    item = json.dumps(item, ensure_ascii=False, allow_nan=False)

                properties[f'value_{name}_{field}'] = item

    return properties


def _record(node):
    from .graph import TYPES

    properties = dict(node.properties)

    if len(node.labels) != 1 or node.labels[0] not in TYPES:
        raise ValueError(f'unknown or ambiguous type {node.labels!r}')

    node_id = properties.get('id')
    if not isinstance(node_id, str) or not node_id:
        raise ValueError('missing application id; migrate the store before loading it')

    record = {
        'id': node_id,
        'type': node.labels[0],
        '_body': properties.pop('body', ''),
        'sources': [],
        'links': [],
    }
    values = {}

    for key, value in properties.items():
        if not key.startswith('value_'):
            if key in {'type', '_body', '_path', 'sources', 'links', 'value'}:
                raise ValueError(f'conflicting stored property {key!r}')

            record[key] = value
            continue

        name = key.removeprefix('value_')
        for number in VALUE_KEYS:
            if name.startswith(number + '_'):
                field = name.removeprefix(number + '_')

                if field == 'evidence':
                    try:
                        value = json.loads(value)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f'value.{number}.evidence is not valid JSON') from exc

                    if not isinstance(value, list):
                        raise ValueError(f'value.{number}.evidence must be a list')

                values.setdefault(number, {})[field] = value
                break
        else:
            values[name] = value

    if values:
        record['value'] = values

    return record
