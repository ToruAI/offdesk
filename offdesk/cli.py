"""offdesk command line: one entry point for the framework tools.

  offdesk demo [DIR] [--copy-only]      copy the English demo to DIR (default ./offdesk-demo) and open the live screen
  offdesk init DIR [--name N] [--lang]  initialize a new company workspace with an empty Relate graph/ store
  offdesk install-skills [OPTIONS]      install /offdesk, /offdesk-poc, /offdesk-eval skills (+ optional .mcp.json) for your agent
  offdesk live CLIENT [...]             live screen for a client folder (tools/live/server.py)
  offdesk serve CLIENTS_DIR [...]       the live screen on your own server, behind a sign-in (docs/self-hosting.md)
  offdesk render CLIENT [...]           offline HTML company map, --check, --stage (tools/render.py)
  offdesk export CLIENT                 read-only YAML export of the client graph
  offdesk mcp CLIENT                    stdio MCP server bound to the client graph
  offdesk search CLIENT                 build the semantic search index (needs the `search` extra)
  offdesk doctor [--pl]                 check the local setup
  offdesk path                          print where the framework files (guidelines, skills, templates) are
  offdesk --version
"""
import argparse
import json
import os
import re
import runpy
import shutil
import sys
from datetime import date
from pathlib import Path

from . import __version__

SCRIPTS = {'live': 'tools/live/server.py', 'serve': 'tools/live/hosted.py', 'render': 'tools/render.py', 'doctor': 'tools/doctor.py'}
MODULES = {'export': 'tools.export', 'mcp': 'tools.mcp', 'search': 'tools.search'}
SKILL_NAMES = ('offdesk', 'offdesk-poc', 'offdesk-eval')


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


def _ensure_importable(fw: Path) -> None:
    if str(fw) not in sys.path:
        sys.path.insert(0, str(fw))
    os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, [str(fw), os.environ.get('PYTHONPATH', '')]))


def run(fw: Path, command: str, args: list[str]) -> None:
    _ensure_importable(fw)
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
    copy_only = '--copy-only' in rest
    rest = [a for a in rest if a != '--copy-only']
    if not target.exists():
        shutil.copytree(fw / 'examples' / 'demo-en', target,
                        ignore=shutil.ignore_patterns('raw', '.relate.writer', '.cypherlite.writer', '__pycache__'))
        print(f'offdesk: demo client copied to {target.resolve()}')
    elif not (target / 'fde.json').exists():
        sys.exit(f'offdesk: {target} exists and is not a client folder')
    if copy_only:
        print(f'offdesk: inspect offline map at {(target / "view" / "index.html").resolve()}')
        print(f'offdesk: or run `offdesk render {target} --stage` / `offdesk live {target}`')
        return
    if '--no-open' in rest:
        rest = [a for a in rest if a != '--no-open']
    elif '--open' not in rest:
        rest = [*rest, '--open']
    run(fw, 'live', [str(target), *rest])


def init_client(fw: Path, args: list[str]) -> None:
    p = argparse.ArgumentParser(prog='offdesk init', description='Initialize a new company workspace with an empty Relate graph/ store.')
    p.add_argument('directory', help='Target directory for the new client workspace (e.g. ./my-company)')
    p.add_argument('--name', default='', help='Display name of the company (defaults to folder name)')
    p.add_argument('--lang', choices=('en', 'pl'), default='en', help='Model & UI language (default: en)')
    p.add_argument('--fde', default='', help='FDE first name (optional)')
    p.add_argument('--commit-transcripts', action='store_true',
                   help='Commit and push conversation transcripts to the git repository of this folder (default: they stay on this computer)')
    opts = p.parse_args(args)

    target = Path(opts.directory)
    if target.exists() and any(target.iterdir()):
        sys.exit(f'offdesk: {target} already exists and is not empty')
    shutil.copytree(fw / 'templates' / 'client', target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('.gitkeep', '__pycache__'))
    slug = re.sub(r'[^a-z0-9]+', '-', target.resolve().name.lower()).strip('-') or 'client'
    company_name = opts.name.strip() or target.resolve().name.replace('-', ' ').replace('_', ' ').title()
    cfg = {
        'client': slug,
        'name': company_name,
        'language': opts.lang,
        'fde': opts.fde.strip(),
        'started': date.today().isoformat(),
        'framework_version': __version__,
        **({'commit_transcripts': True} if opts.commit_transcripts else {}),
    }
    (target / 'fde.json').write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

    _ensure_importable(fw)
    from tools.ontology.graph import Graph  # noqa: PLC0415
    store = target / 'graph'
    store.mkdir(parents=True, exist_ok=True)
    with Graph(store):
        pass

    abs_target = target.resolve()
    print(f'offdesk: initialized "{company_name}" at {abs_target}')
    print(f'  graph store : {store.resolve()}')
    print('  next steps  :')
    print(f'    1) Terminal agent: offdesk install-skills --client {opts.directory}')
    print(f'    2) Live screen   : offdesk live {opts.directory} --open')
    print(f'    3) CLI check/map : offdesk render {opts.directory} --stage')


