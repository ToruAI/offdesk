"""HTTP routes of the analysis mode, all under /api/analysis/. server.py only hands requests over.

Endpoints and payloads: tools/live/README.md, section "Analysis mode".
"""
import json
import re
import threading
import time
from datetime import date
from urllib.parse import parse_qs, unquote, urlparse

from tools import workspace
from tools.live.analysis_common import ApiError, read_json
from tools.live.proposals import Proposals
from tools.live.proposer import Proposer
from tools.live.question_files import QuestionFiles

PREFIX = '/api/analysis/'
AUDIO_TYPES = {'.m4a': 'audio/mp4', '.mp4': 'audio/mp4', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.webm': 'audio/webm',
               '.ogg': 'audio/ogg', '.opus': 'audio/ogg', '.aac': 'audio/aac', '.flac': 'audio/flac', '.aiff': 'audio/aiff'}
OPEN_PROPOSAL = ('Open proposal, waiting for the FDE\'s decision ({what}): {data} '
                 'When the FDE says "this", "it" or "the proposal", they mean this one. Answer from the text of its source (get_sources), '
                 'with the time and the speaker. When they ask for a correction, change this very node with update_node (for a number: '
                 'the value node) or add a link with link_node; never add a second node for the same thing. The corrected version shows '
                 'on the screen at once and the FDE approves or rejects it with a button; you cannot. A wrong link is removed by the FDE '
                 'with the x next to it.')


