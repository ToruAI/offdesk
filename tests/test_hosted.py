"""The hosted live screen over real HTTP: sign-in, ways around it, client separation, broken uploads."""
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from tools.live import audio_chunks, hosted, hosted_auth, proposer, server

PASSWORD = 'correct horse battery'
with patch.object(hosted_auth, 'SCRYPT', (2 ** 4, 8, 2)):
    HASH = hosted_auth.hash_password(PASSWORD)
ORIGIN = 'http://localhost:8510'
HOST = 'localhost:8510'


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class HostedTests(unittest.TestCase):
    trust_proxy = False

    def setUp(self):
        for p in (patch.object(hosted_auth, 'SCRYPT', (2 ** 4, 8, 2)),  # the real cost has its own test
                  patch.object(server.shutil, 'which', return_value=None),
                  patch.object(server.doctor, 'run_checks', return_value=[]),
                  patch.object(server, 'load_env_key', return_value=None),
                  patch.object(server.Live, 'render_map', return_value=True),
                  patch.object(server.Live, 'watch'),
                  patch('builtins.print')):
            p.start()
            self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.root = self.top / 'clients'
        for slug in ('acme', 'beta'):
            (self.root / slug / 'view' / 'tabs').mkdir(parents=True)
            (self.root / slug / 'fde.json').write_text(json.dumps({'name': slug.title(), 'language': 'en'}))
            (self.root / slug / 'view' / 'index.html').write_text(f'<p>map of {slug}</p>')
        (self.top / 'fde.json').write_text('{"name": "outside"}')
        self.clock = Clock()
        self.auth = hosted_auth.Auth(HASH, self.clock)
        self.clients = hosted.Clients(self.root, 8510)
        self.srv = hosted.Server(('127.0.0.1', 0), hosted.make_gateway(self.auth, self.clients, [ORIGIN], self.trust_proxy))
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def ask(self, method, path, body=None, cookie=None, **headers):
        h = {'Host': HOST}
        if method != 'GET':
            h['Origin'] = ORIGIN
        if cookie:
            h['Cookie'] = cookie
        h.update({k.replace('_', '-'): v for k, v in headers.items()})
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=10)
        self.addCleanup(c.close)
        c.request(method, path, body, {k: v for k, v in h.items() if v is not None})
        r = c.getresponse()
        r.text = r.read().decode()
        return r

    def login(self, password=PASSWORD, **kw):
        return self.ask('POST', '/login', urlencode({'password': password}), **kw)

    def signed_in(self):
        r = self.login()
        self.assertEqual((r.status, r.headers['Location']), (303, '/'))
        cookie = '; '.join(v.split(';')[0] for v in r.headers.get_all('Set-Cookie') if v.startswith(hosted.SESSION_COOKIE + '='))
        csrf = self.ask('GET', '/', cookie=cookie).text.split('data-token="')[1].split('"')[0]
        return cookie, csrf

    def post(self, path, body, who, **kw):
        if '/api/recording/' in path and 'X_FDE_Client' not in kw:
            kw['X_FDE_Client'] = self.clients.get(path.split('/')[2])[0].client_id
        data = body if isinstance(body, bytes) else json.dumps(body)
        return self.ask('POST', path, data, cookie=who[0], X_FDE_Token=who[1], **kw)

    # ---------- the door ----------
    def test_nothing_opens_without_a_session(self):
        for path in ('/api/clients', '/c/acme/api/state', '/c/acme/api/settings', '/c/acme/api/chat', '/c/acme/api/events',
                     '/c/acme/view/index.html', '/c/acme/view/tabs/x.html', '/c/acme/anything-new', '/api/state', '/view/index.html'):
            for cookie in (None, f'{hosted.SESSION_COOKIE}=guess', f'{hosted.SESSION_COOKIE}=', 'x=y'):
                r = self.ask('GET', path, cookie=cookie)
                self.assertEqual(r.status, 401, (path, cookie))
                self.assertNotIn('map of', r.text)
        for path in ('/', '/c/acme', '/c/acme/'):
            r = self.ask('GET', path)
            self.assertEqual((r.status, r.headers['Location'], r.text), (303, '/login', ''))
        for method in ('POST', 'DELETE'):
            for path in ('/c/acme/api/chat', '/c/acme/api/recording/start', '/c/acme/api/tabs/x.html', '/logout', '/c/acme/api/settings'):
                self.assertEqual(self.ask(method, path, '{}').status, 401, path)
        self.assertEqual(self.clients.open, {})  # no client was even started
        for method in ('PUT', 'HEAD', 'OPTIONS', 'PATCH'):
            self.assertEqual(self.ask(method, '/c/acme/api/state').status, 501)

    def test_open_paths_tell_nothing(self):
        self.assertEqual(self.ask('GET', '/healthz', Host='127.0.0.1:8470').text, 'ok')
        page = self.ask('GET', '/login').text
        self.assertNotIn('acme', page.lower())
        self.assertEqual(self.ask('GET', '/static/app.css').status, 200)
        for path in ('/static/login.html', '/static/../server.py', '/static/%2e%2e/server.py', '/static//etc/passwd', '/static/server.py'):
            self.assertEqual(self.ask('GET', path).status, 404, path)

    def test_session_cookie_and_headers(self):
        r = self.login()
        mine = [v for v in r.headers.get_all('Set-Cookie') if v.startswith(hosted.SESSION_COOKIE + '=')][0]
        for flag in ('HttpOnly', 'Secure', 'SameSite=Strict', 'Path=/;'):
            self.assertIn(flag, mine)
        self.assertNotIn('Domain', mine)
        cookie, csrf = self.signed_in()
        page = self.ask('GET', '/c/acme/', cookie=cookie)
        self.assertEqual(page.headers['X-Frame-Options'], 'SAMEORIGIN')
        self.assertIn(csrf, page.text)
        self.assertIn('data-base="/c/acme"', page.text)
        scripts = [page.text.index(f'src="/static/{n}.js"') for n in ('hosted', 'app')]
        self.assertEqual(scripts, sorted(scripts))  # the prefix must be in place before app.js asks for anything
        self.assertNotIn(self.clients.open['acme'][0].secret, page.text)
        view = self.ask('GET', '/c/acme/view/index.html', cookie=cookie)
        self.assertIn('map of acme', view.text)
        self.assertIn('sandbox allow-scripts', view.headers['Content-Security-Policy'])
        self.assertIn("default-src 'none'", view.headers['Content-Security-Policy'])

    def test_wrong_host_and_origin(self):
        who = self.signed_in()
        for host in ('evil.example', '127.0.0.1:8470', f'{HOST}.evil.example', ''):
            self.assertEqual(self.ask('GET', '/c/acme/api/state', cookie=who[0], Host=host).status, 403, host)
        for origin in ('https://evil.example', 'null', None, f'{ORIGIN}.evil.example', 'https://localhost:8510'):
            self.assertEqual(self.post('/c/acme/api/conversations', {}, who, Origin=origin).status, 403, origin)
            self.assertEqual(self.login(Origin=origin).status, 403, origin)

    def test_csrf_token_is_needed_and_is_per_session(self):
        a, b = self.signed_in(), self.signed_in()
        for token in ('', 'x', b[1], 'ż', self.clients.get('acme')[0].secret):
            self.assertEqual(self.post('/c/acme/api/conversations', {}, (a[0], token.encode().decode('latin-1'))).status, 403)
        self.assertEqual(self.ask('DELETE', '/c/acme/api/tabs/x.html', cookie=a[0]).status, 403)
        self.assertEqual(self.ask('POST', '/logout', 'token=x', cookie=a[0]).status, 403)
        self.assertEqual(self.post('/c/acme/api/conversations', {}, a).status, 201)

    def test_hidden_second_request_is_refused(self):
        who = self.signed_in()
        port = self.srv.server_address[1]
        inner = f'GET /c/acme/api/settings HTTP/1.1\r\nHost: {HOST}\r\nCookie: {who[0]}\r\n\r\n'
        for head in ('Transfer-Encoding: chunked', f'Content-Length: {len(inner)}', 'Content-Length: -1',
                     'Content-Length: 0\r\nContent-Length: 5', 'Content-Length: +5'):
            with socket.create_connection(('127.0.0.1', port), timeout=5) as s:
                s.sendall(f'GET /login HTTP/1.1\r\nHost: {HOST}\r\n{head}\r\n\r\n{inner}'.encode())
                got = b''
                try:
                    while chunk := s.recv(65536):
                        got += chunk
                except ConnectionResetError:
                    pass
            self.assertEqual(got.count(b'HTTP/1.1 '), 1, head)
            self.assertTrue(got.startswith(b'HTTP/1.1 400'), head)

    def test_strangers_get_one_request_per_connection(self):
        for path in ('/login', '/static/app.css', '/', '/c/acme/api/state'):
            with socket.create_connection(('127.0.0.1', self.srv.server_address[1]), timeout=5) as s:
                s.sendall(f'GET {path} HTTP/1.1\r\nHost: {HOST}\r\n\r\n'.encode() * 2)
                got = b''
                try:
                    while chunk := s.recv(65536):
                        got += chunk
                except ConnectionResetError:
                    pass
            self.assertEqual(got.count(b'HTTP/1.1 '), 1, path)

    def test_answers_on_one_connection_stay_apart(self):
        who = self.signed_in()
        paths = [('/api/clients', 'application/json'), ('/c/acme/', 'text/html'), ('/static/app.css', 'text/css'),
                 ('/c/beta/view/index.html', 'text/html'), ('/c/acme/api/settings', 'application/json'),
                 ('/c/beta/api/settings', 'application/json'), ('/static/app.js', 'text/javascript'), ('/', 'text/html')]
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=10)
        self.addCleanup(c.close)
        for path, kind in paths * 2:
            c.request('GET', path, headers={'Host': HOST, 'Cookie': who[0]})
            r = c.getresponse()
            body = r.read().decode()
            self.assertEqual((r.status, r.headers.get_all('Content-Type')[0].split(';')[0], len(r.headers.get_all('Content-Type'))),
                             (200, kind, 1), path)
            if path.endswith('settings'):
                self.assertEqual(json.loads(body)['client_name'].lower(), path.split('/')[2])

    # ---------- guessing ----------
    def test_guessing_is_slowed_down_but_the_owner_gets_in(self):
        r = self.login()
        device = [v.split(';')[0] for v in r.headers.get_all('Set-Cookie') if v.startswith(hosted.DEVICE_COOKIE)][0]
        codes = [self.login(f'wrong password {i}').status for i in range(6)]
        self.assertEqual(codes, [401] * 5 + [429])
        blocked = self.login()
        self.assertEqual(blocked.status, 429)  # even the right password waits
        self.assertEqual(blocked.headers['Retry-After'], '30')
        self.assertNotIn('Set-Cookie', blocked.headers)
        self.assertEqual(self.login(X_Forwarded_For='9.9.9.9').status, 429)  # an invented address does not help
        self.assertEqual(self.login(cookie=device).status, 303)  # the browser that signed in before
        self.assertEqual(self.login(cookie=device[:-2] + 'xx').status, 429)
        self.clock.now += 31
        self.assertEqual(self.login('wrong again').status, 401)
        self.assertEqual(self.login().headers['Retry-After'], '60')
        self.clock.now += 61
        self.assertEqual(self.login().status, 303)

    def test_common_limit_for_many_addresses(self):
        t = hosted_auth.Throttle(self.clock)
        waits = [t.attempt(f'ip:10.0.{i}.1', False) for i in range(60)]
        self.assertEqual(sum(w == 0 for w in waits), t.ALL_LIMIT)
        self.assertEqual(t.attempt('device:mine', True), 0)
        self.assertEqual(hosted_auth.network('2001:db8::1'), hosted_auth.network('2001:db8::ffff:1'))

    def test_parallel_guesses_count(self):
        codes = []
        ts = [threading.Thread(target=lambda: codes.append(self.login('wrong password').status)) for _ in range(12)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(codes.count(401), 5)

    def test_password_hash(self):
        with patch.object(hosted_auth, 'SCRYPT', (2 ** 16, 8, 2)):
            real = hosted_auth.hash_password(PASSWORD)
            self.assertNotIn('$', real)
            self.assertTrue(hosted_auth.verify_password(PASSWORD, real))
            self.assertFalse(hosted_auth.verify_password(PASSWORD + ' ', real))
            for bad in (PASSWORD, '', HASH, real[:-10]):  # plain text, nothing, too cheap, cut
                with self.assertRaises(ValueError):
                    hosted_auth.Auth(bad)
        with self.assertRaises(ValueError):
            hosted_auth.hash_password('short')

    # ---------- the end of a session ----------
    def test_sign_out_cuts_the_event_stream(self):
        cookie, csrf = self.signed_in()
        s = socket.create_connection(('127.0.0.1', self.srv.server_address[1]), timeout=5)
        self.addCleanup(s.close)
        s.sendall(f'GET /c/acme/api/events HTTP/1.1\r\nHost: {HOST}\r\nCookie: {cookie}\r\n\r\n'.encode())
        got = b''
        while b': hello' not in got:
            got += s.recv(4096)
        self.assertIn(b'X-Accel-Buffering: no', got)
        r = self.ask('POST', '/logout', urlencode({'token': csrf}), cookie=cookie)
        self.assertEqual((r.status, r.headers['Location']), (303, '/login'))
        self.assertEqual(s.recv(4096), b'')  # closed now, not at the next event
        self.assertEqual(self.ask('GET', '/c/acme/api/state', cookie=cookie).status, 401)

    def test_sessions_expire(self):
        cookie, _ = self.signed_in()
        self.clock.now += hosted_auth.IDLE - 10
        self.assertEqual(self.ask('GET', '/api/clients', cookie=cookie).status, 200)
        self.clock.now += hosted_auth.IDLE + 1
        self.assertEqual(self.ask('GET', '/api/clients', cookie=cookie).status, 401)
        cookie, _ = self.signed_in()
        for _ in range(int(hosted_auth.LIFETIME / 36000) + 1):  # busy all week
            self.clock.now += 36000
            last = self.ask('GET', '/api/clients', cookie=cookie).status
        self.assertEqual(last, 401)
        self.auth.sweep()
        self.assertEqual(self.auth.sessions, {})

    # ---------- clients ----------
    def test_pending_audio_for_another_client_with_the_same_stamp_is_refused(self):
        who = self.signed_in()
        stamp = json.loads(self.post('/c/acme/api/recording/start', {'consent': True}, who).text)['stamp']
        path = f'/c/acme/api/recording/audio?stamp={stamp}&offset=0&type=webm'
        self.assertEqual(self.post(path, b'unknown', who, X_FDE_Client=None).status, 400)
        wrong = self.clients.get('beta')[0].client_id
        self.assertEqual(self.post(path, b'wrong', who, X_FDE_Client=wrong).status, 400)
        self.assertFalse((self.root / 'acme' / 'raw' / f'{stamp}.webm').exists())
        right = self.clients.get('acme')[0].client_id
        self.assertEqual(self.post(path, b'right', who, X_FDE_Client=right).status, 200)
        (self.root / 'acme/raw/live/client-id').write_text('replacement')
        self.assertEqual(self.post(path, b'old', who, X_FDE_Client=right).status, 400)

    def test_clients_do_not_mix(self):
        who = self.signed_in()
        stamp = json.loads(self.post('/c/acme/api/recording/start', {'consent': True}, who).text)['stamp']
        self.post('/c/acme/api/recording/transcript', {'stamp': stamp, 'spans': [{'t0': 0, 't1': 5, 'text': 'secret of acme', 'id': '1'}]}, who)
        listing = json.loads(self.ask('GET', '/api/clients', cookie=who[0]).text)['clients']
        self.assertEqual([(c['slug'], c['recording']) for c in listing], [('acme', True), ('beta', False)])
        beta = self.ask('GET', '/c/beta/api/state', cookie=who[0]).text
        self.assertNotIn('secret of acme', beta)
        self.assertIsNone(json.loads(beta)['recording'])
        self.assertIn('secret of acme', self.ask('GET', '/c/acme/api/state', cookie=who[0]).text)
        r = self.post(f'/c/beta/api/recording/audio?stamp={stamp}&offset=0&type=webm', b'acme audio', who)
        self.assertEqual(r.status, 400)
        self.assertEqual(list((self.root / 'beta' / 'raw').glob('*.*')), [])
        for path in ('/api/state', '/view/index.html', '/api/events'):  # no address without a client
            self.assertEqual(self.ask('GET', path, cookie=who[0]).status, 404)

    def test_the_browser_gets_an_identifier_of_the_client_and_no_path(self):
        cookie, _ = self.signed_in()
        pages = {slug: self.ask('GET', f'/c/{slug}/', cookie=cookie).text for slug in ('acme', 'beta')}
        ids = {slug: re.search(r'name="fde-client" content="([0-9a-f]{20})"', page).group(1) for slug, page in pages.items()}
        self.assertNotEqual(ids['acme'], ids['beta'])
        clients = json.loads(self.ask('GET', '/api/clients', cookie=cookie).text)['clients']
        self.assertEqual({c['slug']: c['client_id'] for c in clients}, ids)
        again = server.Live.client_id.func(Mock(client=self.root / 'acme', live=self.root / 'acme' / 'raw' / 'live'))
        self.assertEqual(again, ids['acme'])  # the same after a restart
        shutil.copytree(self.root / 'acme', self.top / 'copy' / 'acme')  # a copy under the same name is another client
        copy = self.top / 'copy' / 'acme'
        self.assertNotEqual(server.Live.client_id.func(Mock(client=copy, live=copy / 'raw' / 'live')), ids['acme'])
        state = self.ask('GET', '/c/acme/api/state', cookie=cookie).text
        for text in (*pages.values(), state, self.ask('GET', '/c/acme/api/settings', cookie=cookie).text):
            self.assertNotIn(str(self.root), text)

    def test_paths_cannot_leave_the_clients_folder(self):
        who = self.signed_in()
        (self.root / 'linked').symlink_to(self.top)
        (self.root / 'sly').mkdir()
        (self.root / 'sly' / 'fde.json').write_text('{}')
        (self.root / 'sly' / 'raw').symlink_to(self.root / 'acme')
        (self.root / 'plain').mkdir()
        (self.root / 'beta' / 'view' / 'tabs' / 'leak.html').symlink_to(self.root / 'acme' / 'fde.json')
        self.assertEqual(sorted(self.clients.folders()), ['acme', 'beta'])
        for slug in ('..', '.', '%2e%2e', '..%2f..', 'linked', 'sly', 'plain', 'nope', 'acme%2f..%2fbeta', 'acme\\..', 'ACME '.strip() + '.'):
            r = self.ask('GET', f'/c/{slug}/api/state', cookie=who[0])
            self.assertEqual(r.status, 404, slug)
        for rest in ('view/tabs/leak.html', 'view/tabs/../../fde.json', 'view/tabs/%2e%2e%2ffde.json', 'fde.json', '../acme/fde.json', '/etc/passwd'):
            self.assertEqual(self.ask('GET', f'/c/beta/{rest}', cookie=who[0]).status, 404, rest)
        for stamp in ('../../x', '2026-01-01-1000/../x', '', '2026-01-01-1000%2f..'):
            self.assertEqual(self.post(f'/c/beta/api/recording/audio?stamp={stamp}&offset=0&type=webm', b'x', who).status, 400)

    # ---------- recording ----------
    def test_consent_stays_required(self):
        who = self.signed_in()
        for body in ({}, {'consent': False}, {'consent': 'true'}):
            self.assertEqual(self.post('/c/acme/api/recording/start', body, who).status, 400)
        for q in ('stamp=2026-01-01-1000', 'stamp=2026-01-01-1000&offset=0&type=webm'):
            self.assertEqual(self.post(f'/c/acme/api/recording/audio?{q}', b'x', who).status, 400)
        self.assertEqual([p.name for p in (self.root / 'acme' / 'raw').iterdir()], ['live'])

    def test_audio_survives_a_broken_connection(self):
        who = self.signed_in()
        stamp = json.loads(self.post('/c/acme/api/recording/start', {'consent': True}, who).text)['stamp']

        def piece(offset, data, kind='webm'):
            r = self.post(f'/c/acme/api/recording/audio?stamp={stamp}&offset={offset}&type={kind}', data, who)
            return r.status, json.loads(r.text).get('size')
        f = self.root / 'acme' / 'raw' / f'{stamp}.webm'
        self.assertEqual(piece(0, b'aaaa'), (200, 4))
        self.assertEqual(piece(0, b'aaaa'), (200, 4))  # the answer got lost, the page repeats
        self.assertEqual(piece(8, b'cccc'), (409, 4))  # a piece is missing in between
        self.assertEqual(piece(4, b'bbbb'), (200, 8))
        f.write_bytes(b'aaaabbbbcc')  # the server died in the middle of a write
        self.assertEqual(piece(8, b'cccc'), (200, 12))
        self.assertEqual(piece(0, b'x', 'mp4')[0], 400)
        app = self.clients.get('acme')[0]
        app.stop_recording(stamp)  # stopped from the computer while the phone was offline
        self.assertFalse(audio_chunks.complete(app, stamp))
        self.assertEqual(piece(12, b'dd'), (200, 14))
        self.assertEqual(self.post('/c/acme/api/recording/stop', {'stamp': stamp, 'bytes': 20}, who).status, 409)
        self.assertEqual(self.post('/c/acme/api/recording/stop', {'stamp': stamp, 'bytes': 14}, who).status, 200)
        self.assertTrue(audio_chunks.complete(app, stamp))
        f.write_bytes(b'rewritten by ffmpeg')
        self.assertEqual(piece(12, b'dd'), (200, 14))  # late repeat after closing
        self.assertEqual(piece(14, b'ee')[0], 400)
        self.assertEqual(f.read_bytes(), b'rewritten by ffmpeg')

    def test_clearing_and_recording_again_in_the_same_minute(self):
        who = self.signed_in()

        def record(data):
            stamp = json.loads(self.post('/c/acme/api/recording/start', {'consent': True}, who).text)['stamp']
            r = self.post(f'/c/acme/api/recording/audio?stamp={stamp}&offset=0&type=webm', data, who)
            self.assertEqual(json.loads(r.text), {'ok': True, 'size': len(data)})
            self.assertEqual(self.post('/c/acme/api/recording/stop', {'stamp': stamp, 'bytes': len(data)}, who).status, 200)
            return self.root / 'acme' / 'raw' / f'{stamp}.webm'
        test = record(b'microphone test')
        self.assertEqual(self.post('/c/acme/api/transcript/clear', {}, who).status, 200)
        real = record(b'the real meeting, much longer than the test')
        self.assertNotEqual(test, real)
        self.assertEqual(real.read_bytes(), b'the real meeting, much longer than the test')

    def test_mp4_from_a_phone_and_repeated_lines(self):
        who = self.signed_in()
        stamp = json.loads(self.post('/c/acme/api/recording/start', {'consent': True}, who).text)['stamp']
        self.assertEqual(self.post(f'/c/acme/api/recording/audio?stamp={stamp}&offset=0&type=mp4', b'mp4', who).status, 200)
        raw = self.root / 'acme' / 'raw'
        self.assertEqual((raw / f'{stamp}.m4a').read_bytes(), b'mp4')
        self.assertIn(f'raw/{stamp}.m4a', (raw / 'live' / f'{stamp}.md').read_text())
        span = {'stamp': stamp, 'spans': [{'t0': 0, 't1': 9, 'text': 'once', 'id': 'abc'}]}
        added = [json.loads(self.post('/c/acme/api/recording/transcript', span, who).text)['added'] for _ in range(2)]
        self.assertEqual(added, [1, 0])

    # ---------- the agent ----------
    def test_agent_has_no_shell_and_stays_in_the_client_folder(self):
        (self.root / '.claude').mkdir()  # a parent that the local screen would take for the repository
        app = self.clients.get('acme')[0]
        self.assertEqual(app.repo, self.root / 'acme')
        app.claude = '/bin/claude'
        for scope in ('main', 'map', 'tab-x'):
            cmd = app.chat_cmd({'session_id': 'x', 'started': False}, scope)
            allowed = cmd[cmd.index('--allowedTools') + 1:cmd.index('--disallowedTools')]
            self.assertTrue(allowed)
            self.assertFalse([t for t in allowed if not t.startswith(('mcp__offdesk__', 'Edit(./view/tabs/', 'Write(./view/tabs/'))], scope)
            for flag in ('--restricted', '--strict-mcp-config'):
                self.assertIn(flag, cmd)
            self.assertEqual(cmd[cmd.index('--tools') + 1], 'Read,Glob,Grep,Edit,Write')
        with self.assertRaises(RuntimeError):  # a Claude Code without --restricted is not started
            app.start_chat('hi')
        app.agy = None
        with self.assertRaises(RuntimeError):
            app.update_settings({'agent_backend': 'agy'})

    def test_agent_environment(self):
        with patch.dict(os.environ, {'CLAUDE_CODE_OAUTH_TOKEN': 't', 'CLAUDECODE': '1'}):
            self.assertNotIn('CLAUDE_CODE_OAUTH_TOKEN', server.child_env())
            with patch.object(server, 'KEEP_ENV', {'CLAUDE_CODE_OAUTH_TOKEN'}):
                env = server.child_env()
        self.assertEqual(env['CLAUDE_CODE_OAUTH_TOKEN'], 't')
        self.assertNotIn('CLAUDECODE', env)


    def test_web_checks_on_the_server_only_search(self):
        app = self.clients.get('acme')[0]
        app.claude, app.claude_help = '/bin/claude', '--tools --strict-mcp-config --safe-mode --system-prompt'
        for second in (False, True):
            cmd = app.copilot.check_cmd(second)
            self.assertEqual(cmd[cmd.index('--tools') + 1], 'WebSearch')
            self.assertEqual(cmd[cmd.index('--allowedTools') + 1:], ['WebSearch'])
            self.assertNotIn('WebFetch', ' '.join(cmd))  # it would fetch from inside the server's network
        with patch.dict(os.environ, {'CLAUDE_CODE_OAUTH_TOKEN': 't', 'ELEVENLABS_API_KEY': 'k', 'OFFDESK_X_SECRET': 's'}), \
                patch.object(server, 'KEEP_ENV', {'CLAUDE_CODE_OAUTH_TOKEN'}):
            env = app.copilot.env()
        self.assertEqual(env['CLAUDE_CODE_OAUTH_TOKEN'], 't')  # without it the checks could not sign in
        self.assertFalse({'ELEVENLABS_API_KEY', 'OFFDESK_X_SECRET'} & set(env))

    def test_after_visit_agent_keeps_to_its_client(self):
        app, handler = self.clients.get('acme')
        app.claude = '/bin/claude'
        agent = proposer.Proposer(app, Mock(), popen=Mock(side_effect=RuntimeError('stop here')))
        cmd = agent.command()
        self.assertEqual(cmd[cmd.index('--tools') + 1], '')
        mcp = json.loads(cmd[cmd.index('--mcp-config') + 1])['mcpServers']
        self.assertEqual(mcp['offdesk']['args'], ['-m', 'tools.mcp', str(self.root / 'acme'), '--proposals'])
        agent.prompt = Mock(return_value='')
        agent.source = Mock(return_value={'id': 'x', 'name': 'x', 'body': ''})
        with patch.dict(os.environ, {'CLAUDE_CODE_OAUTH_TOKEN': 't'}), patch.object(server, 'KEEP_ENV', {'CLAUDE_CODE_OAUTH_TOKEN'}):
            agent.start('x', wait=True)
        call = agent.popen.call_args.kwargs
        self.assertEqual((call['cwd'], call['env']['CLAUDE_CODE_OAUTH_TOKEN']), (self.root / 'acme', 't'))

    # ---------- questions, web checks and analysis of one client ----------
    def test_new_routes_need_a_session_and_a_token(self):
        who = self.signed_in()
        for path in ('/api/analysis/overview', '/api/analysis/recordings', '/api/state'):
            self.assertEqual(self.ask('GET', f'/c/acme{path}').status, 401, path)
            self.assertEqual(self.ask('GET', f'/c/acme{path}', cookie=who[0]).status, 200, path)
        for path in ('/api/goal', '/api/research', '/api/research/x', '/api/settings', '/api/analysis/run', '/api/analysis/questions',
                     '/api/analysis/recordings/upload?name=a.webm'):
            self.assertEqual(self.ask('POST', f'/c/acme{path}', '{}').status, 401, path)
            self.assertEqual(self.post(f'/c/acme{path}', {}, (who[0], 'wrong')).status, 403, path)
        self.assertEqual(self.clients.get('acme')[0].copilot.goal()['text'], '')

    def test_goal_settings_facts_and_analysis_do_not_mix(self):
        who = self.signed_in()
        self.assertEqual(self.post('/c/acme/api/goal', {'text': 'goal of acme'}, who).status, 200)
        self.assertFalse(self.clients.get('acme')[0].copilot.enabled)
        settings = {'research': True, 'research_model': 'opus', 'analysis_model': 'haiku'}
        self.assertEqual(self.post('/c/acme/api/settings', settings, who).status, 200)
        acme, beta = (self.clients.get(c)[0] for c in ('acme', 'beta'))
        fact = acme.copilot.update('f1', term='Lantern Pier', status='done', fact='A fact.', main=False)
        self.assertEqual(self.post('/c/beta/api/research/f1', {'main': True}, who).status, 404)
        self.assertEqual(self.post('/c/acme/api/research/f1', {'main': True}, who).status, 200)
        self.assertTrue(acme.copilot.items()[0]['main'], fact)
        state = {c: json.loads(self.ask('GET', f'/c/{c}/api/state', cookie=who[0]).text) for c in ('acme', 'beta')}
        self.assertEqual([state[c]['copilot']['goal']['text'] for c in state], ['goal of acme', ''])
        self.assertEqual([state[c]['copilot']['research']['enabled'] for c in state], [True, False])
        self.assertEqual([len(state[c]['copilot']['research']['items']) for c in state], [1, 0])
        self.assertEqual([state[c]['settings']['research_model'] for c in state], ['opus', 'sonnet'])
        self.assertIsNot(acme.copilot, beta.copilot)
        self.assertEqual(hosted.HostedLive(acme.client, 0).copilot.settings()['research_model'], 'opus')  # survives a restart
        self.assertEqual(self.post('/c/acme/api/analysis/recordings/upload?name=visit.webm', b'audio', who).status, 201)
        recordings = {c: json.loads(self.ask('GET', f'/c/{c}/api/analysis/recordings', cookie=who[0]).text)['recordings'] for c in ('acme', 'beta')}
        rid = recordings['acme'][0]['id']
        self.assertEqual(recordings['beta'], [])
        self.assertEqual(self.ask('GET', f'/c/acme/api/analysis/recordings/{rid}/audio', cookie=who[0]).text, 'audio')
        self.assertEqual(self.ask('GET', f'/c/beta/api/analysis/recordings/{rid}/audio', cookie=who[0]).status, 404)
        (self.root / 'beta' / 'raw' / 'stolen.webm').symlink_to(next((self.root / 'acme' / 'raw').glob('*.webm')))
        self.assertEqual(json.loads(self.ask('GET', '/c/beta/api/analysis/recordings', cookie=who[0]).text)['recordings'], [])


class BehindProxyTests(HostedTests):
    trust_proxy = True

    def test_guessing_is_slowed_down_but_the_owner_gets_in(self):
        for i in range(5):  # the visitor invents a new address each time; the proxy adds the real one
            self.login('wrong password', X_Forwarded_For=f'10.0.0.{i}, 203.0.113.5')
        self.assertEqual(self.login(X_Forwarded_For='1.1.1.1, 203.0.113.5').status, 429)
        self.assertEqual(self.login(X_Forwarded_For='198.51.100.7').status, 303)


class StartTests(unittest.TestCase):
    def start(self, *args, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith('OFFDESK_')}
        return subprocess.run([sys.executable, str(server.HERE / 'hosted.py'), *args], env={**base, **env},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)

    def test_refuses_to_start_unsafe(self):
        with tempfile.TemporaryDirectory() as d:
            good = {'OFFDESK_PASSWORD_HASH': 'scrypt:65536:8:2:' + 'A' * 22 + ':' + 'A' * 43}
            for host in ('0.0.0.0', '127.0.0.1'):
                r = self.start(d, '--host', host, '--url', 'https://x.example')
                self.assertNotEqual(r.returncode, 0)
                self.assertIn('refusing to start', r.stderr)
            self.assertIn('password hash', self.start(d, '--url', 'https://x.example', OFFDESK_PASSWORD_HASH='hunter2').stderr)
            for url in ('http://x.example', 'x.example', 'https://x.example/app', ''):
                self.assertNotEqual(self.start(d, '--url', url, **good).returncode, 0, url)
            self.assertIn('No folder', self.start(d + '/nope', '--url', 'https://x.example', **good).stderr)

    def test_local_screen_has_no_public_address(self):
        srv = server.free_server(0)
        self.addCleanup(srv.server_close)
        self.assertEqual(srv.server_address[0], '127.0.0.1')
        r = subprocess.run([sys.executable, str(server.HERE / 'server.py'), '--host', '0.0.0.0', 'x'], capture_output=True, text=True, timeout=30)
        self.assertIn('unrecognized arguments', r.stderr)


if __name__ == '__main__':
    unittest.main()
