"""
Internal Routes - For cutlet (VM agent) communication only

These routes are used by cutlets to:
- Send node (VM) heartbeats
- Send session heartbeats
- Watch for session assignments

Similar to kubelet's internal APIs in Kubernetes.
"""

import asyncio
import json
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import ORJSONResponse, StreamingResponse
from pydantic import BaseModel

from multicut.servers.api_server.data_stores import session_store, vm_store
from multicut.servers.api_server.event_queue import get_events_queue

logger = logging.getLogger(__name__)

# Internal API router (for cutlet only)
internal_router = APIRouter(prefix="/internal/v1")

# Sub-routers for node and session (no tags - inherit from parent)
node_internal_router = APIRouter(prefix="/nodes")
session_internal_router = APIRouter(prefix="/sessions")


# ============================================================================
# Node (VM) Internal Routes
# ============================================================================


class NodeLeaseRequest(BaseModel):
    """Lightweight node lease update (heartbeat)"""

    instance_type: str | None = None
    region: str | None = None
    availability_zone: str | None = None
    provider: str | None = None
    version: str | None = None
    # Pool capacity stats (lightweight)
    capacity: dict | None = None  # {total, idle, busy, failed, available}
    pool_config: dict | None = None  # {max_pool_size, min_pool_size}
    active_sessions: int | None = None
    # Note: Individual actor status reported via session heartbeats


@node_internal_router.put("/{vm_id}/lease")
async def update_node_lease(vm_id: str, request: NodeLeaseRequest | None = None):
    """
    Update node lease (heartbeat from cutlet)

    Similar to kubelet updating node lease in Kubernetes.
    Auto-creates VM entry if it doesn't exist (self-reporting).
    Accepts VM metadata and pool stats for monitoring.
    """
    if not await vm_store.contains.aio(vm_id):
        # Auto-create VM entry on first heartbeat (self-reporting)
        logger.info(f"Auto-creating VM entry for {vm_id} on first heartbeat")
        vm_data = {
            "vm_id": vm_id,
            "status": "registering",
            "instance_type": "unknown",
            "region": "unknown",
            "created_at": datetime.utcnow().isoformat(),
            "last_lease": None,
            "sessions": [],
        }
        await vm_store.put.aio(vm_id, vm_data)
    else:
        vm_data = await vm_store.get.aio(vm_id)
    vm_data["last_lease"] = datetime.utcnow().isoformat()
    vm_data["status"] = "running"  # VM is running if sending heartbeat

    # Update VM metadata if provided
    if request:
        # Only update fields that were actually provided (exclude None values)
        updates = request.model_dump(exclude_none=True)
        logger.debug(f"Node {vm_id} lease update with metadata: {updates}")
        vm_data.update(updates)
    else:
        logger.debug(f"Node {vm_id} lease update without metadata (request is None)")

    await vm_store.put.aio(vm_id, vm_data)

    return ORJSONResponse(
        status_code=200,
        content={"message": "lease updated"},
    )


@node_internal_router.get("/{vm_id}/watch")
async def watch_node_sessions(vm_id: str):
    """
    Watch for session changes via SSE (Server-Sent Events)

    Events are pulled from VM's partition in Modal Queue and pushed via SSE.
    This combines persistence (Modal Queue) with streaming (SSE).

    The Modal Queue survives server restarts, so events are never lost.
    """
    if not await vm_store.contains.aio(vm_id):
        raise HTTPException(
            status_code=404,
            detail=f"VM {vm_id} not found. Should have been auto-created on first heartbeat.",
        )

    async def event_generator():
        """Generate SSE events by polling Modal Queue"""
        try:
            queue = get_events_queue()
            logger.info(
                f"Watch client connected for VM {vm_id}, streaming from Modal Queue partition"
            )

            # Send initial sessions (if any exist)
            async for session_data in session_store.values.aio():
                if session_data["vm_id"] == vm_id:
                    event = {
                        "type": "START",
                        "session": session_data,
                    }
                    yield f"data: {json.dumps(event)}\n\n"

            logger.info(f"Watch client for VM {vm_id} entering event loop")

            # Stream events from Modal Queue partition
            while True:
                try:
                    # Poll Modal Queue with timeout (non-blocking)
                    event = await asyncio.wait_for(
                        queue.get.aio(partition=vm_id, block=False), timeout=5.0
                    )
                    logger.info(
                        f"Sending event to watch client for VM {vm_id}: {event.get('type')}"
                    )
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    # No events, send keep-alive comment
                    yield ": keep-alive\n\n"
                except Exception as e:
                    logger.error(f"Error reading from Modal Queue for VM {vm_id}: {e}")
                    yield ": keep-alive\n\n"
                    await asyncio.sleep(1)

        except asyncio.CancelledError:
            logger.info(f"Watch client disconnected for VM {vm_id}")
        except Exception as e:
            logger.error(f"Watch stream error for VM {vm_id}: {e}", exc_info=True)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


# ============================================================================
# Session Internal Routes
# ============================================================================


class SessionLeaseRequest(BaseModel):
    """Session lease update with state metadata"""

    actor_state: str | None = None  # Actor state (READY, BUSY, etc.)
    session_step: str | None = None  # Current step in session lifecycle
    metadata: dict | None = None  # Additional metadata


@session_internal_router.put("/{session_id}/lease")
async def update_session_lease(
    session_id: str, request: SessionLeaseRequest | None = None
):
    """
    Update session lease (heartbeat from ExcelActor)

    Similar to pod updating its lease in Kubernetes.
    Returns 404 if session doesn't exist (triggers ExcelActor to stop).

    Accepts optional metadata about the session state for monitoring.
    """
    if not await session_store.contains.aio(session_id):
        return ORJSONResponse(
            status_code=404, content={"message": f"Session {session_id} not found"}
        )

    session_data = await session_store.get.aio(session_id)
    session_data["last_lease"] = datetime.utcnow().isoformat()

    # Update state metadata if provided
    if request:
        if request.actor_state:
            session_data["actor_state"] = request.actor_state
        if request.session_step:
            session_data["session_step"] = request.session_step
        if request.metadata:
            # Merge metadata, don't replace
            if "runtime_metadata" not in session_data:
                session_data["runtime_metadata"] = {}
            session_data["runtime_metadata"].update(request.metadata)

        logger.debug(
            f"Session {session_id} lease updated: "
            f"actor_state={request.actor_state}, step={request.session_step}"
        )

    await session_store.put.aio(session_id, session_data)

    return ORJSONResponse(
        status_code=200,
        content={"message": "lease updated"},
    )


# Register sub-routers to internal router
internal_router.include_router(node_internal_router)
internal_router.include_router(session_internal_router)
