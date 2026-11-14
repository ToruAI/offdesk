from ..enums import TYPES
from .base import Node


class CompanyNode(Node):
    type = TYPES.COMPANY


class DepartmentNode(Node):
    type = TYPES.DEPARTMENT

    @staticmethod
    def gaps(properties, facts):
        missing = []
        if not facts['processes']:
            missing.append(f'{properties["name"]}: no known processes in this department.')
        if not facts['people']:
            missing.append(f'{properties["name"]}: nobody known who works here.')
        return missing

    @staticmethod
    def discovery_gaps(properties, facts):
        if not facts['problems']:
            return [f'WIDEN: {properties["name"]}: nobody asked yet what goes wrong here.']
        return []


class PersonNode(Node):
    type = TYPES.PERSON

    @staticmethod
    def gaps(properties, facts):
        if not properties.get('influence'):
            return [f'{properties["name"]}: unknown influence on decisions (decider / user / blocker / informant).']
        return []


class ProcessNode(Node):
    type = TYPES.PROCESS

    @staticmethod
    def gaps(properties, facts):
        if not facts['owner']:
            return [f'{properties["name"]}: process without an owner.']
        return []


class SystemNode(Node):
    type = TYPES.SYSTEM


class ServiceNode(Node):
    type = TYPES.SERVICE

    @staticmethod
    def discovery_gaps(properties, facts):
        if not facts['delivered']:
            return [f'WIDEN: {properties["name"]}: we do not know who delivers this service and how.']
        return []


class MetricNode(Node):
    type = TYPES.METRIC


class MoneyFlowNode(Node):
    type = TYPES.MONEY_FLOW


class SolutionNode(Node):
    type = TYPES.SOLUTION


class TrialNode(Node):
    type = TYPES.TRIAL
