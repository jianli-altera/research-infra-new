"""Orchestrator replay library.

This library provides tools for replaying Jupyter notebooks through remote
sandbox environments, managing sessions, and downloading artifacts.

Library Usage:
    from orchestrator_replay import replay_notebook, init_sandbox, cleanup_sandbox
    from orchestrator_replay.artifact import download_notebook

CLI Usage:
    $ orch-replay session start <task_id>
    $ orch-replay run notebook <task_id> <notebook_path>
    $ orch-replay artifact download <task_id> <run_id>
"""

# Core library exports
from .artifact import download_notebook, download_run_files
from .notebook import parse_notebook, replay_notebook, verify_run
from .session import (
    cleanup_sandbox,
    execute_cell,
    get_sandbox_status,
    get_session_id,
    init_sandbox,
)

__all__ = [
    # Session management
    "init_sandbox",
    "cleanup_sandbox",
    "execute_cell",
    "get_sandbox_status",
    "get_session_id",
    # Notebook replay
    "replay_notebook",
    "parse_notebook",
    "verify_run",
    # Artifact downloads
    "download_notebook",
    "download_run_files",
]
