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

_MONEY_ENDS = {'company', 'service', 'department', 'process', 'system'}
# Allowed Entity categories per side; checked only when every Entity on the edge has a specific category.
CATEGORY_ENDPOINTS = {
    RELATIONS.PART_OF: ({'company', 'department', 'process', 'service', 'system'}, {'company', 'department', 'process'}),
    RELATIONS.WORKS_IN: ({'person'}, {'department', 'company'}),
    RELATIONS.OWNS: ({'person'}, {'process', 'system', 'service', 'metric'}),
    RELATIONS.DECIDES_ON: ({'person'}, {'process', 'system', 'money_flow'}),
    RELATIONS.USES: ({'process', 'person', 'department'}, {'system'}),
    RELATIONS.FEEDS: ({'system', 'process'}, {'system', 'process'}),
    RELATIONS.DELIVERS: ({'process', 'department'}, {'service'}),
    RELATIONS.MEASURES: ({'metric'}, {'process', 'service', 'department', 'money_flow'}),
    RELATIONS.FROM: ({'money_flow'}, _MONEY_ENDS),
    RELATIONS.TO: ({'money_flow'}, _MONEY_ENDS),
    RELATIONS.AFFECTS: (set(), {'process', 'department', 'service', 'system', 'money_flow', 'person', 'company'}),
    RELATIONS.CAUSED_BY: (set(), {'process', 'system'}),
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


def validate_categories(source, target, relation):
    entities = [(node.properties.get('category'), allowed)
                for node, allowed in zip((source, target), CATEGORY_ENDPOINTS.get(relation, ()))
                if node.type == TYPES.ENTITY]
    if any(category in (None, 'object') for category, _ in entities):
        return  # plain concepts, for example from Steering Center, can stand on either side
    if any(category not in allowed for category, allowed in entities):
        ends = ' -> '.join(str(node.properties['category'] if node.type == TYPES.ENTITY else node.type)
                           for node in (source, target))
        raise ValueError(f'Invalid categories for {relation}: {ends}')
