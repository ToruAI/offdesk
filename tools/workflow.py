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
        'start': ('Etap: start. Nowy klient: krótki wywiad (guidelines/start.md) — nazwa firmy, KRS lub NIP, strona, kto nas zaprosił i po co.', '/offdesk start'),
        'after-visit': ('Etap: po wizycie {visit}. Jest nagranie bez transkrypcji ({files}): następny krok to transkrypcja, propozycje do modelu i sesja z FDE.', '/offdesk after-visit'),
        'before-visit': ('Etap: przed wizytą {visit} ({date}). Pytania czekają w {file}; {focus}', '/offdesk questions'),
        'no-date': 'data nieustalona',
        'poc': ('Etap: POC. Problem „{title}” spełnia warunki z guidelines/poc.md: następny krok to opis próby, którą klient przyjmie albo odrzuci na liczbach.', '/offdesk poc'),
        'questions': ('Etap: między wizytami. Nie ma pytań na następną wizytę: następny krok to lista pytań (pogłębić i poszerzyć).', '/offdesk questions'),
        'focus1': 'na pierwszej wizycie najważniejsza jest ścieżka jednego zamówienia (guidelines/first-visit.md).',
        'focusN': 'dopytaj o brakujące liczby i dokumenty, poszerz o działy, o które nikt nie pytał (guidelines/questions.md).',
    },
    'en': {
        'start': ('Stage: start. New workspace: quick intake (guidelines/start.md) — company & website, role & key people, biggest suspected pain, and existing material.', '/offdesk start'),
        'after-visit': ('Stage: after visit {visit}. A recording has no transcript yet ({files}): next is the transcript, model proposals and the session with the FDE.', '/offdesk after-visit'),
        'before-visit': ('Stage: before visit {visit} ({date}). Questions wait in {file}; {focus}', '/offdesk questions'),
        'no-date': 'no date yet',
        'poc': ('Stage: POC. Problem "{title}" meets guidelines/poc.md: next is a trial the client can accept or reject on numbers.', '/offdesk poc'),
        'questions': ('Stage: between visits. No questions for the next visit yet: next is the question list (deepen and widen).', '/offdesk questions'),
        'focus1': 'at the first visit the path of one order matters most (guidelines/first-visit.md).',
        'focusN': 'ask for missing numbers and documents, widen to departments nobody asked about (guidelines/questions.md).',
    },
}

# Gaps by code. English is what agents read (--check, MCP); other languages are shown to the FDE as questions.
GAP_TEXT = {
    'en': {
        'company': 'No company node yet: start with guidelines/start.md.',
        'department_processes': 'no known processes in this department.',
        'department_people': 'nobody known who works here.',
        'process_owner': 'process without an owner.',
        'owner_second_hand': 'owner known only second-hand ({who}); confirm with that person.',
        'influence': 'unknown influence on decisions (decider / user / blocker / informant).',
        'value': 'problem without a value estimate.',
        'baseline': 'no baseline (what it would be without the problem).',
        'occurrence': 'what counts as one occurrence is not defined.',
        'affects': 'not linked to any process, department or service.',
        'problem_owner': 'nobody at the client owns this problem.',
        'evidence': '{kind} rests on {basis} — find a document or data to confirm it.',
        'order_path': 'the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).',
        'department_problems': 'nobody asked yet what goes wrong here.',
        'service_delivery': 'we do not know who delivers this service and how.',
        'money_flows': 'no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?',
        'one_place': 'all problems sit in one place; ask about other departments before going deeper.',
    },
    'pl': {
        'company': 'W modelu nie ma jeszcze firmy. Zacznij od krótkiego wywiadu z agentem.',
        'department_processes': 'Jakie procesy prowadzi ten dział?',
        'department_people': 'Kto tu pracuje?',
        'process_owner': 'Kto prowadzi ten proces?',
        'owner_second_hand': 'Czy na pewno odpowiada za to {who}? Wiemy to tylko z drugiej ręki.',
        'influence': 'Jaki ma wpływ na decyzje: decyduje, używa, blokuje czy tylko informuje?',
        'value': 'Podaj ostatni konkretny przypadek: ile to kosztowało lub zajęło czasu i jak często się powtarza?',
        'baseline': 'Jak to powinno działać normalnie, żeby było do czego porównać?',
        'occurrence': 'Co dokładnie liczymy jako jeden konkretny przypadek?',
        'affects': 'Którego kroku procesu, działu lub usługi to dotyczy?',
        'problem_owner': 'Kto u klienta odpowiada za ten temat na co dzień?',
        'evidence': 'Jaki konkretny dokument, faktura lub eksport danych potwierdzi {kind} ({basis})?',
        'order_path': 'Jak wygląda jedno zamówienie krok po kroku, od zapytania do płatności?',
        'department_problems': 'Co się tu psuje? Nikt jeszcze o to nie pytał.',
        'service_delivery': 'Kto i jak dostarcza tę usługę?',
        'money_flows': 'Skąd firma ma pieniądze i na co idą największe koszty?',
        'one_place': 'Wszystkie problemy są w jednym miejscu. Co nie działa w innych działach?',
    },
}
WIDEN = {'order_path', 'department_problems', 'service_delivery', 'money_flows', 'one_place'}


