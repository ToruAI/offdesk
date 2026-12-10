"""Bidirectional Steering Center ontology sync on the unified Relate client graph.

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
    load_sc_yaml,
    read_sc_from_graph,
    read_sc_graph_view,
    sc_contract,
    sync_sc_to_graph,
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('client', type=Path, help='Client folder containing graph/')
    sub = ap.add_subparsers(dest='command', required=True)

    p_check = sub.add_parser('check', help='Validate a Steering Center ontology.yaml without writing')
    p_check.add_argument('file', type=Path)

    p_imp = sub.add_parser('import', help='Upsert a Steering Center ontology.yaml into the unified Relate graph')
    p_imp.add_argument('file', type=Path)

    p_exp = sub.add_parser('export', help='Export SC Entities & DataSources from the unified Relate graph to YAML')
    p_exp.add_argument('--out', type=Path, help='Output path (default: CLIENT/sc-ontology.yaml; use - for stdout)')
    p_exp.add_argument('--json-view', action='store_true',
                       help='Write JSON SC view including sc_contract and ignored FDE-only counts')

    sub.add_parser('status', help='Show SC Entities & DataSources counts in the unified graph')
    sub.add_parser('contract', help='Print the JSON contract of FDE-only elements Steering Center ignores')

    args = ap.parse_args(argv)
    client = args.client.resolve()

    try:
        if args.command == 'contract':
            print(json.dumps(sc_contract(), ensure_ascii=False, indent=2))
            return 0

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
            print(f'Synced SC ontology: {report.data_sources} dataSources, {report.entities} entities '
                  f'(created={report.created}, updated={report.updated}, removed={report.removed}, '
                  f'orphaned_with_fde_links={len(report.orphaned_in_sc)})')
            for item in report.orphaned_in_sc:
                print(f'ORPHANED IN SC (kept for FDE links): {item["label"]}:{item["name"]} ({item["id"]})')
            return 0

        if args.command == 'export':
            if not workspace.exists(client):
                raise ValueError(f'{client} has no graph/ to export')
            with workspace.open_graph(client) as graph:
                if args.json_view:
                    text = json.dumps(read_sc_graph_view(graph), ensure_ascii=False, indent=2) + '\n'
                    default_out = client / 'sc-view.json'
                else:
                    ont = read_sc_from_graph(graph)
                    text = dump_sc_yaml(ont)
                    default_out = client / 'sc-ontology.yaml'
            if args.out and str(args.out) == '-':
                sys.stdout.write(text)
            else:
                out = args.out or default_out
                out.write_text(text, encoding='utf-8')
                print(f'Written {out}')
            return 0

        if args.command == 'status':
            if not workspace.exists(client):
                print(json.dumps({'has_sc': False, 'data_sources': 0, 'entities': 0,
                                  'sc_contract': sc_contract()}, ensure_ascii=False))
                return 0
            with workspace.open_graph(client) as graph:
                view = read_sc_graph_view(graph)
            print(json.dumps({
                'has_sc': view['has_sc'],
                'data_sources': len(view['dataSources']),
                'entities': len(view['entities']),
                'ignored_fde_only': view['ignored_fde_only'],
                'sc_contract': view['sc_contract'],
            }, ensure_ascii=False, indent=2))
            return 0

    except Exception as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
