"""offdesk command line: one entry point for the framework tools.

  offdesk demo [DIR]          copy the English demo client to DIR (default ./offdesk-demo) and open the live screen
  offdesk live CLIENT [...]   live screen for a client folder (tools/live/server.py)
  offdesk render CLIENT [...] company map, --check, --stage (tools/render.py)
  offdesk export CLIENT       read-only YAML export of the client graph
  offdesk mcp CLIENT          stdio MCP server bound to the client graph
  offdesk search CLIENT       build the semantic search index (needs the `search` extra)
  offdesk doctor              check the local setup
  offdesk path                print where the framework files (guidelines, skills, templates) are
  offdesk --version
"""
import os
import runpy
import shutil
import sys
from pathlib import Path

from . import __version__

SCRIPTS = {'live': 'tools/live/server.py', 'render': 'tools/render.py', 'doctor': 'tools/doctor.py'}
MODULES = {'export': 'tools.export', 'mcp': 'tools.mcp', 'search': 'tools.search'}


def framework_dir() -> Path:
    """Framework files: bundled in the installed package, or the repository root in a checkout."""
    here = Path(__file__).resolve().parent
    bundled = here / 'framework'
    if (bundled / 'tools').is_dir():
        return bundled
    root = here.parent
    if (root / 'tools').is_dir():
        return root
    sys.exit('offdesk: framework files not found (broken install?)')


def run(fw: Path, command: str, args: list[str]) -> None:
    sys.path.insert(0, str(fw))
    os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, [str(fw), os.environ.get('PYTHONPATH', '')]))
    if command in SCRIPTS:
        script = fw / SCRIPTS[command]
        sys.path.insert(0, str(script.parent))  # as `python script.py` would
        sys.argv = [str(script), *args]
        runpy.run_path(str(script), run_name='__main__')
    else:
        sys.argv = [MODULES[command], *args]
        runpy.run_module(MODULES[command], run_name='__main__', alter_sys=True)


def demo(fw: Path, args: list[str]) -> None:
    target = Path(args[0]) if args and not args[0].startswith('-') else Path('offdesk-demo')
    rest = args[1:] if args and not args[0].startswith('-') else args
    if not target.exists():
        shutil.copytree(fw / 'examples' / 'demo-en', target,
                        ignore=shutil.ignore_patterns('raw', '.relate.writer', '.cypherlite.writer', '__pycache__'))
        print(f'offdesk: demo client copied to {target.resolve()}')
    elif not (target / 'fde.json').exists():
        sys.exit(f'offdesk: {target} exists and is not a client folder')
    if '--no-open' in rest:
        rest = [a for a in rest if a != '--no-open']
    elif '--open' not in rest:
        rest = [*rest, '--open']
    run(fw, 'live', [str(target), *rest])


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__.strip())
        return
    if argv[0] in ('-V', '--version', 'version'):
        print(f'offdesk {__version__}')
        return
    command, args = argv[0], argv[1:]
    fw = framework_dir()
    if command == 'path':
        print(fw)
    elif command == 'demo':
        demo(fw, args)
    elif command in SCRIPTS or command in MODULES:
        run(fw, command, args)
    else:
        sys.exit(f'offdesk: unknown command {command!r}; see `offdesk --help`')


if __name__ == '__main__':
    main()
