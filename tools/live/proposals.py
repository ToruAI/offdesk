"""What waits for the FDE's decision, and the decisions themselves.

The list is read from the graph (nodes and links with review 'proposed'), so it also holds what an
agent proposed in the chat or the terminal. Every quote carries its place in the source text. Writes
go through tools.ontology.graph.Graph. A decision never touches basis, verdict or verification.
"""
import hashlib
import json
import re
import uuid
from contextlib import contextmanager

from tools import workspace
from tools.live.analysis_common import ApiError, graph_writer, now_iso
from tools.ontology.enums import RELATIONS, TYPES
from tools.ontology.graph.records import metadata, metadata_projection
from tools.ontology.nodes.base import PREVIOUS

VERIFICATION = ('verified_by', 'verification_source', 'verification_quote')
EDITABLE = {'name', 'summary', 'description', 'note', 'role', 'influence', 'access', 'definition', 'journey_step',
            'baseline', 'unit_of_occurrence', 'stage', 'aliases', 'low', 'high', 'unit', 'kind', 'category'}
EDITABLE_BY_TYPE = {  # kind is the identity of a value and a source, not a detail to correct
    TYPES.VALUE: {'low', 'high', 'unit', 'note'}, TYPES.SOURCE: {'name', 'note'},
}
STAGES = {'open', 'diagnosed', 'in_trial', 'solved', 'rejected'}
HIDDEN = {'id', 'name', 'review', PREVIOUS, 'body', 'verdict', *VERIFICATION}
RESPONSIBILITY = {RELATIONS.OWNS, RELATIONS.DECIDES_ON}
ORDER = ['problem', 'value', 'person', 'responsibility', 'process', 'department', 'system', 'service', 'money_flow',
         'metric', 'company', 'object', 'Entity', 'DataSource', 'solution', 'trial', 'link', 'source']
LINE_RE = re.compile(r'^\[(\d+(?::\d{2}){1,2})\]\s*(?:([^:\n]{1,80}):)?')


# ---------- place of a quote ----------
def normalized_text(text):
    """The same normalisation as nodes.evidence.normalize_quote, with the position of every character."""
    chars, places = [], []
    for i, ch in enumerate(text):
        ch = {'’': "'", '–': '-', '—': '-', '|': ' '}.get(ch, '"' if ch in '„”“"«»' else ch)
        if ch.isspace():
            if chars and chars[-1] != ' ':
                chars.append(' ')
                places.append(i)
            continue
        for c in ch.casefold():
            chars.append(c)
            places.append(i)
    return ''.join(chars), places


def find_place(body, quote, normalized=None):
    """Where a quote stands in a source: character range, line, time and speaker, and the text around it."""
    text, places = normalized or normalized_text(body)
    wanted = normalized_text(quote or '')[0].strip()
    at = text.find(wanted) if wanted else -1
    if at < 0:
        return None
    start, end = places[at], places[at + len(wanted) - 1] + 1
    line_start = body.rfind('\n', 0, start) + 1
    head = LINE_RE.match(body[line_start:line_start + 120])
    return {'start': start, 'end': end, 'line': body.count('\n', 0, start) + 1,
            'time': head.group(1) if head else None, 'speaker': (head.group(2) or '').strip() or None if head else None,
            'before': body[max(0, start - 160):start], 'after': body[end:end + 160]}


def link_key(row):
    raw = '|'.join(str(row[k] or '') for k in ('source', 'target', 'relation', 'source_id', 'quote'))
    return 'link-' + hashlib.sha1(raw.encode()).hexdigest()[:16]


def changed_by(before, after):
    """What a decision changed: the earlier values, and a digest of what it left, to see whether anyone touched it since."""
    def earlier(old, new):
        return {key: old.get(key) for key in {*old, *new} if old.get(key) != new.get(key)}
    (nodes, links), (new_nodes, new_links) = before, after
    return {'nodes': [{'id': key, 'name': new_nodes[key]['name'], 'before': earlier(old, new_nodes[key]), 'after': revision(new_nodes[key])}
                      for key, old in nodes.items() if old != new_nodes[key]],
            'links': [{'key': list(key), 'before': earlier(old, new_links[key]), 'after': revision(new_links[key])}
                      for key, old in links.items() if old != new_links[key]]}


