"""
CLI package for querying the shortcut benchmark database.
"""

from .query_cli import QueryCLI
from .main import main

__version__ = "1.0.0"
__all__ = ["QueryCLI", "main"]
