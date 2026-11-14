from .enums import RELATIONS, TYPES
from .nodes import SourceNode
from .nodes.source import quote_found


_MONEY_ENDS = {TYPES.COMPANY, TYPES.SERVICE, TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.SYSTEM}
RELATION_ENDPOINTS = {
    RELATIONS.PART_OF: ({TYPES.COMPANY, TYPES.DEPARTMENT, TYPES.PROCESS, TYPES.SERVICE, TYPES.SYSTEM},
                        {TYPES.COMPANY, TYPES.DEPARTMENT, TYPES.PROCESS}),
    RELATIONS.WORKS_IN: ({TYPES.PERSON}, {TYPES.DEPARTMENT, TYPES.COMPANY}),
    RELATIONS.OWNS: ({TYPES.PERSON},
                    {TYPES.PROCESS, TYPES.SYSTEM, TYPES.PROBLEM, TYPES.SERVICE, TYPES.METRIC, TYPES.TRIAL}),
    RELATIONS.DECIDES_ON: ({TYPES.PERSON},
                          {TYPES.PROCESS, TYPES.SYSTEM, TYPES.PROBLEM, TYPES.SOLUTION, TYPES.TRIAL, TYPES.MONEY_FLOW}),
    RELATIONS.USES: ({TYPES.PROCESS, TYPES.PERSON, TYPES.DEPARTMENT}, {TYPES.SYSTEM}),
    RELATIONS.FEEDS: ({TYPES.SYSTEM, TYPES.PROCESS}, {TYPES.SYSTEM, TYPES.PROCESS}),
    RELATIONS.DELIVERS: ({TYPES.PROCESS, TYPES.DEPARTMENT}, {TYPES.SERVICE}),
    RELATIONS.MEASURES: ({TYPES.METRIC},
                        {TYPES.PROCESS, TYPES.SERVICE, TYPES.PROBLEM, TYPES.DEPARTMENT, TYPES.MONEY_FLOW, TYPES.TRIAL}),
    RELATIONS.FROM: ({TYPES.MONEY_FLOW}, _MONEY_ENDS),
    RELATIONS.TO: ({TYPES.MONEY_FLOW}, _MONEY_ENDS),
    RELATIONS.AFFECTS: ({TYPES.PROBLEM}, {TYPES.PROCESS, TYPES.DEPARTMENT, TYPES.SERVICE, TYPES.SYSTEM,
                                      TYPES.MONEY_FLOW, TYPES.PERSON, TYPES.COMPANY}),
    RELATIONS.CAUSED_BY: ({TYPES.PROBLEM}, {TYPES.PROBLEM, TYPES.PROCESS, TYPES.SYSTEM}),
    RELATIONS.ADDRESSES: ({TYPES.SOLUTION}, {TYPES.PROBLEM}),
    RELATIONS.TESTS: ({TYPES.TRIAL}, {TYPES.SOLUTION}),
    RELATIONS.SOURCED_FROM: (set(TYPES) - {TYPES.SOURCE}, {TYPES.SOURCE}),
    RELATIONS.HAS_VALUE: ({TYPES.PROBLEM}, {TYPES.VALUE}),
}


class CitationRelation:
    @staticmethod
    def valid_endpoints(relation, starts, ends):
        return TYPES.SOURCE not in starts and TYPES.SOURCE in ends

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        if source_id is not None or first_hand:
            raise ValueError('Citation evidence is its target; first_hand belongs to domain links')
        return target

    @classmethod
    def errors(cls, row):
        errors = []
        if not cls.valid_endpoints(row['relation'], row['start'], row['end']):
            errors.append('invalid SOURCED_FROM endpoints')
        quote = row['properties'].get('quote')
        if not quote_found(row['body'], quote):
            errors.append(f'quote not found in {row["target"]}: {str(quote)[:60]!r}')
        return errors


class ValueOwnershipRelation:
    @staticmethod
    def valid_endpoints(relation, starts, ends):
        return TYPES.PROBLEM in starts and TYPES.VALUE in ends

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        if source_id is not None or quote is not None or first_hand:
            raise ValueError('HAS_VALUE is structural; cite the value itself')
        return None

    @classmethod
    def errors(cls, row):
        if not cls.valid_endpoints(row['relation'], row['start'], row['end']):
            return ['invalid HAS_VALUE endpoints']
        return []


class DomainRelation:
    @staticmethod
    def valid_endpoints(relation, starts, ends):
        allowed_starts, allowed_ends = RELATION_ENDPOINTS[relation]
        return bool(allowed_starts.intersection(starts) and allowed_ends.intersection(ends))

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        return source_id

    @classmethod
    def errors(cls, row):
        relation, props = row['relation'], row['properties']
        errors = []
        if not cls.valid_endpoints(relation, row['start'], row['end']):
            errors.append(f'invalid endpoints for {relation}')
        if not isinstance(props.get('first_hand'), bool):
            errors.append(f'{relation} needs boolean first_hand')
        if row['source'] is None:
            errors.append(f'{relation} evidence source does not exist')
        elif not quote_found(row['source_body'], props.get('quote')):
            errors.append(f'{relation} quote not found in {row["source"]}')
        return errors


RELATION_POLICIES = {
    RELATIONS.PART_OF: DomainRelation,
    RELATIONS.WORKS_IN: DomainRelation,
    RELATIONS.OWNS: DomainRelation,
    RELATIONS.DECIDES_ON: DomainRelation,
    RELATIONS.USES: DomainRelation,
    RELATIONS.FEEDS: DomainRelation,
    RELATIONS.DELIVERS: DomainRelation,
    RELATIONS.MEASURES: DomainRelation,
    RELATIONS.FROM: DomainRelation,
    RELATIONS.TO: DomainRelation,
    RELATIONS.AFFECTS: DomainRelation,
    RELATIONS.CAUSED_BY: DomainRelation,
    RELATIONS.ADDRESSES: DomainRelation,
    RELATIONS.TESTS: DomainRelation,
    RELATIONS.SOURCED_FROM: CitationRelation,
    RELATIONS.HAS_VALUE: ValueOwnershipRelation,
}


def validate_first_hand(first_hand):
    if not isinstance(first_hand, bool):
        raise ValueError('first_hand must be a boolean')


def validate_endpoints(source, target, relation):
    if not RELATION_POLICIES[relation].valid_endpoints(relation, (source.type,), (target.type,)):
        raise ValueError(f'Invalid endpoints for {relation}: {source.type} -> {target.type}')


def validate_evidence(source, quote):
    if not isinstance(source, SourceNode):
        raise ValueError('Evidence needs an existing source and a quote found in its body')
    source.validate_evidence(quote)


def relation_errors(row):
    """Inspect a raw relationship row without constructing or validating new nodes."""
    relation = row['relation']
    errors = []
    if row['properties'].get('review', 'proposed') not in ('proposed', 'approved', 'rejected'):
        errors.append(f'invalid relationship review for {relation}')
    policy = RELATION_POLICIES.get(relation)
    if policy is None:
        errors.append(f'unknown relation {relation!r}')
    else:
        errors.extend(policy.errors(row))
    return errors
