"""Transcripts of conversations kept in the client's git repository as soon as they exist.

Off unless `fde.json` has "commit_transcripts": true: a transcript is raw, names included, so it goes only to a
repository the FDE chose for it. What counts as saved is read from git (the same content on the remote branch), never
from the fact that a recording ended: late lines, a failed push, a restart and older talks are all picked up.

Nothing here touches the FDE's own work: files go in by exact path, the index and the working tree stay as they are,
there is no pull, no merge, no force. When the remote is ahead, the transcripts are added on top of the remote branch.
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

RETRY_S = 60
LIVE_RE = re.compile(r'\d{4}-\d{2}-\d{2}-\d{4}(?:-\d+)?\.(?:md|jsonl)')
MESSAGE = 'docs: conversation transcripts'


class GitError(RuntimeError):
    pass


class TranscriptGit:
    def __init__(self, app):
        self.app, self.client = app, app.client
        self.on = getattr(app, 'cfg', {}).get('commit_transcripts') is True and app.transcripts_in_git
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.done = None  # what the files looked like when they were last found on the remote
        self.status = {'state': 'waiting' if self.on else 'off', 'error': ''}

    # ---------- which files ----------
    def files(self):
        """Client-relative path -> file, or None for a transcript the FDE removed on the screen."""
        raw, out = self.client / 'raw', {}
        rec = self.app.recording
        found = [*(f for f in raw.glob('live/*') if LIVE_RE.fullmatch(f.name) and not (rec and f.stem == rec['stamp'])),
                 *raw.glob('*-TRANSKRYPCJA*.txt'), *raw.glob('analysis/*/response*.json')]
        for box in raw.glob('library/removed-recordings/*'):
            for f in [*box.glob('live/*'), *box.glob('*-TRANSKRYPCJA*.txt'), *box.glob('analysis/*/response*.json')]:
                out[(raw / f.relative_to(box)).relative_to(self.client).as_posix()] = None
        out.update((f.relative_to(self.client).as_posix(), f) for f in found if f.is_file() and not f.is_symlink())
        return out

    @staticmethod
    def signature(files):
        def look(f):
            st = f.stat()
            return st.st_mtime_ns, st.st_size
        return {k: f and look(f) for k, f in files.items()}

    # ---------- git ----------
    def git(self, *args, cwd=None, env=None, check=True):
        clean = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE')}
        try:  # its own session: without a terminal neither git nor ssh can stop to ask for a password
            r = subprocess.run(['git', *args], cwd=cwd or self.client, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
                               start_new_session=True, env={**clean, 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C', **(env or {})})
        except FileNotFoundError:
            raise GitError('git is not installed') from None
        except subprocess.TimeoutExpired:
            raise GitError(f'git {args[0]} took too long') from None
        if check and r.returncode:
            lines = [x for x in (r.stderr or r.stdout).strip().splitlines() if x.strip() and not x.startswith('hint:')]
            why = next((x for x in lines if x.startswith(('fatal:', 'error:', ' ! '))), lines[0] if lines else f'exit code {r.returncode}')
            raise GitError(f'git {args[0]}: ' + re.sub(r'//[^/@\s]+@', '//', why.strip())[:200])
        return r.stdout.strip() if check else r

    def ok(self, *args, cwd):
        return self.git(*args, cwd=cwd, check=False).returncode == 0

    def blob(self, rev, path, cwd):
        r = self.git('rev-parse', '--verify', '-q', f'{rev}:{path}', cwd=cwd, check=False)
        return r.stdout.strip() if r.returncode == 0 else None

    def sync(self):
        """Commit what changed and see it through to the remote. Returns whether anything was sent;
        raises GitError with the reason when it cannot."""
        root = Path(self.git('rev-parse', '--show-toplevel'))
        prefix = self.git('rev-parse', '--show-prefix')
        files = {prefix + k: f for k, f in self.files().items()}
        if not files:
            return False
        branch = self.git('symbolic-ref', '--short', 'HEAD', cwd=root)
        self.git('rev-parse', '--verify', 'HEAD', cwd=root)
        remote = self.git('config', f'branch.{branch}.remote', cwd=root, check=False).stdout.strip() or 'origin'
        merge = self.git('config', f'branch.{branch}.merge', cwd=root, check=False).stdout.strip() or f'refs/heads/{branch}'
        self.git('remote', 'get-url', remote, cwd=root)

        self.commit(root, files)
        want = {p: self.blob('HEAD', p, root) if f else None for p, f in files.items()}

        heads = self.git('ls-remote', remote, merge, cwd=root)
        up = None
        if heads:
            self.git('fetch', '-q', '--no-tags', remote, merge, cwd=root)
            up = self.git('rev-parse', 'FETCH_HEAD', cwd=root)
        missing = {p: b for p, b in want.items() if not up or self.blob(up, p, root) != b}
        if not missing:
            return False
        if not up or self.ok('merge-base', '--is-ancestor', up, 'HEAD', cwd=root):
            self.git('push', '-q', remote, f'HEAD:{merge}', cwd=root)
        else:
            self.git('push', '-q', remote, f'{self.on_top(root, up, missing)}:{merge}', cwd=root)
        return True

    def commit(self, root, files):
        here, gone = [p for p, f in files.items() if f], [p for p, f in files.items() if not f]
        if here:
            self.git('add', '-f', '--', *here, cwd=root)  # by name: client folders ignore the rest of raw/
        if gone:
            self.git('rm', '-q', '--cached', '--ignore-unmatch', '--', *gone, cwd=root)
        changed = [p for p in self.git('diff', '--cached', '--name-only', '--no-renames', '-z', 'HEAD', '--', *files, cwd=root).split('\0') if p]
        if changed:
            self.git('commit', '-q', '-m', MESSAGE, '--only', '--', *changed, cwd=root)

    def on_top(self, root, up, missing):
        """A commit on the remote branch with only the transcripts added; the FDE's branch and files are not touched."""
        with tempfile.TemporaryDirectory() as tmp:
            env = {'GIT_INDEX_FILE': str(Path(tmp) / 'index')}
            self.git('read-tree', up, cwd=root, env=env)
            for path, blob in missing.items():
                change = ('--add', '--cacheinfo', f'100644,{blob},{path}') if blob else ('--force-remove', '--', path)
                self.git('update-index', *change, cwd=root, env=env)
            tree = self.git('write-tree', cwd=root, env=env)
        return self.git('commit-tree', tree, '-p', up, '-m', MESSAGE, cwd=root)

    # ---------- when ----------
    def check(self):
        """One round: nothing when every transcript is known to be on the remote. Returns whether they all are."""
        with self.lock:
            sent = False
            try:
                now = self.signature(self.files())
                if now == self.done:
                    return True
                sent = self.sync()
                self.done, status = now, {'state': 'saved' if now else 'waiting', 'error': ''}
            except (GitError, OSError) as exc:
                status = {'state': 'error', 'error': str(exc)}
            if sent or status != self.status:
                self.status = status
                self.app.hub.send('transcripts_git', {**status, 'sent': sent})
            return status['state'] != 'error'

    def soon(self):
        self.wake.set()

    def run(self):
        while True:
            self.wake.clear()
            try:
                self.check()
            except Exception as exc:  # keep trying: this thread is the only one that saves
                print('transcripts:', exc, file=sys.stderr)
            self.wake.wait(RETRY_S)

    def start(self):
        if self.on:
            threading.Thread(target=self.run, daemon=True).start()
