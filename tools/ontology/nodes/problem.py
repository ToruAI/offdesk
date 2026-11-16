from ..enums import TYPES
from .base import Node


class ProblemNode(Node):
    type = TYPES.PROBLEM

    @classmethod
    def integrity_errors(cls, properties, facts):
        errors = super().integrity_errors(properties, facts)
        errors.extend(f'duplicate value component {kind}'
                      for kind, count in facts.get('components', ()) if not cls.component_available(count))
        return errors

    @staticmethod
    def validate_value_owner(owner):
        if not isinstance(owner, ProblemNode):
            raise ValueError('Value owner must be a problem')

    @staticmethod
    def component_available(count):
        return count <= 1

    @classmethod
    def validate_value_attachment(cls, count):
        if not cls.component_available(count):
            raise ValueError('Problem already has this value component')

    @staticmethod
    def missing_baseline(properties):
        baseline = str(properties.get('baseline') or '').strip().lower()
        return not baseline or baseline.startswith(('unknown', 'nieznan', '?'))

    @classmethod
    def gaps(cls, properties, facts):
        from .value import ValueNode

        missing = []
        values = facts['values']
        if not values.get('annual_loss') and not values.get('annual_gain'):
            missing.append('problem without a value estimate.')
        if cls.missing_baseline(properties):
            missing.append('no baseline (what it would be without the problem).')
        if not properties.get('unit_of_occurrence'):
            missing.append('what counts as one occurrence is not defined.')
        if not facts['affects']:
            missing.append('not linked to any process, department or service.')
        if not facts['owner']:
            missing.append('nobody at the client owns this problem.')
        missing.extend(gap for key, value in values.items()
                       for gap in ValueNode.gaps(value, confirmed=facts['confirmed'][key]))
        return [f'{properties["name"]}: {gap}' for gap in missing]

    @classmethod
    def poc_readiness(cls, properties, facts):
        from .value import ValueNode

        if properties.get('stage') in ('in_trial', 'solved', 'rejected'):
            return None
        values, missing = facts['values'], []
        if not ValueNode.has_range(values.get('annual_loss')):
            missing.append('value range')
        if cls.missing_baseline(properties):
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
