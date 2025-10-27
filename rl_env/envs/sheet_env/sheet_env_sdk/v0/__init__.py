"""Sheet Environment SDK v0 - Modular implementation."""

from sheet_env_sdk.v0.core import SpreadsheetEnv
from sheet_env_sdk.v0.factory import from_task as _from_task, get_task_info


# Create a proper classmethod wrapper
async def _from_task_classmethod(cls, task_id, **kwargs):
    """Classmethod wrapper for from_task."""
    return await _from_task(task_id, **kwargs)


# Attach as classmethod to SpreadsheetEnv
SpreadsheetEnv.from_task = classmethod(_from_task_classmethod)

# Also expose the standalone function
from_task = _from_task

__all__ = ["SpreadsheetEnv", "from_task", "get_task_info"]
