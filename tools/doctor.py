#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["certifi"]
# ///
"""Setup check for the FDE's machine: everything the framework and the live screen need.

  uv run --script tools/doctor.py [--json]

Checks Claude Code (installed, recent, logged in), the ElevenLabs key (present and accepted,
over HTTPS with certifi so a Python without system certificates still works), uv, ffmpeg,
Chrome and the client repository remote. Prints one line per check with the fix in Polish.
Exit code 1 when something blocking is missing. Never prints the key.
"""
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

UA = 'fde-doctor'
MIN_CLAUDE = (2, 1, 319)


def ssl_context():
    """HTTPS context that works on Pythons without system CA certificates (python.org, uv)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def load_key():
    key = os.environ.get('ELEVENLABS_API_KEY', '').strip()
    if key:
        return key
    env = Path.home() / '.claude' / '.env'
    try:
        for line in env.read_text(encoding='utf-8').splitlines():
            m = re.match(r'\s*(?:export\s+)?ELEVENLABS_API_KEY\s*=\s*(.+)\s*$', line)
            if m:
                return m.group(1).strip().strip('"').strip("'")
    except OSError:
        pass
    return ''


def run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or '') + (p.stderr or '')
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def check(id, ok, label, fix='', level='error'):
    return {'id': id, 'ok': bool(ok), 'level': level, 'label': label, 'fix': '' if ok else fix}


def chrome_found():
    s = platform.system()
    if s == 'Darwin':
        return Path('/Applications/Google Chrome.app').exists() or (Path.home() / 'Applications/Google Chrome.app').exists()
    if s == 'Windows':
        for base in (os.environ.get('PROGRAMFILES', ''), os.environ.get('PROGRAMFILES(X86)', ''), os.environ.get('LOCALAPPDATA', '')):
            if base and Path(base, 'Google/Chrome/Application/chrome.exe').exists():
                return True
        return False
    return any(shutil.which(n) for n in ('google-chrome', 'google-chrome-stable', 'chrome'))


def elevenlabs(key):
    req = urllib.request.Request('https://api.elevenlabs.io/v1/single-use-token/realtime_scribe', method='POST',
                                 headers={'xi-api-key': key, 'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=15, context=ssl_context()) as r:
            return bool(json.loads(r.read()).get('token')), ''
    except urllib.error.HTTPError as e:
        return False, f'ElevenLabs odrzucił klucz (HTTP {e.code}). Sprawdź, czy klucz jest cały i aktywny.'
    except urllib.error.URLError as e:
        reason = str(getattr(e, 'reason', e))
        if 'CERTIFICATE' in reason.upper() or 'SSL' in reason.upper():
            return False, ('Python nie ufa certyfikatom HTTPS (' + reason + '). Uruchamiaj przez `uv run --script`, '
                           'a jeśli to Python z python.org: otwórz „Install Certificates.command” w folderze Pythona w Aplikacjach.')
        return False, f'Brak połączenia z ElevenLabs: {reason}'
    except OSError as e:
        return False, f'Brak połączenia z ElevenLabs: {e}'


def run_checks(repo=None, network=True, lang='pl'):
    en = lang == 'en'
    out = []
    v = sys.version_info
    out.append(check('python', v >= (3, 10), f'Python {v.major}.{v.minor}',
                     'Python 3.10+ required.' if en else 'Potrzebny Python 3.10 lub nowszy.'))

    claude = shutil.which('claude')
    agy = shutil.which('agy')
    has_cli = bool(claude or agy)
    out.append(check(
        'agent-cli', has_cli,
        ('Coding agent CLI (claude / agy)' if en else 'Agent CLI (claude / agy)'),
        ('Install Claude Code (`claude`) or Antigravity CLI (`agy`) so chat and live analysis can run.' if en
         else 'Zainstaluj Claude Code (`claude`) albo Antigravity CLI (`agy`), aby czat i analiza działały.'),
    ))
    if claude:
        _, ver = run([claude, '--version'])
        m = re.search(r'(\d+)\.(\d+)\.(\d+)', ver)
        got = tuple(int(x) for x in m.groups()) if m else (0, 0, 0)
        out.append(check('claude-version', got >= MIN_CLAUDE, f'Claude Code {".".join(map(str, got))}',
                         (f'Recommended >= {".".join(map(str, MIN_CLAUDE))}: run `claude update`.' if en
                          else f'Ekran potrzebuje co najmniej {".".join(map(str, MIN_CLAUDE))}: wpisz `claude update`.'), 'warn'))
        code, txt = run([claude, 'auth', 'status'])
        logged = False
        try:
            logged = bool(json.loads(txt[txt.find('{'):]).get('loggedIn'))
        except Exception:
            logged = code == 0 and 'loggedIn' in txt and 'false' not in txt.lower()
        out.append(check('claude-login', logged,
                         'Claude Code logged in' if en else 'Claude Code zalogowany w terminalu',
                         ('Run `claude` in a terminal and sign in.' if en
                          else 'Wpisz w terminalu `claude`, wybierz logowanie kontem Claude i kliknij w przeglądarce.'),
                         'warn' if agy else 'error'))

    key = load_key()
    out.append(check('elevenlabs-key', key,
                     'ElevenLabs key (live transcription)' if en else 'Klucz ElevenLabs (transkrypcja na żywo)',
                     ('Optional: add ELEVENLABS_API_KEY in Settings (⚙) or ~/.claude/.env to enable live transcription.' if en
                      else 'Opcjonalnie: dodaj klucz ELEVENLABS_API_KEY w Ustawieniach (⚙) albo w ~/.claude/.env, aby włączyć transkrypcję na żywo.'),
                     'warn'))
    if key and network:
        ok, why = elevenlabs(key)
        out.append(check('elevenlabs-api', ok,
                         'ElevenLabs API reachable' if en else 'ElevenLabs przyjmuje klucz (HTTPS działa)', why, 'warn'))

    out.append(check('uv', shutil.which('uv'), 'uv',
                     'Install uv: https://docs.astral.sh/uv/' if en else 'Zainstaluj uv: `brew install uv` (Mac) albo https://docs.astral.sh/uv/.'))
    out.append(check('ffmpeg', shutil.which('ffmpeg'),
                     'ffmpeg (long recordings)' if en else 'ffmpeg (długie nagrania)',
                     'Install ffmpeg: `brew install ffmpeg`.' if en else 'Zainstaluj ffmpeg: `brew install ffmpeg`.', 'warn'))
    out.append(check('chrome', chrome_found(),
                     'Google Chrome (live screen)' if en else 'Google Chrome (ekran na żywo)',
                     'Install Google Chrome for the best live recording experience.' if en else 'Zainstaluj Google Chrome dla najlepszego działania nagrywania.', 'warn'))

    if repo:
        code, url = run(['git', '-C', str(repo), 'remote', 'get-url', 'origin'])
        has = code == 0 and url.strip()
        out.append(check('git-remote', has,
                         'Git remote configured' if en else 'Repo klienta ma remote origin',
                         'No git remote configured.' if en else 'Repo nie ma remote origin (praca zostaje lokalnie).', 'warn'))
        if has and network:
            code, txt = run(['git', '-C', str(repo), 'ls-remote', '--heads', 'origin'], timeout=20)
            out.append(check('git-access', code == 0,
                             'Git remote reachable' if en else 'Dostęp do remote Git',
                             (('Git cannot reach remote: ' if en else 'Git nie może połączyć się z repo: ') + txt.strip()[:160]), 'warn'))
    return out


def main():
    as_json = '--json' in sys.argv
    repo = Path(__file__).resolve().parent.parent
    res = run_checks(repo)
    if as_json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        for r in res:
            mark = 'OK ' if r['ok'] else ('BŁĄD' if r['level'] == 'error' else 'UWAGA')
            print(f"{mark:5} {r['label']}" + (f"\n      → {r['fix']}" if r['fix'] else ''))
        bad = [r for r in res if not r['ok'] and r['level'] == 'error']
        print('\nWszystko gotowe.' if not bad else f'\nDo naprawy przed startem: {len(bad)}.')
    sys.exit(1 if any(not r['ok'] and r['level'] == 'error' for r in res) else 0)


if __name__ == '__main__':
    main()
