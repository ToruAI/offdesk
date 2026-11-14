"""Choose the FDE's next step from model qualification and visit artifacts."""
import re

if __package__:
    from .ontology.enums import TYPES
    from .ontology.nodes import NODE_CLASSES, DepartmentNode, ProblemNode, ServiceNode
else:
    from ontology.enums import TYPES
    from ontology.nodes import NODE_CLASSES, DepartmentNode, ProblemNode, ServiceNode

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
        facts = self.graph.discovery_facts()
        if not facts['company']:
            out.append('No company node yet: start with guidelines/start.md.')
        departments = self.graph.qualification_facts(TYPES.DEPARTMENT)
        for kind in (TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.PROBLEM, TYPES.PERSON):
            records = departments if kind == TYPES.DEPARTMENT else self.graph.qualification_facts(kind)
            for properties, node_facts in records:
                out.extend(NODE_CLASSES[kind].gaps(properties, node_facts))
        if facts['company'] and facts['journey_steps'] < 3:
            out.append('WIDEN: the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).')
        for properties, node_facts in departments:
            out.extend(DepartmentNode.discovery_gaps(properties, node_facts))
        for properties, node_facts in self.graph.qualification_facts(TYPES.SERVICE):
            out.extend(ServiceNode.discovery_gaps(properties, node_facts))
        if facts['company'] and not facts['money_flows']:
            out.append('WIDEN: no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?')
        if facts['problems'] and facts['affected_places'] <= 1:
            out.append('WIDEN: all problems sit in one place; ask about other departments before going deeper.')
        return out

    def poc_readiness(self):
        """Return missing POC conditions for each active, open problem."""
        out = []
        for properties, facts in self.graph.qualification_facts(TYPES.PROBLEM):
            readiness = ProblemNode.poc_readiness(properties, facts)
            if readiness is not None:
                out.append(readiness)
        return out

    def stage(self, *, recordings=(), questions=(), lang='pl'):
        """Choose start > after-visit > before-visit > POC > questions, without filesystem I/O."""
        text = STAGE_TEXT.get(lang, STAGE_TEXT['en'])
        nodes = self.graph.stage_nodes()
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
        errors, _ = self.graph.validate()
        poc = self.poc_readiness() if not errors else []
        ready = [problem for problem in poc if not problem['missing']]
        out = {'stage': None, 'visit': len(visit_dates) + 1, 'visits_done': len(visit_dates),
               'company': companies[0].get('name') if companies else None,
               'recordings_without_transcript': [f for _, f in recordings],
               'pending_questions': pending[-1][1] if pending else None,
               'poc_ready': [problem['title'] for problem in ready],
               'poc_closest': sorted((problem for problem in poc if problem['missing']), key=lambda problem: len(problem['missing']))[:3],
               'model_errors': len(errors)}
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
