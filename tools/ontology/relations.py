from .enums import RELATIONS, TYPES
from .nodes.evidence import CitationRelation
from .nodes.valuation import ValueOwnershipRelation

RELATION_ENDPOINTS = {
    RELATIONS.STEMS_FROM: ({TYPES.ENTITY}, {TYPES.DATA_SOURCE}),
    RELATIONS.JOINS: ({TYPES.DATA_SOURCE}, {TYPES.DATA_SOURCE}),
    RELATIONS.PART_OF: ({TYPES.ENTITY, TYPES.DATA_SOURCE}, {TYPES.ENTITY, TYPES.DATA_SOURCE}),
    RELATIONS.FROM: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.TO: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.WORKS_IN: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.OWNS: ({TYPES.ENTITY}, {TYPES.ENTITY, TYPES.PROBLEM, TYPES.TRIAL}),
    RELATIONS.DECIDES_ON: ({TYPES.ENTITY}, {TYPES.ENTITY, TYPES.PROBLEM, TYPES.SOLUTION, TYPES.TRIAL}),
    RELATIONS.USES: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.FEEDS: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.DELIVERS: ({TYPES.ENTITY}, {TYPES.ENTITY}),
    RELATIONS.MEASURES: ({TYPES.ENTITY}, {TYPES.ENTITY, TYPES.PROBLEM, TYPES.TRIAL}),
    RELATIONS.AFFECTS: ({TYPES.PROBLEM}, {TYPES.ENTITY, TYPES.DATA_SOURCE}),
    RELATIONS.CAUSED_BY: ({TYPES.PROBLEM}, {TYPES.PROBLEM, TYPES.ENTITY, TYPES.DATA_SOURCE}),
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


class ScStructuralRelation(DomainRelation):
    """SC structural links (STEMS_FROM, JOINS): evidence is optional; validated when supplied."""

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        if source_id is None and quote is None and not first_hand:
            return None
        return source_id


RELATION_POLICIES = {
    **dict.fromkeys(RELATION_ENDPOINTS, DomainRelation),
    RELATIONS.STEMS_FROM: ScStructuralRelation,
    RELATIONS.JOINS: ScStructuralRelation,
    RELATIONS.SOURCED_FROM: CitationRelation,
    RELATIONS.HAS_VALUE: ValueOwnershipRelation,
}


def validate_first_hand(first_hand):
    if not isinstance(first_hand, bool):
        raise ValueError('first_hand must be a boolean')


def validate_endpoints(source, target, relation):
    if not RELATION_POLICIES[relation].valid_endpoints(relation, (source.type,), (target.type,)):
        raise ValueError(f'Invalid endpoints for {relation}: {source.type} -> {target.type}')
