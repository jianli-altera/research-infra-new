"""
Cutlet - Excel Automation Orchestrator

A distributed system for managing pools of Excel instances for automation tasks.
"""

from cutlet.libs.config import (
    CutletConfig,
    ExcelActorConfig,
    ExcelPoolConfig,
    SessionConfig,
)
from cutlet.libs.events import ActorState, EventType
from cutlet.libs.orchestrator import Cutlet
from cutlet.libs.version import __version__

__all__ = [
    "Cutlet",
    "CutletConfig",
    "ExcelPoolConfig",
    "ExcelActorConfig",
    "SessionConfig",
    "ActorState",
    "EventType",
    "__version__",
]
