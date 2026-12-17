"""Analysis mode of the live screen: transcription once, source, agent run, decisions, questions. No network."""
import io
import json
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import workspace
from tools.export import export
from tools.live import question_files, server
from tools.live.analysis_api import AnalysisApi
from tools.live.analysis_common import ApiError
from tools.live.proposals import PREVIOUS, find_place
from tools.live.transcripts import build_segments, find_flags
from tools.mcp.server import create_server
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph import Graph
from tools.ontology.nodes.evidence import quote_found

BODY = ('Uczestnicy: Anna (magazyn), Tomek (FDE)\n\n[00:00] Tomek: Co się psuje najczęściej?\n'
        '[00:04] Anna: Zwroty. W październiku było „sto dwadzieścia” zwrotów – każdy kosztuje 40 złotych.\n'
        '[00:15] Anna: Marek odpowiada za reklamacje w programie Subiekt.\n')
QUESTIONS = '''# Visit (data nieustalona) — Anna
Goal of this visit: zwroty

## Deepen
### 1. Ile było zwrotów w październiku?
- closes when: liczba
- status: (after the visit) answered / partly / not asked

### 2. Ile kosztuje jeden zwrot?
- custom note: zostaje

## Widen
### 3. Co się psuje w dziale zakupów?

## Ask for documents
- raport zwrotów
'''


def words(*turns):
    """ElevenLabs word list from (speaker, start, text)."""
    out = []
    for speaker, start, text in turns:
        for i, word in enumerate(text.split()):
            out += [{'type': 'word', 'text': word, 'start': start + i / 10, 'end': start + i / 10 + .1, 'speaker_id': speaker},
                    {'type': 'spacing', 'text': ' ', 'start': start, 'end': start, 'speaker_id': speaker}]
    return {'language_code': 'pol', 'text': '', 'words': out}