class AnalysisApi:
    def __init__(self, app):
        self.app = app
        self.recordings = app.library.recordings  # one object, so both lists know what is being transcribed
        self.questions = QuestionFiles(app)
        self.agent = Proposer(app, self.questions)
        self.proposals = Proposals(app, busy=self.agent.busy)

    def serve(self, handler, method):
        """Answer one request of the screen's HTTP handler; the handler already checked host and token."""
        url = urlparse(handler.path)
        parts = [unquote(p) for p in url.path.removeprefix(PREFIX).strip('/').split('/')]
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        try:
            if method == 'GET':
                if parts[0] == 'recordings' and parts[2:] == ['audio']:
                    return self._audio(handler, self.recordings.audio(parts[1]))
                return handler.send(200, self.get(parts, query))
            if parts == ['recordings', 'upload']:
                return handler.send(201, self.recordings.upload(query.get('name'), handler.body()))
            body = handler.json_body()
            if not isinstance(body, dict):
                raise ApiError(400, 'body', 'The request body must be a JSON object.')
            return handler.send(200, self.post(parts, body))
        except ApiError as exc:
            return handler.send(exc.status, exc.payload())
        except (ValueError, RuntimeError) as exc:
            return handler.send(400, {'error': str(exc), 'code': 'invalid'})

    def get(self, parts, query):
        match parts:
            case ['overview']:
                return self.overview()
            case ['recordings']:
                return {'recordings': self.recordings.list()}
            case ['recordings', rid]:
                return self.recordings.draft(rid)
            case ['sources', sid]:
                return self.source(sid)
            case ['run']:
                return {'run': self.agent.state(query.get('source'))}
            case ['proposals']:
                return {'proposals': self.proposals.list(query.get('source')), 'busy': self.agent.busy()}
            case ['decisions']:
                return {'decisions': self.proposals.decided()}
            case ['debrief', sid]:
                return self.agent.debrief(sid)
            case ['questions']:
                return {'files': self.questions.list(), 'next': self.questions.pending()}
            case ['questions', name]:
                return self.questions.read(name)
        raise ApiError(404, 'not_found', 'not found')

    def post(self, parts, body):
        match parts:
            case ['recordings', rid, 'transcribe']:
                return self.recordings.transcribe(rid, speakers=body.get('speakers'), language=body.get('language'),
                                                  confirm=body.get('confirm') is True)
            case ['recordings', rid, 'edit']:
                return self.recordings.edit(rid, body.get('rev'), body.get('ops'))
            case ['recordings', rid, 'save']:
                saved = self.recordings.save(rid, body.get('rev'), consent=body.get('consent'), name=body.get('name'),
                                             confirm_flags=body.get('confirm_flags') is True)
                if body.get('questions_file'):  # the list used in this conversation gets its day
                    saved['questions_file'] = self.questions.set_date(body['questions_file'], saved['date'])['name']
                return saved
            case ['recordings', rid, 'auto']:
                if not getattr(self.app, 'claude', None):
                    raise ApiError(503, 'no_agent', 'Proposals need Claude Code: the command claude is not in PATH.')
                saved = self.recordings.auto(rid)
                threading.Thread(target=self._run_when_free, args=(saved['source_id'],), daemon=True).start()
                return saved
            case ['run']:
                return {'run': self.agent.start(body.get('source_id'), confirm=body.get('confirm') is True)}
            case ['run', 'stop']:
                return self.agent.stop()
            case ['proposals', 'decide']:
                return self.proposals.decide(body.get('decisions'))
            case ['proposals', 'undo']:
                return self.proposals.undo(decision=body.get('decision_id'), batch=body.get('batch'))
            case ['proposals', 'reject-link']:
                return self.proposals.reject_link(body.get('ids') or body.get('id'), body.get('reason'))
            case ['questions']:
                return self.questions.create(body.get('who'), body.get('date'), body.get('goal'))
            case ['questions', name, 'edit']:
                return self.questions.edit(name, body.get('rev'), body.get('ops'))
            case ['questions', name, 'date']:
                return self.questions.set_date(name, body.get('date'))
        raise ApiError(404, 'not_found', 'not found')

    def _run_when_free(self, source_id, wait=5, tries=720):
        """The agent reads one conversation at a time: an automatic analysis waits for its turn."""
        for _ in range(tries):
            try:
                return self.agent.start(source_id)
            except ApiError as exc:
                if exc.code != 'agent_running':
                    return None  # already analysed, too long, no agent: the meeting screen says which
            time.sleep(wait)
        return None

    def chat_context(self, scope, body):
        """What a chat message carries, from the request that brings its text: the thread, the sources shown as attached
        and the open conversation and proposal. One request, so a click made later cannot change it."""
        seen = body.get('context') or {}
        if not isinstance(seen, dict) or any(not isinstance(v, (str, type(None))) for v in seen.values()):
            raise ApiError(400, 'context', 'context must be an object with ids.')
        if seen.get('scope', scope) != scope:
            raise ApiError(409, 'context_scope', 'The open material belongs to another thread.')
        msg_id = body.get('msg_id')
        if not (msg_id is None or isinstance(msg_id, str) and len(msg_id) <= 80):
            raise ApiError(400, 'context', 'msg_id must be a short text.')
        return {**self.app.chat_context(scope, self.on_screen(seen), body.get('sources')), 'msg_id': msg_id}

    def on_screen(self, seen):
        """The open conversation and proposal, for the chat agent: "where is this from?" needs to know what "this" is."""
        gone = ApiError(409, 'context_gone', 'What was open on the screen has changed in the meantime.')
        parts = []
        try:
            if seen.get('source_id'):
                s = self.agent.source(seen['source_id'])
                parts.append(f'Open conversation: "{s["name"]}", {s["date"]}, source UUID {s["id"]}.')
            elif seen.get('recording_id'):
                f = self.recordings.file(seen['recording_id'])
                draft = self.recordings.dir / seen['recording_id'] / 'draft.json'
                parts.append(f'Open recording: {self.recordings.rel(f)}; not saved as a source yet, so it is not evidence.'
                             + (f' Its transcript: {draft}' if draft.is_file() else ' It has no transcript yet.'))
        except ApiError:
            raise gone from None
        if seen.get('proposal_id'):
            item = next((i for i in self.proposals.list(seen.get('source_id')) if i['id'] == seen['proposal_id']), None)
            if not item:
                raise gone
            data = {'title': item['title'], 'type': item['type'], 'fields': item['fields'], 'change_before_after': item['change'],
                    'problem': item['problem'], 'ends': item.get('ends'),
                    'links': [{'relation': link['relation'], 'outgoing': link['outgoing'], 'other': link['other'],
                               'quote': link['quote']['text']} for link in item['links']],
                    'quotes': [{'text': q['text'], 'source_id': q['source_id'], 'time': (q['place'] or {}).get('time'),
                                'speaker': (q['place'] or {}).get('speaker')} for q in item['quotes']]}
            parts.append(OPEN_PROPOSAL.format(what='link' if item['item'] == 'link' else f'node UUID {item["id"]}',
                                              data=json.dumps(data, ensure_ascii=False, default=str)))
        return '\n[analysis mode on the screen. ' + ' '.join(parts) + ']' if parts else ''

    def source(self, sid):
        """One source as numbered lines, for the transcript beside the proposals."""
        s = self.agent.source(sid)
        recording = next((r['id'] for r in self.recordings.list() if r['source_id'] == sid and r['status'] == 'saved'
                          and not r['file'].endswith('.jsonl')), None)
        return {k: s.get(k) for k in ('id', 'name', 'kind', 'date', 'provenance', 'consent', 'review', 'body')} | {'recording': recording}

    def overview(self):
        """What waits between sessions, in the order of the work."""
        recordings, files = self.recordings.list(), self.questions.list()
        run, counts = self.agent.state(), self.proposals.counts()
        todo = [{'kind': 'recording', 'status': r['status'], 'id': r['id'], 'file': r['file'], 'date': r['date']}
                for r in recordings if r['status'] not in ('saved', 'no_audio')]
        if self.agent.busy():
            todo.append({'kind': 'agent_running', 'source_id': run['source_id'], 'source': run['source']})
        for r in recordings:  # saved here, but the agent has not finished with it
            if r['status'] == 'saved' and r['draft'] and (self.agent.state(r['source_id']) or {}).get('status') not in ('done', 'running'):
                todo.append({'kind': 'propose', 'source_id': r['source_id'], 'date': r['date']})
        if counts:
            todo.append({'kind': 'proposals', 'total': sum(counts.values()), 'by_type': counts})
        pending = self.questions.pending()
        current = next((f for f in files if f['name'] == pending), None)
        todo.append({'kind': 'questions', **current} if current else {'kind': 'no_questions'})
        with workspace.open_graph(self.app.client) as graph:
            conversations = [dict(row) for row in graph.query(
                'MATCH (s:source) WHERE s.kind = "interview" AND s.review <> "rejected" AND s.purpose IS NULL '
                'RETURN s.id AS id, s.name AS name, s.date AS date ORDER BY s.date DESC, s.name')]
        runs = {read['source_id']: read['status'] for p in self.agent.dir.glob('*.json') if (read := read_json(p))}
        for c in conversations:
            c['run'] = runs.get(c['id'])
        return {'stage': self.app.stage(), 'todo': todo, 'waiting': counts, 'run': run, 'conversations': conversations,
                'next_questions': pending, 'today': date.today().isoformat()}

    @staticmethod
    def _audio(handler, path):
        """Audio with byte ranges, so the player can jump to a quote."""
        size = path.stat().st_size
        m = re.fullmatch(r'bytes=(\d*)-(\d*)', handler.headers.get('Range') or '')
        start, end = 0, size - 1
        if m and any(m.groups()):
            start = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2)))
            end = min(end, int(m.group(2))) if m.group(1) and m.group(2) else end
            if start > end:
                return handler.send(416, {'error': 'range', 'code': 'range'}, extra={'Content-Range': f'bytes */{size}'})
        handler.send_response(206 if m and any(m.groups()) else 200)
        handler.send_header('Content-Type', AUDIO_TYPES.get(path.suffix.lower(), 'application/octet-stream'))
        handler.send_header('Content-Length', str(end - start + 1))
        handler.send_header('Accept-Ranges', 'bytes')
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        if m and any(m.groups()):
            handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        handler.end_headers()
        left = end - start + 1
        try:
            with path.open('rb') as f:
                f.seek(start)
                while left > 0 and (chunk := f.read(min(left, 1 << 18))):
                    handler.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            handler.close_connection = True