def _skill_targets(target: str, project: bool, home: Path, cwd: Path) -> list[tuple[str, Path]]:
    mapping = {
        'claude': (cwd / '.claude' / 'skills') if project else (home / '.claude' / 'skills'),
        'agy': home / '.gemini' / 'config' / 'skills',
        'codex': home / '.codex' / 'skills',
    }
    if target == 'all':
        return list(mapping.items())
    if target in mapping:
        return [(target, mapping[target])]
    # auto: install into every detected agent home, defaulting to claude if none exist yet
    detected = []
    if (home / '.claude').exists() or shutil.which('claude'):
        detected.append(('claude', mapping['claude']))
    if (home / '.gemini').exists() or shutil.which('agy'):
        detected.append(('agy', mapping['agy']))
    if (home / '.codex').exists() or shutil.which('codex'):
        detected.append(('codex', mapping['codex']))
    return detected or [('claude', mapping['claude'])]


def install_skills(fw: Path, args: list[str], *, home: Path | None = None, cwd: Path | None = None) -> None:
    p = argparse.ArgumentParser(prog='offdesk install-skills',
                                description='Install /offdesk, /offdesk-poc, and /offdesk-eval skills into your coding agent.')
    p.add_argument('--target', choices=('auto', 'claude', 'agy', 'codex', 'all'), default='auto',
                   help='Which coding agent to install into (default: auto-detect)')
    p.add_argument('--project', action='store_true',
                   help='Install Claude skills into ./.claude/skills/ instead of ~/.claude/skills/')
    p.add_argument('--client', default='',
                   help='Optional client folder to wire into ./.mcp.json (defaults to current dir if it has fde.json)')
    p.add_argument('--no-mcp', action='store_true', help='Skip writing ./.mcp.json')
    opts = p.parse_args(args)

    home_dir = home or Path.home()
    work_dir = cwd or Path.cwd()
    src_root = fw / 'skills'
    dests = _skill_targets(opts.target, opts.project, home_dir, work_dir)
    for agent_name, dest_dir in dests:
        dest_dir.mkdir(parents=True, exist_ok=True)
        for skill in SKILL_NAMES:
            src = src_root / skill
            if not src.is_dir():
                continue
            dst = dest_dir / skill
            if dst.is_symlink() or dst.is_file():
                dst.unlink()
            elif dst.is_dir():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        print(f'offdesk: installed {", ".join(SKILL_NAMES)} for {agent_name} -> {dest_dir}')

    if not opts.no_mcp:
        client_arg = opts.client.strip()
        client_path = Path(client_arg).resolve() if client_arg else (work_dir.resolve() if (work_dir / 'fde.json').exists() else None)
        if client_path:
            mcp_path = work_dir / '.mcp.json'
            existing = {}
            if mcp_path.exists():
                try:
                    existing = json.loads(mcp_path.read_text(encoding='utf-8'))
                except (OSError, json.JSONDecodeError):
                    existing = {}
            if not isinstance(existing, dict):
                existing = {}
            servers = existing.get('mcpServers')
            if not isinstance(servers, dict):
                servers = {}
            if (fw / 'pyproject.toml').exists():
                entry = {'command': 'uv', 'args': ['run', '--directory', str(fw), 'python', '-m', 'tools.mcp', str(client_path)]}
            else:
                entry = {'command': 'uvx', 'args': ['offdesk', 'mcp', str(client_path)]}
            servers['offdesk'] = entry
            existing['mcpServers'] = servers
            mcp_path.write_text(json.dumps(existing, indent=2) + '\n', encoding='utf-8')
            print(f'offdesk: wrote Relate MCP config for {client_path.name} -> {mcp_path}')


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
    elif command == 'init':
        init_client(fw, args)
    elif command == 'install-skills':
        install_skills(fw, args)
    elif command in SCRIPTS or command in MODULES:
        run(fw, command, args)
    else:
        sys.exit(f'offdesk: unknown command {command!r}; see `offdesk --help`')


if __name__ == '__main__':
    main()
