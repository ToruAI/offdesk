"""Run with uv run --with playwright==1.66.0 python -m unittest e2e.live."""
import json
import secrets
import subprocess
import tempfile
import threading
import unittest
from contextlib import contextmanager, ExitStack
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from tools.live import hosted, hosted_auth, server
from tools.ontology.graph import Graph
from tools.ontology.enums import TYPES
from tools import workspace
from tools.live.transcript_git import TranscriptGit


@contextmanager
def demo():
    """Real server, disposable graph, no credentials or agent subprocesses."""
    with tempfile.TemporaryDirectory() as tmp, patch.object(server, 'load_key', return_value=None):
        root = Path(tmp) / 'bakery'
        root.mkdir()
        (root / 'fde.json').write_text(json.dumps({'name': 'Demo Bakery', 'language': 'en'}))
        with Graph(workspace.graph_path(root)) as graph:
            source = graph.add_node('Morning interview', TYPES.SOURCE, {
                'kind': 'interview', 'body': 'Mia handles orders at the bakery.',
                'date': '2026-01-05', 'provenance': 'test', 'consent': True}).id
            process = graph.add_node('Orders', TYPES.ENTITY, {'category': 'process'},
                                     source=source, quote='orders').id
            for node in (source, process):
                graph.update_node(node, {'review': 'approved'})
            person = graph.add_node('Mia', TYPES.ENTITY, {'category': 'person'}, source=source, quote='Mia').id
            graph.link_node(person, process, 'OWNS', quote='Mia handles orders', source_id=source, review='proposed')
        with server.free_server(0) as srv:
            with patch.object(server.shutil, 'which', return_value=None):
                app = server.Live(root, srv.server_port)
            if not app.render_map():
                raise RuntimeError('Failed to render the test map')
            srv.RequestHandlerClass = server.make_handler(app)
            thread = threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True)
            thread.start()
            try:
                yield f'http://127.0.0.1:{srv.server_port}', app
            finally:
                srv.shutdown()
                thread.join()


class LiveBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(args=['--use-fake-device-for-media-stream',
                                               '--use-fake-ui-for-media-stream'])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.url, self.app = stack.enter_context(demo())
        self.page = page = self.browser.new_page(viewport={'width': 1440, 'height': 900}, color_scheme='light')
        stack.callback(page.close)
        page.set_default_timeout(6000)
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.url + '/') else r.abort())
        page.goto(self.url)
        expect(page.locator('#convList .conv-item')).to_have_count(1)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_thread_sources(self):
        p = self.page
        p.locator('#newConvBtn').click()
        rows = p.locator('#convList .conv-item')
        expect(rows).to_have_count(2)
        p.locator('#openLibrary').click()
        p.locator('#plus').click()
        p.locator('#types [data-a="1"]').click()
        p.locator('#caption').fill('Stock note')
        p.locator('#bodyText').fill('Restock flour on Friday')
        expect(p.locator('#attachNew')).to_be_checked()
        p.locator('#addSubmit').click()
        expect(p.locator('#addition')).to_be_hidden()
        p.keyboard.press('Escape')
        attachment = p.locator('#srcPane input[aria-label*="Stock note"]')
        expect(attachment).to_be_checked()
        p.locator('#convList [data-cid="main"]').click()
        expect(attachment).not_to_be_checked()
        p.locator('#convList .conv-item:not([data-cid="main"])').click()
        expect(attachment).to_be_checked()

    def test_decision_and_undo(self):
        p = self.page
        p.locator('#anNav').get_by_text('Morning interview').click()
        approve = p.locator('[data-an="approve"]')
        expect(approve).to_be_visible()
        expect(p.locator('#toast')).to_be_visible()
        self.assertTrue(p.evaluate('''() => document.querySelector('#toast').getBoundingClientRect().bottom
            <= document.querySelector('.an-foot').getBoundingClientRect().top'''))
        approve.click()
        undo = p.locator('#toast button')
        expect(undo).to_be_visible()
        with p.expect_response(lambda r: r.url.endswith('/proposals/undo')) as saved:
            undo.click()
        self.assertTrue(saved.value.ok)
        expect(approve).to_be_enabled()
        p.reload()
        p.locator('#anNav').get_by_text('Morning interview').click()
        expect(approve).to_be_visible()

    def test_stop_with_delayed_transcript_and_interrupted_upload(self):
        p = self.page
        # The fake Chromium microphone feeds the actual MediaRecorder. Hold the
        # transcript open until we have observed capture stop independently.
        p.route('**/static/stt.js', lambda r: r.fulfill(content_type='text/javascript', body='''
            export function startStt({stream}) {
                window.mic = stream.getAudioTracks()[0];
                return {level: () => 0, stop: () => new Promise(ok => {window.finishText = ok;})};
            }
        '''))
        uploads = []

        def interrupt(route):
            uploads.append(route.request.post_data_buffer)
            if len(uploads) == 1:
                route.abort()
            else:
                route.continue_()

        p.route('**/api/recording/audio?*', interrupt)
        p.reload()
        p.click('#audioPick'); p.click('#audioMenu [data-v="mic"]')  # the source is chosen in the menu by Record
        rec = p.locator('#rec')
        rec.click()
        expect(p.locator('#consentPrivacy')).to_be_visible()
        p.locator('#consentNo').click()
        self.assertIsNone(self.app.recording)
        rec.click()
        p.locator('#consentYes').click(delay=500)  # double-click guard
        expect(rec).to_have_attribute('aria-pressed', 'true')
        stamp = self.app.recording['stamp']
        p.wait_for_function("window.mic?.readyState === 'live'")
        # Wait for the first real chunk. Stopping before the encoder emits
        # any audio can produce a legitimate zero-byte recording.
        p.wait_for_event('requestfailed', predicate=lambda r: '/api/recording/audio?' in r.url, timeout=12000)
        with p.expect_response(lambda r: r.url.endswith('/api/recording/stop') and r.ok, timeout=16000):
            rec.click()
            p.wait_for_function("window.mic.readyState === 'ended' && !!window.finishText", timeout=1500)
            p.evaluate('window.finishText()')
        self.assertGreaterEqual(len(uploads), 2)
        self.assertTrue(uploads[0])
        self.assertEqual(uploads[0], uploads[1])
        self.assertIsNone(self.app.recording)
        self.assertGreater((self.app.client / 'raw' / f'{stamp}.webm').stat().st_size, 0)

    def test_hosted_resume_checks_client_identity(self):
        # A replaced folder may have the old slug. Only the matching recording
        # can leave IndexedDB, even from the multi-client landing page.
        password = secrets.token_urlsafe(24)
        with hosted.Server(('127.0.0.1', 0), None) as srv:
            origin = f'http://127.0.0.1:{srv.server_port}'
            clients = hosted.Clients(self.app.client.parent, srv.server_port)
            auth = hosted_auth.Auth(hosted_auth.hash_password(password))
            srv.RequestHandlerClass = hosted.make_gateway(auth, clients, [origin])
            thread = threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True)
            thread.start()
            self.addCleanup(srv.shutdown)
            p = self.page
            p.route(origin + '/**', lambda r: r.continue_())
            p.goto(origin)
            p.locator('#password').fill(password)
            p.locator('#loginForm button').click()
            expect(p.locator('#clientList')).to_contain_text('Demo Bakery')
            active = self.app.client_id
            p.evaluate('''async active => {
                const {pendingRecordings} = await import('/static/audio-buffer.js');
                await pendingRecordings();
                const db = await new Promise(resolve => {
                    const r = indexedDB.open('offdesk-audio');
                    r.onsuccess = () => resolve(r.result);
                });
                const tx = db.transaction(['recs', 'chunks'], 'readwrite');
                for (const client of ['previous-client', active]) {
                    const stamp = '2026-01-05-0900', id = client + '|' + stamp;
                    tx.objectStore('recs').put({id, base:'/c/bakery', client, stamp, type:'webm', bytes:1, ended:true});
                    tx.objectStore('chunks').put({id, offset:0, data:new Uint8Array([1]).buffer});
                }
                await new Promise(resolve => tx.oncomplete = resolve);
            }''', active)
            uploads = []

            def receive(route):
                uploads.append(route.request.headers.get('x-fde-client'))
                route.fulfill(json={'size': 1, 'ok': True})

            p.route(origin + '/c/bakery/api/recording/**', receive)
            with p.expect_response('**/recording/stop'):
                p.reload()
            p.wait_for_function('''async () => {
                const {pendingRecordings} = await import('/static/audio-buffer.js');
                const left = await pendingRecordings();
                return left.length === 1 && left[0].client === 'previous-client';
            }''')
            self.assertEqual(uploads, [active, active])
            srv.shutdown()
            thread.join()

    def test_transcript_only_on_this_computer_is_shown_until_it_is_saved(self):
        p, client = self.page, self.app.client
        remote = client.parent / 'remote.git'

        def git(*args):
            subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com', *args], cwd=client, check=True, capture_output=True)

        git('init', '-q', '-b', 'main')
        git('config', 'user.name', 'Test')
        git('config', 'user.email', 'test@example.com')
        git('commit', '-qm', 'start', '--allow-empty')
        git('remote', 'add', 'origin', str(remote))
        self.app.cfg['commit_transcripts'] = True
        keeper = self.app._transcripts = TranscriptGit(self.app)
        stamp = self.app.start_recording(True, 'Mia')['stamp']
        self.app.add_spans(stamp, [{'t0': 0, 't1': 900, 'text': 'Two hundred orders'}])
        self.app.stop_recording(stamp)
        notice = p.locator('#unsaved')
        expect(notice).to_be_hidden()
        self.assertFalse(keeper.check())  # there is no remote yet
        expect(notice).to_contain_text('only on this computer')
        p.set_viewport_size({'width': 390, 'height': 844})
        p.reload()
        expect(notice).to_be_visible()
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(remote)], check=True)
        self.assertTrue(keeper.check())
        expect(notice).to_be_hidden()
        expect(p.locator('#toast')).to_contain_text('Transcript saved')

    def test_map_and_mobile_theme(self):
        p = self.page
        p.locator('[data-p=map]').click()
        frame = p.frame_locator('#mapFrame')
        expect(frame.locator('#graph')).to_be_visible()
        expect(frame.locator('#graph')).to_contain_text('Orders')
        p.locator('#themeBtn').click()
        expect(frame.locator('html')).to_have_attribute('data-theme', 'dark')
        p.set_viewport_size({'width': 390, 'height': 844})
        p.reload()
        expect(p.locator('html')).to_have_attribute('data-theme', 'dark')
        p.locator('#navBurger').click()
        p.locator('#openLibrary').click()
        expect(p.locator('#plus')).to_be_visible()
        self.assertTrue(p.evaluate('document.documentElement.scrollWidth <= innerWidth'))


if __name__ == '__main__':
    with demo() as (url, _):
        print(url, flush=True)
        threading.Event().wait()
