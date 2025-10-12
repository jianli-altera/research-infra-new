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
from multicut.servers.api_server.event_queue import watch_subscribers

logger = logging.getLogger(__name__)

# Internal API router (for cutlet only)
internal_router = APIRouter(prefix="/internal/v1")

# Sub-routers for node and session (no tags - inherit from parent)
node_internal_router = APIRouter(prefix="/nodes")
session_internal_router = APIRouter(prefix="/sessionss")


# ============================================================================
# Node (VM) Internal Routes
# ============================================================================


@node_internal_router.put("/{vm_id}/lease")
async def update_node_lease(vm_id: str):
    """
    Update node lease (heartbeat from cutlet)

    Similar to kubelet updating node lease in Kubernetes.
    Auto-creates VM entry if it doesn't exist (self-reporting).
    """
    if vm_id not in vm_store:
        # Auto-create VM entry on first heartbeat (self-reporting)
        logger.info(f"Auto-creating VM entry for {vm_id} on first heartbeat")
        vm_store[vm_id] = {
            "vm_id": vm_id,
            "status": "running",
            "instance_type": "unknown",  # Will be updated via status report
            "region": "unknown",
            "created_at": datetime.utcnow().isoformat(),
            "last_lease": None,
            "last_status_report": None,
            "sessions": [],
        }

    vm_store[vm_id]["last_lease"] = datetime.utcnow().isoformat()

    return ORJSONResponse(
        status_code=200,
        content={"message": "lease updated"},
    )


class NodeStatusReportRequest(BaseModel):
    """Periodic status report with detailed metadata"""

    metadata: dict | None = None


@node_internal_router.post("/{vm_id}/status")
async def update_node_status(vm_id: str, report: NodeStatusReportRequest):
    """
    Update node status with detailed metadata

    Similar to kubelet posting node status in Kubernetes.
    Not used for liveness (that's the lease), but for monitoring.
    """
    if vm_id not in vm_store:
        # Create VM if not exists
        vm_store[vm_id] = {
            "vm_id": vm_id,
            "status": "running",
            "instance_type": "unknown",
            "region": "unknown",
            "created_at": datetime.utcnow().isoformat(),
            "last_lease": None,
            "last_status_report": None,
            "sessions": [],
        }

    vm_data = vm_store[vm_id]
    vm_data["last_status_report"] = datetime.utcnow().isoformat()

    if report.metadata:
        vm_data["metadata"] = report.metadata

    logger.info(f"Node {vm_id} status report received")

    return ORJSONResponse(
        status_code=200,
        content={"message": "status report received"},
    )


@node_internal_router.get("/{vm_id}/watch")
async def watch_node_sessions(vm_id: str):
    """
    Watch for session changes on this node (like k8s watch API)
    Uses SSE/chunked HTTP streaming to push events to cutlet

    Like k8s, this streams events with types:
    - START: new session assigned to this node
    - MODIFIED: session state changed
    - DELETED: session removed from this node
    """
    # Create a queue for this watch client
    queue = asyncio.Queue()

    if vm_id not in vm_store:
        raise HTTPException(
            status_code=404,
            detail=f"VM {vm_id} not found. Should have been auto-created on first heartbeat.",
        )

    # Register this watch subscriber
    if vm_id not in watch_subscribers:
        watch_subscribers[vm_id] = []
    watch_subscribers[vm_id].append(queue)

    async def event_stream():
        try:
            # Send initial list of sessions (like k8s watch does)
            for session_data in session_store.values():
                if session_data["vm_id"] == vm_id:
                    event = {
                        "type": "START",
                        "session": session_data,
                    }
                    yield f"data: {json.dumps(event)}\n\n"

            # Stream updates as they come
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event)}\n\n"

        except asyncio.CancelledError:
            # Client disconnected
            logger.info(f"Watch client disconnected for VM {vm_id}")
        finally:
            # Cleanup: remove from subscribers
            if vm_id in watch_subscribers and queue in watch_subscribers[vm_id]:
                watch_subscribers[vm_id].remove(queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


# ============================================================================
# Session Internal Routes
# ============================================================================


@session_internal_router.put("/{session_id}/lease")
async def update_session_lease(session_id: str):
    """
    Update session lease (heartbeat from CutletSession)

    Similar to pod updating its lease in Kubernetes.
    Returns 404 if session doesn't exist (triggers CutletSession to stop).
    """
    if session_id not in session_store:
        return ORJSONResponse(
            status_code=404, content={"message": f"Session {session_id} not found"}
        )

    session_data = session_store[session_id]
    session_data["last_lease"] = datetime.utcnow().isoformat()

    return ORJSONResponse(
        status_code=200,
        content={"message": "lease updated"},
    )


class SessionStatusReportRequest(BaseModel):
    """Periodic status report with detailed metadata"""

    metadata: dict | None = None


@session_internal_router.post("/{session_id}/status")
async def update_session_status(session_id: str, report: SessionStatusReportRequest):
    """
    Update session status with detailed metadata

    Not used for liveness (that's the lease), but for monitoring.
    """
    if session_id not in session_store:
        return ORJSONResponse(
            status_code=404, content={"message": f"Session {session_id} not found"}
        )

    session_data = session_store[session_id]
    session_data["last_status_report"] = datetime.utcnow().isoformat()

    if report.metadata:
        session_data["metadata"] = report.metadata

    logger.info(f"Session {session_id} status report received")

    return ORJSONResponse(
        status_code=200,
        content={"message": "status report received"},
    )


# Register sub-routers to internal router
internal_router.include_router(node_internal_router)
internal_router.include_router(session_internal_router)
