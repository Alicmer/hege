"""hege: a local quality gate for source code."""

from hege.engine import check_path
from hege.models import CheckReport, Finding

__all__ = ["CheckReport", "Finding", "check_path"]
__version__ = "0.1.0"
