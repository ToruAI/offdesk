"""Choose the FDE's next step from model qualification and visit artifacts."""
import re

if __package__:
    from .ontology.enums import RELATIONS, TYPES
    from .ontology.nodes import ProblemNode, ValueNode
    from .ontology.nodes.evidence import quote_found
else:
    from ontology.enums import RELATIONS, TYPES
    from ontology.nodes import ProblemNode, ValueNode
    from ontology.nodes.evidence import quote_found

DATE_RE = re.compile(r'(\d{4}-\d{2}-\d{2})')
STAGE_TEXT = {
    'pl': {
        'start': ('Etap: start. Nowy klient: krótki wywiad (guidelines/start.md) — nazwa firmy, KRS lub NIP, strona, kto nas zaprosił i po co.', 'fde start'),
        'after-visit': ('Etap: po wizycie {visit}. Jest nagranie bez transkrypcji ({files}): następny krok to transkrypcja, propozycje do modelu i sesja z FDE.', 'fde after-visit'),
        'before-visit': ('Etap: przed wizytą {visit} ({date}). Pytania czekają w {file}; {focus}', 'fde questions'),
        'poc': ('Etap: POC. Problem „{title}” spełnia warunki z guidelines/poc.md: następny krok to opis próby, którą klient przyjmie albo odrzuci na liczbach.', 'fde poc'),
        'questions': ('Etap: między wizytami. Nie ma pytań na następną wizytę: następny krok to lista pytań (pogłębić i poszerzyć).', 'fde questions'),
        'focus1': 'na pierwszej wizycie najważniejsza jest ścieżka jednego zamówienia (guidelines/first-visit.md).',
        'focusN': 'dopytaj o brakujące liczby i dokumenty, poszerz o działy, o które nikt nie pytał (guidelines/questions.md).',
    },
    'en': {
        'start': ('Stage: start. New client: short interview (guidelines/start.md) — company name, registry number, website, who invited us and why.', 'fde start'),
        'after-visit': ('Stage: after visit {visit}. A recording has no transcript yet ({files}): next is the transcript, model proposals and the session with the FDE.', 'fde after-visit'),
        'before-visit': ('Stage: before visit {visit} ({date}). Questions wait in {file}; {focus}', 'fde questions'),
        'poc': ('Stage: POC. Problem "{title}" meets guidelines/poc.md: next is a trial the client can accept or reject on numbers.', 'fde poc'),
        'questions': ('Stage: between visits. No questions for the next visit yet: next is the question list (deepen and widen).', 'fde questions'),
        'focus1': 'at the first visit the path of one order matters most (guidelines/first-visit.md).',
        'focusN': 'ask for missing numbers and documents, widen to departments nobody asked about (guidelines/questions.md).',
    },
}


