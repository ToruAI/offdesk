from ..enums import TYPES
from .base import Node
from .evidence import SourceNode
from .organisation import (
    CompanyNode,
    DepartmentNode,
    MetricNode,
    MoneyFlowNode,
    PersonNode,
    ProcessNode,
    ServiceNode,
    SystemNode,
)
from .valuation import ProblemNode, SolutionNode, TrialNode, ValueNode

NODE_CLASSES = {
    TYPES.COMPANY: CompanyNode,
    TYPES.DEPARTMENT: DepartmentNode,
    TYPES.PERSON: PersonNode,
    TYPES.PROCESS: ProcessNode,
    TYPES.SYSTEM: SystemNode,
    TYPES.SERVICE: ServiceNode,
    TYPES.METRIC: MetricNode,
    TYPES.MONEY_FLOW: MoneyFlowNode,
    TYPES.PROBLEM: ProblemNode,
    TYPES.SOLUTION: SolutionNode,
    TYPES.TRIAL: TrialNode,
    TYPES.SOURCE: SourceNode,
    TYPES.VALUE: ValueNode,
}

__all__ = [
    'NODE_CLASSES',
    'CompanyNode',
    'DepartmentNode',
    'MetricNode',
    'MoneyFlowNode',
    'Node',
    'PersonNode',
    'ProblemNode',
    'ProcessNode',
    'ServiceNode',
    'SolutionNode',
    'SourceNode',
    'SystemNode',
    'TrialNode',
    'ValueNode',
]
