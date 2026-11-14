from ..enums import TYPES
from .base import Node


class CompanyNode(Node):
    type = TYPES.COMPANY


class DepartmentNode(Node):
    type = TYPES.DEPARTMENT


class PersonNode(Node):
    type = TYPES.PERSON


class ProcessNode(Node):
    type = TYPES.PROCESS


class SystemNode(Node):
    type = TYPES.SYSTEM


class ServiceNode(Node):
    type = TYPES.SERVICE


class MetricNode(Node):
    type = TYPES.METRIC


class MoneyFlowNode(Node):
    type = TYPES.MONEY_FLOW


class SolutionNode(Node):
    type = TYPES.SOLUTION


class TrialNode(Node):
    type = TYPES.TRIAL
