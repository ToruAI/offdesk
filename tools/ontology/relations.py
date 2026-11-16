from .enums import RELATIONS, TYPES
from .nodes.evidence import CitationRelation, quote_found
from .nodes.valuation import ValueOwnershipRelation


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
    **dict.fromkeys(RELATION_ENDPOINTS, DomainRelation),
    RELATIONS.SOURCED_FROM: CitationRelation,
    RELATIONS.HAS_VALUE: ValueOwnershipRelation,
}


def validate_first_hand(first_hand):
    if not isinstance(first_hand, bool):
        raise ValueError('first_hand must be a boolean')


def validate_endpoints(source, target, relation):
    if not RELATION_POLICIES[relation].valid_endpoints(relation, (source.type,), (target.type,)):
        raise ValueError(f'Invalid endpoints for {relation}: {source.type} -> {target.type}')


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
