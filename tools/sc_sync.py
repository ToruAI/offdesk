"""Bidirectional Steering Center ontology sync for an FDE client graph.

Usage:
  uv run python -m tools.sc_sync CLIENT check SC_ONTOLOGY_YAML
  uv run python -m tools.sc_sync CLIENT import SC_ONTOLOGY_YAML
  uv run python -m tools.sc_sync CLIENT export [--out PATH]
  uv run python -m tools.sc_sync CLIENT status
"""
import argparse
import json
import sys
from pathlib import Path

from . import workspace
from .ontology.graph import Graph
from .ontology.sc import (
    dump_sc_yaml,
    has_sc_ontology,
    list_sc_bridges,
    load_sc_yaml,
    read_sc_from_graph,
    sync_sc_to_graph,
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path, help='Client folder containing graph/')
    sub = ap.add_subparsers(dest='command', required=True)

    p_check = sub.add_parser('check', help='Validate a Steering Center ontology.yaml without writing')
    p_check.add_argument('file', type=Path)

    p_imp = sub.add_parser('import', help='Sync a Steering Center ontology.yaml into the client Relate graph')
    p_imp.add_argument('file', type=Path)

    p_exp = sub.add_parser('export', help='Export the Steering Center layer from the client Relate graph to YAML')
    p_exp.add_argument('--out', type=Path, help='Output path (default: CLIENT/sc-ontology.yaml; use - for stdout)')

    sub.add_parser('status', help='Show Steering Center layer counts and FDE <-> SC bridges')

    args = ap.parse_args(argv)
    client = args.client.resolve()

    try:
        if args.command == 'check':
            ont = load_sc_yaml(args.file)
            ont.assert_valid(f'in {args.file}')
            print(f'OK: {len(ont.data_sources)} dataSources, {len(ont.entities)} entities')
            return 0

        if args.command == 'import':
            ont = load_sc_yaml(args.file)
            ont.assert_valid(f'in {args.file}')
            if not client.is_dir():
                raise ValueError(f'Client directory does not exist: {client}')
            with Graph(workspace.graph_path(client)) as graph:
                report = sync_sc_to_graph(graph, ont)
            print(f'Synced SC layer: {report.data_sources} dataSources, {report.entities} entities; '
                  f'{report.preserved_bridges} bridges preserved, {len(report.dropped_bridges)} dropped')
            for b in report.dropped_bridges:
                print(f'DROPPED BRIDGE: {b["fde_id"]} -> {b["sc_label"]}:{b["sc_name"]}')
            return 0

        if args.command == 'export':
            if not workspace.exists(client):
                raise ValueError(f'{client} has no graph/ to export')
            with workspace.open_graph(client) as graph:
                ont = read_sc_from_graph(graph)
            text = dump_sc_yaml(ont)
            if args.out and str(args.out) == '-':
                sys.stdout.write(text)
            else:
                out = args.out or client / 'sc-ontology.yaml'
                out.write_text(text, encoding='utf-8')
                print(f'Written {out}')
            return 0

        if args.command == 'status':
            if not workspace.exists(client):
                print(json.dumps({'has_sc': False, 'data_sources': 0, 'entities': 0, 'bridges': []}, ensure_ascii=False))
                return 0
            with workspace.open_graph(client) as graph:
                if not has_sc_ontology(graph):
                    print(json.dumps({'has_sc': False, 'data_sources': 0, 'entities': 0, 'bridges': []}, ensure_ascii=False))
                    return 0
                ont = read_sc_from_graph(graph)
                bridges = list_sc_bridges(graph)
            print(json.dumps({
                'has_sc': True,
                'data_sources': len(ont.data_sources),
                'entities': len(ont.entities),
                'bridges': bridges,
            }, ensure_ascii=False, indent=2))
            return 0

    except Exception as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
