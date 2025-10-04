"""
Fundamental Ocean - A powerful SDK and CLI for querying ML benchmark data.
"""

__version__ = "2.0.0"
__author__ = "Altera"
__email__ = "hello@altera.ai"

# Import main components for easy access
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.cli.main import main

__all__ = ["Ocean", "main", "__version__"]