class EngagementWorkflow:
    def __init__(self, graph):
        self.graph = graph

    def gaps(self):
        """Combine per-node depth gaps with cross-company discovery priorities."""
        out = []
        facts = self._discovery_facts()
        if not facts['company']:
            out.append('No company node yet: start with guidelines/start.md.')
        departments = self._qualification_records(TYPES.DEPARTMENT)
        for kind in (TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.PROBLEM, TYPES.PERSON):
            records = departments if kind == TYPES.DEPARTMENT else self._qualification_records(kind)
            for properties, node_facts in records:
                out.extend(self._node_gaps(kind, properties, node_facts))
        if facts['company'] and facts['journey_steps'] < 3:
            out.append('WIDEN: the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).')
        for properties, node_facts in departments:
            out.extend(self._discovery_gaps(TYPES.DEPARTMENT, properties, node_facts))
        for properties, node_facts in self._qualification_records(TYPES.SERVICE):
            out.extend(self._discovery_gaps(TYPES.SERVICE, properties, node_facts))
        if facts['company'] and not facts['money_flows']:
            out.append('WIDEN: no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?')
        if facts['problems'] and facts['affected_places'] <= 1:
            out.append('WIDEN: all problems sit in one place; ask about other departments before going deeper.')
        return out

    def annual_losses(self):
        """Annual loss of each active problem, stored or computed, largest lower bound first; unknown last."""
        out = [{'id': properties['id'], 'title': properties['name'], 'annual_loss': ValueNode.annual_loss(facts['values'])}
               for properties, facts in self._qualification_records(TYPES.PROBLEM)]
        return sorted(out, key=lambda row: (row['annual_loss'] is None,
                                            -row['annual_loss']['low'] if row['annual_loss'] else 0, row['title']))

    def poc_readiness(self):
        """Return missing POC conditions for each active, open problem."""
        out = []
        for properties, facts in self._qualification_records(TYPES.PROBLEM):
            readiness = self._problem_readiness(properties, facts)
            if readiness is not None:
                out.append(readiness)
        return out

    def stage(self, *, recordings=(), questions=(), lang='pl'):
        """Choose start > after-visit > before-visit > POC > questions, without filesystem I/O."""
        text = STAGE_TEXT.get(lang, STAGE_TEXT['en'])
        nodes = self._stage_nodes()
        companies = [row['properties'] for row in nodes if TYPES.COMPANY in row['labels']]
        visits, interviews = set(), set()
        for source in (row['properties'] for row in nodes if TYPES.SOURCE in row['labels']):
            if source.get('kind') not in ('interview', 'fde_note'):
                continue
            date = next((match.group(1) for candidate in (source.get('date'), source.get('name'), source.get('id'))
                         if (match := DATE_RE.search(str(candidate or '')))), None)
            if date:
                visits.add(date)
                if source['kind'] == 'interview':
                    interviews.add(date)
        visit_dates = sorted(visits)
        recordings = sorted((d, f) for d, f in recordings if d not in interviews)
        pending = sorted((d, f) for d, f in questions if not any(v >= d for v in visit_dates))
        poc = self.poc_readiness()
        ready = [problem for problem in poc if not problem['missing']]
        out = {'stage': None, 'visit': len(visit_dates) + 1, 'visits_done': len(visit_dates),
               'company': companies[0].get('name') if companies else None,
               'recordings_without_transcript': [f for _, f in recordings],
               'pending_questions': pending[-1][1] if pending else None,
               'poc_ready': [problem['title'] for problem in ready],
               'poc_closest': sorted((problem for problem in poc if problem['missing']), key=lambda problem: len(problem['missing']))[:3]}
        if not companies:
            out['stage'], out['visit'] = 'start', 1
            sentence, command = text['start']
        elif recordings:
            day = recordings[0][0]
            out['stage'], out['visit'] = 'after-visit', sum(v < day for v in visit_dates) + 1
            sentence, command = text['after-visit']
            sentence = sentence.format(visit=out['visit'], files=', '.join(f for _, f in recordings[:3]))
        elif pending:
            day, filename = pending[-1]
            out['stage'], out['visit'] = 'before-visit', sum(v < day for v in visit_dates) + 1
            sentence, command = text['before-visit']
            sentence = sentence.format(visit=out['visit'], date=day, file=filename, focus=text['focus1'] if out['visit'] == 1 else text['focusN'])
        elif ready:
            out['stage'] = 'poc'
            sentence, command = text['poc']
            sentence = sentence.format(title=ready[0]['title'])
        else:
            out['stage'] = 'questions'
            sentence, command = text['questions']
        out['command'], out['sentence'] = command, sentence
        return out

    @classmethod
    def _node_gaps(cls, kind, properties, facts):
        missing = []
        if kind == TYPES.DEPARTMENT:
            if not facts['processes']:
                missing.append(f'{properties["name"]}: no known processes in this department.')
            if not facts['people']:
                missing.append(f'{properties["name"]}: nobody known who works here.')
        elif kind == TYPES.PROCESS:
            if not facts['owner']:
                missing.append(f'{properties["name"]}: process without an owner.')
        elif kind == TYPES.PROBLEM:
            return cls._problem_gaps(properties, facts)
        elif kind == TYPES.PERSON:
            if not properties.get('influence'):
                missing.append(f'{properties["name"]}: unknown influence on decisions (decider / user / blocker / informant).')
        return missing

    @staticmethod
    def _discovery_gaps(kind, properties, facts):
        if kind == TYPES.DEPARTMENT and not facts['problems']:
            return [f'WIDEN: {properties["name"]}: nobody asked yet what goes wrong here.']
        if kind == TYPES.SERVICE and not facts['delivered']:
            return [f'WIDEN: {properties["name"]}: we do not know who delivers this service and how.']
        return []

    @classmethod
    def _problem_gaps(cls, properties, facts):
        missing = []
        values = facts['values']
        if not ValueNode.annual_loss(values) and not values.get('annual_gain'):
            missing.append('problem without a value estimate.')
        if ProblemNode.missing_baseline(properties):
            missing.append('no baseline (what it would be without the problem).')
        if not properties.get('unit_of_occurrence'):
            missing.append('what counts as one occurrence is not defined.')
        if not facts['affects']:
            missing.append('not linked to any process, department or service.')
        if not facts['owner']:
            missing.append('nobody at the client owns this problem.')
        missing.extend(gap for key, value in values.items()
                       for gap in cls._value_gaps(value, confirmed=facts['confirmed'][key]))
        return [f'{properties["name"]}: {gap}' for gap in missing]

    @staticmethod
    def _value_gaps(properties, *, confirmed):
        if properties.get('basis') in ('stated', 'estimate') and not confirmed:
            return [f'{properties["kind"]} rests on {properties.get("basis")} — find a document or data to confirm it.']
        return []

    @staticmethod
    def _problem_readiness(properties, facts):
        if properties.get('stage') in ('in_trial', 'solved', 'rejected'):
            return None
        values, missing = facts['values'], []
        if not ValueNode.annual_loss(values):
            missing.append('value range')
        if ProblemNode.missing_baseline(properties):
            missing.append('baseline')
        if not (ValueNode.has_range(values.get('frequency')) and ValueNode.has_range(values.get('cost_per_occurrence'))):
            missing.append('frequency and cost per occurrence')
        elif not (facts['confirmed'].get('frequency') or facts['confirmed'].get('cost_per_occurrence')):
            missing.append('frequency or cost confirmed')
        for key in ('owner', 'decider'):
            if not facts[key]:
                missing.append(key)
        if not facts['data_access']:
            missing.append('data access (system with access)')
        if properties.get('kind') not in ('one_off', 'persistent'):
            missing.append('kind one_off or persistent')
        return {'id': properties['id'], 'title': properties.get('name', properties['id']), 'missing': missing}

    def _stage_nodes(self):
        return self.graph.query('''MATCH (n) WHERE ($company IN labels(n) OR $source IN labels(n))
            AND (n.review IS NULL OR n.review <> $rejected)
            RETURN properties(n) AS properties, labels(n) AS labels ORDER BY n.name, n.id''',
            {'company': TYPES.COMPANY, 'source': TYPES.SOURCE, 'rejected': 'rejected'})

    def _discovery_facts(self):
        steps = self._active_query(
            f'MATCH (p:process) WHERE {self._active("p")} AND p.journey_step IS NOT NULL RETURN count(p) AS total',
        )[0]['total']
        touched = self._active_query(
            f'MATCH (p:problem)-[r:AFFECTS]->(n) WHERE {self._active("p", "r", "n")} RETURN count(DISTINCT n) AS total',
        )[0]['total']
        return {
            'company': self._exists('(n:company)', ('n',)),
            'journey_steps': steps,
            'money_flows': self._exists('(n:money_flow)', ('n',)),
            'problems': self._exists('(n:problem)', ('n',)),
            'affected_places': touched,
        }

    def _qualification_records(self, kind):
        rows = self._active_query(
            f'MATCH (n) WHERE $kind IN labels(n) AND {self._active("n")} '
            'RETURN properties(n) AS properties ORDER BY n.name, n.id',
            kind=TYPES(kind),
        )
        return [(row['properties'], self._qualification_facts(row['properties'], kind)) for row in rows]

    def _active_query(self, statement, **params):
        return self.graph.query(statement, {'rejected': 'rejected', **params})

    @staticmethod
    def _active(*names):
        return ' AND '.join(f'({name}.review IS NULL OR {name}.review <> $rejected)' for name in names)

    def _exists(self, pattern, names, **params):
        return bool(self._active_query(
            f'MATCH {pattern} WHERE {self._active(*names)} RETURN 1 AS found LIMIT 1', **params,
        ))

    def _qualification_facts(self, properties, kind):
        nid = properties['id']
        if kind == TYPES.DEPARTMENT:
            direct = self._exists(
                '(p:problem)-[r:AFFECTS]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid,
            )
            indirect = self._exists(
                '(p:problem)-[r:AFFECTS]->(n)-[part:PART_OF]->(d:department {id: $id})',
                ('p', 'r', 'n', 'part', 'd'), id=nid,
            )
            return {
                'processes': self._exists('(p:process)-[r:PART_OF]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid),
                'people': self._exists('(p:person)-[r:WORKS_IN]->(d:department {id: $id})', ('p', 'r', 'd'), id=nid),
                'problems': direct or indirect,
            }
        if kind == TYPES.PROCESS:
            return {'owner': self._responsible(nid, RELATIONS.OWNS)}
        if kind == TYPES.SERVICE:
            return {'delivered': self._exists('(n)-[r:DELIVERS]->(s:service {id: $id})', ('n', 'r', 's'), id=nid)}
        if kind == TYPES.PROBLEM:
            values = self._values(nid)
            confirmed = {
                key: ValueNode.confirmation_eligible(value, self.graph.verification_citations(value))
                for key, value in values.items()
            }
            direct = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(s:system)
                WHERE {self._active('p', 'r', 's')} RETURN s.access AS access''', id=nid)
            indirect = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(n)-[u:USES]->(s:system)
                WHERE {self._active('p', 'r', 'n', 'u', 's')} RETURN s.access AS access''', id=nid)
            return {
                'values': values,
                'confirmed': confirmed,
                'affects': self._exists('(p:problem {id: $id})-[r:AFFECTS]->(n)', ('p', 'r', 'n'), id=nid),
                'owner': self._responsible(nid, RELATIONS.OWNS),
                'decider': self._responsible(nid, RELATIONS.DECIDES_ON),
                'data_access': any(row['access'] for row in direct + indirect),
            }
        return {}

    def _values(self, problem):
        rows = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:HAS_VALUE]->(v:value)
            WHERE {self._active('p', 'r', 'v')} RETURN properties(v) AS value''', id=problem)
        return ValueNode.current_components(row['value'] for row in rows)

    def _responsible(self, node, relation):
        rows = self._active_query(f'''MATCH (p:person)-[r]->(n {{id: $id}}), (s:source)
            WHERE type(r) = $relation AND r.first_hand = $first_hand AND s.id = r.source_id
            AND {self._active('p', 'r', 'n', 's')} RETURN s.body AS body, r.quote AS quote''',
            id=node, relation=relation, first_hand=True)
        return any(quote_found(row['body'], row['quote']) for row in rows)
