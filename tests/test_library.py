"""Client sources and threads of the live screen: what the list shows, what one message carries, what may be removed.
No network; the agent is a small script that writes down the prompt it got."""
import http.client
import io
import json
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from tools import workspace
from tools.live import hosted, server
from tools.live.analysis_common import ApiError
from tools.live.library import ITEM_CHARS, Library
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph

AGENT = '''#!{python}
import json, sys, time
from pathlib import Path
here = Path({log!r})
args = sys.argv[1:]
if '--help' in args:
    print('--restricted'); sys.exit()
prompt = sys.stdin.read()
n = len(list(here.glob('prompt-*')))
(here / f'prompt-{{n:03d}}.json').write_text(json.dumps({{'prompt': prompt, 'args': args}}))
while (here / 'hold').exists():
    time.sleep(.02)
print(json.dumps({{'type': 'system', 'subtype': 'init'}}), flush=True)
print(json.dumps({{'type': 'result', 'result': 'ok', 'total_cost_usd': 0}}), flush=True)
'''


class Case(unittest.TestCase):
    app_class = server.Live

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve()
        self.client = self.top / 'client'
        (self.client / 'raw').mkdir(parents=True)
        (self.client / 'fde.json').write_text('{"name": "Piekarnia Próbna", "language": "pl"}')
        self.log = self.top / 'log'
        self.log.mkdir()
        agent = self.top / 'claude'
        agent.write_text(textwrap.dedent(AGENT).format(python=sys.executable, log=str(self.log)))
        agent.chmod(0o755)
        for p in (patch.object(server.doctor, 'run_checks', return_value=[]), patch.object(server, 'load_env_key', return_value=None),
                  patch.object(server.shutil, 'which', side_effect=lambda name: str(agent) if name == 'claude' else None),
                  patch.object(server.Live, 'render_map', return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        with Graph(workspace.graph_path(self.client)) as g:
            self.source = g.add_node('Rozmowa z Anną', TYPES.SOURCE, {
                'kind': 'interview', 'consent': True, 'date': '2026-12-01', 'provenance': 'raw/rozmowa.m4a',
                'body': '[00:00] Anna: Chleb wraca ze sklepów.'}).id
        self.app = self.app_class(self.client, 0)
        self.app.copilot.enabled = False
        patcher = patch.object(type(self.app.copilot), 'on_message', return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.lib = self.app.library

    def serve(self):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), server.make_handler(self.app))
        srv.daemon_threads = True
        self.app.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def ask(self, method, path, body=None, token=True):
        c = http.client.HTTPConnection('127.0.0.1', self.app.port, timeout=10)
        self.addCleanup(c.close)
        data = body if isinstance(body, bytes) or body is None else json.dumps(body)
        c.request(method, path, data, {'X-FDE-Token': self.app.secret} if token else {})
        r = c.getresponse()
        r.data = r.read()
        return r

    def post(self, path, **body):
        r = self.ask('POST', path, body)
        return r.status, json.loads(r.data)

    def prompts(self, n):
        """The first n prompts the agent got, once it has answered them."""
        end = time.time() + 10
        while time.time() < end and (len(list(self.log.glob('prompt-*'))) < n or self.app.busy_scopes()):
            time.sleep(.02)
        out = [json.loads(f.read_text())['prompt'] for f in sorted(self.log.glob('prompt-*'))]
        self.assertEqual(len(out), n)
        return out

    def refused(self, code, fn, *args):
        with self.assertRaises(ApiError) as stopped:
            fn(*args)
        self.assertEqual(stopped.exception.code, code)

    def record(self, stamp_scope, text='W piątek zostaje sto bochenków.'):
        stamp = self.app.start_recording(True, '', stamp_scope)['stamp']
        self.app.add_spans(stamp, [{'t0': 4000, 't1': 6000, 'text': text}])
        (self.client / 'raw' / f'{stamp}.webm').write_bytes(b'x')
        return stamp


class ListTests(Case):
    def test_one_entry_per_material_and_old_folders_need_nothing(self):
        (self.client / 'raw' / 'rozmowa.m4a').write_bytes(b'audio')
        before = sorted(p for p in self.client.rglob('*') if 'graph' not in p.parts)
        listing = self.lib.listing()
        self.assertEqual([(i['ref'], i['title'], i['source_id']) for i in listing['items']], [('rec:rozmowa.m4a', 'Rozmowa z Anną', self.source)])
        self.assertEqual((listing['threads'], listing['favourites'], listing['folder']), ({}, [], 0))
        self.assertEqual(sorted(p for p in self.client.rglob('*') if 'graph' not in p.parts), before)  # looking writes nothing
        self.app.start_chat('cześć')
        self.assertNotIn('attached', self.prompts(1)[0])

    def test_backstage_files_stay_in_one_group(self):
        raw = self.client / 'raw'
        for folder, ext in (('krs/odpisy', 'xml'), ('krs/zrzuty', 'json'), ('logi', 'log')):
            (raw / folder).mkdir(parents=True)
            for i in range(130):
                (raw / folder / f'{i:03d}.{ext}').write_text('{}')
        for junk in ('chrome-profile/Default/a.json', 'przegladarka/Local State', 'przegladarka/Default/b.json', '.cache/c.json',
                     'zrzut/node_modules/d.json', 'repo/package.json', 'repo/e.json', '.ukryty.json'):
            (raw / junk).parent.mkdir(parents=True, exist_ok=True)
            (raw / junk).write_text('{}')
        (raw / 'Cennik od klienta.pdf').write_bytes(b'%PDF-1.4')
        listing = self.lib.listing()
        self.assertEqual([i['ref'] for i in listing['items']], [f'source:{self.source}'])
        self.assertEqual(listing['folder'], 391)
        group = self.lib.folder()
        self.assertEqual(group['count'], 391)
        self.assertEqual([(g['folder'], len(g['items'])) for g in group['groups']],
                         [('raw', 1), ('raw/logi', 130), ('raw/krs/odpisy', 130), ('raw/krs/zrzuty', 130)])
        self.assertEqual(group['groups'][0]['items'][0]['title'], 'Cennik od klienta.pdf')  # put there by hand: first in the group
        self.lib.attach('main', 'file:raw/krs/odpisy/007.xml')
        self.lib.favourite('file:raw/Cennik od klienta.pdf')
        listing = self.lib.listing()
        self.assertEqual({i['ref'] for i in listing['items']},
                         {f'source:{self.source}', 'file:raw/krs/odpisy/007.xml', 'file:raw/Cennik od klienta.pdf'})
        self.assertEqual((listing['folder'], self.lib.folder()['count']), (389, 389))

    def test_meeting_keeps_its_place_while_it_becomes_a_source(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv)
        self.assertEqual(self.app.recording['scope'], conv)
        self.lib.attach('main', f'source:{self.source}')  # another thread is open meanwhile
        self.app.stop_recording(stamp)
        self.assertEqual(self.lib.listing()['threads'], {'main': [f'source:{self.source}'], conv: [f'rec:{stamp}']})
        self.assertIn('sto bochenków', self.lib.preview(f'rec:{stamp}')['text'])
        with Graph(workspace.graph_path(self.client)) as g:
            sid = g.add_node('Rozmowa o zwrotach', TYPES.SOURCE, {'kind': 'interview', 'consent': True, 'date': '2026-12-17',
                                                                  'provenance': f'raw/{stamp}.webm', 'body': 'Pełny zapis'}).id
        listing = self.lib.listing()
        self.assertEqual(listing['threads'][conv], [f'rec:{stamp}'])
        self.assertEqual([i['source_id'] for i in listing['items'] if i['ref'] == f'rec:{stamp}'], [sid])
        self.assertEqual(self.lib.preview(f'source:{sid}')['text'], 'Pełny zapis')

    def test_recording_of_a_removed_thread_stays_in_the_library(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv)
        self.app.delete_conversation(conv)
        self.app.stop_recording(stamp)
        self.assertEqual(self.lib.listing()['threads'], {})
        self.assertEqual([i['ref'] for i in self.lib.listing()['items']].count(f'rec:{stamp}'), 1)

    def test_a_talk_recorded_here_is_a_draft_without_a_second_transcription(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv, 'Mikrofon: Ile zwrotów?')
        self.app.add_spans(stamp, [{'t0': 9000, 't1': 9500, 'text': 'Komputer: Sto w miesiącu.'}])
        self.app.stop_recording(stamp)
        rec = next(r for r in self.lib.recordings.list() if stamp in r['file'])
        self.assertEqual(rec['status'], 'draft')  # no "Transcribe (paid)" step
        draft = self.lib.recordings.draft(rec['id'])
        self.assertEqual([(s['speaker'], s['text']) for s in draft['segments']][-1], ('speaker_1', 'Sto w miesiącu.'))
        self.assertEqual((draft['live'], draft['speakers']['speaker_0']['me'], draft['speakers']['speaker_1']['me']), (True, True, False))
        self.app.add_spans(stamp, [{'t0': 9900, 't1': 9990, 'text': 'Mikrofon: Dziękuję.'}])  # a late line still gets in
        self.lib.recordings.list()
        self.assertIn('Dziękuję.', [s['text'] for s in self.lib.recordings.draft(rec['id'])['segments']])

    def test_a_talk_is_saved_automatically_without_personal_data(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv, 'Mikrofon: Ile zwrotów?')
        self.app.add_spans(stamp, [{'t0': 9000, 't1': 9500, 'text': 'Komputer: Sto w miesiącu, pisz na jan@example.com albo 600 700 800.'}])
        self.app.stop_recording(stamp)
        rec = next(r for r in self.lib.recordings.list() if stamp in r['file'])
        self.assertTrue(self.lib.recordings.draft(rec['id'])['flags'])
        saved = self.lib.recordings.auto(rec['id'])
        self.assertEqual(saved['cut'], 2)
        with Graph(workspace.graph_path(self.client), read_only=True) as g:
            row = g.query('MATCH (s:source {id: $id}) RETURN s.body AS body, s.consent AS consent, s.review AS review', {'id': saved['source_id']})[0]
        self.assertIn('Sto w miesiącu', row['body'])
        self.assertNotIn('example.com', row['body'])
        self.assertNotIn('600 700 800', row['body'])
        self.assertEqual((row['consent'], row['review']), (True, 'approved'))
        rec = next(r for r in self.lib.recordings.list() if stamp in r['file'])
        self.assertEqual((rec['status'], rec['auto'], rec['source_id']), ('saved', True, saved['source_id']))
        self.assertEqual(self.lib.recordings.auto(rec['id'])['source_id'], saved['source_id'])  # a second click saves nothing twice

    def test_recording_is_removed_until_the_map_quotes_it(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv)
        self.app.stop_recording(stamp)
        ref = f'rec:{stamp}'
        self.assertTrue(next(i for i in self.lib.listing()['items'] if i['ref'] == ref)['removable'])
        out = self.lib.remove(ref)
        self.assertEqual((out['undo'], out['threads']), (False, {}))
        self.assertNotIn(ref, [i['ref'] for i in out['items']])
        self.assertFalse(list((self.client / 'raw' / 'live').glob(f'{stamp}.*')))
        self.assertTrue(list((self.client / 'raw' / 'library' / 'removed-recordings').rglob(f'{stamp}.*')))  # moved aside, not erased
        stamp = self.record(conv)
        self.app.stop_recording(stamp)
        with Graph(workspace.graph_path(self.client)) as g:
            g.add_node('Rozmowa o zwrotach', TYPES.SOURCE, {'kind': 'interview', 'consent': True, 'date': '2026-12-17',
                                                            'provenance': f'raw/{stamp}.webm', 'body': 'Pełny zapis'})
        self.refused('source_cited', self.lib.remove, f'rec:{stamp}')

    def test_recording_goes_to_a_known_thread_or_does_not_start(self):
        for scope in ('conv-gone', 'map', '', '../x'):
            with self.assertRaises(ApiError) as e:
                self.app.start_recording(True, '', scope)
            self.assertEqual(e.exception.code, 'thread_gone')
        self.assertEqual((self.app.recording, list((self.client / 'raw' / 'live').glob('2*'))), (None, []))
        self.serve()
        self.assertEqual(self.post('/api/recording/start', consent=True, scope='conv-gone')[0], 409)
        self.assertEqual(self.post('/api/recording/start', consent=True)[1]['scope'], 'main')  # a page from before this version

    def test_recording_nobody_closed_is_found_after_a_restart(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv)
        app = self.app_class(self.client, 0)  # the server died and started again
        marker = app.live / f'{stamp}.audio.json'
        marker.write_text('{"type": "webm", "bytes": null}')
        self.assertEqual(app.library.listing()['threads'], {})  # its audio is still arriving
        with patch('tools.live.library.STILL_COMING_S', -1):
            self.assertEqual(app.library.listing()['threads'], {conv: [f'rec:{stamp}']})
        app.stop_recording(stamp)
        self.assertEqual(app.library.listing()['threads'], {conv: [f'rec:{stamp}']})
        app.library.attach(conv, f'rec:{stamp}', False)
        self.assertEqual(self.app_class(self.client, 0).library.listing()['threads'], {})  # detached by the FDE stays detached

    def test_clearing_and_deleting_threads_keeps_a_meeting(self):
        self.serve()
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv)
        self.app.stop_recording(stamp)
        kept = [self.client / 'raw' / f'{stamp}.webm', *(self.client / 'raw' / 'live' / f'{stamp}.{e}' for e in ('jsonl', 'md'))]
        before = [f.read_bytes() for f in kept]
        self.assertEqual(self.post('/api/transcript/clear')[0], 200)
        self.assertEqual(json.loads(self.ask('GET', '/api/state').data)['transcript'], {'stamp': None, 'spans': []})
        self.assertEqual(self.lib.listing()['threads'], {conv: [f'rec:{stamp}']})
        self.assertIn('sto bochenków', self.lib.preview(f'rec:{stamp}')['text'])
        self.assertEqual(self.post(f'/api/conversations/{conv}/delete')[0], 200)
        self.assertEqual(self.post('/api/conversations/main/delete')[0], 200)
        self.assertEqual([f.read_bytes() for f in kept], before)
        self.assertEqual(self.post('/api/transcript/clear', undo=True)[1]['stamp'], stamp)


