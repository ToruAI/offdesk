from ..enums import TYPES
from .base import Node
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
from .evidence import SourceNode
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
    'Node', 'CompanyNode', 'DepartmentNode', 'PersonNode', 'ProcessNode', 'SystemNode',
    'ServiceNode', 'MetricNode', 'MoneyFlowNode', 'ProblemNode', 'SolutionNode', 'TrialNode',
    'SourceNode', 'ValueNode', 'NODE_CLASSES',
]
