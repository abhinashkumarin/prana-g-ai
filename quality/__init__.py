"""
quality package — validator and cleaner for the universal index.
"""
from .validator import validate
from .cleaner   import clean

__all__ = ["validate", "clean"]
