from ..enums import TYPES
from .base import Node


class ProblemNode(Node):
    type = TYPES.PROBLEM

    @staticmethod
    def validate_value_owner(owner):
        if not isinstance(owner, ProblemNode):
            raise ValueError('Value owner must be a problem')

    @staticmethod
    def validate_value_attachment(*, duplicate=False, other_owner=False):
        if duplicate:
            raise ValueError('Problem already has this value component')
        if other_owner:
            raise ValueError('A value component belongs to exactly one problem')

    @staticmethod
    def missing_baseline(properties):
        baseline = str(properties.get('baseline') or '').strip().lower()
        return not baseline or baseline.startswith(('unknown', 'nieznan', '?'))
