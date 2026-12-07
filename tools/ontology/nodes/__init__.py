from ..enums import TYPES
from .base import Node
from .entity import DATA_SOURCE_KINDS, ENTITY_CATEGORIES, ENTITY_KINDS, DataSourceNode, EntityNode
from .evidence import SourceNode
from .valuation import ProblemNode, SolutionNode, TrialNode, ValueNode

NODE_CLASSES = {
    TYPES.ENTITY: EntityNode,
    TYPES.DATA_SOURCE: DataSourceNode,
    TYPES.PROBLEM: ProblemNode,
    TYPES.SOLUTION: SolutionNode,
    TYPES.TRIAL: TrialNode,
    TYPES.SOURCE: SourceNode,
    TYPES.VALUE: ValueNode,
}

__all__ = [
    'DATA_SOURCE_KINDS',
    'ENTITY_CATEGORIES',
    'ENTITY_KINDS',
    'NODE_CLASSES',
    'DataSourceNode',
    'EntityNode',
    'Node',
    'ProblemNode',
    'SolutionNode',
    'SourceNode',
    'TrialNode',
    'ValueNode',
]