ANSWER = words(('speaker_0', 0, 'Co się psuje?'), ('speaker_1', 3, 'Zwroty, Jan Kowalski dzwoni 601 222 333.'),
               ('speaker_1', 9, ' '.join(['Długa wypowiedź o zwrotach bez końca.'] * 12)), ('speaker_0', 30, 'Dziękuję.'))


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.client = Path(temp.name)
        app = self.app = server.Live.__new__(server.Live)
        app.client, app.lang, app.cfg, app.port, app.secret = self.client, 'pl', {'language': 'pl'}, 8500, 'token'
        app.hub, app.lock, app.recording, app.claude = Mock(), threading.RLock(), None, 'claude'
        app.live = self.client / 'raw' / 'live'
        app.claude_help = ''
        self.api = AnalysisApi(app)
        (self.client / 'raw').mkdir()
        key = patch('tools.doctor.load_key', return_value='key')
        key.start()
        self.addCleanup(key.stop)

    def fails(self, code, call, *args, **kwargs):
        with self.assertRaises(ApiError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def graph(self):
        """An approved graph and one consented conversation."""
        with Graph(workspace.graph_path(self.client)) as g:
            src = g.add_node('Rozmowa z Anną', TYPES.SOURCE, {'kind': 'interview', 'body': BODY, 'date': '2026-12-10',
                                                              'provenance': 'test', 'consent': True}).id
            self.firm = g.add_node('Firma', TYPES.ENTITY, {'category': 'company'}, source=src, quote='Zwroty').id
            self.process = g.add_node('Reklamacje', TYPES.ENTITY, {'category': 'process', 'summary': 'stary opis'},
                                      source=src, quote='reklamacje').id
            for node in (src, self.firm, self.process):
                g.update_node(node, {'review': 'approved'})
        self.source = src

    def node(self, node):
        with workspace.open_graph(self.client) as g:
            return g.read_nodes([node])[0]['properties']

    def decide(self, node, decision, **extra):
        item = next(i for i in self.api.proposals.list() if i['id'] == node)
        return self.api.proposals.decide([{'id': node, 'decision': decision, 'rev': item['rev'], **extra}])


class RecordingTests(Case):
    def setUp(self):
        super().setUp()
        (self.client / 'raw' / '2026-12-10-0900.m4a').write_bytes(b'0123456789')
        self.convert = self.api.recordings.convert = Mock(return_value=ANSWER)
        self.rid = self.api.recordings.list()[0]['id']

    def transcribe(self, **kwargs):
        return self.api.recordings.transcribe(self.rid, wait=True, **kwargs)

    def ready(self):
        self.transcribe()
        draft = self.api.recordings.draft(self.rid)
        return self.api.recordings.edit(self.rid, draft['rev'], [
            {'op': 'speaker', 'id': 'speaker_0', 'name': 'Tomek', 'role': 'FDE', 'me': True},
            {'op': 'speaker', 'id': 'speaker_1', 'name': 'Anna', 'role': 'magazyn'},
            {'op': 'cut', 'id': 's2', 'fragment': 'Jan Kowalski'}, {'op': 'cut', 'id': 's2', 'fragment': '601 222 333'}])

    def test_the_same_recording_is_never_paid_for_twice_without_confirmation(self):
        self.assertEqual(self.api.recordings.list()[0]['status'], 'new')
        self.transcribe(speakers=2)
        self.assertEqual(self.convert.call_args.kwargs, {'language': 'pl', 'speakers': 2})
        self.assertEqual(self.api.recordings.list()[0]['status'], 'draft')
        self.assertEqual(self.fails('already_transcribed', self.transcribe).details['reason'], 'transcribed')
        copy = self.client / 'raw' / 'kopia.m4a'
        copy.write_bytes(b'0123456789')
        other = next(r['id'] for r in self.api.recordings.list() if r['file'] == 'raw/kopia.m4a')
        self.assertEqual(self.fails('already_transcribed', self.api.recordings.transcribe, other).details['reason'], 'same_file')
        self.assertEqual(self.convert.call_count, 1)
        self.transcribe(confirm=True)
        self.assertEqual(self.convert.call_count, 2)
        self.assertEqual(len(list((self.client / 'raw' / 'analysis' / self.rid).glob('response*.json'))), 2)  # the first answer stays

    def test_recording_still_arriving_is_not_paid_for_by_accident(self):
        self.app.live.mkdir()
        mark = self.app.live / '2026-12-10-0900.audio.json'
        mark.write_text('{"type": "mp4", "bytes": null}')
        self.assertFalse(self.api.recordings.list()[0]['audio_complete'])
        self.fails('audio_incomplete', self.transcribe)
        mark.write_text('{"type": "mp4", "bytes": 10}')
        self.transcribe()
        self.assertEqual(self.convert.call_count, 1)

    def test_failed_and_interrupted_requests(self):
        self.convert.side_effect = RuntimeError('ElevenLabs HTTP 500')
        self.transcribe()
        row = self.api.recordings.list()[0]
        self.assertEqual((row['status'], row['error']), ('failed', 'ElevenLabs HTTP 500'))
        job = self.client / 'raw' / 'analysis' / self.rid / 'job.json'
        job.write_text(json.dumps({'status': 'running'}))
        self.assertEqual(self.api.recordings.list()[0]['status'], 'interrupted')
        self.assertEqual(self.fails('already_transcribed', self.transcribe).details['reason'], 'interrupted')

    def test_answer_of_the_transcribe_skill_is_used_for_free(self):
        (self.client / 'raw' / '2026-12-10-0900-TRANSKRYPCJA.txt.json').write_text(json.dumps(ANSWER))
        self.assertFalse(self.transcribe()['paid'])
        self.convert.assert_not_called()
        self.assertEqual(self.api.recordings.draft(self.rid)['segments'][0]['text'], 'Co się psuje?')

    def test_segments_and_flags(self):
        segments = build_segments(ANSWER)
        self.assertEqual([s['speaker'] for s in segments], ['speaker_0', 'speaker_1', 'speaker_1', 'speaker_0'])
        self.assertTrue(segments[1]['text'].endswith('.'))
        flags = {(f['kind'], f['text']) for f in find_flags(segments, {})}
        self.assertEqual(flags, {('surname', 'Jan Kowalski'), ('number', '601 222 333')})
        spoken = 'sześćset jeden, dwieście dwadzieścia dwa, trzysta trzydzieści trzy'
        found = find_flags([{'id': 's1', 't0': 0, 'removed': False, 'text': f'Numer {spoken}. Było sto dwadzieścia zwrotów i dwa kursy.'}], {})
        self.assertEqual([(f['kind'], f['text']) for f in found], [('number', spoken)])

    def test_corrections_are_atomic_and_versioned(self):
        self.transcribe()
        draft = self.api.recordings.draft(self.rid)
        edit = self.api.recordings.edit
        self.fails('first_name_only', edit, self.rid, draft['rev'], [{'op': 'remove', 'ids': ['s1']},
                                                                     {'op': 'speaker', 'id': 'speaker_0', 'name': 'Jan Nowak'}])
        self.assertFalse(self.api.recordings.draft(self.rid)['segments'][0]['removed'])
        draft = edit(self.rid, draft['rev'], [{'op': 'split', 'id': 's2', 'at': 8}, {'op': 'assign', 'ids': ['s2'], 'speaker': 'new'},
                                              {'op': 'text', 'id': 's1', 'text': 'Co nie działa?'}])
        self.assertEqual([s['text'] for s in draft['segments'][:3]][:2], ['Co nie działa?', 'Zwroty,'])
        self.assertEqual(draft['segments'][1]['speaker'], 'speaker_2')
        self.assertEqual(draft['segments'][2]['id'], 's5')
        self.assertEqual(draft['changed'], 1)
        self.fails('stale', edit, self.rid, draft['rev'] - 1, [{'op': 'reset', 'id': 's1'}])

    def test_source_needs_consent_names_and_a_look_at_flags(self):
        self.transcribe()
        save, draft = self.api.recordings.save, self.api.recordings.draft(self.rid)
        for consent in (False, None, 'true', 1):
            self.fails('consent', save, self.rid, draft['rev'], consent=consent)
        self.fails('speakers_unnamed', save, self.rid, draft['rev'], consent=True)
        draft = self.api.recordings.edit(self.rid, draft['rev'], [
            {'op': 'speaker', 'id': 'speaker_0', 'name': 'Tomek'}, {'op': 'speaker', 'id': 'speaker_1', 'role': 'magazyn'}])
        self.assertEqual(len(self.fails('open_flags', save, self.rid, draft['rev'], consent=True).details['flags']), 2)
        self.assertFalse(workspace.exists(self.client))

    def test_saved_source_has_no_removed_words_and_is_fixed_once_quoted(self):
        draft = self.ready()
        draft = self.api.recordings.edit(self.rid, draft['rev'], [{'op': 'remove', 'ids': ['s3']}])
        saved = self.api.recordings.save(self.rid, draft['rev'], consent=True)
        with workspace.open_graph(self.client) as g:
            source = g.find_nodes(type=TYPES.SOURCE)[0]
        body = source.properties['body']
        self.assertTrue(body.startswith('Uczestnicy: Tomek (FDE), Anna (magazyn)\n'))
        self.assertIn('[00:03] Anna: Zwroty, […] dzwoni […].', body)
        self.assertIn('[00:14] [fragment usunięty przed zapisem]', body)
        self.assertNotIn('Kowalski', body)
        self.assertEqual(body.count('Długa'), 9)  # a long monologue is several fragments, one of them removed
        self.assertEqual((source.properties['consent'], source.properties['review'], source.properties['date'], source.name),
                         (True, 'approved', '2026-12-10', 'Rozmowa 2026-12-10: Anna'))
        self.assertEqual(self.api.recordings.list()[0]['status'], 'saved')
        # a correction before anything quotes it replaces the same source
        draft = self.api.recordings.edit(self.rid, self.api.recordings.draft(self.rid)['rev'], [{'op': 'text', 'id': 's4', 'text': 'Dzięki.'}])
        again = self.api.recordings.save(self.rid, draft['rev'], consent=True)
        self.assertEqual(again['source_id'], saved['source_id'])
        with Graph(workspace.graph_path(self.client)) as g:
            g.add_node('Firma', TYPES.ENTITY, {'category': 'company'}, source=saved['source_id'], quote='Dzięki')
        draft = self.api.recordings.edit(self.rid, self.api.recordings.draft(self.rid)['rev'], [{'op': 'text', 'id': 's4', 'text': 'Inaczej.'}])
        self.fails('source_cited', self.api.recordings.save, self.rid, draft['rev'], consent=True)

    def test_other_date_still_ends_the_after_visit_stage(self):
        with Graph(workspace.graph_path(self.client)) as g:
            src = g.add_node('Notatka', TYPES.SOURCE, {'kind': 'document', 'body': 'Firma', 'date': '2026-12-01', 'provenance': 'x'})
            g.add_node('Firma', TYPES.ENTITY, {'category': 'company'}, source=src.id, quote='Firma')
        self.assertEqual(workspace.stage(self.client)['stage'], 'after-visit')
        draft = self.ready()
        draft = self.api.recordings.edit(self.rid, draft['rev'], [{'op': 'date', 'date': '2026-12-09'}])
        self.api.recordings.save(self.rid, draft['rev'], consent=True)
        self.assertEqual(workspace.stage(self.client)['stage'], 'questions')

    def test_upload_never_replaces_a_file(self):
        first = self.api.recordings.upload('../../Rozmowa z Anną.M4A', b'audio')
        second = self.api.recordings.upload('Rozmowa z Anną.m4a', b'other')
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual((self.client / 'raw' / 'Rozmowa-z-Anną.m4a').read_bytes(), b'audio')
        self.fails('format', self.api.recordings.upload, 'plik.exe', b'x')


class ProposalTests(Case):
    def setUp(self):
        super().setUp()
        self.graph()

    def propose(self):
        with Graph(workspace.graph_path(self.client)) as g:
            problem = g.add_node('Zwroty', TYPES.PROBLEM, {'summary': 'Dużo zwrotów'}, source=self.source, quote='Zwroty').id
            value = g.add_value(problem, 'frequency', {'low': 120, 'high': 120, 'unit': '/month', 'basis': 'stated', 'author': 'agent'},
                                source=self.source, quote='było "sto dwadzieścia" zwrotów - każdy').id
            system = g.add_node('Subiekt', TYPES.ENTITY, {'category': 'system'}, source=self.source, quote='Subiekt').id
            person = g.add_node('Marek', TYPES.ENTITY, {'category': 'person'}, source=self.source, quote='Marek').id
            for start, end, relation in ((problem, self.process, 'AFFECTS'), (self.process, system, 'USES'), (person, self.process, 'OWNS')):
                g.link_node(start, end, relation, quote='Marek odpowiada za reklamacje', source_id=self.source, review='proposed')
        return problem, value, system, person

    def test_list_has_quotes_with_their_place(self):
        problem, value, system, person = self.propose()
        items = self.api.proposals.list()
        self.assertEqual([i['id'] for i in items], [problem, value, person, system])
        self.assertEqual([i['minor'] for i in items], [False, False, False, True])
        quote = items[1]['quotes'][0]
        self.assertEqual((quote['place']['time'], quote['place']['speaker']), ('00:04', 'Anna'))
        self.assertEqual(BODY[quote['place']['start']:quote['place']['end']], 'było „sto dwadzieścia” zwrotów – każdy')
        self.assertEqual(self.api.proposals.list(source='other'), [])

    def test_what_is_open_on_the_screen_goes_with_one_message_only(self):
        self.propose()
        item = next(i for i in self.api.proposals.list() if i['item'] == 'node')
        seen = {'scope': 'main', 'source_id': self.source, 'proposal_id': item['id']}
        line = self.api.chat_context('main', {'context': seen})['screen']
        for text in (self.source, item['id'], item['title'], item['quotes'][0]['text'], 'update_node', 'you cannot'):
            self.assertIn(text, line)
        self.assertEqual(self.api.chat_context('main', {})['screen'], '')  # nothing is remembered for the next message
        for change, code in (({'scope': 'conv-1'}, 'context_scope'), ({'source_id': 'gone'}, 'context_gone'),
                             ({'proposal_id': 'gone'}, 'context_gone'), ({'proposal_id': 7}, 'context')):
            with self.assertRaises(ApiError) as stopped:
                self.api.chat_context('main', {'context': {**seen, **change}})
            self.assertEqual(stopped.exception.code, code)

    def test_place_agrees_with_the_graph_rule_for_quotes(self):
        for quote in ('Subiekt', 'SUBIEKT.\n', 'było "sto', 'nie ma tego', '', 'zwrotów - każdy', 'Anna:  Zwroty'):
            self.assertEqual(find_place(BODY, quote) is not None, quote_found(BODY, quote), quote)

    def test_approval_does_not_touch_verification_and_takes_corrections(self):
        problem, value, _, _ = self.propose()
        with Graph(workspace.graph_path(self.client)) as g:
            data = g.add_node('Raport', TYPES.SOURCE, {'kind': 'data', 'body': '120 zwrotów', 'date': '2026-12-11', 'provenance': 'eksport'}).id
            g.link_node(value, data, RELATIONS.SOURCED_FROM, quote='120 zwrotów')
            g.update_node(value, {'basis': 'data', 'verdict': 'confirmed', 'verified_by': 'ktoś inny',
                                  'verification_source': data, 'verification_quote': '120 zwrotów'})
        before = self.node(value)
        self.decide(value, 'approve')
        self.assertEqual(self.node(value), {**before, 'review': 'approved'})
        self.api.proposals.decide([{'id': value, 'decision': 'reopen'}])
        self.decide(value, 'approve', changes={'high': 130})  # another number than the verified one
        self.assertEqual((self.node(value)['verdict'], self.node(value)['high']), ('unverified', 130))
        for field in ('verdict', 'verified_by', 'basis', 'review', 'id'):
            self.fails('changes', self.decide, problem, 'approve', changes={field: 'confirmed'})
        self.decide(problem, 'approve', changes={'name': 'Zwroty z magazynu', 'stage': 'diagnosed'})
        self.assertEqual((self.node(problem)['name'], self.node(problem)['review']), ('Zwroty z magazynu', 'approved'))

    def test_rejection_needs_a_reason_and_takes_numbers_and_links_along(self):
        problem, value, _, _ = self.propose()
        self.fails('reason', self.decide, problem, 'reject', reason=' ')
        result = self.decide(problem, 'reject', reason='to nie jest problem')
        self.assertEqual(len(result['results'][0]['also']), 2)
        self.assertEqual(self.node(value)['review'], 'rejected')
        self.assertIn('to nie jest problem', self.node(problem)['note'])
        with workspace.open_graph(self.client) as g:
            self.assertEqual(g.query('MATCH (:problem)-[r:AFFECTS]->() RETURN r.review AS review')[0]['review'], 'rejected')
        self.assertEqual(self.api.proposals.decided()[0]['reason'], 'to nie jest problem')

    def test_only_minor_items_go_together(self):
        problem, _, system, person = self.propose()
        revs = {i['id']: i['rev'] for i in self.api.proposals.list()}
        both = [{'id': k, 'decision': 'approve', 'rev': revs[k]} for k in (system, person)]
        self.assertEqual(self.fails('one_by_one', self.api.proposals.decide, both).details['ids'], [person])
        self.decide(person, 'approve')
        with workspace.open_graph(self.client) as g:  # the responsibility shown with the person is decided with the person
            self.assertEqual(g.query('MATCH ()-[r:OWNS]->() RETURN r.review AS review')[0]['review'], 'approved')
        self.fails('decided', self.api.proposals.decide, [{'id': person, 'decision': 'approve', 'rev': revs[person]}])
        self.fails('stale', self.api.proposals.decide, [{'id': problem, 'decision': 'approve', 'rev': 'old'}])

    def test_one_link_can_be_rejected_alone(self):
        _, _, _, person = self.propose()
        link = next(i for i in self.api.proposals.list() if i['id'] == person)['links'][0]
        self.api.proposals.reject_link(link['id'], 'odpowiada Kasia')
        self.assertEqual(next(i for i in self.api.proposals.list() if i['id'] == person)['links'], [])
        self.decide(person, 'approve')
        with workspace.open_graph(self.client) as g:
            self.assertEqual(g.query('MATCH ()-[r:OWNS]->() RETURN r.review AS review')[0]['review'], 'rejected')

    # ---------- taking a decision back ----------
    def exported(self):
        with workspace.open_graph(self.client) as g:
            return export(g)

    def link_of(self, node, relation):
        item = next(i for i in self.api.proposals.list() if i['id'] == node)
        return next(x for x in item['links'] if x['relation'] == relation)

    def back(self, node, before):
        """Undo works from a new process too: everything it needs is on the disk."""
        result = AnalysisApi(self.app).proposals.decide([{'id': node, 'decision': 'reopen'}])['results'][0]
        self.assertEqual(self.exported(), before)
        self.assertNotIn('status_only', result)
        return result

    def test_undo_brings_back_the_text_and_the_verification_and_returns_the_correction(self):
        problem, value, _, _ = self.propose()
        with Graph(workspace.graph_path(self.client)) as g:
            data = g.add_node('Raport', TYPES.SOURCE, {'kind': 'data', 'body': '120 zwrotów', 'date': '2026-12-11', 'provenance': 'eksport'}).id
            g.link_node(value, data, RELATIONS.SOURCED_FROM, quote='120 zwrotów')
            g.update_node(value, {'basis': 'data', 'verdict': 'confirmed', 'verified_by': 'ktoś inny',
                                  'verification_source': data, 'verification_quote': '120 zwrotów'})
        before = self.exported()
        self.decide(value, 'approve', changes={'high': 130, 'note': 'dopisek'})
        self.assertEqual(self.back(value, before)['restored'], [{'id': value, 'changes': {'high': 130, 'note': 'dopisek'}}])
        self.decide(problem, 'approve', changes={'name': 'Inna nazwa', 'summary': 'dopisane'})
        self.back(problem, before)
        self.assertEqual(self.api.proposals.decided()[0]['decision'], 'reopen')
        self.fails('reopen', self.api.proposals.decide, [{'id': problem, 'decision': 'reopen'}])  # only once

    def test_undo_brings_back_links_and_values_decided_together(self):
        problem, value, _, person = self.propose()
        before = self.exported()
        self.assertEqual(len(self.decide(person, 'approve')['results'][0]['also']), 1)
        self.back(person, before)
        self.decide(person, 'reject', reason='nie ta osoba')
        self.back(person, before)
        self.decide(problem, 'reject', reason='to nie jest problem')
        self.back(problem, before)
        self.decide(problem, 'reject', reason='to nie jest problem')
        self.back(value, before)  # the number went with its problem, so it comes back with it

    def test_undo_of_one_link_and_of_a_source(self):
        _, _, _, person = self.propose()
        before, link = self.exported(), self.link_of(person, 'OWNS')
        done = self.api.proposals.reject_link(link['id'], 'odpowiada Kasia')
        self.api.proposals.undo(decision=done['decision_id'])
        self.assertEqual(self.exported(), before)
        self.fails('undone', self.api.proposals.undo, decision=done['decision_id'])
        self.fails('reopen', self.api.proposals.undo, decision='nie ma')
        with Graph(workspace.graph_path(self.client)) as g:
            note = g.add_node('Notatka', TYPES.SOURCE, {'kind': 'fde_note', 'body': 'x', 'date': '2026-12-11', 'provenance': 'test'}).id
        before = self.exported()
        self.decide(note, 'approve', changes={'name': 'Notatka z hali'})
        self.assertEqual(self.api.proposals.decided()[0]['undo'], 'full')
        self.back(note, before)

    def test_the_same_link_said_twice_is_rejected_and_undone_as_one(self):
        _, _, _, person = self.propose()
        first = self.link_of(person, 'OWNS')
        with Graph(workspace.graph_path(self.client)) as g:
            row = next(r for r in self.api.proposals._rows(g) if r['id'] == first['id'])
            g.link_node(row['source'], row['target'], row['relation'], source_id=self.source, quote='Subiekt', review='proposed')
        before = self.exported()
        twins = [x for x in next(p for p in self.api.proposals.list() if p['id'] == person)['links'] if x['relation'] == 'OWNS']
        self.assertEqual(len(twins), 2)
        done = self.api.proposals.reject_link([x['id'] for x in twins], 'odpowiada Kasia')
        self.assertEqual(done['also'], [twins[1]['id']])
        self.assertFalse([x for x in next(p for p in self.api.proposals.list() if p['id'] == person)['links'] if x['relation'] == 'OWNS'])
        self.api.proposals.undo(decision=done['decision_id'])
        self.assertEqual(self.exported(), before)
        rejected = self.exported()
        self.fails('decided', self.api.proposals.reject_link, [twins[0]['id'], 'nie ma'], 'powód')
        self.assertEqual(self.exported(), rejected)  # all or nothing

    def test_undo_of_several_approved_together(self):
        _, _, system, _ = self.propose()
        with Graph(workspace.graph_path(self.client)) as g:
            other = g.add_node('Arkusz', TYPES.ENTITY, {'category': 'system'}, source=self.source, quote='Subiekt').id
            g.link_node(system, other, RELATIONS.FEEDS, source_id=self.source, quote='Subiekt', review='proposed')
        before = self.exported()
        revs = {i['id']: i['rev'] for i in self.api.proposals.list()}
        together = [{'id': k, 'decision': 'approve', 'rev': revs[k]} for k in (system, other)]
        done = self.api.proposals.decide(together)
        self.assertTrue(all(r['ok'] for r in done['results']))
        self.assertEqual(len(self.api.proposals.undo(batch=done['batch'])['restored']), 2)
        self.assertEqual(self.exported(), before)
        done = self.api.proposals.decide(together)
        with Graph(workspace.graph_path(self.client)) as g:
            g.update_node(system, {'summary': 'nowe'})
        before = self.exported()
        self.assertEqual(self.fails('changed_since', self.api.proposals.undo, batch=done['batch']).details['changed'], ['Subiekt'])
        self.assertEqual(self.exported(), before)  # all of them or none

    def test_undo_never_overwrites_a_later_change(self):
        problem, value, _, person = self.propose()
        link = self.link_of(person, 'OWNS')
        self.decide(problem, 'reject', reason='to nie jest problem')
        with Graph(workspace.graph_path(self.client)) as g:
            g.update_node(value, {'note': 'dopisane później'})
        before = self.exported()
        self.fails('changed_since', self.api.proposals.decide, [{'id': problem, 'decision': 'reopen'}])
        self.assertEqual(self.exported(), before)
        self.decide(person, 'approve')
        with Graph(workspace.graph_path(self.client)) as g:
            g.review_link(person, self.process, RELATIONS.OWNS, 'rejected', quote=link['quote']['text'], source_id=self.source)
        before = self.exported()
        self.fails('changed_since', self.api.proposals.decide, [{'id': person, 'decision': 'reopen'}])
        self.assertEqual(self.exported(), before)

    def test_a_decision_and_its_record_are_stored_together(self):
        problem, _, _, _ = self.propose()
        before = self.exported()
        self.decide(problem, 'approve')
        self.api.proposals.decide([{'id': problem, 'decision': 'reopen'}])
        log = self.api.proposals.log.read_bytes()
        record = self.api.proposals._record

        def broken(entry):
            record(entry)
            raise OSError('disk')
        with patch.object(self.api.proposals, '_record', broken), self.assertRaises(OSError):
            self.decide(problem, 'reject', reason='x')
        self.assertEqual((self.exported(), self.api.proposals.log.read_bytes()), (before, log))

    def test_an_older_decision_gets_only_its_status_back(self):
        problem, _, _, _ = self.propose()
        self.decide(problem, 'approve', changes={'name': 'Inna nazwa'})
        log = self.api.proposals.log
        entry = json.loads(log.read_text(encoding='utf-8'))
        for key in ('undo', 'decision_id', 'also'):
            entry.pop(key)
        log.write_text(json.dumps(entry) + '\n', encoding='utf-8')
        self.assertEqual(self.api.proposals.decided()[0]['undo'], 'status')
        result = self.api.proposals.decide([{'id': problem, 'decision': 'reopen'}])['results'][0]
        self.assertTrue(result['status_only'])
        self.assertEqual((self.node(problem)['name'], self.node(problem)['review']), ('Inna nazwa', 'proposed'))
        self.assertEqual([d['undo'] for d in self.api.proposals.decided()], [None, None])

    def test_no_decisions_while_the_agent_works_or_the_graph_is_open_elsewhere(self):
        _, _, system, _ = self.propose()
        self.api.agent.current = {'status': 'running', 'source_id': self.source}
        self.fails('agent_running', self.decide, system, 'approve')
        self.api.agent.current = None
        with Graph(workspace.graph_path(self.client)):
            self.fails('graph_busy', self.decide, system, 'approve')


class AgentGraphTests(Case, unittest.IsolatedAsyncioTestCase):
    """The MCP server as the agent of a run gets it."""

    async def call(self, tool, **args):
        _, data = await create_server(self.client, propose_links=True).call_tool(tool, args)
        return data

    async def test_links_to_approved_nodes_wait_and_changes_can_be_taken_back(self):
        self.graph()
        person = (await self.call('add_node', name='Marek', type='Entity', meta={'category': 'person'},
                                  source=self.source, quote='Marek'))['node']['id']
        await self.call('link_node', source=person, target=self.process, relation='OWNS', source_id=self.source,
                        quote='Marek odpowiada za reklamacje', first_hand=False)
        await self.call('link_node', source=self.process, target=self.firm, relation='PART_OF', source_id=self.source, quote='Zwroty')
        with self.assertRaisesRegex(Exception, 'already exists'):
            await self.call('link_node', source=self.process, target=self.firm, relation='PART_OF', source_id=self.source, quote='Zwroty')
        self.assertEqual(self.node(self.process)['review'], 'approved')
        with self.assertRaisesRegex(Exception, 'Agents cannot supply review'):
            await self.call('update_node', node=person, changes={'review': 'approved'})
        with self.assertRaisesRegex(Exception, 'written by the server'):
            await self.call('update_node', node=person, changes={PREVIOUS: '{}'})
        await self.call('update_node', node=self.process, changes={'summary': 'nowy opis', 'access': 'eksport'})
        await self.call('update_node', node=self.process, changes={'summary': 'jeszcze nowszy'})
        await self.call('link_node', source=self.process, target=self.source, relation='SOURCED_FROM', quote='programie Subiekt')
        items = {i['id']: i for i in self.api.proposals.list()}
        self.assertEqual(items[self.process]['change'], {'summary': ['stary opis', 'jeszcze nowszy'], 'access': [None, 'eksport']})
        before = self.node(self.firm)
        self.decide(person, 'approve')  # the responsibility does not wait for the changed description of the process
        with workspace.open_graph(self.client) as g:
            self.assertEqual(g.query('MATCH ()-[r:OWNS]->() RETURN r.review AS review')[0]['review'], 'approved')
        with workspace.open_graph(self.client) as g:
            waiting = export(g)
        self.decide(self.process, 'reject', reason='stary opis jest dobry')
        self.api.proposals.decide([{'id': self.process, 'decision': 'reopen'}])
        with workspace.open_graph(self.client) as g:
            self.assertEqual(export(g), waiting)  # the change the agent proposed waits again, with its quote
        self.decide(self.process, 'reject', reason='stary opis jest dobry')
        self.assertEqual(self.node(self.process), {'id': self.process, 'name': 'Reklamacje', 'kind': 'thing', 'category': 'process',
                                                   'summary': 'stary opis', 'review': 'approved'})
        self.assertEqual(self.node(self.firm), before)
        (link,) = self.api.proposals.list()
        self.assertEqual((link['title'], link['minor']), ('Reklamacje → Firma', True))
        self.decide(link['id'], 'approve')
        self.assertEqual(self.api.proposals.list(), [])


AGENT = textwrap.dedent('''
    import json, sys, time
    sys.stdin.read()
    def out(d): print(json.dumps(d), flush=True)
    def tool(i, name, args, error=False):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": args}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": error}]}})
    tool("1", "mcp__offdesk__get_context", {})
    tool("2", "mcp__offdesk__add_node", {"name": "Marek"})
    tool("3", "mcp__offdesk__add_value", {"kind": "frequency"}, True)
    if "--hang" in sys.argv: time.sleep(60)
    out({"type": "result", "is_error": False, "total_cost_usd": 0.1, "structured_output": json.loads(sys.argv[1])})
''')
RESULT = {
    'summary': 'Zwroty są drogie.',
    'debrief': {'worked': {'text': 'Pytanie o przypadek.', 'quote': 'Co się psuje najczęściej?', 'technique': 'przypadek'},
                'improve': [{'text': 'Brak dopytania o dokument.', 'quote': 'tego nikt nie powiedział'}]},
    'prepared_questions': [{'question': 'Ile było zwrotów w październiku?', 'status': 'answered', 'answer': '120'}],
    'next_questions': [{'part': 'widen', 'text': 'Kto liczy zwroty?', 'why': 'brak właściciela'},
                       {'part': 'deepen', 'text': 'Skąd jest 40 złotych?', 'why': 'liczba bez dokumentu'}],
    'documents': ['raport zwrotów za październik'],
}


class RunTests(Case):
    def setUp(self):
        super().setUp()
        self.graph()
        (self.client / 'questions').mkdir()
        (self.client / 'questions' / '2026-12-10-anna.md').write_text(QUESTIONS)

    def fake(self, *extra):
        def popen(cmd, **kwargs):
            self.cmd = cmd
            return subprocess.Popen([sys.executable, '-c', AGENT, json.dumps(RESULT), *extra], **kwargs)
        self.api.agent.popen = popen

    def test_run_counts_writes_saves_debrief_and_questions(self):
        self.fake()
        run = self.api.agent.start(self.source, wait=True)
        self.assertEqual((run['status'], run['error'], run['counts']), ('done', None, {'nodes': 1, 'values': 0, 'links': 0, 'changes': 0}))
        self.assertEqual(self.cmd[self.cmd.index('--tools') + 1], '')
        allowed = self.cmd[self.cmd.index('--allowedTools') + 1:self.cmd.index('--strict-mcp-config')]
        self.assertTrue(all(tool.startswith('mcp__offdesk__') for tool in allowed))
        self.assertIn('--proposals', self.cmd[self.cmd.index('--mcp-config') + 1])
        debrief = self.api.agent.debrief(self.source)
        self.assertEqual(debrief['debrief']['worked']['place']['time'], '00:00')
        self.assertIsNone(debrief['debrief']['improve'][0]['quote'])  # an invented quote is dropped
        self.assertEqual((debrief['visit_questions'], debrief['next_questions']), (['2026-12-10-anna.md'], 'next-conversation.md'))
        self.assertTrue(self.api.questions.read('2026-12-10-anna.md')['questions'][0]['closed'])
        questions = self.api.questions.read('next-conversation.md')
        self.assertEqual([(q['part'], q['text']) for q in questions['questions']],
                         [('deepen', 'Skąd jest 40 złotych?'), ('widen', 'Kto liczy zwroty?')])
        self.assertEqual(questions['documents'], RESULT['documents'])
        self.assertEqual(self.app.stage()['stage'], 'before-visit')
        self.assertEqual(self.api.proposals.list(), [])  # the debrief is not a decision
        self.fails('already_analysed', self.api.agent.start, self.source)
        self.api.agent.start(self.source, confirm=True, wait=True)  # known questions are not added twice
        self.assertEqual(len(self.api.questions.read('next-conversation.md')['questions']), 2)

    def test_stop_keeps_the_run_visible(self):
        self.fake('--hang')
        started = threading.Event()
        self.app.hub.send.side_effect = lambda event, data: started.set() if event == 'analysis_run' and data['counts']['nodes'] else None
        self.api.agent.start(self.source)
        self.assertTrue(started.wait(10))
        self.fails('agent_running', self.api.agent.start, self.source, confirm=True)
        self.api.agent.stop()
        for _ in range(100):
            if not self.api.agent.busy():
                break
            threading.Event().wait(.1)
        self.assertEqual(self.api.agent.state()['status'], 'stopped')
        self.api.agent.current = None
        self.assertEqual(self.api.agent.state(self.source)['status'], 'stopped')
        self.fails('not_running', self.api.agent.stop)

    def test_failure_is_reported(self):
        self.api.agent.popen = lambda cmd, **kwargs: subprocess.Popen(
            [sys.executable, '-c', 'import sys; sys.exit("Not logged in")'], **kwargs)
        run = self.api.agent.start(self.source, wait=True)
        self.assertEqual((run['status'], run['error']), ('error', 'Not logged in'))


class QuestionTests(Case):
    def setUp(self):
        super().setUp()
        self.dir = self.client / 'questions'
        self.dir.mkdir()
        (self.dir / 'README.md').write_text('### not a question list')
        (self.dir / 'anna.md').write_text(QUESTIONS)

    def test_file_without_a_date_is_the_next_conversation(self):
        self.graph()
        stage = workspace.stage(self.client, 'pl')
        self.assertEqual((stage['stage'], stage['visit'], stage['pending_questions']), ('before-visit', 2, 'questions/anna.md'))
        self.assertIn('data nieustalona', stage['sentence'])
        self.assertIn('no date yet', workspace.stage(self.client, 'en')['sentence'])
        (self.dir / '2026-12-30-marek.md').write_text(QUESTIONS)
        self.assertEqual(workspace.stage(self.client)['pending_questions'], 'questions/2026-12-30-marek.md')  # a fixed day goes first
        (self.dir / '2026-12-30-marek.md').unlink()
        renamed = self.api.questions.set_date('anna.md', '2026-12-10')  # the conversation took place: its day has a source
        self.assertEqual((renamed['name'], renamed['title']), ('2026-12-10-anna.md', 'Visit 2026-12-10 — Anna'))
        self.assertEqual(workspace.stage(self.client)['stage'], 'questions')
        self.assertEqual(self.api.questions.set_date('2026-12-10-anna.md', None)['title'], 'Visit (data nieustalona) — Anna')
        data = self.api.questions.read('anna.md')
        self.api.questions.edit('anna.md', data['rev'], [
            {'op': 'edit', 'id': q['id'], 'fields': {'status': 'answered — tak'}} for q in data['questions']])
        self.assertEqual(workspace.stage(self.client)['stage'], 'questions')  # everything answered: nothing to ask

    def test_changing_one_question_keeps_the_rest_of_the_file(self):
        self.assertEqual(''.join(line for block in question_files.split(QUESTIONS) for line in block), QUESTIONS)
        data = self.api.questions.read('anna.md')
        first, second, third = (q['id'] for q in data['questions'])
        edited = self.api.questions.edit('anna.md', data['rev'], [{'op': 'edit', 'id': first, 'text': 'Ile zwrotów?', 'fields': {'gap': 'x'}}])
        text = (self.dir / 'anna.md').read_text()
        self.assertEqual(text, QUESTIONS.replace('Ile było zwrotów w październiku?', 'Ile zwrotów?').replace(
            'not asked\n\n### 2', 'not asked\n- gap: x\n\n### 2'))
        self.fails('stale', self.api.questions.edit, 'anna.md', data['rev'], [{'op': 'remove', 'id': first}])
        moved = self.api.questions.edit('anna.md', edited['rev'], [
            {'op': 'move', 'id': third, 'before': first}, {'op': 'remove', 'id': second},
            {'op': 'add', 'part': 'widen', 'text': 'Skąd firma ma klientów?'}, {'op': 'document', 'text': 'faktury'}])
        self.assertEqual([(q['part'], q['text']) for q in moved['questions']], [
            ('deepen', 'Co się psuje w dziale zakupów?'), ('deepen', 'Ile zwrotów?'), ('widen', 'Skąd firma ma klientów?')])
        self.assertEqual(moved['documents'], ['raport zwrotów', 'faktury'])
        self.assertIn('### 2. Ile zwrotów?', (self.dir / 'anna.md').read_text())

    def test_the_other_person_is_a_part_of_the_title(self):
        data = self.api.questions.read('anna.md')
        self.assertEqual(data['who'], 'Anna')
        data = self.api.questions.edit('anna.md', data['rev'], [{'op': 'who', 'who': 'Marek, magazyn'}])
        self.assertEqual((data['who'], data['title']), ('Marek, magazyn', 'Visit (data nieustalona) — Marek, magazyn'))
        self.assertEqual((self.dir / 'anna.md').read_text(), QUESTIONS.replace('— Anna', '— Marek, magazyn'))
        data = self.api.questions.edit('anna.md', data['rev'], [{'op': 'who', 'who': ''}])
        self.assertEqual((data['who'], data['title']), ('', 'Visit (data nieustalona)'))

    def test_names_stay_inside_the_folder(self):
        for name in ('../fde.json', '/etc/passwd.md', 'README.md', '.hidden.md', 'a/b.md'):
            self.fails('name', self.api.questions.read, name)
        self.assertEqual(self.api.questions.create('Anna Maria', None)['name'], 'anna-maria.md')
        self.assertEqual(self.api.questions.create('Marek', '2026-12-30')['name'], '2026-12-30-marek.md')
        self.fails('date', self.api.questions.create, 'x', '30.12.2026')


class RouteTests(Case):
    def request(self, method, path, body=None, token='token', headers=()):
        handler = server.make_handler(self.app)
        h = handler.__new__(handler)
        raw = json.dumps(body).encode() if body is not None else b''
        h.path, h.rfile, h.wfile, h.close_connection = path, io.BytesIO(raw), io.BytesIO(), False
        h.request_version, h.requestline, h.client_address = 'HTTP/1.1', '', ('127.0.0.1', 0)
        h.headers = {'Host': 'localhost:8500', 'X-FDE-Token': token, 'Content-Length': str(len(raw)), **dict(headers)}
        getattr(h, f'do_{method}')()
        head, _, payload = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), head.decode(), payload

    def test_server_hands_requests_over_and_keeps_its_checks(self):
        self.graph()
        status, _, payload = self.request('GET', '/api/analysis/overview')
        self.assertEqual((status, json.loads(payload)['todo']), (200, [{'kind': 'no_questions'}]))
        self.assertEqual(self.request('GET', '/api/analysis/overview', headers={'Host': 'evil.example'}.items())[0], 403)
        self.assertEqual(self.request('POST', '/api/analysis/run', {'source_id': self.source}, token='wrong')[0], 403)
        status, _, payload = self.request('POST', '/api/analysis/run', {'source_id': 'nope'})
        self.assertEqual((status, json.loads(payload)['code']), (404, 'no_source'))
        self.assertEqual(self.request('POST', '/api/analysis/run', [])[0], 400)
        self.assertEqual(self.request('GET', '/api/analysis/nothing')[0], 404)

    def test_audio_ranges(self):
        (self.client / 'raw' / 'a.m4a').write_bytes(b'0123456789')
        rid = self.api.recordings.list()[0]['id']
        path = f'/api/analysis/recordings/{rid}/audio'
        self.assertEqual(self.request('GET', path)[2], b'0123456789')
        status, head, payload = self.request('GET', path, headers={'Range': 'bytes=2-4'}.items())
        self.assertEqual((status, payload), (206, b'234'))
        self.assertIn('Content-Range: bytes 2-4/10', head)
        self.assertEqual(self.request('GET', path, headers={'Range': 'bytes=-3'}.items())[2], b'789')
        self.assertEqual(self.request('GET', path, headers={'Range': 'bytes=20-'}.items())[0], 416)
        self.assertEqual(self.request('GET', '/api/analysis/recordings/..%2F..%2Ffde/audio')[0], 404)


if __name__ == '__main__':
    unittest.main()
