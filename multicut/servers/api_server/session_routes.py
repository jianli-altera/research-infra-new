"""
Session Routes - Control plane for spreadsheet environment resources
A VM can host multiple spreadsheet sessions
"""

import logging
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import ORJSONResponse
from pydantic import BaseModel

from multicut.servers.api_server.data_stores import session_store, vm_store
from multicut.servers.api_server.event_queue import (
    enqueue_session_request,
    notify_watch_subscribers,
)

logger = logging.getLogger(__name__)
session_router = APIRouter(prefix="/sessions")

session_lease_ttl = 30  # seconds - for liveness detection
session_status_report_interval = 60  # seconds - how often status reports expected


class SessionCreateRequest(BaseModel):
    session_id: str
    vm_id: Optional[str] = None  # Optional - scheduler will assign if not provided
    spreadsheet_type: str = "excel"  # excel, sheets, etc
    init_file_url: Optional[str] = None  # Optional - initial file to load
    # the spreadsheet api url
    api_url: str = "https://pr-403.shortcut.ai"
    # the agent server/proxy api url
    agent_url: str = "https://longcut-xkfx.onrender.com/"


class SessionStatusResponse(BaseModel):
    session_id: str
    vm_id: str
    status: Literal["creating", "active", "idle", "stopped"]
    spreadsheet_type: str
    created_at: str


@session_router.post("")
async def create_session(request: SessionCreateRequest):
    """
    Create a new spreadsheet session

    If vm_id is provided: directly assign to that VM (manual placement)
    If vm_id is None: enqueue for scheduler to assign (automatic placement)
    """
    if request.session_id in session_store:
        raise HTTPException(
            status_code=400, detail=f"Session {request.session_id} already exists"
        )

    # If vm_id is provided, do manual placement (old behavior)
    if request.vm_id:
        # Check if VM exists and is running
        if request.vm_id not in vm_store:
            raise HTTPException(status_code=404, detail=f"VM {request.vm_id} not found")

        vm_data = vm_store[request.vm_id]
        if vm_data["status"] != "running":
            raise HTTPException(
                status_code=400,
                detail=f"VM {request.vm_id} is not running (status: {vm_data['status']})",
            )

        session_data = {
            "session_id": request.session_id,
            "vm_id": request.vm_id,
            "status": "creating",
            "spreadsheet_type": request.spreadsheet_type,
            "created_at": datetime.utcnow().isoformat(),
            "last_lease": None,
            "last_status_report": None,
            "init_file_url": request.init_file_url,
            "api_url": request.api_url,
            "agent_url": request.agent_url,
        }

        session_store[request.session_id] = session_data
        vm_store[request.vm_id]["sessions"].append(request.session_id)

        logger.info(f"Created session {request.session_id} on VM {request.vm_id}")

        # TODO: there is a LOT to be done for AWS

        # Notify watch subscribers
        await notify_watch_subscribers(
            request.vm_id,
            {
                "type": "START",
                "session": session_data,
            },
        )

        return ORJSONResponse(status_code=201, content=session_data)

    # If vm_id is not provided, use scheduler (automatic placement)
    else:
        logger.info(f"Enqueuing session {request.session_id} for scheduler")

        # Enqueue for scheduler to assign
        await enqueue_session_request(
            {
                "session_id": request.session_id,
                "spreadsheet_type": request.spreadsheet_type,
                "init_file_url": request.init_file_url,
                "api_url": request.api_url,
                "agent_url": request.agent_url,
            }
        )

        # Return 202 Accepted - session will be scheduled asynchronously
        return ORJSONResponse(
            status_code=202,
            content={
                "session_id": request.session_id,
                "status": "pending",
                "message": "Session queued for scheduling",
            },
        )


@session_router.get("/{session_id}")
async def get_session(session_id: str):
    """Get session status and details"""
    if session_id not in session_store:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = session_store[session_id].copy()

    # Check if lease is stale (determines liveness)
    if session_data.get("last_lease"):
        last_lease = datetime.fromisoformat(session_data["last_lease"])
        is_alive = (datetime.utcnow() - last_lease).total_seconds() <= session_lease_ttl
        session_data["is_alive"] = is_alive
    else:
        session_data["is_alive"] = False

    return ORJSONResponse(status_code=200, content=session_data)


@session_router.get("")
async def list_sessions(vm_id: Optional[str] = None):
    """List all sessions with liveness info, optionally filtered by VM"""
    sessions = []
    for session_data in session_store.values():
        session = session_data.copy()
        # Check if lease is stale (determines liveness)
        if session.get("last_lease"):
            last_lease = datetime.fromisoformat(session["last_lease"])
            is_alive = (
                datetime.utcnow() - last_lease
            ).total_seconds() <= session_lease_ttl
            session["is_alive"] = is_alive
        else:
            session["is_alive"] = False
        sessions.append(session)

    if vm_id:
        sessions = [s for s in sessions if s["vm_id"] == vm_id]

    return ORJSONResponse(
        status_code=200,
        content={"total": len(sessions), "sessions": sessions},
    )


@session_router.post("/{session_id}/activate")
async def activate_session(session_id: str):
    """Activate a session"""
    if session_id not in session_store:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_store[session_id]["status"] = "active"
    logger.info(f"Activated session {session_id}")

    session_data = session_store[session_id]

    # Notify watch subscribers
    await notify_watch_subscribers(
        session_data["vm_id"],
        {
            "type": "MODIFIED",
            "session": session_data,
        },
    )

    return ORJSONResponse(status_code=200, content=session_data)


@session_router.post("/{session_id}/stop")
async def stop_session(session_id: str):
    """Stop a session"""
    if session_id not in session_store:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_store[session_id]["status"] = "stopped"
    logger.info(f"Stopped session {session_id}")

    session_data = session_store[session_id]

    # Notify watch subscribers
    await notify_watch_subscribers(
        session_data["vm_id"],
        {
            "type": "MODIFIED",
            "session": session_data,
        },
    )

    return ORJSONResponse(status_code=200, content=session_data)


@session_router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a session"""
    if session_id not in session_store:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = session_store[session_id]
    vm_id = session_data["vm_id"]

    # Remove session from VM's session list
    if vm_id in vm_store and session_id in vm_store[vm_id]["sessions"]:
        vm_store[vm_id]["sessions"].remove(session_id)

    del session_store[session_id]
    logger.info(f"Deleted session {session_id}")

    # Notify watch subscribers
    await notify_watch_subscribers(
        vm_id,
        {
            "type": "DELETED",
            "session": session_data,
        },
    )

    return ORJSONResponse(
        status_code=200,
        content={"message": f"Session {session_id} deleted", "session_id": session_id},
    )
