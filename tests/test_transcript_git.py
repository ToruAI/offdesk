"""Transcripts reach the remote repository whatever state the FDE's own work is in. Real git, local remotes."""
import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.live.transcript_git import TranscriptGit

IDENTITY = {f'GIT_{who}_{k}': v for who in ('AUTHOR', 'COMMITTER') for k, v in (('NAME', 'Test'), ('EMAIL', 'test@example.com'))}


def git(cwd, *args):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class TranscriptGitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {**IDENTITY, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_SYSTEM': os.devnull})
        env.start()
        self.addCleanup(env.stop)
        self.tmp = Path(tmp.name)
        self.remote, self.client = self.tmp / 'remote.git', self.tmp / 'bakery'
        git(self.tmp, 'init', '-q', '--bare', '-b', 'main', str(self.remote))
        git(self.tmp, 'clone', '-q', str(self.remote), str(self.client))
        git(self.client, 'switch', '-q', '-c', 'main')
        self.write('.gitignore', 'raw/\n*.webm\n')
        self.write('log.md', 'start\n')
        git(self.client, 'add', '.')
        git(self.client, 'commit', '-qm', 'start')
        git(self.client, 'push', '-qu', 'origin', 'main')
        self.keeper = self.make(self.client)

    def make(self, client, on=True, allowed=True):
        app = SimpleNamespace(client=client, cfg={'commit_transcripts': on}, transcripts_in_git=allowed, recording=None, hub=Mock())
        return TranscriptGit(app)

    def write(self, path, text, root=None):
        f = (root or self.client) / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding='utf-8')
        return f

    def talk(self, stamp='2026-01-05-0900', text='Two hundred orders'):
        self.write(f'raw/live/{stamp}.md', text)
        self.write(f'raw/live/{stamp}.jsonl', json.dumps({'type': 'span', 'text': text}))

    def there(self, path):
        r = subprocess.run(['git', 'show', f'main:{path}'], cwd=self.remote, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    def colleague(self, path, text):
        other = self.tmp / 'other'
        if not other.exists():
            git(self.tmp, 'clone', '-q', str(self.remote), str(other))
        git(other, 'pull', '-q')
        self.write(path, text, other)
        git(other, 'add', '-f', path)
        git(other, 'commit', '-qm', 'colleague')
        git(other, 'push', '-q')

    def test_only_transcripts_leave_an_ignored_raw_folder(self):
        self.talk()
        self.talk('2026-01-05-0900-2', 'Second talk in the same minute')
        self.write('raw/2026-01-05-0900-TRANSKRYPCJA.txt', 'Exact')
        self.write('raw/analysis/2026-01-05-0900-abc/response.json', '{}')
        for private in ('raw/2026-01-05-0900.webm', 'raw/live/server.json', 'raw/live/2026-01-05-chat.jsonl', 'raw/orders.csv'):
            self.write(private, 'private')
        self.assertTrue(self.keeper.check())
        self.assertEqual(self.keeper.status, {'state': 'saved', 'error': ''})
        self.assertEqual(git(self.remote, 'ls-tree', '-r', '--name-only', 'main', 'raw').splitlines(), [
            'raw/2026-01-05-0900-TRANSKRYPCJA.txt', 'raw/analysis/2026-01-05-0900-abc/response.json',
            'raw/live/2026-01-05-0900-2.jsonl', 'raw/live/2026-01-05-0900-2.md',
            'raw/live/2026-01-05-0900.jsonl', 'raw/live/2026-01-05-0900.md'])

    def test_staged_and_unsaved_work_is_left_alone(self):
        self.talk()
        self.write('log.md', 'staged\n')
        git(self.client, 'add', 'log.md')
        self.write('log.md', 'still writing\n')
        self.assertTrue(self.keeper.check())
        self.assertEqual(self.there('log.md'), 'start\n')
        self.assertEqual(git(self.client, 'diff', '--cached', '--name-only'), 'log.md')
        self.assertEqual((self.client / 'log.md').read_text(), 'still writing\n')

    def test_remote_ahead_gets_the_transcript_and_a_late_line_and_a_pull_still_works(self):
        self.colleague('log.md', 'colleague\n')
        self.talk()
        self.assertTrue(self.keeper.check())
        self.assertEqual((self.there('log.md'), self.there('raw/live/2026-01-05-0900.md')), ('colleague\n', 'Two hundred orders'))
        self.assertEqual((self.client / 'log.md').read_text(), 'start\n')
        self.talk(text='Two hundred orders\nand a late line')
        self.assertTrue(self.keeper.check())
        self.assertIn('late line', self.there('raw/live/2026-01-05-0900.md'))
        git(self.client, 'pull', '-q', '--no-rebase', '--no-edit')
        self.assertEqual((self.client / 'log.md').read_text(), 'colleague\n')
        self.assertIn('late line', (self.client / 'raw/live/2026-01-05-0900.md').read_text())

    def test_failure_is_shown_and_the_next_round_saves(self):
        self.talk()
        away = self.remote.rename(self.tmp / 'away.git')
        self.assertFalse(self.keeper.check())
        self.assertEqual(self.keeper.status['state'], 'error')
        self.assertTrue(self.keeper.status['error'])
        away.rename(self.remote)
        self.assertTrue(self.keeper.check())
        self.assertEqual(self.there('raw/live/2026-01-05-0900.md'), 'Two hundred orders')
        self.keeper.app.hub.send.assert_called_with('transcripts_git', {'state': 'saved', 'error': '', 'sent': True})

    def test_missing_repository_or_remote_is_a_reason_not_silence(self):
        for setup in (lambda d: None, lambda d: (git(d, 'init', '-q', '-b', 'main'), git(d, 'commit', '-qm', 'x', '--allow-empty'))):
            folder = Path(tempfile.mkdtemp(dir=self.tmp))
            setup(folder)
            self.write('raw/live/2026-01-05-0900.md', 'talk', folder)
            keeper = self.make(folder)
            self.assertFalse(keeper.check())
            self.assertTrue(keeper.status['error'])

    def test_client_inside_a_bigger_repository(self):
        client = self.client / 'clients' / 'acme'
        self.write('raw/live/2026-01-05-0900.md', 'talk', client)
        self.assertTrue(self.make(client).check())
        self.assertEqual(self.there('clients/acme/raw/live/2026-01-05-0900.md'), 'talk')

    def test_a_running_recording_waits_until_it_ends(self):
        self.talk()
        self.keeper.app.recording = {'stamp': '2026-01-05-0900'}
        self.assertTrue(self.keeper.check())
        self.assertIsNone(self.there('raw/live/2026-01-05-0900.md'))
        self.keeper.app.recording = None
        self.keeper.check()
        self.assertIsNotNone(self.there('raw/live/2026-01-05-0900.md'))

    def test_removed_on_screen_leaves_the_branch_but_a_lost_file_does_not(self):
        self.talk()
        self.talk('2026-01-06-0900')
        self.keeper.check()
        box = self.client / 'raw/library/removed-recordings/20260107-100000-x/live'
        box.mkdir(parents=True)
        for f in (self.client / 'raw/live').glob('2026-01-05-0900.*'):
            f.rename(box / f.name)
        for f in (self.client / 'raw/live').glob('2026-01-06-0900.*'):
            f.unlink()
        self.assertTrue(self.keeper.check())
        self.assertIsNone(self.there('raw/live/2026-01-05-0900.md'))
        self.assertIsNotNone(self.there('raw/live/2026-01-06-0900.md'))

    def test_off_by_default_and_on_a_shared_server(self):
        with patch.object(threading, 'Thread') as thread:
            for keeper in (self.make(self.client, on=None), self.make(self.client, on='true'), self.make(self.client, allowed=False)):
                keeper.start()
                self.assertEqual(keeper.status['state'], 'off')
        thread.assert_not_called()


if __name__ == '__main__':
    unittest.main()
