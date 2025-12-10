"""
Centralized path definitions for the webenv package.

This module provides consistent path resolution regardless of where the code
is running (local development vs Modal container).

Directory structure:
    shortcut_webenv/           <- PACKAGE_ROOT
    ├── pyproject.toml         <- PYPROJECT_PATH
    ├── .auth-excel/           <- AUTH_EXCEL_DIR (Microsoft auth state for Excel Online)
    │   ├── microsoft_auth.json
    │   └── microsoft_session.json
    └── webenv/
        ├── __init__.py
        ├── _paths.py          <- This file
        ├── cli/
        └── server/
"""

from pathlib import Path

import webenv

# shortcut_webenv/ directory - the package root
# Using webenv.__file__ ensures this resolves correctly regardless of which
# module imports _paths, whether running locally or in a Modal container.
PACKAGE_ROOT = Path(webenv.__file__).resolve().parent.parent

# Path to pyproject.toml for Modal's pip_install_from_pyproject()
PYPROJECT_PATH = PACKAGE_ROOT / "pyproject.toml"

# Path to .auth-excel directory containing Microsoft auth state files.
# These files are created by setup_addin_auth.py and copied into Modal images
# at build time for Excel Online browser automation.
AUTH_EXCEL_DIR = PACKAGE_ROOT / ".auth-excel"
