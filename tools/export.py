"""One-way YAML export of a client graph for reading and diffing in Git; nothing loads it back.

Usage: uv run python -m tools.export CLIENT [--out PATH]   (default CLIENT/graph.yaml)
"""
import argparse
import sys
from pathlib import Path

import yaml

from . import workspace
from .ontology.graph.records import node_type


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(str, lambda dumper, text: dumper.represent_scalar(
    'tag:yaml.org,2002:str', text, style='|' if '\n' in text else None))


def export(graph) -> str:
    nodes = []
    for row in graph.query('MATCH (n:FdeNode) RETURN labels(n) AS labels, properties(n) AS properties'):
        properties = dict(row['properties'])
        node = {'id': properties.pop('id'), 'type': node_type(row['labels']).value, 'name': properties.pop('name')}
        nodes.append(node | dict(sorted(properties.items())))
    relationships = [
        {'type': row['type'], 'from': row['source'], 'to': row['target'], **dict(sorted(dict(row['properties']).items()))}
        for row in graph.query('MATCH (a:FdeNode)-[r]->(b:FdeNode) '
                               'RETURN type(r) AS type, a.id AS source, b.id AS target, properties(r) AS properties')
    ]
    nodes.sort(key=lambda n: (n['type'], n['name'], n['id']))
    relationships.sort(key=lambda r: (r['type'], r['from'], r['to'], r.get('quote') or '', str(r)))
    return yaml.dump({'nodes': nodes, 'relationships': relationships}, Dumper=_Dumper,
                     sort_keys=False, allow_unicode=True, width=float('inf'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    client = args.client.resolve()
    if not workspace.exists(client):
        print(f'ERROR: {client} has no graph/ to export', file=sys.stderr)
        return 1
    with workspace.open_graph(client) as graph:
        text = export(graph)
    out = args.out or client / 'graph.yaml'
    out.write_text(text, encoding='utf-8')
    print(f'Written {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
