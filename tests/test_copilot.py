"""Network-free checks of the live copilot: goal, current questions and isolated web research."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools.live import copilot, server

FLAGS = '--tools --strict-mcp-config --safe-mode --system-prompt --max-budget-usd --permission-prompts --effort'
SPANS = [{'t0': 1000, 't1': 9000, 'text': 'Mikrofon: How do you plan the bread deliveries?'},
         {'t0': 9000, 't1': 30000, 'text': 'Komputer: The shops ring us every evening with changes, so Marta redoes the whole list by hand.'}]


def stream(structured, *calls, cost=0.03):
    """A stream-json run: calls are (tool, input, result text)."""
    lines = []
    for i, (name, given, text) in enumerate(calls):
        lines.append({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f't{i}', 'name': name, 'input': given}]}})
        lines.append({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f't{i}', 'content': text}]}})
    lines.append({'type': 'result', 'is_error': False, 'total_cost_usd': cost, 'structured_output': structured})
    return '\n'.join(json.dumps(x) for x in lines)


def term(text, kind='company', asks=('owner',), said=''):
    return {'term': text, 'kind': kind, 'asks': list(asks), 'said': said}


FACT = {'status': 'done', 'fact': 'A fact.', 'url': 'https://a.example.com', 'source': 'A', 'confidence': 'high'}


class CopilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = server.Live.__new__(server.Live)
        self.app.client = self.app.live = self.app.repo = Path(temp.name)
        self.app.tabs_dir = self.app.client / 'view' / 'tabs'
        self.app.cfg = {'name': 'Crumb Bakery'}
        self.app.lang = 'en'
        self.app.hub = Mock()
        self.app.lock = threading.RLock()
        self.app.recording = None
        self.app.chat_procs = {}
        self.app.claude, self.app.claude_help = 'claude', FLAGS
        self.app.analysis_model = 'sonnet'
        self.c = self.app.copilot
        self.c.enabled = True  # exercise opted-in web checks

    def settle(self):
        while alive := [t for t in self.c.threads if t.is_alive()]:
            alive[0].join(5)

    def states(self):
        return {c['text']: c['state'] for c in self.app.cards()}

    def accept(self, *questions, **more):
        data = {'questions': [{'text': t, 'quote': q, 'why': 'w'} for t, q in questions], 'keep': [], **more}
        return self.c.accept_analysis(data, SPANS, '00:30')

    # ---------- questions ----------
    def test_at_most_two_current_and_older_move_to_earlier(self):
        quote = 'Marta redoes the whole list by hand'
        self.accept(('Who redid the list yesterday?', quote), ('What happens when a shop rings after midnight?', 'The shops ring us every evening'),
                    ('How much flour is wasted?', quote))
        self.assertEqual([c['text'] for c in self.c.current()], ['Who redid the list yesterday?', 'What happens when a shop rings after midnight?'])
        self.assertEqual(len(self.app.cards()), 2)  # the third one was over the limit
        self.accept(('Would Marta show us one evening?', quote))
        self.assertEqual([c['text'] for c in self.c.current()], ['Would Marta show us one evening?'])
        self.assertEqual(len(self.app.cards()), 3)  # nothing is lost
        self.assertEqual(self.states()['Who redid the list yesterday?'], 'earlier')

    def test_nothing_new_is_a_valid_result_and_kept_questions_expire(self):
        self.accept(('Who redid the list yesterday?', 'Marta redoes the whole list'))
        cid = self.c.current()[0]['id']
        for _ in range(copilot.MAX_KEPT):
            cards, _ = self.accept(keep=[cid])
            self.assertEqual((cards, [c['id'] for c in self.c.current()]), ([], [cid]))
        self.accept(keep=[cid])
        self.assertEqual(self.c.current(), [])

    def test_question_needs_a_quote_of_the_other_person_and_no_repetition(self):
        _, dropped = self.accept(('Invented?', 'we lose a million every year'), ('From the FDE?', 'How do you plan the bread deliveries'))
        self.assertEqual([d['reason'] for d in dropped], ['quote not in transcript'] * 2)
        self.accept(('Who redid the delivery list yesterday evening?', 'Marta redoes the whole list'))
        _, dropped = self.accept(('And who redid that delivery list yesterday?', 'Marta redoes the whole list'))
        self.assertEqual(dropped[0]['reason'], 'repeats')
        data = {'questions': [{'text': 'Is anybody taking the list over from Marta?', 'quote': 'Marta redoes the whole list', 'why': 'w', 'repeats': True}]}
        self.assertEqual(self.c.accept_analysis(data, SPANS, '00:30')[1][0]['reason'], 'repeats')  # the model says so itself

    def test_question_must_come_from_the_new_part_of_the_call(self):
        spans = SPANS + [{'t0': 31000, 't1': 39000, 'text': 'Komputer: On Friday the owner comes to see the new oven.'}]
        old = {'questions': [{'text': 'Who redid the list?', 'quote': 'Marta redoes the whole list', 'why': 'w'}]}
        self.assertEqual(self.c.accept_analysis(old, spans, '00:39', since=2)[1][0]['reason'], 'quote not in transcript')
        new = {'questions': [{'text': 'Could I join you on Friday?', 'quote': 'On Friday the owner comes', 'why': 'w'}]}
        self.assertEqual(len(self.c.accept_analysis(new, spans, '00:39', since=2)[0]), 1)
        only_fde = SPANS + [{'t0': 31000, 't1': 39000, 'text': 'Mikrofon: We could start with the evening list.'}]
        mine = {'questions': [{'text': 'Evening list?', 'quote': 'start with the evening list', 'why': 'w'}]}
        self.assertEqual(self.c.accept_analysis(mine, only_fde, '00:39', since=2)[0], [])

    def test_no_coaching_notes_unless_the_goal_asks(self):
        self.assertNotIn('note', copilot.analysis_schema()['properties'])
        self.c.set_goal('Help a friend with his bakery')
        self.assertEqual(self.accept(note='Go back to the diagnosis.')[0], [])
        self.c.set_goal('Help a friend, and remind me when I talk too much')
        self.assertEqual(self.accept(note='You talk a lot.')[0][0]['kind'], 'note')

    def test_top_question_can_be_a_kept_one_and_fde_can_bring_one_back(self):
        self.accept(('Who redid the list yesterday?', 'Marta redoes the whole list'))
        first = self.c.current()[0]['id']
        self.accept(('When do the shops stop ringing?', 'The shops ring us every evening'), keep=[first], top=first)
        self.assertEqual(self.c.current()[0]['id'], first)
        self.accept(('Would Marta show us one evening?', 'Marta redoes the whole list'))
        self.app.set_card(first, 'open')
        self.assertEqual([c['id'] for c in self.c.current()][0], first)
        self.assertEqual(len(self.c.current()), 2)

    def test_chat_reply_with_many_questions_shows_two(self):
        block = ''.join(f'```fde-question\n{{"text": "{t}"}}\n```\n' for t in ('One thing?', 'Another matter?', 'Third subject?'))
        self.app.place_questions(server.split_questions(block), 'main')
        self.assertEqual(self.states(), {'One thing?': 'open', 'Another matter?': 'open', 'Third subject?': 'earlier'})

    # ---------- what the analysis gets ----------
    def test_analysis_gets_goal_chat_summary_and_open_questions(self):
        tf = self.app.live / '2026-01-05-1000.jsonl'
        tf.with_suffix('.analysis.json').write_text(json.dumps({'spans': 1, 'summary': 'SUMMARY-SO-FAR'}))
        self.app.transcript_file = Mock(return_value=tf)
        self.app.append_jsonl(self.app.scope_file('main', 'chat'), {'role': 'user', 'text': 'this is a favour for a friend', 'at': server.now_iso()})
        self.accept(('Who redid the list yesterday?', 'Marta redoes the whole list'))
        self.c.set_goal('Find a way in')
        args = ({'sentence': 'STAGE-TEXT'}, SPANS, 1, ['GAP-TEXT'], 'RULES-TEXT', ['PLANNED'])
        _, prompt, _ = self.c.analysis_request(*args)
        for expected in ('Find a way in', 'this is a favour for a friend', 'SUMMARY-SO-FAR', self.c.current()[0]['id'], 'Marta redoes'):
            self.assertIn(expected, prompt)
        for discovery in ('STAGE-TEXT', 'GAP-TEXT', 'RULES-TEXT', 'PLANNED'):  # the FDE's goal outranks the discovery plan
            self.assertNotIn(discovery, prompt)
        self.c.set_goal('')
        self.assertIn('GAP-TEXT', self.c.analysis_request(*args)[1])

    # ---------- goal ----------
    def test_goal_from_plan_manual_chat_and_undo(self):
        (self.app.client / 'questions').mkdir()
        (self.app.client / 'questions' / f'{self.app.day()}-marta.md').write_text('# Visit\nGoal of this visit: see one evening.\n')
        self.assertEqual((self.c.goal()['text'], self.c.goal()['source']), ('see one evening.', 'plan'))
        with patch.object(self.c, 'ask', return_value={'changed': True, 'goal': 'a favour for a friend'}):
            self.c.update_goal_from_chat('this is a favour for a friend')
        self.assertEqual((self.c.goal()['text'], self.c.goal()['source']), ('a favour for a friend', 'chat'))
        self.assertEqual(self.c.undo_goal()['text'], 'see one evening.')

        def typed_meanwhile(*_, **__):
            self.c.set_goal('typed by hand')
            return {'changed': True, 'goal': 'from chat'}
        with patch.object(self.c, 'ask', side_effect=typed_meanwhile):
            self.c.update_goal_from_chat('something')
        self.assertEqual(self.c.goal()['text'], 'typed by hand')

    def test_goal_of_an_earlier_call_does_not_return(self):
        goal = {'text': 'old goal', 'source': 'manual', 'at': '2026-01-05T09:00:00+01:00'}
        (self.app.live / 'goal.json').write_text(json.dumps(goal))
        self.assertEqual(self.c.goal()['text'], 'old goal')  # prepared ahead, no recording yet
        (self.app.live / '2026-01-05-1000.jsonl').write_text('')
        self.assertEqual(self.c.goal()['text'], '')

    # ---------- research ----------
    def test_check_process_gets_only_the_term_and_web_tools(self):
        self.c.set_goal('SECRETGOAL about the merger')
        self.app.append_jsonl(self.app.scope_file('main', 'chat'), {'role': 'user', 'text': 'SECRETCHAT', 'at': server.now_iso()})
        runs = []

        def popen(cmd, **kw):
            stdin = {}
            proc = Mock(pid=0)
            answer = stream({'found': False, 'fact': '', 'url': '', 'source': '', 'confidence': 'low'})
            proc.communicate = lambda text=None, timeout=None: (stdin.update(text=text), runs.append((cmd, text, kw)), (answer, None))[-1]
            return proc
        with patch.object(copilot.subprocess, 'Popen', popen), \
                patch.dict('os.environ', {'ELEVENLABS_API_KEY': 'SECRETKEY', 'SOME_TOKEN': 'SECRETKEY'}):
            self.c.enqueue([term('Flourline delivery planning software', 'product', ['terms', 'SECRETASK about the merger'], 'SECRETSAID we use Flourline')],
                           ['SECRETTRANSCRIPT'])
            self.settle()
        (cmd, stdin, kw), = runs
        sent = json.dumps([cmd, stdin, kw['cwd']])
        self.assertIn('Flourline delivery planning software', stdin)
        self.assertIn(copilot.ASKS['terms'], stdin)  # the question is one of the fixed ones, word for word
        for private in ('SECRET', 'Crumb', 'merger', str(self.app.client)):
            self.assertNotIn(private, sent)
        self.assertNotIn('SECRETKEY', json.dumps(kw['env']))
        self.assertEqual(cmd[cmd.index('--tools') + 1], 'WebSearch,WebFetch')
        allowed = cmd[cmd.index('--allowedTools') + 1:cmd.index('--disallowedTools')]
        self.assertEqual(allowed, ['WebSearch', 'WebFetch'])
        self.assertIn('--strict-mcp-config', cmd)
        self.assertIn('--safe-mode', cmd)
        self.assertNotIn('--mcp-config', cmd)
        self.assertTrue(kw['start_new_session'])

    def test_research_refuses_a_cli_without_isolation_flags(self):
        self.app.claude_help = '--tools --system-prompt'
        self.assertEqual(self.c.ready(), 'version')
        self.assertEqual(self.c.enqueue([{'term': 'Flourline software', 'kind': 'product'}], []), [])

    def test_private_or_vague_terms_do_not_leave(self):
        self.c.set_goal('win the contract for delivery planning in Leeds')
        said = 'honestly the owner wants to sell the whole chain before the summer ends'
        for term, kind in (('owner wants to sell the whole chain', 'claim'), ('Crumb Bakery Leeds', 'company'), ('contract for delivery planning in Leeds', 'claim'),
                           ('our client Flourline', 'company'), ('Marta', 'person'), ('marta@example.com', 'person'), ('x' * 90, 'company'), ('ok term', 'gossip')):
            self.assertIsNone(self.c.clean_term(term, kind, [said]), term)
        self.assertEqual(self.c.clean_term(' "Flourline Ltd York" ', 'company', [said]), 'Flourline Ltd York')
        self.assertEqual(self.c.clean_term('Crumb Bakery Leeds', 'company', [], manual=True), 'Crumb Bakery Leeds')  # the FDE asked

    def test_slow_and_cancelled_processes_are_killed(self):
        cmd = [sys.executable, '-c', 'import time; time.sleep(30)']
        with patch.object(self.c, 'env', return_value=dict(os.environ)):
            t0 = time.time()
            self.assertIsNone(self.c.run(cmd, '', 0.5))
            out = []
            t = threading.Thread(target=lambda: out.append(self.c.run(cmd, '', 25)))
            t.start()
            while not self.c.procs:
                time.sleep(0.02)
            self.c.cancel()
            t.join(5)
        self.assertFalse(t.is_alive())
        self.assertFalse(self.c.procs)
        self.assertLess(time.time() - t0, 10)

    def test_spotter_cannot_leak_the_goal_or_check_what_the_fde_said(self):
        self.c.set_goal('A way in with Panelio for hotels')
        text = 'Mikrofon: We host on Cloudnest.\nKomputer: An agency called Green Finch made our site and it was bad.'
        terms = [term('Panelio', 'product', ['terms'], 'An agency called Green Finch'),
                 term('Cloudnest hosting', 'product', ['terms'], 'We host on Cloudnest'),
                 term('Green Finch agency', said='An agency called Green Finch made our site')]
        self.app.transcript_file = Mock(return_value=None)
        for t in terms:
            with patch.object(self.c, 'ask', return_value={'terms': [t]}), patch.object(self.c, 'check', return_value={'status': 'none'}):
                self.c.spot(text, '')
                self.settle()
        self.assertEqual([x['term'] for x in self.c.items()], ['Green Finch agency'])

    def test_fact_needs_a_page_the_process_really_saw(self):
        fact = {'found': True, 'fact': 'Flourline costs 40 USD a month.', 'url': 'https://flourline.example.com/pricing', 'source': 'Flourline', 'confidence': 'high'}
        search = ('WebSearch', {'query': 'q'}, 'Links: [{"title":"x","url":"https://flourline.example.com/pricing"}]')
        opened = ('WebFetch', {'url': 'https://flourline.example.com/pricing/'}, 'page')
        for out, status, conf in ((stream(fact), 'none', None), (stream(fact, search), 'done', 'medium'), (stream(fact, search, opened), 'done', 'high'),
                                  (stream({**fact, 'url': 'javascript:alert(1)'}, search), 'none', None), (stream({**fact, 'found': False}, search), 'none', None),
                                  (None, 'timeout', None), ('garbage', 'error', None)):
            with patch.object(self.c, 'run', return_value=out):
                got = self.c.check('Flourline', 'product')
            self.assertEqual((got['status'], got.get('confidence')), (status, conf))

    def research(self, terms, judge, found=None, **kw):
        found = found or FACT
        with patch.object(self.c, 'check', return_value=dict(found)) as check, patch.object(self.c, 'ask', return_value=judge):
            self.c.enqueue(terms, [], **kw)
            self.settle()
        return check

    def test_only_facts_for_the_goal_reach_the_main_view_and_nothing_is_checked_twice(self):
        mill = term('Flourline Ltd Leeds', said='s')
        self.research([mill], {'show': False, 'why': ''})
        self.research([term('Rye import duty 2026', 'number', ['truth'])], {'show': True, 'why': 'Sizes the saving.'})
        self.assertEqual([x['main'] for x in self.c.items()], [False, True])
        self.assertFalse(self.research([mill], {'show': True, 'why': 'x'}).called)
        missing = {'status': 'none'}
        self.research([term('Unknown Mill Ltd')], {}, missing)
        self.assertEqual((self.c.items()[-1]['status'], self.c.items()[-1]['main']), ('none', False))
        low = {'status': 'done', 'fact': 'Maybe.', 'url': 'https://a.example.com', 'source': 'A', 'confidence': 'low'}
        self.research([term('Oat price index', 'number', ['truth'])], {'show': True, 'why': 'x'}, low)
        self.assertFalse(self.c.items()[-1]['main'])
        self.assertNotIn('said', self.c.state()['research']['items'][0])

    def test_follow_up_can_read_parent_during_update(self):
        parent = self.c.update('venue', quiet=True, status='running', fact='Alder runs the pier.')
        observed = []

        def partial_write(path, data, encoding):
            with path.open('w', encoding=encoding) as f:
                # The child can run after truncate but before the first byte is written.
                observed.append(self.c.items())
                f.write(data)

        with patch.object(Path, 'write_text', partial_write):
            self.c.update('venue', quiet=True, status='done')
        self.assertEqual(observed, [[parent]])
        self.assertEqual(self.c.items()[0]['status'], 'done')

    def test_one_step_from_a_venue_to_who_stands_behind_it(self):
        venue = {**FACT, 'fact': 'Lantern Pier is run by Alder Leisure Ltd, director Ida Crane.', 'lead': {'name': 'Ida Crane', 'kind': 'person'}}
        person = {**FACT, 'fact': 'Ida Crane also owns Crane Hotels, nine hotels.', 'lead': {'name': 'Crane Family Trust', 'kind': 'company'}}
        with patch.object(self.c, 'check', side_effect=[venue, person]) as check, patch.object(self.c, 'ask', return_value={'show': True, 'why': 'w'}):
            self.c.set_goal('Get to Ida Crane')  # the name came from a public page, so it is no leak of the goal
            self.c.enqueue([term('Lantern Pier Whitby')], [])
            self.settle()
        self.assertEqual([c.args[0] for c in check.call_args_list], ['Lantern Pier Whitby', 'Ida Crane'])  # and no third step
        first, second = self.c.items()
        self.assertEqual((second['parent'], second['origin'], second['asks'], second['main']), (first['id'], 'web', ['reach'], True))
        self.assertEqual(check.call_args_list[1].args[3]['fact'], venue['fact'])
        with patch.object(self.c, 'check', return_value=venue) as check, patch.object(self.c, 'ask', return_value={'show': True, 'why': 'w'}):
            self.c.enqueue([term('Beacon Arcade Scarborough')], [])  # leads to the same person: known already
            self.settle()
        self.assertEqual(check.call_count, 1)
        venue['lead'] = {'name': 'Otto Vale', 'kind': 'person'}
        for found, asks, name, show in (({**venue, 'confidence': 'low'}, ['owner'], 'Moss Hall', True), (venue, ['size'], 'Fern Court', True),
                                        ({**venue, 'lead': {'name': 'Crumb Bakery', 'kind': 'company'}}, ['owner'], 'Reed House', True),
                                        (venue, ['owner'], 'Elm Yard', False)):  # the last one: a namesake, the judge said no
            with patch.object(self.c, 'check', return_value=found) as check, patch.object(self.c, 'ask', return_value={'show': show, 'why': 'w'}):
                self.c.enqueue([term(name, asks=asks)], [])
                self.settle()
            self.assertEqual(check.call_count, 1, name)

    def test_second_step_gets_the_public_fact_and_nothing_else(self):
        self.c.set_goal('SECRETGOAL')
        with patch.object(self.c, 'run', return_value=None) as run:
            self.c.check('Ida Crane', 'person', ['reach'], {'fact': 'PUBLICFACT', 'url': 'https://a.example.com', 'said': 'SECRETSAID'})
        cmd, stdin = run.call_args.args[:2]
        self.assertIn('PUBLICFACT', stdin)
        self.assertIn('The same name alone is not enough', cmd[cmd.index('--system-prompt') + 1])
        self.assertNotIn('SECRET', json.dumps([cmd, stdin]))

    def test_a_missed_name_gets_one_more_try_when_the_call_gives_a_better_detail(self):
        self.research([term('Lantern Pier film studio')], {}, {'status': 'none'})
        self.assertFalse(self.research([term('Lantern Pier studio')], {}, {'status': 'none'}).called)
        self.assertTrue(self.research([term('Lantern Pier studio Whitby')], {}, {'status': 'none'}).called)
        self.assertFalse(self.research([term('Lantern Pier studio harbour')], {}, {'status': 'none'}).called)

    def test_descriptions_are_not_checked_on_their_own(self):
        self.assertNotIn('about', copilot.SPOT_ASKS)
        for asks in (['about'], [], ['gossip'], None):
            self.assertFalse(self.research([{'term': 'Flourline planner', 'kind': 'product', 'asks': asks}], {}).called)
        self.assertTrue(self.research([{'term': 'Flourline planner', 'kind': 'product'}], {}, manual=True).called)  # the FDE asked

    def test_parallel_limit_budget_and_switch(self):
        gate, peak, now = threading.Event(), [0], [0]

        def slow(*_):
            now[0] += 1
            peak[0] = max(peak[0], now[0])
            gate.wait(5)
            now[0] -= 1
            return {'status': 'none'}
        names = ['Alder Mill', 'Birch Foods', 'Cedar Logistics', 'Dogwood Software', 'Elm Insurance', 'Fir Packaging']
        with patch.object(self.c, 'check', side_effect=slow):
            for n in names:
                self.c.enqueue([term(n)], [])
            time.sleep(.1)
            self.assertEqual(sum(x['status'] == 'running' for x in self.c.items()), copilot.MAX_PARALLEL)
            self.app.model_override, self.app.agent_backend, self.app.analysis_auto, self.app.analysis_interval = '', 'claude', True, 3
            self.assertFalse(self.app.update_settings({'research': False})['research'])  # the switch stops everything at once
            gate.set()
            self.settle()
        self.assertEqual(peak[0], copilot.MAX_PARALLEL)
        self.assertEqual({x['status'] for x in self.c.items()}, {'stopped'})
        self.assertEqual(self.c.enqueue([term('Gum Trading')], []), [])
        cmd = self.app.chat_cmd({'session_id': 's', 'started': False})
        self.assertIn('WebSearch', cmd[cmd.index('--disallowedTools'):cmd.index('--mcp-config')])
        self.assertFalse(json.loads((self.app.live / 'settings.json').read_text())['research'])
        self.c.enabled = True
        self.c.log_cost('check', self.c.day_budget, 1)
        self.assertEqual(self.c.enqueue([term('Hazel Bank')], []), [])

    def test_hanging_process_is_killed(self):
        t0 = time.time()
        self.assertIsNone(self.c.run(['sh', '-c', 'sleep 30 & sleep 30'], '', .3))
        self.assertLess(time.time() - t0, 5)
        self.assertFalse(self.c.procs)

    def test_transcript_does_not_wait_for_research(self):
        stamp = self.app.start_recording(True, '')['stamp']
        gate = threading.Event()
        with patch.object(self.c, 'ask', side_effect=lambda *a: gate.wait(5) and {'terms': []}) as ask:
            t0 = time.time()
            for i in range(4):
                self.app.add_spans(stamp, [{'t0': i * 60000, 't1': i * 60000 + 50000, 'text': 'We bake. ' * 100}])
            self.assertLess(time.time() - t0, 1)
            gate.set()
            self.settle()
        self.assertEqual(ask.call_count, 1)  # one look at a time; the rest waits for the next one

    def test_check_message_runs_in_background_and_other_messages_go_to_the_agent(self):
        self.app.start_chat = Mock(return_value=True)
        self.app.transcript_file = Mock(return_value=None)
        with patch.object(self.c, 'ask', return_value={'web': True, 'terms': [term('Flourline Ltd Leeds')]}), \
                patch.object(self.c, 'check', return_value={'status': 'none'}):
            self.assertTrue(self.c.on_message('check Flourline', 'main'))
            self.settle()
        self.assertEqual([m['role'] for m in self.app.chat_log()], ['user', 'assistant'])
        self.assertFalse(self.app.start_chat.called)
        with patch.object(self.c, 'ask', return_value={'web': False, 'terms': []}):
            self.c.on_message('check what Marta said about the list', 'main')
            self.settle()
            self.app.start_chat.assert_called_once()
            self.assertFalse(self.c.on_message('what now?', 'main'))
            self.settle()


if __name__ == '__main__':
    unittest.main()
