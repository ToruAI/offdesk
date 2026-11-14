"""Discovery gaps and evidence-backed qualification of problems for a POC."""
from .enums import RELATIONS, TYPES
from .node import quote_found, number
from .evidence import ConfirmationEvidence


class ProblemQualification:
    def __init__(self, graph):
        self.graph = graph
        self.evidence = ConfirmationEvidence(graph)

    def _query(self, statement, **params):
        return self.graph.query(statement, {'rejected': 'rejected', **params})

    @staticmethod
    def _active(*names):
        return ' AND '.join(f'({n}.review IS NULL OR {n}.review <> $rejected)' for n in names)

    def _exists(self, pattern, names, *, where='true', **params):
        return bool(self._query(f'MATCH {pattern} WHERE {self._active(*names)} AND ({where}) RETURN 1 AS found LIMIT 1', **params))

    def _nodes(self, kind):
        return [row['properties'] for row in self._query(
            f'MATCH (n) WHERE $kind IN labels(n) AND {self._active("n")} RETURN properties(n) AS properties ORDER BY n.name, n.id', kind=kind)]

    def _values(self, problem):
        rows = self._query(f'''MATCH (p:problem {{id: $id}})-[r:HAS_VALUE]->(v:value)
            WHERE {self._active('p', 'r', 'v')} RETURN properties(v) AS value''', id=problem)
        # A duplicate component is invalid, not an arbitrary winner for readiness.
        values = {}
        for row in rows:
            value = row['value']
            kind = value.get('kind')
            if isinstance(kind, str):
                values[kind] = None if kind in values else value
        return {kind: value for kind, value in values.items()
                if value is not None and value.get('verdict') != 'artifact'}

    @staticmethod
    def _range(value):
        return bool(value and number(value.get('low')) and number(value.get('high'))
                    and value['low'] <= value['high'] and isinstance(value.get('unit'), str)
                    and value['unit'].strip() and value.get('verdict') != 'artifact')

    def _responsible(self, problem, relation):
        rows = self._query(f'''MATCH (p:person)-[r]->(n {{id: $id}}), (s:source)
            WHERE type(r) = $relation AND r.first_hand = $first_hand AND s.id = r.source_id
            AND {self._active('p', 'r', 'n', 's')} RETURN s.body AS body, r.quote AS quote''',
            id=problem, relation=relation, first_hand=True)
        return any(quote_found(row['body'], row['quote']) for row in rows)

    def gaps(self):
        """Find depth and breadth gaps without materializing an application graph snapshot."""
        out = []
        company = self._exists('(n:company)', ('n',))
        if not company:
            out.append('No company node yet: start with guidelines/start.md.')
        for department in self._nodes(TYPES.DEPARTMENT):
            did, name = department['id'], department['name']
            if not self._exists('(p:process)-[r:PART_OF]->(d:department {id: $id})', ('p', 'r', 'd'), id=did):
                out.append(f'{name}: no known processes in this department.')
            if not self._exists('(p:person)-[r:WORKS_IN]->(d:department {id: $id})', ('p', 'r', 'd'), id=did):
                out.append(f'{name}: nobody known who works here.')
        for process in self._nodes(TYPES.PROCESS):
            if not self._responsible(process['id'], RELATIONS.OWNS):
                out.append(f'{process["name"]}: process without an owner.')
        for problem in self._nodes(TYPES.PROBLEM):
            pid, name = problem['id'], problem['name']
            values = self._values(pid)
            if not values.get('annual_loss') and not values.get('annual_gain'):
                out.append(f'{name}: problem without a value estimate.')
            if self._missing_baseline(problem):
                out.append(f'{name}: no baseline (what it would be without the problem).')
            if not problem.get('unit_of_occurrence'):
                out.append(f'{name}: what counts as one occurrence is not defined.')
            if not self._exists('(p:problem {id: $id})-[r:AFFECTS]->(n)', ('p', 'r', 'n'), id=pid):
                out.append(f'{name}: not linked to any process, department or service.')
            if not self._responsible(pid, RELATIONS.OWNS):
                out.append(f'{name}: nobody at the client owns this problem.')
            for kind, value in values.items():
                if value.get('basis') in ('stated', 'estimate') and not self.evidence.is_eligible(value):
                    out.append(f'{name}: {kind} rests on {value.get("basis")} — find a document or data to confirm it.')
        for person in self._nodes(TYPES.PERSON):
            if not person.get('influence'):
                out.append(f'{person["name"]}: unknown influence on decisions (decider / user / blocker / informant).')
        steps = self._query(f'MATCH (p:process) WHERE {self._active("p")} AND p.journey_step IS NOT NULL RETURN count(p) AS total')[0]['total']
        if company and steps < 3:
            out.append('WIDEN: the order path is not mapped (inquiry → offer → order → delivery → invoice → payment); walk through it step by step (guidelines/first-visit.md).')
        for department in self._nodes(TYPES.DEPARTMENT):
            direct = self._exists('(p:problem)-[r:AFFECTS]->(d:department {id: $id})', ('p', 'r', 'd'), id=department['id'])
            indirect = self._exists('(p:problem)-[r:AFFECTS]->(n)-[part:PART_OF]->(d:department {id: $id})', ('p', 'r', 'n', 'part', 'd'), id=department['id'])
            if not direct and not indirect:
                out.append(f'WIDEN: {department["name"]}: nobody asked yet what goes wrong here.')
        for service in self._nodes(TYPES.SERVICE):
            if not self._exists('(n)-[r:DELIVERS]->(s:service {id: $id})', ('n', 'r', 's'), id=service['id']):
                out.append(f'WIDEN: {service["name"]}: we do not know who delivers this service and how.')
        if company and not self._exists('(n:money_flow)', ('n',)):
            out.append('WIDEN: no money flows: where does the money come from (main services, channels) and where does it go (largest costs)?')
        touched = self._query(f'MATCH (p:problem)-[r:AFFECTS]->(n) WHERE {self._active("p", "r", "n")} RETURN count(DISTINCT n) AS total')[0]['total']
        if self._exists('(n:problem)', ('n',)) and touched <= 1:
            out.append('WIDEN: all problems sit in one place; ask about other departments before going deeper.')
        return out

    @staticmethod
    def _missing_baseline(problem):
        baseline = str(problem.get('baseline') or '').strip().lower()
        return not baseline or baseline.startswith(('unknown', 'nieznan', '?'))

    def poc_readiness(self):
        """Return missing POC conditions per active, open problem; names populate title."""
        out = []
        for problem in self._nodes(TYPES.PROBLEM):
            if problem.get('stage') in ('in_trial', 'solved', 'rejected'):
                continue
            pid, missing = problem['id'], []
            values = self._values(pid)
            if not self._range(values.get('annual_loss')):
                missing.append('value range')
            if self._missing_baseline(problem):
                missing.append('baseline')
            frequency, cost = values.get('frequency'), values.get('cost_per_occurrence')
            if not (self._range(frequency) and self._range(cost)):
                missing.append('frequency and cost per occurrence')
            elif not (self.evidence.is_eligible(frequency) or self.evidence.is_eligible(cost)):
                missing.append('frequency or cost confirmed')
            for relation, label in ((RELATIONS.OWNS, 'owner'), (RELATIONS.DECIDES_ON, 'decider')):
                if not self._responsible(pid, relation):
                    missing.append(label)
            direct = self._query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(s:system)
                WHERE {self._active('p', 'r', 's')} RETURN s.access AS access''', id=pid)
            indirect = self._query(f'''MATCH (p:problem {{id: $id}})-[r:AFFECTS]->(n)-[u:USES]->(s:system)
                WHERE {self._active('p', 'r', 'n', 'u', 's')} RETURN s.access AS access''', id=pid)
            if not any(row['access'] for row in direct + indirect):
                missing.append('data access (system with access)')
            if problem.get('kind') not in ('one_off', 'persistent'):
                missing.append('kind one_off or persistent')
            out.append({'id': pid, 'title': problem.get('name', pid), 'missing': missing})
        return out

