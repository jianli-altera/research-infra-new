"""
Event types for Cutlet components
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any


# NOTE: this needs to match the event types in the SSE stream from multicut server.
class EventType(str, Enum):
    """External event types from SSE stream"""

    START_SESSION = "START"
    STOP_SESSION = "STOP"
    UPDATE = "UPDATE"
    CONFIGURE_POOL = "CONFIGURE_POOL"  # Update pool configuration
    HEALTH_CHECK = "HEALTH_CHECK"


class ActorState(str, Enum):
    """States for ExcelActor lifecycle"""

    INITIALIZING = "initializing"
    READY = "ready"
    BUSY = "busy"
    STOPPING = "stopping"
    FAILED = "failed"


@dataclass
class InternalEvent:
    """
    Internal event for component-to-component communication
    Used by the event bus inside Cutlet
    """

    type: str  # Event type string
    data: dict[str, Any]  # Event payload


@dataclass
class Event:
    """Base event structure (external events)"""

    type: EventType
    data: dict[str, Any]


@dataclass
class SessionEvent(Event):
    """Session-related event"""

    session_id: str
    session_info: dict[str, Any]

    @classmethod
    def from_event(cls, event: Event) -> "SessionEvent":
        """Create SessionEvent from generic Event"""
        data = event.data
        return cls(
            type=event.type,
            data=data,
            session_id=data.get("session_id", ""),
            session_info=data.get("object", {}),
        )


@dataclass
class UpdateEvent(Event):
    """Update event with restart policy"""

    force: bool = False
    policy: str = "GRACEFUL"

    @classmethod
    def from_event(cls, event: Event) -> "UpdateEvent":
        """Create UpdateEvent from generic Event"""
        data = event.data
        return cls(
            type=event.type,
            data=data,
            force=data.get("force", False),
            policy=data.get("policy", "GRACEFUL"),
        )


@dataclass
class PoolConfigEvent(Event):
    """Pool configuration update event"""

    max_pool_size: int

    @classmethod
    def from_event(cls, event: Event) -> "PoolConfigEvent":
        """Create PoolConfigEvent from generic Event"""
        data = event.data
        return cls(
            type=event.type,
            data=data,
            max_pool_size=data.get("max_pool_size", 4),
        )
