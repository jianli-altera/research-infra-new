#!/usr/bin/env python3
"""
Convenience wrapper script for the CLI.
This provides backward compatibility while directing users to the new structure.
"""

import sys
import os

# Add current directory to path so we can import from cli
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fundamental_ocean.cli.main import main

if __name__ == "__main__":
    print(
        "ℹ️  Note: Consider using 'python -m cli' or installing with 'pip install -e .' for the full CLI experience"
    )
    main()
