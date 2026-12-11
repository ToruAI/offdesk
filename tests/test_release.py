import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReleaseTest(unittest.TestCase):
    def test_npm_launcher_matches_python_version(self):
        version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        npm = json.loads((ROOT / 'npm' / 'package.json').read_text(encoding='utf-8'))
        self.assertEqual(npm['version'], version)

    def test_cli_help_and_framework_dir(self):
        from offdesk import cli
        self.assertTrue((cli.framework_dir() / 'tools' / 'render.py').exists())

    def test_cli_init_creates_empty_relate_store(self):
        from offdesk import cli
        from tools.ontology.graph import Graph
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'acme-co'
            cli.init_client(cli.framework_dir(), [str(target), '--name', 'Acme Co.', '--lang', 'en'])
            cfg = json.loads((target / 'fde.json').read_text(encoding='utf-8'))
            self.assertEqual(cfg['name'], 'Acme Co.')
            self.assertEqual(cfg['language'], 'en')
            self.assertTrue((target / 'graph').is_dir())
            with Graph(target / 'graph', read_only=True) as g:
                self.assertEqual(g.query('MATCH (n:FdeNode) RETURN count(n) AS c')[0]['c'], 0)

    def test_cli_install_skills_and_mcp_json(self):
        from offdesk import cli
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / 'home'
            work = Path(tmp) / 'work'
            client = work / 'demo-co'
            work.mkdir()
            cli.init_client(cli.framework_dir(), [str(client), '--name', 'Demo Co'])
            cli.install_skills(
                cli.framework_dir(),
                ['--target', 'all', '--client', str(client)],
                home=fake_home,
                cwd=work,
            )
            for rel in ('.claude/skills', '.gemini/config/skills', '.codex/skills'):
                for sk in ('offdesk', 'offdesk-poc', 'offdesk-eval'):
                    self.assertTrue((fake_home / rel / sk / 'SKILL.md').is_file())
            mcp = json.loads((work / '.mcp.json').read_text(encoding='utf-8'))
            self.assertIn('offdesk', mcp['mcpServers'])
            self.assertIn(str(client.resolve()), mcp['mcpServers']['offdesk']['args'])


if __name__ == '__main__':
    unittest.main()
