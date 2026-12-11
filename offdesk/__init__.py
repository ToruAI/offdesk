"""offdesk: evidence-backed company graphs for forward deployed engineers, on Relate."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version('offdesk')
except PackageNotFoundError:  # plain checkout without install
    __version__ = '0+unknown'
