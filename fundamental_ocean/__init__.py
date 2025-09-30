"""
Fundamental Ocean - A powerful CLI for querying PostgreSQL databases.
"""

__version__ = "1.0.0"
__author__ = "Altera"
__email__ = "hello@altera.ai"

# Import main components for easy access
from fundamental_ocean.ocean.cli.main import main
from fundamental_ocean.ocean.db.query import QueryCLI

__all__ = ["main", "QueryCLI", "__version__"]
