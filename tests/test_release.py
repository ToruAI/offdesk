import json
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


if __name__ == '__main__':
    unittest.main()
