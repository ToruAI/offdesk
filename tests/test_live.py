"""Network-free workspace and live refresh checks using real Relate stores."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import workspace
from tools.live import server
from tools.mcp.server import create_server
from tools.ontology.enums import TYPES
from tools.ontology.graph import Graph


class WorkspaceLiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = Path(self.temp.name)
        self.app = server.Live.__new__(server.Live)
        self.app.client = self.client
        self.app.lang = 'pl'
        self.app.tabs_dir = self.client / 'view' / 'tabs'
        self.app.hub = Mock()

    def create_graph(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Company notes', TYPES.SOURCE, {
                'kind': 'fde_note', 'date': '2026-11-14',
                'provenance': 'Test workspace notes', 'body': 'Acme. Second. Forbidden.',
            })
            graph.add_node('Acme', TYPES.ENTITY, {'category': 'company'}, source=source.id, quote='Acme')
            return source.id

    def test_questions_stay_where_the_agent_wrote_them(self):
        self.app.live = self.client
        self.app.lock = threading.RLock()
        block = '```fde-question\n{"text": "%s", "why": "gap"}\n```'
        reply = f'Intro:\n\n{block % "First?"}\n\n{block % "Second?"}\n\nAfter.\n\n```fde-question\nnot json\n```'
        text, parts = self.app.place_questions(server.split_questions(reply), 'main')
        ids = {c['text']: c['id'] for c in self.app.cards()}
        self.assertEqual(parts, [{'text': 'Intro:'}, {'card': ids['First?']}, {'card': ids['Second?']},
                                 {'text': 'After.\n\n```fde-question\nnot json\n```'}])
        self.assertLess(text.index('First?'), text.index('After.'))
        _, again = self.app.place_questions(server.split_questions(block % 'First?'), 'main')
        self.assertEqual(again, [{'card': ids['First?']}])  # repeated: same card, not an empty answer
        self.assertEqual(len(self.app.cards()), 2)
        _, side = self.app.place_questions(server.split_questions(block % 'Third?'), 'tab-overview')
        self.assertEqual(side, [{'text': '**„Third?”**'}])
        self.assertEqual(len(self.app.cards()), 2)

    def test_missing_store_stays_absent(self):
        before = workspace.revision(self.client)
        self.assertEqual(workspace.stage(self.client)['stage'], 'start')
        workspace.gaps(self.client)
        self.assertEqual(workspace.revision(self.client), before)
        self.assertFalse(workspace.exists(self.client))

    def test_persistence_read_only_and_revision(self):
        source = self.create_graph()
        before = workspace.revision(self.client)
        with workspace.open_graph(self.client) as graph:
            self.assertEqual(graph.query('MATCH (n:Entity) RETURN n.name AS name')[0]['name'], 'Acme')
            with self.assertRaises(Exception):
                graph.add_node('Forbidden', TYPES.ENTITY, {'category': 'company'}, source=source, quote='Forbidden')
        workspace.stage(self.client)
        workspace.gaps(self.client)
        self.assertEqual(workspace.revision(self.client), before)
        root = workspace.graph_path(self.client)
        (root / 'test.lease').write_text('ephemeral')
        (root / 'test.lock').write_text('ephemeral')
        self.assertEqual(workspace.revision(self.client), before)
        with Graph(root) as graph:
            graph.add_node('Second', TYPES.ENTITY, {'category': 'company'}, source=source, quote='Second')
        self.assertNotEqual(workspace.revision(self.client), before)
        self.assertGreater(workspace.last_modified(self.client), 0)
        shutil.rmtree(root)
        self.assertFalse(workspace.revision(self.client)[0])

    def test_reader_process_beside_writer(self):
        with Graph(workspace.graph_path(self.client)) as graph:
            source = graph.add_node('Company notes', TYPES.SOURCE, {
                'kind': 'fde_note', 'date': '2026-11-14',
                'provenance': 'Test workspace notes', 'body': 'Acme.',
            })
            graph.add_node('Acme', TYPES.ENTITY, {'category': 'company'}, source=source.id, quote='Acme')
            result = subprocess.run(
                [sys.executable, '-c',
                 'from pathlib import Path\nfrom tools import workspace\nimport sys\n'
                 'with workspace.open_graph(Path(sys.argv[1])) as graph:\n'
                 ' assert graph.query("MATCH (n:Entity) RETURN n.name AS name")[0]["name"] == "Acme"\n',
                 str(self.client)], cwd=server.FRAMEWORK, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_store_is_not_missing(self):
        workspace.graph_path(self.client).write_text('not a database directory')
        with self.assertRaises(ValueError):
            workspace.stage(self.client)
        self.assertIn('error', self.app.stage())
        self.assertEqual(self.app.stage()['stage'], 'unknown')

    def test_render_failure_does_not_accept_stale_html(self):
        view = self.client / 'view' / 'index.html'
        view.parent.mkdir()
        view.write_text('old')
        with patch.object(server.subprocess, 'run', return_value=Mock(returncode=1, stderr='broken graph', stdout='')):
            self.assertFalse(self.app.render_map())
        with patch.object(server.subprocess, 'run', side_effect=subprocess.TimeoutExpired('render', 60)):
            self.assertFalse(self.app.render_map())

    def test_map_made_by_older_code_is_made_again(self):
        """The page has its scripts inside, so an update of offdesk must reach it without new data."""
        source = self.create_graph()
        self.assertTrue(source)
        view = self.client / 'view' / 'index.html'
        self.assertTrue(workspace.map_is_old(self.client))
        self.assertTrue(self.app.render_map())
        self.assertFalse(workspace.map_is_old(self.client))
        last = {'model': None, 'tabs': None, 'other': None, 'view': None}
        self.app.poll(last)
        old = view.read_text(encoding='utf-8').replace(workspace.map_code(), '0' * 16).replace('#theme=', '#old=')
        for page in (old, '<!doctype html><title>made before the fingerprint</title>'):
            view.write_text(page, encoding='utf-8')
            os.utime(view, (time.time() + 60,) * 2)  # newer than the data
            self.assertTrue(workspace.map_is_old(self.client))
            self.app.hub.reset_mock()
            self.app.poll(last)
            self.assertFalse(workspace.map_is_old(self.client))
            self.assertIn('theme=', view.read_text(encoding='utf-8'))
            self.assertIn('map', [call.args[0] for call in self.app.hub.send.call_args_list])
        view.write_text(old, encoding='utf-8')
        with patch.object(self.app, 'render_map', return_value=False) as failed:  # a broken renderer is not started every second
            self.app.poll(last)
            self.app.poll(last)
        self.assertEqual(failed.call_count, 1)

    def test_real_render_and_poll_refresh(self):
        source = self.create_graph()
        self.assertTrue(self.app.render_map())
        last = {'model': None, 'tabs': None, 'other': None, 'view': None}
        self.app.poll(last)
        self.app.hub.reset_mock()
        with workspace.open_graph(self.client) as graph:
            graph.query('MATCH (n) RETURN n LIMIT 1')
        self.app.poll(last)
        self.assertFalse(self.app.hub.send.called)
        with Graph(workspace.graph_path(self.client)) as graph:
            graph.add_node('Second', TYPES.ENTITY, {'category': 'company'}, source=source, quote='Second')
        old_revision = last['model']
        with patch.object(self.app, 'render_map', return_value=False):
            self.app.poll(last)
        self.assertEqual(last['model'], old_revision)
        self.assertNotIn('map', [call.args[0] for call in self.app.hub.send.call_args_list])
        self.app.hub.reset_mock()
        self.app.poll(last)
        self.assertNotEqual(last['model'], old_revision)
        self.assertIn('map', [call.args[0] for call in self.app.hub.send.call_args_list])

    def test_chat_mcp_config_is_scoped_to_client(self):
        self.app.claude = 'claude'
        self.app.claude_help = '--permission-prompts'
        self.app.repo = self.client.parent
        tools = asyncio.run(create_server(self.client).list_tools())
        expected_mcp = {f'mcp__offdesk__{tool.name}' for tool in tools}
        for client in (self.client, self.client / 'another client'):
            self.app.client = client
            cmd = self.app.chat_cmd({'session_id': 'test-session', 'started': False})
            config = json.loads(cmd[cmd.index('--mcp-config') + 1])
            self.assertEqual(config, {'mcpServers': {'offdesk': {
                'command': sys.executable,
                'args': ['-m', 'tools.mcp', str(client.resolve())],
                'env': {'PYTHONPATH': str(server.FRAMEWORK)},
            }}})
            allowed = cmd[cmd.index('--allowedTools') + 1:cmd.index('--disallowedTools')]
            self.assertEqual({tool for tool in allowed if tool.startswith('mcp__')}, expected_mcp)
            self.assertEqual(cmd[cmd.index('--permission-prompts') + 1], 'none')
            self.assertNotIn('--dangerously-skip-permissions', cmd)

    def test_side_agent_scopes_restrict_tools_and_render_out(self):
        self.app.claude = 'claude'
        self.app.claude_help = '--permission-prompts'
        self.app.repo = self.client.parent
        tab = self.app.tabs_dir / 'overview.html'
        tab.parent.mkdir(parents=True, exist_ok=True)
        tab.write_text('<title>Overview</title>', encoding='utf-8')
        map_cmd = self.app.chat_cmd({'session_id': 'map-s', 'started': False}, scope='map')
        map_allowed = map_cmd[map_cmd.index('--allowedTools') + 1:map_cmd.index('--disallowedTools')]
        map_denied = map_cmd[map_cmd.index('--disallowedTools') + 1:map_cmd.index('--mcp-config')]
        self.assertIn('mcp__offdesk__link_node', map_allowed)
        self.assertNotIn('mcp__offdesk__add_node', map_allowed)
        self.assertIn('Edit', map_denied)
        self.assertIn('Bash(*render.py * --out*)', map_denied)
        tab_cmd = self.app.chat_cmd({'session_id': 'tab-s', 'started': False}, scope='tab-overview')
        tab_allowed = tab_cmd[tab_cmd.index('--allowedTools') + 1:tab_cmd.index('--disallowedTools')]
        tab_denied = tab_cmd[tab_cmd.index('--disallowedTools') + 1:tab_cmd.index('--mcp-config')]
        self.assertIn(f'Edit({self.app.client_rel()}/view/tabs/overview.html)', tab_allowed)
        self.assertNotIn('mcp__offdesk__link_node', tab_allowed)
        self.assertIn('Bash(git *)', tab_denied)
        self.assertIn('Bash(*render.py * --out*)', tab_denied)

    def test_analysis_has_no_graph_tools(self):
        self.app.claude = 'claude'
        self.app.claude_help = '--strict-mcp-config --safe-mode'
        self.app.analysis_model = 'sonnet'
        self.app.live = self.client
        self.app.lock = threading.RLock()
        self.app.transcript_file = Mock(return_value=self.client / 'transcript.jsonl')
        self.app.spans = Mock(return_value=[{
            't0': 0, 't1': 1000,
            'text': 'A sufficiently long transcript fragment for analysis to run.',
        }])
        self.app.cards = Mock(return_value=[])
        self.app.add_cards = Mock(return_value=[])
        with patch.object(server.subprocess, 'run', return_value=Mock(
                returncode=0, stdout='{"structured_output": {"cards": []}}')) as run:
            self.assertTrue(self.app._analyse(False)['ok'])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index('--tools') + 1], '')
        self.assertIn('--strict-mcp-config', cmd)
        self.assertIn('--safe-mode', cmd)
        self.assertNotIn('--mcp-config', cmd)
        self.assertNotIn('--allowedTools', cmd)
        self.assertFalse(any('mcp__offdesk__' in arg for arg in cmd))

    def test_analysis_propagates_graph_errors_without_llm(self):
        self.app.claude = 'unused'
        self.app.transcript_file = Mock(return_value=self.client / 'transcript.jsonl')
        self.app.spans = Mock(return_value=[{'t0': 0, 'text': 'A sufficiently long transcript fragment for analysis to run.'}])
        self.app.cards = Mock(return_value=[])
        with patch.object(server.workspace, 'stage', side_effect=ValueError('corrupt')):
            self.assertFalse(self.app._analyse(False)['ok'])
        with patch.object(server.workspace, 'stage', return_value={'stage': 'start'}), \
                patch.object(server.workspace, 'gaps', side_effect=ValueError('corrupt')):
            result = self.app._analyse(False)
        self.assertFalse(result['ok'])
        self.assertIn('corrupt', result['message'])

    def test_named_conversations_persist_and_enter_context(self):
        self.app.live = self.client
        self.app.repo = self.client
        self.app.lock = threading.RLock()
        self.app.recording = None
        self.app.stage = Mock(return_value={'stage': 'questions', 'sentence': 'Stage text'})
        self.app.transcript_file = Mock(return_value=None)
        conv = self.app.create_conversation('Jan — przetargi', 'Wycena pozycji kosztorysu')
        self.assertTrue(conv['id'].startswith('conv-'))
        self.assertFalse(conv['auto_title'])
        self.assertEqual(self.app.check_scope(conv['id']), conv['id'])
        self.assertIn('Jan — przetargi', self.app.context_line(conv['id']))
        self.assertIn('Wycena pozycji kosztorysu', self.app.context_line(conv['id']))
        updated = self.app.update_conversation(conv['id'], description='Nowy opis rozmowy')
        self.assertEqual(updated['description'], 'Nowy opis rozmowy')
        # Blank conversation starts with default title and auto-titles on first user message
        blank = self.app.create_conversation()
        self.assertEqual(blank['title'], 'New conversation')
        self.assertTrue(blank['auto_title'])
        self.app._auto_title_conversation(blank['id'], 'Jak wygląda kosztorysowanie ofert podwykonawców w firmie i ile trwa?')
        refreshed = self.app.conversation(blank['id'])
        self.assertFalse(refreshed['auto_title'])
        self.assertTrue(refreshed['title'].startswith('Jak wygląda kosztorysowanie'))
        self.assertTrue(refreshed['title'].endswith('…'))
        # Second message does not overwrite title
        self.app._auto_title_conversation(blank['id'], 'Inna wiadomość')
        self.assertEqual(self.app.conversation(blank['id'])['title'], refreshed['title'])
        block = '```fde-question\n{"text": "Ile trwa wycena?", "why": "gap"}\n```'
        _, parts = self.app.place_questions(server.split_questions(block), conv['id'])
        self.assertTrue(parts and 'card' in parts[0])
        with self.assertRaises(ValueError):
            self.app.check_scope('conv-missing')

        # Delete named conversation removes metadata + chat file
        self.app.scope_file(conv['id'], 'chat').write_text('{"role":"user","text":"hi"}\n', encoding='utf-8')
        res = self.app.delete_conversation(conv['id'])
        self.assertEqual(res['deleted'], conv['id'])
        self.assertIsNone(self.app.conversation(conv['id']))
        self.assertFalse(self.app.scope_file(conv['id'], 'chat').exists())

        # Clear main conversation keeps main slot and deletes its chat log
        self.app.scope_file('main', 'chat').write_text('{"role":"user","text":"hello"}\n', encoding='utf-8')
        self.app.delete_conversation('main')
        self.assertIsNotNone(self.app.conversation('main'))
        self.assertFalse(self.app.scope_file('main', 'chat').exists())

    def test_clear_transcript_only_hides_it_from_the_screen(self):
        self.app.live, self.app.lock, self.app.hub, self.app.recording = self.client, threading.RLock(), server.Hub(), None
        rec = self.app.start_recording(True, 'Elena')
        self.app.add_spans(rec['stamp'], [{'t0': 1000, 't1': 2000, 'text': 'Hello world'}])
        with self.assertRaises(BlockingIOError):
            self.app.clear_transcript()
        self.app.recording = None
        files = {f: f.read_bytes() for f in self.client.iterdir()}
        self.assertEqual((self.app.clear_transcript()['stamp'], self.app.transcript_file()), (None, None))
        again = server.Live.__new__(server.Live)  # after a restart it stays hidden
        again.live, again.recording = self.client, None
        self.assertIsNone(again.transcript_file())
        self.assertEqual({f: f.read_bytes() for f in files}, files)
        self.assertEqual(len(self.app.clear_transcript(undo=True)['spans']), 1)
        self.app.clear_transcript()
        new = self.app.start_recording(True, '')['stamp']  # a new recording starts clean and is the only one analysed
        self.assertEqual((self.app.transcript_file().stem, self.app.spans(self.app.transcript_file())), (new, []))
        self.app.recording = None
        self.assertEqual(self.app.transcript_file().stem, new)
        self.assertEqual({f: f.read_bytes() for f in files}, files)

    def test_recording_starts_only_after_consent_and_notes_the_time(self):
        self.app.live = self.client
        self.app.lock = threading.RLock()
        self.app.recording = None
        before = sorted(self.client.iterdir())
        for answer in (False, None):
            with self.assertRaises(ValueError):
                self.app.start_recording(answer, '')
        self.assertEqual(sorted(self.client.iterdir()), before)  # no file, so no consent was noted
        self.assertIsNone(self.app.recording)
        stamp = self.app.start_recording(True, '')['stamp']
        first = json.loads((self.client / f'{stamp}.jsonl').read_text(encoding='utf-8').splitlines()[0])
        self.assertEqual(first['type'], 'consent')
        self.assertRegex(first['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d')

    def test_the_page_records_only_from_the_consent_dialog(self):
        js = (Path(server.__file__).parent / 'static' / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('consent: true', js)
        self.assertEqual(js.count("'/api/recording/start'"), 1)
        calls = [i for i in range(len(js)) if js.startswith('startRec(', i) and not js[:i].endswith('function ')]
        self.assertEqual(len(calls), 1)
        self.assertGreater(calls[0], js.index("$('consentYes').addEventListener('click'"))
        self.assertLess(calls[0], js.index('async function captureAudioStream'))
        for key in ('consentTitle', 'consentText', 'consentYes'):
            self.assertEqual(js.count(f'{key}: \''), 2, key)  # English and Polish

    def test_agy_backend_chat_and_analysis_commands(self):
        self.app.claude = None
        self.app.agy = 'agy'
        self.app.agent_backend = 'agy'
        self.app.repo = self.client.parent
        self.app.live = self.client
        self.app.lock = threading.RLock()
        cmd1 = self.app.agy_chat_cmd({'session_id': 's1', 'started': False}, 'Hello')
        self.assertEqual(cmd1[0], 'agy')
        rules = json.loads(cmd1[cmd1.index('--settings') + 1])['permissions']  # headless agy runs only listed commands
        self.assertIn('command(ls)', rules['allow'])
        self.assertIn('command(rm -rf)', rules['deny'])
        self.assertEqual(server.agy_command_rules(['Bash(git status*)', 'Bash(python3 */krs/scripts/*)', 'Read']), ['command(git status)'])
        self.assertIn('--output-format', cmd1)
        self.assertIn('stream-json', cmd1)
        self.assertIn('-p', cmd1)
        self.assertIn('<system_instructions>', cmd1[-1])
        cmd2 = self.app.agy_chat_cmd({'session_id': 's1', 'started': False, 'agy_conversation_id': 'c-123'}, 'Follow up')
        self.assertIn('--resume', cmd2)
        self.assertIn('c-123', cmd2)
        self.assertEqual(cmd2[-1], 'Follow up')

        self.app.transcript_file = Mock(return_value=self.client / 'transcript.jsonl')
        self.app.spans = Mock(return_value=[{
            't0': 0, 't1': 1000,
            'text': 'A sufficiently long transcript fragment for agy analysis to run.',
        }])
        self.app.cards = Mock(return_value=[])
        self.app.add_cards = Mock(return_value=[{'id': '1', 'text': 'Pytanie?'}])
        agy_out = json.dumps({'event': 'result', 'result': {
            'status': 'SUCCESS',
            'response': json.dumps({'cards': [{'kind': 'question', 'text': 'Pytanie?', 'why': 'w', 'rule': 'poszerzenie'}]}),
            'usage': {'input_tokens': 100, 'output_tokens': 20},
        }})
        with patch.object(server.subprocess, 'run', return_value=Mock(returncode=0, stdout=agy_out, stderr='')) as run:
            res = self.app._analyse(False)
        self.assertTrue(res['ok'], res)
        self.assertEqual(run.call_args.args[0][0], 'agy')
        self.assertIn('--json-schema', run.call_args.args[0])

    def test_settings_update_persists_and_switches_language(self):
        self.app.live = self.client
        self.app.repo = self.client
        self.app.lock = threading.RLock()
        self.app.claude = 'claude'
        self.app.agy = 'agy'
        self.app.agent_backend = 'claude'
        self.app.task_models = dict(server.MODEL_PRESETS['quality'])
        self.app.chat_effort, self.app.agy_chat = '', {'label': '', 'level': ''}
        claude_init = '\n'.join(json.dumps(x) for x in ({'type': 'system'}, {'type': 'control_response', 'response': {'response': {'models': [
            {'value': 'default', 'displayName': 'Default (recommended)', 'resolvedModel': 'claude-opus-5-5', 'supportedEffortLevels': ['low', 'high']},
            {'value': 'fable', 'displayName': 'Fable 5.2', 'supportedEffortLevels': ['low', 'high']},
            {'value': 'claude-opus-4-8', 'displayName': 'Opus 4.8', 'overflow': True}]}}}))
        self.app.claude_catalog = {'models': server.parse_claude_models(claude_init), 'fetched_at': None, 'error': ''}
        self.assertEqual([(m['id'], m['label'], m['more']) for m in self.app.claude_catalog['models']],
                         [('default', 'Default (recommended)', False), ('fable', 'Fable 5.2', False), ('claude-opus-4-8', 'Opus 4.8', True)])
        self.app.agy_catalog = {'families': server.parse_agy_models('gemini-4-neon-high\tGemini 4 Neon (High)\ngemini-4-neon-low\tGemini 4 Neon (Low)\nbad line'),
                                'fetched_at': None, 'error': ''}
        self.assertEqual(self.app.agy_catalog['families'], [{'label': 'Gemini 4 Neon', 'levels': {'high': 'gemini-4-neon-high', 'low': 'gemini-4-neon-low'}}])
        self.app.analysis_auto = True
        self.app.analysis_interval = 3
        self.app.cfg = {'name': 'Demo'}
        with patch.object(self.app, 'render_map', return_value=True) as rmap, \
             patch.object(self.app, 'check_setup'), \
             patch.object(self.app, 'stage', return_value={'stage': 'start', 'sentence': 'Stage: start'}):
            updated = self.app.update_settings({
                'language': 'en',
                'chat': {'tool': 'agy', 'model': 'Gemini 4 Neon', 'effort': 'high'},
                'models': {'spot': 'fable'},
                'analysis_auto': False,
                'analysis_interval': 5,
            })
        self.assertEqual(updated['language'], 'en')
        self.assertEqual(updated['agent_backend'], 'agy')
        self.assertEqual(updated['agy_chat'], {'label': 'Gemini 4 Neon', 'level': 'high'})
        self.assertEqual(updated['models']['spot'], 'fable')
        self.assertEqual(self.app.agy_model_id(), 'gemini-4-neon-high')
        self.assertIn('gemini-4-neon-high', self.app.agy_chat_cmd({'session_id': 's', 'started': False}, 'hi'))
        for bad in ({'models': {'spot': 'gemini-4-neon'}}, {'chat': {'tool': 'claude', 'model': 'fable', 'effort': 'max'}},
                    {'chat': {'tool': 'agy', 'model': 'Gemini 9'}}):
            with self.assertRaises(ValueError):  # only what the tools list
                self.app.update_settings(bad)
        self.assertEqual(server.model_flag('default'), [])
        self.assertEqual(self.app.claude_model_for('chat'), 'default')
        self.assertFalse(updated['analysis_auto'])
        self.assertEqual(updated['analysis_interval'], 5)
        self.assertNotIn('elevenlabs_key', updated)
        self.assertTrue(rmap.called)
        persisted = json.loads((self.client / 'settings.json').read_text(encoding='utf-8'))
        self.assertEqual(persisted['language'], 'en')
        self.assertEqual(persisted['agent_backend'], 'agy')
        self.assertEqual(persisted['models']['spot'], 'fable')
        self.assertEqual(persisted['agy_chat']['label'], 'Gemini 4 Neon')

    def test_suggested_questions_reads_prepared_and_gaps(self):
        qdir = self.client / 'questions'
        qdir.mkdir(parents=True, exist_ok=True)
        (qdir / '2026-12-12-visit.md').write_text(
            '# Visit\n\n### 1. How many bids per month?\n- **Why:** Missing frequency.\n\n'
            '### 2. Who approves margins?\n- **Closes gap:** Owner unknown.\n',
            encoding='utf-8',
        )
        self.app.lang = 'en'
        items = self.app.suggested_questions({'stage': 'before-visit', 'pending_questions': 'questions/2026-12-12-visit.md'})
        self.assertGreaterEqual(len(items), 2)
        self.assertEqual(items[0]['text'], 'How many bids per month?')
        self.assertEqual(items[0]['why'], 'Missing frequency.')
        self.assertEqual(items[0]['source'], 'prepared')
        self.assertEqual(items[1]['text'], 'Who approves margins?')
        self.assertEqual(items[1]['why'], 'Owner unknown.')
        # Marking a question answered removes it from the open queue; fde-answered blocks parse cleanly
        self.app.live = self.client
        self.app.lock = threading.RLock()
        self.app.mark_question_answered('How many bids per month?', answer='28 bids', source='manual')
        remaining = [q['text'] for q in self.app.suggested_questions({'stage': 'before-visit', 'pending_questions': 'questions/2026-12-12-visit.md'})]
        self.assertNotIn('How many bids per month?', remaining)
        self.assertIn('Who approves margins?', remaining)
        clean, found = server.extract_answered('Got it.\n\n```fde-answered\n[{"question": "Who approves margins?", "evidence": "Elena approves"}]\n```')
        self.assertEqual(clean, 'Got it.')
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['question'], 'Who approves margins?')


if __name__ == '__main__':
    unittest.main()
