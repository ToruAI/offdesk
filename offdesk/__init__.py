"""offdesk: evidence-backed company graphs for forward deployed engineers, on Relate."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

try:
    __version__ = version('offdesk')
except PackageNotFoundError:  # plain checkout without install, the Docker image
    _file = Path(__file__).resolve().parent.parent / 'VERSION'
    __version__ = _file.read_text(encoding='utf-8').strip() if _file.is_file() else '0+unknown'