class EngagementWorkflow:
    def __init__(self, graph):
        self.graph = graph

    def gaps(self):
        """Gaps as English sentences for agents; discovery priorities start with WIDEN."""
        return [('WIDEN: ' if gap['code'] in WIDEN else '') + (f'{gap["name"]}: ' if gap['name'] else '')
                + GAP_TEXT['en'][gap['code']].format(**gap) for gap in self.gap_items()]

    def gap_items(self):
        """Combine per-node depth gaps with cross-company discovery priorities.

        Each item has a code from GAP_TEXT and the id and name of its node (None for the whole company).
        Uncategorized SC Entities (no operational FDE category) never generate false gaps.
        """
        out = []

        def add(codes, properties=None):
            for code in codes:
                code, details = code if isinstance(code, tuple) else (code, {})
                out.append({'code': code, 'id': properties and properties['id'], 'name': properties and properties['name'], **details})
        facts = self._discovery_facts()
        if not facts['company']:
            add(['company'])
        departments = self._entity_records('department')
        for category in ('department', 'process', 'person'):
            records = departments if category == 'department' else self._entity_records(category)
            for properties, node_facts in records:
                add(self._node_gaps(category, properties, node_facts), properties)
        for properties, node_facts in self._problem_records():
            add(self._node_gaps(TYPES.PROBLEM, properties, node_facts), properties)
        if facts['company'] and facts['journey_steps'] < 3:
            add(['order_path'])
        for properties, node_facts in departments:
            add(self._discovery_gaps('department', node_facts), properties)
        for properties, node_facts in self._entity_records('service'):
            add(self._discovery_gaps('service', node_facts), properties)
        if facts['company'] and not facts['money_flows']:
            add(['money_flows'])
        if facts['problems'] and facts['affected_places'] <= 1:
            add(['one_place'])
        return out

    def annual_losses(self):
        """Annual loss of each active problem, stored or computed, largest lower bound first; unknown last."""
        out = [{'id': properties['id'], 'title': properties['name'], 'annual_loss': ValueNode.annual_loss(facts['values'])}
               for properties, facts in self._problem_records()]
        return sorted(out, key=lambda row: (row['annual_loss'] is None,
                                            -row['annual_loss']['low'] if row['annual_loss'] else 0, row['title']))

    def poc_readiness(self):
        """Return missing POC conditions for each active, open problem."""
        out = []
        for properties, facts in self._problem_records():
            readiness = self._problem_readiness(properties, facts)
            if readiness is not None:
                out.append(readiness)
        return out

    def stage(self, *, recordings=(), questions=(), lang='en'):
        """Choose start > after-visit > before-visit > POC > questions, without filesystem I/O.

        A question file without a date (date None) belongs to the next conversation, whenever it is;
        a dated one goes first. A recording named in the provenance of a source has its transcript,
        also when the source carries a different date than the file.
        """
        text = STAGE_TEXT.get(lang, STAGE_TEXT['en'])
        nodes = self._stage_nodes()
        companies = [
            row['properties'] for row in nodes
            if TYPES.ENTITY in row['labels'] and row['properties'].get('category') == 'company'
        ]
        visits, interviews, provenance = set(), set(), []
        for source in (row['properties'] for row in nodes if TYPES.SOURCE in row['labels']):
            if source.get('kind') not in ('interview', 'fde_note'):
                continue
            provenance.append(str(source.get('provenance') or ''))
            date = next((match.group(1) for candidate in (source.get('date'), source.get('name'), source.get('id'))
                         if (match := DATE_RE.search(str(candidate or '')))), None)
            if date:
                visits.add(date)
                if source['kind'] == 'interview':
                    interviews.add(date)
        visit_dates = sorted(visits)
        recordings = sorted((d, f) for d, f in recordings
                            if d not in interviews and not any(f in origin for origin in provenance))
        undated = sorted((d, f) for d, f in questions if d is None)
        pending = undated + sorted((d, f) for d, f in questions if d and not any(v >= d for v in visit_dates))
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
            out['stage'], out['visit'] = 'before-visit', sum(day is None or v < day for v in visit_dates) + 1
            sentence, command = text['before-visit']
            sentence = sentence.format(visit=out['visit'], date=day or text['no-date'], file=filename, focus=text['focus1'] if out['visit'] == 1 else text['focusN'])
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
        if kind == 'department':
            return [code for code, known in (('department_processes', facts['processes']), ('department_people', facts['people'])) if not known]
        if kind == 'process':
            return cls._owner_gaps('process_owner', facts)
        if kind == TYPES.PROBLEM:
            return cls._problem_gaps(properties, facts)
        return [] if kind != 'person' or properties.get('influence') else ['influence']

    @staticmethod
    def _owner_gaps(code, facts):
        if facts['owner']:
            return []
        return [('owner_second_hand', {'who': ', '.join(facts['named_owners'])})] if facts['named_owners'] else [code]

    @staticmethod
    def _discovery_gaps(kind, facts):
        if kind == 'department' and not facts['problems']:
            return ['department_problems']
        if kind == 'service' and not facts['delivered']:
            return ['service_delivery']
        return []

    @classmethod
    def _problem_gaps(cls, properties, facts):
        missing = []
        values = facts['values']
        if not ValueNode.annual_loss(values) and not values.get('annual_gain'):
            missing.append('value')
        if ProblemNode.missing_baseline(properties):
            missing.append('baseline')
        if not properties.get('unit_of_occurrence'):
            missing.append('occurrence')
        if not facts['affects']:
            missing.append('affects')
        missing.extend(cls._owner_gaps('problem_owner', facts))
        missing.extend(('evidence', {'kind': value['kind'], 'basis': value['basis']}) for key, value in values.items()
                       if value.get('basis') in ('stated', 'estimate') and not facts['confirmed'][key])
        return missing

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
        return self.graph.query('''MATCH (n) WHERE ($entity IN labels(n) OR $source IN labels(n))
            AND (n.review IS NULL OR n.review <> $rejected)
            RETURN properties(n) AS properties, labels(n) AS labels ORDER BY n.name, n.id''',
            {'entity': TYPES.ENTITY, 'source': TYPES.SOURCE, 'rejected': 'rejected'})

    def _discovery_facts(self):
        steps = self._active_query(
            f'MATCH (p:Entity) WHERE p.category = "process" AND {self._active("p")} AND p.journey_step IS NOT NULL RETURN count(p) AS total',
        )[0]['total']
        touched = self._active_query(
            f'MATCH (p:problem)-[r:AFFECTS]->(n) WHERE {self._active("p", "r", "n")} RETURN count(DISTINCT n) AS total',
        )[0]['total']
        return {
            'company': self._exists('(n:Entity)', ('n',), extra='n.category = "company"'),
            'journey_steps': steps,
            'money_flows': self._exists('(n:Entity)', ('n',), extra='n.category = "money_flow"'),
            'problems': self._exists('(n:problem)', ('n',)),
            'affected_places': touched,
        }

    def _entity_records(self, category):
        rows = self._active_query(
            f'MATCH (n:Entity) WHERE n.category = $category AND {self._active("n")} '
            'RETURN properties(n) AS properties ORDER BY n.name, n.id',
            category=category,
        )
        return [(row['properties'], self._qualification_facts(row['properties'], category)) for row in rows]

    def _problem_records(self):
        rows = self._active_query(
            f'MATCH (n:problem) WHERE {self._active("n")} '
            'RETURN properties(n) AS properties ORDER BY n.name, n.id',
        )
        return [(row['properties'], self._qualification_facts(row['properties'], TYPES.PROBLEM)) for row in rows]

    def _active_query(self, statement, **params):
        return self.graph.query(statement, {'rejected': 'rejected', **params})

    @staticmethod
    def _active(*names):
        return ' AND '.join(f'({name}.review IS NULL OR {name}.review <> $rejected)' for name in names)

    def _exists(self, pattern, names, *, extra=None, **params):
        where = self._active(*names) + (f' AND {extra}' if extra else '')
        return bool(self._active_query(
            f'MATCH {pattern} WHERE {where} RETURN 1 AS found LIMIT 1', **params,
        ))

    def _qualification_facts(self, properties, kind):
        nid = properties['id']
        if kind == 'department':
            direct = self._exists(
                '(p:problem)-[r:AFFECTS]->(d:Entity {id: $id})', ('p', 'r', 'd'), id=nid,
            )
            indirect = self._exists(
                '(p:problem)-[r:AFFECTS]->(n)-[part:PART_OF]->(d:Entity {id: $id})',
                ('p', 'r', 'n', 'part', 'd'), id=nid,
            )
            return {
                'processes': self._exists('(p:Entity)-[r:PART_OF]->(d:Entity {id: $id})', ('p', 'r', 'd'),
                                          extra='p.category = "process"', id=nid),
                'people': self._exists('(p:Entity)-[r:WORKS_IN]->(d:Entity {id: $id})', ('p', 'r', 'd'),
                                       extra='p.category = "person"', id=nid),
                'problems': direct or indirect,
            }
        if kind == 'process':
            return {'owner': self._responsible(nid, RELATIONS.OWNS), 'named_owners': self._named_owners(nid)}
        if kind == 'service':
            return {'delivered': self._exists('(n)-[r:DELIVERS]->(s:Entity {id: $id})', ('n', 'r', 's'), id=nid)}
        if kind == TYPES.PROBLEM:
            values = self._values(nid)
            confirmed = {
                key: ValueNode.confirmation_eligible(value, self.graph.verification_citations(value))
                for key, value in values.items()
            }
            direct = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(s:Entity)
                WHERE s.category = "system" AND {self._active('p', 'r', 's')} RETURN s.access AS access''', id=nid)
            indirect = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(n)-[u:USES]->(s:Entity)
                WHERE s.category = "system" AND {self._active('p', 'r', 'n', 'u', 's')} RETURN s.access AS access''', id=nid)
            sc_data = self._exists('(p:problem {id: $id})-[r:AFFECTS]->(d:DataSource)', ('p', 'r', 'd'), id=nid) or \
                      self._exists('(p:problem {id: $id})-[r:AFFECTS]->(e:Entity)-[:STEMS_FROM]->(d:DataSource)', ('p', 'r', 'e', 'd'),
                                   extra='d.kind IN ["table", "column", "join"]', id=nid)
            return {
                'values': values,
                'confirmed': confirmed,
                'affects': self._exists('(p:problem {id: $id})-[r:AFFECTS]->(n)', ('p', 'r', 'n'), id=nid),
                'owner': self._responsible(nid, RELATIONS.OWNS),
                'named_owners': self._named_owners(nid),
                'decider': self._responsible(nid, RELATIONS.DECIDES_ON),
                'data_access': any(row['access'] for row in direct + indirect) or sc_data,
            }
        return {}

    def _values(self, problem):
        rows = self._active_query(f'''MATCH (p:problem {{id: $id}})-[r:HAS_VALUE]->(v:value)
            WHERE {self._active('p', 'r', 'v')} RETURN properties(v) AS value''', id=problem)
        return ValueNode.current_components(row['value'] for row in rows)

    def _named_owners(self, node):
        """People somebody named as the owner, first-hand or not."""
        rows = self._active_query(f'''MATCH (p:Entity)-[r:OWNS]->(n {{id: $id}})
            WHERE p.category = "person" AND {self._active('p', 'r', 'n')} RETURN DISTINCT p.name AS name ORDER BY name''', id=node)
        return [row['name'] for row in rows]

    def _responsible(self, node, relation):
        rows = self._active_query(f'''MATCH (p:Entity)-[r]->(n {{id: $id}}), (s:source)
            WHERE p.category = "person" AND type(r) = $relation AND r.first_hand = $first_hand AND s.id = r.source_id
            AND {self._active('p', 'r', 'n', 's')} RETURN s.body AS body, r.quote AS quote''',
            id=node, relation=relation, first_hand=True)
        return any(quote_found(row['body'], row['quote']) for row in rows)