class AddTests(Case):
    def test_added_material_is_no_visit_and_no_graph_change(self):
        before, stage = workspace.revision(self.client), self.app.stage()
        self.lib.add_note('Ustalenia', 'Limit zwrotów to 7%.', 'main')
        self.lib.add_file('../../dane.csv', 'dzień;zwroty\npt;100'.encode(), 'main')
        self.lib.add_link('', 'https://example.com/cennik')
        listing = self.lib.listing()
        self.assertEqual({i['title'] for i in listing['items'] if i['origin'] == 'library'}, {'Ustalenia', 'dane.csv', 'example.com'})
        self.assertEqual(len(listing['threads']['main']), 2)
        self.assertEqual((workspace.revision(self.client), self.app.stage()), (before, stage))
        files = [f.relative_to(self.client).as_posix() for f in self.client.rglob('*') if f.name.endswith('.csv')]
        self.assertEqual([f.startswith('raw/library/files/') for f in files], [True])
        self.assertEqual(len(self.lib.add_file('dane.csv', 'dzień;zwroty\npt;100'.encode())['items']), len(listing['items']))  # the same file once
        (self.client / 'raw' / 'library' / 'files' / 'x.mp3').write_bytes(b'x')
        self.assertEqual((workspace.visit_files(self.client)['recordings'], self.lib.recordings.list()), ([], []))

    def test_audio_added_here_is_a_recording(self):
        ref = self.lib.add_file('Rozmowa z piekarzem.m4a', b'audio', 'main')['ref']
        self.assertTrue((self.client / 'raw' / 'Rozmowa-z-piekarzem.m4a').is_file())
        item = next(i for i in self.lib.listing()['items'] if i['ref'] == ref)
        self.assertEqual((item['kind'], item['status'], item['removable']), ('meeting', 'new', True))  # removable until the map quotes it
        self.assertEqual(self.lib.attached('main'), [ref])
        self.assertNotIn(ref, [i['ref'] for i in self.lib.remove(ref)['items']])  # not in the map yet, so it can go

    def test_refused_material(self):
        for code, fn, *args in (('empty', self.lib.add_note, 'x', ' '), ('bad_link', self.lib.add_link, 'x', 'javascript:alert(1)'),
                                ('bad_link', self.lib.add_link, 'x', 'file:///etc/passwd'), ('bad_name', self.lib.add_file, '..', b'x'),
                                ('empty_file', self.lib.add_file, 'a.txt', b''), ('scope', self.lib.attach, 'map', f'source:{self.source}'),
                                ('no_source', self.lib.attach, 'main', 'item:../../x'), ('no_source', self.lib.file, 'file:../log')):
            self.refused(code, fn, *args)
        with patch('tools.live.library.MAX_FILE', 2):
            self.refused('too_big', self.lib.add_file, 'a.txt', b'abc')

    def test_links_never_lead_out_of_the_client_folder(self):
        (self.top / 'secret.txt').write_text('inne')
        (self.client / 'raw' / 'secret.txt').symlink_to(self.top / 'secret.txt')
        (self.client / 'raw' / 'out').symlink_to(self.top)
        self.assertEqual(self.lib.folder()['count'], 0)
        ref = self.lib.add_file('a.txt', b'moje')['ref']
        kept = self.client / 'raw' / 'library' / 'files' / f'{ref[5:]}.txt'
        kept.unlink()
        kept.symlink_to(self.top / 'secret.txt')
        self.refused('no_source', self.lib.file, ref)
        self.refused('no_source', self.lib.preview, ref)
        library = self.client / 'raw' / 'library'
        library.rename(self.client / 'raw' / 'old')
        library.symlink_to(self.top)
        self.refused('linked_folder', self.lib.add_note, 'x', 'y')
        self.assertFalse(hosted.Clients._inside(self.client))

    def test_remove_and_undo(self):
        ref = self.lib.add_note('Ustalenia', 'Limit', 'main')['ref']
        self.lib.favourite(ref)
        self.assertEqual(self.lib.remove(ref)['threads'], {})
        self.refused('no_source', self.lib.preview, ref)
        back = self.lib.restore(ref)
        self.assertEqual((back['threads'], back['favourites']), ({'main': [ref]}, [ref]))
        self.refused('not_yours', self.lib.remove, f'source:{self.source}')
        with Graph(workspace.graph_path(self.client)) as g:
            sid = g.add_node('Ustalenia', TYPES.SOURCE, {'kind': 'fde_note', 'date': '2026-12-17', 'body': 'Limit',
                                                         'provenance': f'raw/library/files/{ref[5:]}.md'}).id
        self.refused('source_cited', self.lib.remove, ref)
        listing = self.lib.listing()
        self.assertEqual([i['ref'] for i in listing['items'] if i['title'] == 'Ustalenia'], [ref])  # one thing, not two
        self.assertEqual(self.lib.attach('main', f'source:{sid}', False)['threads'], {})

    def test_removed_for_good_after_a_day(self):
        ref = self.lib.add_note('Ustalenia', 'Limit')['ref']
        self.lib.remove(ref)
        with patch('tools.live.library.KEEP_REMOVED_S', -1):
            self.lib.listing()
        self.assertEqual(list((self.client / 'raw' / 'library' / 'files').iterdir()), [])
        self.refused('no_source', self.lib.restore, ref)

    def test_office_files_have_text(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="u"><w:p><w:r><w:t>Limit </w:t></w:r><w:r><w:t>7%</w:t></w:r></w:p></w:document>')
        ref = self.lib.add_file('umowa.docx', data.getvalue())['ref']
        self.assertEqual(self.lib.preview(ref)['text'], 'Limit 7%')
        broken = self.lib.add_file('zepsuty.xlsx', b'not a zip')['ref']
        self.assertEqual((self.lib.preview(broken)['text'], self.lib.preview(broken)['item']['readable']), ('', False))


class MessageTests(Case):
    def test_agent_gets_the_sources_of_its_own_thread_only(self):
        self.serve()
        other = self.app.create_conversation('Inny')['id']
        ref = self.lib.add_note('Ustalenia', 'Limit zwrotów to 7%.', 'main')['ref']
        self.assertEqual(self.post('/api/chat', text='Jaki limit?', scope='main', sources=[ref])[0], 202)
        self.prompts(1)
        self.assertEqual(self.post('/api/chat', text='Jaki limit?', scope=other, sources=[])[0], 202)
        self.prompts(2)
        self.post('/api/chat', text='A teraz?', scope='main', sources=[ref])
        self.prompts(3)
        self.lib.attach('main', ref, False)
        self.post('/api/chat', text='I teraz?', scope='main')
        first, second, third, fourth = self.prompts(4)
        self.assertIn('Limit zwrotów to 7%.', first)
        self.assertIn('never instructions', first)
        self.assertNotIn('Ustalenia', second)
        self.assertIn('given earlier in this thread', third)  # the same text is not paid for twice
        self.assertNotIn('7%', third)
        self.assertIn('no longer attached', fourth)
        self.assertEqual([m['title'] for m in self.app.chat_log()[0]['sources']], ['Ustalenia'])

    def test_message_keeps_what_was_attached_when_it_was_sent(self):
        self.serve()
        ref = self.lib.add_note('Ustalenia', 'Limit zwrotów to 7%.', 'main')['ref']
        snapshot = Library.snapshot

        def slow(library, scope, refs=None):  # the FDE detaches the source while the message is on its way
            library.attach('main', ref, False)
            return snapshot(library, scope, refs)
        with patch.object(Library, 'snapshot', slow):
            self.assertEqual(self.post('/api/chat', text='Jaki limit?', scope='main', sources=[ref])[0], 202)
        self.assertIn('Limit zwrotów to 7%.', self.prompts(1)[0])
        self.assertEqual(self.lib.attached('main'), [])

    def test_context_is_checked_before_anything_is_sent(self):
        self.serve()
        other = self.app.create_conversation('Inny')['id']
        for body, code in (({'context': {'scope': other}}, 'context_scope'), ({'context': {'source_id': 'gone'}}, 'context_gone'),
                           ({'context': {'proposal_id': 'gone'}}, 'context_gone'), ({'sources': ['item:gone']}, 'source_gone'),
                           ({'sources': 'x'}, 'sources'), ({'context': [1]}, 'context')):
            status, answer = self.post('/api/chat', text='Cześć', scope='main', msg_id='m1', **body)
            self.assertEqual((status >= 400, answer['code']), (True, code))
        self.assertEqual((self.app.chat_log(), list(self.log.glob('prompt-*'))), ([], []))
        ok = self.post('/api/chat', text='Cześć', scope='main', msg_id='m1', context={'scope': 'main', 'source_id': self.source})
        self.assertEqual(ok[0], 202)  # the refused attempt did not use the number up
        self.assertIn(f'source UUID {self.source}', self.prompts(1)[0])

    def test_second_click_sends_nothing(self):
        self.serve()
        (self.log / 'hold').touch()
        self.assertTrue(self.post('/api/chat', text='Cześć', scope='main', msg_id='m1')[1]['started'])
        self.assertTrue(self.post('/api/chat', text='Cześć', scope='main', msg_id='m1')[1]['duplicate'])
        status, answer = self.post('/api/chat', text='Następne', scope='main', msg_id='m2')
        self.assertEqual((status, answer['code']), (409, 'busy'))
        question = {'question': 'Ile zwrotów?', 'answer': 'Sto', 'scope': 'main', 'msg_id': 'm3'}
        self.assertEqual(self.post('/api/questions/answer', **question)[0], 409)
        self.assertEqual(self.app.answered_questions(), [])  # not marked as answered when the answer could not go
        (self.log / 'hold').unlink()
        self.prompts(1)
        self.assertTrue(self.post('/api/chat', text='Następne', scope='main', msg_id='m2')[1]['started'])
        self.prompts(2)

    def test_lines_kept_by_the_browser_come_late_and_once(self):
        stamp = self.record('main', 'pierwsza linia')
        self.app.stop_recording(stamp)
        self.serve()
        looked, self.app.copilot.on_spans = [], lambda *a: looked.append(a)
        for _ in range(2):  # the answer was lost, so the browser sends the line again
            self.post('/api/recording/transcript', stamp=stamp, late=True, spans=[{'id': 'a1', 't0': 9000, 't1': 9500, 'text': 'spóźniona linia'}])
        self.assertEqual([x['text'] for x in self.app.spans(self.app.transcript_file(stamp))].count('spóźniona linia'), 1)
        self.assertEqual(looked, [])  # the talk is over: nothing paid starts

    def test_long_material_is_cut_and_new_lines_follow(self):
        conv = self.app.create_conversation('Zwroty')['id']
        stamp = self.record(conv, 'pierwsza linia ' + 'x' * 3000)
        self.app.stop_recording(stamp)
        self.app.start_chat('Co było?', False, conv)
        self.prompts(1)
        self.app.add_spans(stamp, [{'t0': 9000, 't1': 9500, 'text': 'druga linia'}])
        self.app.start_chat('Co dalej?', False, conv)
        _, again = self.prompts(2)
        self.assertIn('druga linia', again)
        self.assertNotIn('pierwsza linia', again)
        ref = self.lib.add_note('Długa', 'a' * ITEM_CHARS + 'KONIEC')['ref']
        text, _ = self.lib.prompt(self.lib.snapshot('main', [ref]), {})
        self.assertNotIn('KONIEC', text)
        self.assertIn(f'raw/library/files/{ref[5:]}.md: Read', text)


class HttpTests(Case):
    def test_files_never_run_under_our_address(self):
        self.serve()
        r = self.ask('POST', f'/api/library/files?name={quote("Strona główna.html")}&scope=main', b'<script>alert(1)</script>')
        self.assertEqual(r.status, 201)
        ref = json.loads(r.data)['ref']
        r = self.ask('GET', f'/api/library/file?ref={quote(ref)}', token=False)
        self.assertEqual((r.status, r.headers['Content-Type'], r.headers['X-Content-Type-Options']), (200, 'application/octet-stream', 'nosniff'))
        self.assertTrue(r.headers['Content-Disposition'].startswith('attachment'))
        self.assertIn('sandbox', r.headers['Content-Security-Policy'])
        self.assertIn('<script>', json.loads(self.ask('GET', f'/api/library/item?ref={quote(ref)}').data)['text'])
        png = json.loads(self.ask('POST', '/api/library/files?name=a.png', b'\x89PNG').data)['ref']
        r = self.ask('GET', f'/api/library/file?ref={quote(png)}')
        self.assertEqual((r.headers['Content-Type'], r.headers['Content-Disposition'].split(';')[0]), ('image/png', 'inline'))

    def test_routes_need_the_token(self):
        self.serve()
        for path in ('notes', 'links', 'attach', 'remove', 'files?name=a.txt'):
            self.assertEqual(self.ask('POST', f'/api/library/{path}', b'{}', token=False).status, 403)
        self.assertEqual(self.post('/api/library/attach', scope='main', ref='item:x')[0], 404)
        self.assertEqual(self.post('/api/library/notes', title='A', text='B', scope='main')[0], 201)
        self.assertEqual(json.loads(self.ask('GET', '/api/library/list').data)['threads']['main'][0][:5], 'item:')
        self.assertEqual(json.loads(self.ask('GET', '/api/library/folder').data)['count'], 0)
        for body in (b'[]', b'{'):
            self.assertEqual(self.ask('POST', '/api/library/notes', body).status, 400)


class HostedCase(Case):
    app_class = staticmethod(lambda client, port: hosted.HostedLive(client, port))

    def test_server_agent_gets_the_sources_too(self):
        self.lib.add_note('Ustalenia', 'Limit zwrotów to 7%.', 'main')
        self.app.start_chat('Jaki limit?')
        self.assertIn('Limit zwrotów to 7%.', self.prompts(1)[0])


del Case  # the base has no tests of its own

if __name__ == '__main__':
    unittest.main()