def revision(*parts):
    return hashlib.sha1(json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


LINKS = ('MATCH (a:FdeNode)-[r]->(b:FdeNode) WHERE NOT type(r) IN ["SOURCED_FROM", "HAS_VALUE"] '
         'AND coalesce(r.review, "") <> "rejected" AND (a.review = "proposed" OR b.review = "proposed" OR r.review = "proposed") '
         'RETURN a.id AS source, b.id AS target, a.name AS source_name, b.name AS target_name, type(r) AS relation, '
         f'a.review = "approved" OR a.{PREVIOUS} IS NOT NULL AS source_known, b.review = "approved" OR b.{PREVIOUS} IS NOT NULL AS target_known, '
         'r.source_id AS source_id, r.quote AS quote, r.review AS review, r.first_hand AS first_hand')
CITATIONS = ('MATCH (n:FdeNode)-[r:SOURCED_FROM]->(s:source) WHERE (n.review = "proposed" OR r.review = "proposed") '
             'AND coalesce(r.review, "") <> "rejected" RETURN n.id AS source, n.name AS source_name, '
             's.id AS target, s.name AS target_name, true AS source_known, true AS target_known, "SOURCED_FROM" AS relation, '
             'null AS source_id, r.quote AS quote, r.review AS review')


class Proposals:
    def __init__(self, app, busy=lambda: False):
        self.app, self.client, self.busy = app, app.client, busy
        self.log = self.client / 'raw' / 'analysis' / 'decisions.jsonl'

    # ---------- read ----------
    def _read(self, graph):
        nodes = [metadata(row['node']) for row in graph.query(
            f'MATCH (n:FdeNode) WHERE n.review = "proposed" AND n.purpose IS NULL RETURN {metadata_projection("n")} AS node')]
        owners = {row['value']: {'id': row['id'], 'name': row['name']} for row in graph.query(
            'MATCH (p:problem)-[:HAS_VALUE]->(v:value) WHERE v.review = "proposed" RETURN v.id AS value, p.id AS id, p.name AS name')}
        links = [{**dict(row), 'id': link_key(row)} for row in graph.query(LINKS)]
        citations = [{**dict(row), 'id': link_key(row)} for row in graph.query(CITATIONS)]
        wanted = list({row['target'] for row in citations} | {row['source_id'] for row in links if row['source_id']})
        sources = {row['id']: dict(row) for row in graph.query(
            'MATCH (s:source) WHERE s.id IN $ids RETURN s.id AS id, s.name AS name, s.kind AS kind, s.date AS date, s.body AS body',
            {'ids': wanted})}
        return nodes, owners, links, citations, sources

    def list(self, source=None):
        with workspace.open_graph(self.client) as graph:
            nodes, owners, links, citations, sources = self._read(graph)
        normalized = {key: normalized_text(s['body'] or '') for key, s in sources.items()}

        def quoted(source_id, quote):
            s = sources.get(source_id)
            return {'text': quote, 'source_id': source_id, 'source': s and s['name'], 'kind': s and s['kind'], 'date': s and s['date'],
                    'place': find_place(s['body'] or '', quote, normalized[source_id]) if s and quote else None}
        out = []
        for node in nodes:
            out.append(self._node_item(node, owners.get(node['id']), [r for r in links if node['id'] in (r['source'], r['target'])],
                                       [r for r in citations if r['source'] == node['id']], quoted))
        pending = {node['id'] for node in nodes}
        for row in links + citations:
            if row['review'] == 'proposed' and not pending & {row['source'], row['target']}:
                out.append(self._link_item(row, quoted))
        if source:
            out = [item for item in out if any(q['source_id'] == source for q in item['quotes'])]
        place = {item['id']: i for i, item in enumerate(sorted(
            (i for i in out if i['type'] != 'value'), key=lambda i: (ORDER.index(i['type']), i['title'].casefold(), i['id'])))}
        after = {item['id']: place.get((item['problem'] or {}).get('id'), ORDER.index('value') - len(ORDER)) for item in out if item['type'] == 'value'}
        return sorted(out, key=lambda i: (after[i['id']], 1, i['title']) if i['type'] == 'value' else (place[i['id']], 0, ''))

    @staticmethod
    def _node_item(node, problem, links, citations, quoted):
        props = node['properties']
        kind = props.get('category') or node['type'] if node['type'] == TYPES.ENTITY else node['type']
        previous = json.loads(props.get(PREVIOUS) or '{}')
        change = {key: [old, props.get(key)] for key, old in previous.items()
                  if key not in {'review', *VERIFICATION} and old != props.get(key)} if previous else None
        item = {
            'id': node['id'], 'item': 'change' if previous else 'node', 'type': str(kind), 'title': props['name'],
            'fields': {key: value for key, value in props.items() if key not in HIDDEN}, 'change': change,
            'verdict': props.get('verdict'), 'problem': problem,
            # beside a changed node only what is new matters; its older links were decided before
            'quotes': [{**quoted(row['target'], row['quote']), 'new': not previous or row['review'] == 'proposed'} for row in citations],
            'links': [{'id': row['id'], 'relation': row['relation'], 'outgoing': row['source'] == node['id'],
                       'other': {'id': row['target'], 'name': row['target_name']} if row['source'] == node['id']
                       else {'id': row['source'], 'name': row['source_name']},
                       'first_hand': row['first_hand'], 'review': row['review'], 'quote': quoted(row['source_id'], row['quote'])}
                      for row in links if not previous or row['review'] == 'proposed'],
            'editable': sorted(EDITABLE_BY_TYPE.get(node['type'], EDITABLE - {'low', 'high', 'unit', 'kind'})),
            'minor': kind not in ('problem', 'value', 'person'),
        }
        if kind == 'value':
            item['title'] = f'{problem["name"] if problem else "?"}: {props["kind"]}'
        item['rev'] = revision(props, sorted(row['id'] for row in links + citations))
        return item

    @staticmethod
    def _link_item(row, quoted):
        citation = row['relation'] == 'SOURCED_FROM'
        heavy = row['relation'] in RESPONSIBILITY
        return {'id': row['id'], 'item': 'link', 'type': 'responsibility' if heavy else 'link',
                'title': f'{row["source_name"]} → {row["target_name"]}', 'fields': {'relation': row['relation']}, 'change': None,
                'verdict': None, 'problem': None, 'links': [], 'editable': [], 'minor': not heavy,
                'ends': {'source': {'id': row['source'], 'name': row['source_name']},
                         'target': {'id': row['target'], 'name': row['target_name']}},
                'first_hand': row.get('first_hand'),
                'quotes': [quoted(row['target'] if citation else row['source_id'], row['quote'])], 'rev': revision(row['id'])}

    def counts(self):
        out = {}
        for item in self.list():
            out[item['type']] = out.get(item['type'], 0) + 1
        return out

    # ---------- decide ----------
    def decide(self, decisions):
        """Approve (with corrections), reject with a reason, or reopen. Several at once only for minor items."""
        if not isinstance(decisions, list) or not 1 <= len(decisions) <= 100 or not all(isinstance(d, dict) for d in decisions):
            raise ApiError(400, 'decisions', 'Give 1 to 100 decisions.')
        if self.busy():
            raise ApiError(409, 'agent_running', 'The agent is still writing proposals. Wait for it or stop it first.')
        items = {item['id']: item for item in self.list()}
        if len(decisions) > 1:
            heavy = [d.get('id') for d in decisions if d.get('decision') != 'approve' or not items.get(d.get('id'), {}).get('minor')]
            if heavy:
                raise ApiError(400, 'one_by_one', 'Problems, numbers, people and responsibility are decided one at a time; '
                               'only approvals of other items can go together.', ids=heavy)
        results, batch = [], uuid.uuid4().hex[:12] if len(decisions) > 1 else None
        with graph_writer(self.client) as graph:
            for d in decisions:
                try:
                    results.append(self._decide(graph, items, d, batch))
                except (ApiError, ValueError) as exc:
                    if len(decisions) == 1:
                        raise exc if isinstance(exc, ApiError) else ApiError(400, 'invalid', str(exc)) from exc
                    results.append({'id': d.get('id'), 'ok': False, 'error': str(exc), 'code': getattr(exc, 'code', 'invalid')})
        self.app.hub.send('analysis_changed', {'what': 'proposals', 'at': now_iso()})
        return {'results': results, 'left': len(self.list()), 'batch': batch}

    def _decide(self, graph, items, d, batch=None):
        decision, item = d.get('decision'), items.get(d.get('id'))
        if decision == 'reopen':
            return self._reopen(graph, d)
        if decision not in ('approve', 'reject'):
            raise ApiError(400, 'decision', 'The decision must be approve, reject or reopen.')
        if item is None:
            raise ApiError(404, 'decided', 'This proposal does not exist or was already decided.')
        if d.get('rev') != item['rev']:
            raise ApiError(409, 'stale', 'This proposal changed after you opened it. Look at it again.', id=item['id'])
        reason = re.sub(r'\s+', ' ', str(d.get('reason') or '')).strip()[:500]
        if decision == 'reject' and not reason:
            raise ApiError(400, 'reason', 'Give a reason for rejecting it.')
        changes = d.get('changes') or {}
        if not isinstance(changes, dict) or set(changes) - set(item['editable']) or changes and decision == 'reject':
            raise ApiError(400, 'changes', 'These fields cannot be changed here.', editable=item['editable'])
        for key, value in changes.items():
            if key == 'aliases':
                valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
            elif key in ('low', 'high'):
                valid = isinstance(value, (int, float))
            else:
                valid = value is None or isinstance(value, str) and (key != 'stage' or value in STAGES)
            if not valid:
                raise ApiError(400, 'changes', f'Invalid value of {key}.', field=key)
        entry = {'id': item['id'], 'type': item['type'], 'title': item['title'], 'decision': decision, 'reason': reason or None,
                 'changes': changes or None, 'batch': batch}
        if item['item'] == 'link':
            ends = [item['ends']['source']['id'], item['ends']['target']['id']]
            return self._carry_out(graph, entry, ends, lambda: self._review_link(
                graph, item['id'], 'approved' if decision == 'approve' else 'rejected', reason))
        return self._carry_out(graph, entry, [item['id'], *self._values_of(graph, item['id'])], lambda: (
            self._approve(graph, item, changes) if decision == 'approve' else self._reject(graph, item, reason)))

    def _carry_out(self, graph, entry, nodes, change):
        """The decision and the state before it, stored together."""
        with self._kept_together(graph):
            before = graph.state(nodes)
            also = change() or []
            entry = {'decision_id': uuid.uuid4().hex, **entry, 'also': also, 'undo': changed_by(before, graph.state(nodes))}
            self._record(entry)
        return {'id': entry['id'], 'ok': True, 'decision': entry['decision'], 'also': also, 'decision_id': entry['decision_id']}

    @contextmanager
    def _kept_together(self, graph):
        """One transaction; when it fails, the log goes back to what it was as well."""
        size = self.log.stat().st_size if self.log.is_file() else 0
        try:
            with graph.transaction():
                yield
        except BaseException:
            if self.log.is_file():
                with self.log.open('r+b') as f:
                    f.truncate(size)
            raise

    @staticmethod
    def _values_of(graph, node):
        return [row['id'] for row in graph.query('MATCH (p:problem {id: $id})-[:HAS_VALUE]->(v:value) RETURN v.id AS id', {'id': node})]

    def _approve(self, graph, item, changes):
        current = graph.read_nodes([item['id']])[0]['properties']
        changes = {key: value for key, value in changes.items() if value != current.get(key)}
        # a corrected number is no longer the number somebody verified
        if current.get('verdict') == 'confirmed' and {'low', 'high', 'unit'} & set(changes):
            changes.update(verdict='unverified', **dict.fromkeys(VERIFICATION))
        graph.update_node(item['id'], {**changes, 'review': 'approved'})
        return self._links_of(graph, item['id'], 'approved')

    def _reject(self, graph, item, reason):
        current = graph.read_nodes([item['id']])[0]['properties']
        if item['item'] == 'change':  # the node was reviewed before the agent changed it: bring that version back
            graph.update_node(item['id'], json.loads(current[PREVIOUS]))
            # the quote added for this change goes with it; new links to other nodes are separate statements
            return self._links_of(graph, item['id'], 'rejected', f'Rejected {now_iso()[:10]}: {reason}', citations_only=True)
        note = f'Rejected {now_iso()[:10]}: {reason}'
        also = [row['id'] for row in graph.query(
            'MATCH (p:problem {id: $id})-[:HAS_VALUE]->(v:value) WHERE v.review = "proposed" RETURN v.id AS id', {'id': item['id']})]
        for node in [item['id'], *also]:
            old = graph.read_nodes([node])[0]['properties'].get('note')
            graph.update_node(node, {'review': 'rejected', 'note': f'{old}\n{note}' if old else note})
        return also + self._links_of(graph, item['id'], 'rejected', note)

    @staticmethod
    def _rows(graph):
        return [{**dict(row), 'id': link_key(row)} for row in [*graph.query(LINKS), *graph.query(CITATIONS)]]

    @staticmethod
    def _set_link(graph, row, review, note=None):
        graph.review_link(row['source'], row['target'], row['relation'], review,
                          quote=row['quote'], source_id=row['source_id'], note=note)

    def _links_of(self, graph, node, review, note=None, citations_only=False):
        """Links proposed together with a node follow it, except those to another node that is itself new."""
        done = []
        for row in self._rows(graph):
            if row['review'] != 'proposed' or node not in (row['source'], row['target']):
                continue
            known = row['target_known'] if row['source'] == node else row['source_known']
            if review == 'approved' and not known or citations_only and row['relation'] != 'SOURCED_FROM':
                continue
            self._set_link(graph, row, review, note)
            done.append(row['id'])
        return done

    def _review_link(self, graph, key, review, note=None):
        row = next((r for r in self._rows(graph) if r['id'] == key and r['review'] == 'proposed'), None)
        if row is None:
            raise ApiError(404, 'decided', 'This link does not exist or was already decided.')
        self._set_link(graph, row, review, note or None)

    def reject_link(self, keys, reason):
        """Reject one link shown inside a node proposal, for example a wrong owner, and keep the node.

        The same link said in several places is several records: `keys` names all of them, and they are one decision."""
        keys = list(dict.fromkeys(keys if isinstance(keys, list) else [keys]))
        reason = re.sub(r'\s+', ' ', str(reason or '')).strip()[:500]
        if not reason:
            raise ApiError(400, 'reason', 'Give a reason for rejecting it.')
        if self.busy():
            raise ApiError(409, 'agent_running', 'The agent is still writing proposals. Wait for it or stop it first.')
        with graph_writer(self.client) as graph:
            found = {r['id']: r for r in self._rows(graph)}
            if not keys or any(key not in found for key in keys):
                raise ApiError(404, 'decided', 'This link does not exist or was already decided.')
            row = found[keys[0]]
            if len({(found[k]['source'], found[k]['target'], found[k]['relation']) for k in keys}) > 1:
                raise ApiError(400, 'links', 'These are different links. Reject them one by one.')

            def reject():
                for key in keys:
                    self._review_link(graph, key, 'rejected', f'Rejected {now_iso()[:10]}: {reason}')
                return keys[1:]
            entry = {'id': keys[0], 'type': 'responsibility' if row['relation'] in RESPONSIBILITY else 'link',
                     'title': f'{row["source_name"]} → {row["target_name"]}', 'decision': 'reject', 'reason': reason}
            done = self._carry_out(graph, entry, [row['source'], row['target']], reject)
        self.app.hub.send('analysis_changed', {'what': 'proposals', 'at': now_iso()})
        return done

    # ---------- take back ----------
    def undo(self, *, decision=None, batch=None):
        """Bring back exactly what was there before a decision, or before a group of them approved together."""
        if self.busy():
            raise ApiError(409, 'agent_running', 'The agent is still writing proposals. Wait for it or stop it first.')
        entries = [e for e in self._entries() if e.get('undo') and (e['decision_id'] == decision if decision else batch and e.get('batch') == batch)]
        if not entries:
            raise ApiError(404, 'reopen', 'There is no such decision to take back.')
        with graph_writer(self.client) as graph:
            done = self._take_back(graph, entries)
        self.app.hub.send('analysis_changed', {'what': 'proposals', 'at': now_iso()})
        return {**done, 'left': len(self.list())}

    def _reopen(self, graph, d):
        """The same for one element, by its id: its last decision is the one to take back."""
        key = d.get('id')
        last = next((e for e in reversed(self._entries()) if e['decision'] != 'reopen' and not e['undone'] and (e['id'] == key or key in (e.get('also') or []))), None)
        if last and last.get('undo'):
            return {**self._take_back(graph, [last]), 'id': key, 'decision': 'reopen', 'also': []}
        try:  # decided before the earlier state was kept: only the status can come back
            current = graph.read_nodes([key])[0]
        except ValueError:
            raise ApiError(404, 'no_node', 'This node does not exist.') from None
        if current['type'] == TYPES.SOURCE or current['properties']['review'] == 'proposed':
            raise ApiError(400, 'reopen', 'Only a decided proposal can be reopened.')
        with self._kept_together(graph):
            graph.update_node(key, {'review': 'proposed'})
            self._record({'id': key, 'type': current['type'], 'title': current['name'], 'decision': 'reopen'})
        return {'id': key, 'ok': True, 'decision': 'reopen', 'also': [], 'status_only': True, 'restored': [{'id': key, 'changes': None}]}

    def _take_back(self, graph, entries):
        restored = []
        with self._kept_together(graph):
            for e in reversed(entries):
                if e['undone']:
                    raise ApiError(409, 'undone', 'This decision was already taken back.')
                undo = e['undo']
                links = [(tuple(x['key']), x) for x in undo['links']]
                nodes, kept = graph.state([x['id'] for x in undo['nodes']] + [end for key, _ in links for end in key[:2]])
                changed = [x['name'] for x in undo['nodes'] if x['id'] not in nodes or revision(nodes[x['id']]) != x['after']]
                changed += [' → '.join(nodes[end]['name'] if end in nodes else '?' for end in key[:2])
                            for key, x in links if key not in kept or revision(kept[key]) != x['after']]
                if changed:
                    raise ApiError(409, 'changed_since', f'This decision cannot be taken back: {", ".join(changed[:3])} changed after it.', changed=changed[:3])
                try:
                    graph.restore({x['id']: x['before'] for x in undo['nodes']}, [(key, x['before']) for key, x in links])
                except ValueError as exc:
                    raise ApiError(409, 'changed_since', f'This decision cannot be taken back: {exc}', changed=[e['title']]) from exc
                self._record({'id': e['id'], 'type': e['type'], 'title': e['title'], 'decision': 'reopen', 'undoes': e['decision_id']})
                restored.append({'id': e['id'], 'changes': e.get('changes')})
        return {'ok': True, 'restored': restored}

    # ---------- the log ----------
    def _record(self, entry):
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open('a', encoding='utf-8') as f:
            f.write(json.dumps({'at': now_iso(), **{k: v for k, v in entry.items() if v is not None}}, ensure_ascii=False) + '\n')

    def _entries(self):
        """All decisions, the oldest first, with `undone` on those that were taken back."""
        out = []
        if self.log.is_file():
            for line in self.log.read_text(encoding='utf-8').splitlines():
                try:
                    out.append({**json.loads(line), 'undone': False})
                except json.JSONDecodeError:  # a line cut by a crash
                    continue
        for i, e in enumerate(out):
            if e['decision'] == 'reopen':
                was = next((x for x in reversed(out[:i]) if not x['undone'] and x['decision'] != 'reopen' and (
                    x.get('decision_id') == e['undoes'] if 'undoes' in e else x['id'] == e['id'])), None)
                if was:
                    was['undone'] = True
        return out

    def decided(self, limit=50):
        """For the screen: `undo` says how much can come back ('full', 'status' or nothing)."""
        out = []
        for e in self._entries()[-limit:][::-1]:
            full = e.pop('undo', None)
            can = None if e['undone'] or e['decision'] == 'reopen' else 'full' if full else None if e['type'] in ('link', 'responsibility', 'source') else 'status'
            out.append({**e, 'undo': can})
        return out
