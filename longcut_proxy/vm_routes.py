import json
import orjson
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict as TypeDict
from typing import Literal, Optional, Tuple

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import ORJSONResponse

from modal import Dict
from pydantic import BaseModel
import secrets

from longcut_proxy.utils import pop_or_none

vm_router = APIRouter()
logger = logging.getLogger(__name__)

# VM heartbeat TTL (2 minutes in seconds)
VM_HEARTBEAT_TTL = 120

# VM trace TTL (24 hours in seconds)
VM_TRACE_TTL = 24 * 60 * 60

# Initialize EC2 client
try:
    ec2_client = boto3.client(
        "ec2", region_name=os.environ.get("AWS_REGION", "us-west-1")
    )
    logger.info("EC2 client initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize EC2 client: {e}")
    ec2_client = None


class VMPostStatusRequest(BaseModel):
    ec2_instance_id: str
    state: Literal["idle", "running", "draining", "syncing", "stopping", "dead"]
    be_id: str = ""
    task_id: str = ""
    job_id: str = ""
    is_session: bool = False
    is_temp: bool = False


class VMStatusResponse(BaseModel):
    hostname: str
    ec2_instance_id: str
    state: Literal["idle", "running", "draining", "syncing", "stopping", "dead"]
    be_id: str
    task_id: str
    job_id: str
    is_session: bool
    is_temp: bool
    last_updated: str


# Initialize Modal Dicts for VM state management
vm_status_dict = Dict.from_name("longcut-vm-status", create_if_missing=True)
# Dicts to store most recent heartbeat/log/err per VM
vm_heartbeat_dict = Dict.from_name("longcut-vm-latest-heartbeat", create_if_missing=True)
# Dict to store one-shot VM control commands (sync / reboot / force_reboot)
vm_control_dict = Dict.from_name("longcut-vm-control", create_if_missing=True)
# Dict to store confirmation codes for bulk VM control actions
vm_confirmation_codes_dict = Dict.from_name(
    "longcut-vm-confirmation-codes", create_if_missing=True
)
logger.info("VM Modal Dicts initialized successfully")

# def clear_session_and_checkpoint_data(session_id: str) -> None:
#     """
#     Clear session and associated checkpoint data.

#     Args:
#         session_id: The session ID to clear data for
#     """
#     if not session_id:
#         return
#     # Clear session from dict
#     pop_or_none(session_dict, session_id)
#     # Clear associated checkpoint if it exists
#     pop_or_none(checkpoint_dict, session_id)


# def clear_vm_session_mappings(hostname: str) -> Optional[str]:
#     """
#     Clear all session mappings for a VM.

#     Args:
#         hostname: The VM hostname to clear mappings for

#     Returns:
#         The session_id that was cleared, or None if no mapping existed
#     """
#     old_session = pop_or_none(vm_to_session_dict, hostname)
#     if old_session:
#         pop_or_none(session_to_vm_dict, old_session)
#         logger.info(
#             f"Cleared session mappings for VM {hostname} (was in session {old_session})"
#         )

#         # Clean up session and checkpoint data
#         clear_session_and_checkpoint_data(old_session)

#     return old_session


# def update_vm_session_mappings(hostname: str, session_id: str) -> None:
#     """
#     Update bidirectional VM-session mappings, clearing any old mappings first.

#     Args:
#         hostname: The VM hostname
#         session_id: The new session ID to map
#     """
#     if not session_id:
#         return

#     # Clear any previous session mapping for this VM
#     old_session = vm_to_session_dict.get(hostname)
#     if old_session and old_session != session_id:
#         # Remove old mapping from session_to_vm
#         pop_or_none(session_to_vm_dict, old_session)
#         logger.info(
#             f"Cleared old session mapping: VM {hostname} was in session {old_session}"
#         )

#     # Set new bidirectional mappings
#     vm_to_session_dict[hostname] = session_id
#     session_to_vm_dict[session_id] = hostname
#     logger.info(f"VM {hostname} mapped to session {session_id}")

@vm_router.get("/vm/{hostname}")
async def get_vm_status(hostname: str):
    """
    Retrieve VM status derived from latest heartbeat and logs.
    """
    status = vm_status_dict.get(hostname)
    
    if not status:
        raise HTTPException(
            status_code=404, detail=f"No data found for VM {hostname}"
        )

    return ORJSONResponse(status_code=200, content=status)

class VMHeartbeatRequest(BaseModel):
    timestamp: str
    state: Literal["idle", "running", "draining", "syncing", "stopping", "dead"]
    metadata: Optional[dict] = None
    instance: str


class VMLogRequest(BaseModel):
    timestamp: str
    category: str
    message: str
    metadata: Optional[dict] = None
    instance: str


@vm_router.post("/vm/{hostname}/heartbeat")
async def post_vm_heartbeat(hostname: str, heartbeat: VMHeartbeatRequest):
    """Receive heartbeat from VM and store it."""
    try:
        logger.debug(
            f"VM {hostname} heartbeat: state={heartbeat.state}, instance={heartbeat.instance}"
        )

        # Store heartbeat data
        heartbeat_data = {
            "timestamp": heartbeat.timestamp,
            "state": heartbeat.state,
            "metadata": heartbeat.metadata or {},
            "instance": heartbeat.instance,
        }

        vm_heartbeat_dict[hostname] = heartbeat_data

        # Check for pending one-shot control commands
        control = vm_control_dict.get(hostname, {})
        should_sync = bool(control.get("should_sync", False))
        should_reboot = bool(control.get("should_reboot", False))
        force_reboot = bool(control.get("force_reboot", False))

        # Clear one-shot commands after they're read so the VM acts once
        if should_sync or should_reboot or force_reboot:
            try:
                pop_or_none(vm_control_dict, hostname)
            except Exception:
                pass

        payload = {
            "message": "Heartbeat received with new state " + heartbeat.state,
        }

        if should_sync:
            payload["should_sync"] = should_sync
        if should_reboot:
            payload["should_reboot"] = should_reboot
        if force_reboot:
            payload["force_reboot"] = force_reboot

        return ORJSONResponse(
            status_code=200,
            content=payload,
        )

    except Exception as e:
        logger.error(f"Error processing heartbeat from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process heartbeat: {str(e)}"
        )

@vm_router.get("/vm/{hostname}/heartbeat")
async def get_vm_heartbeat(hostname: str):
    """Get the most recent hartbeat from a VM."""
    try:
        heartbeat_entry = vm_heartbeat_dict.get(hostname)
        
        if not heartbeat_entry:
            raise HTTPException(
                status_code=404, detail=f"No heartbeat found for VM {hostname}"
            )
        
        return ORJSONResponse(
            status_code=200,
            content=heartbeat_entry,
        )
    
    except Exception as e:
        logger.error(f"Error retrieving heartbeat for {hostname}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve heartbeat: {str(e)}")

@vm_router.get("/vm/all/stats")
async def get_all_vm_stats():
    """Get statistics about all VMs derived from latest data."""
    try:
        # Get all VM hostnames from latest heartbeat dict
        hostnames = list(vm_heartbeat_dict.keys())
        
        # Initialize counters
        state_counts = {"idle": 0, "running": 0, "draining": 0, "syncing": 0, "stopping": 0, "dead": 0}
        job_type_counts = {"session": 0, "benchmark": 0, "idle": 0}
        temp_counts = {"temp": 0, "permanent": 0}
        vm_details = []

        # Process each VM
        for hostname in hostnames:
            vm_status = vm_status_dict.get(hostname)
            if not vm_status:
                continue
            
            # Extract fields
            state = vm_status.get("state", "dead")
            current_job = vm_status.get("current_job")
            
            # Count states
            if state in state_counts:
                state_counts[state] += 1
            
            # Count job types
            if not current_job or not current_job.get("job_id"):
                job_type_counts["idle"] += 1
            elif current_job.get("is_session"):
                job_type_counts["session"] += 1
            else:
                job_type_counts["benchmark"] += 1
            
            # Count temp vs permanent
            if current_job and current_job.get("job_id"):
                if current_job.get("is_temp"):
                    temp_counts["temp"] += 1
                else:
                    temp_counts["permanent"] += 1
            
            # Build VM detail
            vm_details.append({
                "hostname": hostname,
                "state": state,
                "is_stale": vm_status.get("is_stale", False),
                "last_heartbeat": vm_status.get("last_heartbeat"),
                "session_id": vm_status.get("session_id") or None,
                "job": current_job if current_job and current_job.get("job_id") else None,
            })

        # Sort by last heartbeat
        vm_details.sort(key=lambda x: x.get("last_heartbeat", ""), reverse=True)
        total = state_counts["idle"] + state_counts["running"] + state_counts["draining"] + state_counts["syncing"] + state_counts["stopping"] + state_counts["dead"]
        active = state_counts["idle"] + state_counts["running"] + state_counts["draining"]

        return ORJSONResponse(
            status_code=200,
            content={
                "total_vms": total,
                "active_vms": active,
                "state_breakdown": state_counts,
                "job_type_breakdown": job_type_counts,
                "temp_breakdown": temp_counts,
                "vms": vm_details,
            },
        )

    except Exception as e:
        logger.error(f"Error retrieving VM statistics: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM statistics: {str(e)}"
        )


# =============================
# VM CONTROL (single host)
# =============================

class VMControlResponse(BaseModel):
    hostname: str
    action: Literal["sync", "reboot", "force_reboot"]
    scheduled: bool
    issued_at: str


def _set_vm_control(hostname: str, action: str) -> None:
    """Set one-shot control command for a single VM."""
    payload = {"should_sync": False, "should_reboot": False, "force_reboot": False}
    if action == "sync":
        payload["should_sync"] = True
    elif action == "reboot":
        payload["should_reboot"] = True
    elif action == "force_reboot":
        payload["force_reboot"] = True
    else:
        raise ValueError("Invalid action")
    vm_control_dict[hostname] = {**payload, "issued_at": datetime.now().isoformat()}

@vm_router.get("/vm/{hostname}/link")
async def get_vm_link(hostname: str):
    """Get the link for a VM."""
    vm_status = vm_status_dict.get(hostname)
    if not vm_status:
        raise HTTPException(status_code=404, detail=f"VM {hostname} not found")
    instance_id = vm_status.get("instance_id")

    return ORJSONResponse(
        status_code=200,
        content={"link": f"https://us-west-1.console.aws.amazon.com/systems-manager/fleet-manager/remote-desktop?nodeIds={instance_id}&region=us-west-1&authType=USER_CREDENTIALS"},
    )


@vm_router.post("/vm/{hostname}/sync")
async def sync_vm(hostname: str):
    _set_vm_control(hostname, "sync")
    return ORJSONResponse(
        status_code=200,
        content=VMControlResponse(
            hostname=hostname,
            action="sync",
            scheduled=True,
            issued_at=datetime.now().isoformat(),
        ).model_dump(),
    )


@vm_router.post("/vm/{hostname}/reboot")
async def reboot_vm(hostname: str):
    _set_vm_control(hostname, "reboot")
    return ORJSONResponse(
        status_code=200,
        content=VMControlResponse(
            hostname=hostname,
            action="reboot",
            scheduled=True,
            issued_at=datetime.now().isoformat(),
        ).model_dump(),
    )


@vm_router.post("/vm/{hostname}/force_reboot")
async def force_reboot_vm(hostname: str):
    _set_vm_control(hostname, "force_reboot")
    return ORJSONResponse(
        status_code=200,
        content=VMControlResponse(
            hostname=hostname,
            action="force_reboot",
            scheduled=True,
            issued_at=datetime.now().isoformat(),
        ).model_dump(),
    )


# =============================
# VM CONTROL (bulk with confirmation)
# =============================

class BulkControlRequest(BaseModel):
    confirmation_code: Optional[str] = None


def _list_all_known_vms() -> list[str]:
    try:
        return list(vm_heartbeat_dict.keys())
    except Exception:
        return []


def _generate_bulk_confirmation(action: str) -> dict:
    current_time = datetime.utcnow()
    hostnames = _list_all_known_vms()
    count = len(hostnames)
    if count == 0:
        return {
            "status": "no_targets",
            "message": "No VMs are currently known (no recent heartbeats)",
            "action": action,
            "hostnames": [],
            "targets": 0,
        }

    code = secrets.token_urlsafe(16)
    expires_at = current_time + timedelta(minutes=5)
    vm_confirmation_codes_dict[code] = {
        "created_at": current_time.isoformat(),
        "expires_at": expires_at.isoformat(),
        "action": action,
        "hostnames": hostnames,
    }
    logger.warning(f"{action.upper()} confirmation requested for {count} VMs")
    return {
        "status": "confirmation_required",
        "message": f"This will {action.replace('_', ' ')} on {count} VMs. Re-post with confirmation_code to proceed.",
        "confirmation_code": code,
        "expires_at": expires_at.isoformat(),
        "action": action,
        "targets": count,
        "hostnames": hostnames,
    }


def _validate_and_apply_bulk(code: str, action: str) -> dict:
    current_time = datetime.utcnow()
    data = vm_confirmation_codes_dict.get(code)
    if not data:
        raise HTTPException(status_code=403, detail="Invalid confirmation code")

    if data.get("action") != action:
        raise HTTPException(
            status_code=403,
            detail=f"Confirmation code not for action '{action}'",
        )

    try:
        expires_at = datetime.fromisoformat(data["expires_at"])  # type: ignore[index]
    except Exception:
        expires_at = current_time
    if current_time > expires_at:
        pop_or_none(vm_confirmation_codes_dict, code)
        raise HTTPException(status_code=403, detail="Confirmation code expired")

    hostnames: list[str] = data.get("hostnames", [])  # type: ignore[assignment]
    for hn in hostnames:
        if action == "sync_all":
            _set_vm_control(hn, "sync")
        elif action == "reboot_all":
            _set_vm_control(hn, "reboot")
        elif action == "force_reboot_all":
            _set_vm_control(hn, "force_reboot")

    pop_or_none(vm_confirmation_codes_dict, code)
    return {"affected": len(hostnames), "hostnames": hostnames}


@vm_router.post("/vm/sync_all")
async def sync_all_vms(request: BulkControlRequest):
    action = "sync_all"
    if not request.confirmation_code:
        return ORJSONResponse(status_code=200, content=_generate_bulk_confirmation(action))
    result = _validate_and_apply_bulk(request.confirmation_code, action)
    return ORJSONResponse(
        status_code=200,
        content={
            "status": "scheduled",
            "action": action,
            "affected": result["affected"],
            "hostnames": result["hostnames"],
        },
    )


@vm_router.post("/vm/reboot_all")
async def reboot_all_vms(request: BulkControlRequest):
    action = "reboot_all"
    if not request.confirmation_code:
        return ORJSONResponse(status_code=200, content=_generate_bulk_confirmation(action))
    result = _validate_and_apply_bulk(request.confirmation_code, action)
    return ORJSONResponse(
        status_code=200,
        content={
            "status":
            "scheduled",
            "action": action,
            "affected": result["affected"],
            "hostnames": result["hostnames"],
        },
    )


@vm_router.post("/vm/force_reboot_all")
async def force_reboot_all_vms(request: BulkControlRequest):
    action = "force_reboot_all"
    if not request.confirmation_code:
        return ORJSONResponse(status_code=200, content=_generate_bulk_confirmation(action))
    result = _validate_and_apply_bulk(request.confirmation_code, action)
    return ORJSONResponse(
        status_code=200,
        content={
            "status": "scheduled",
            "action": action,
            "affected": result["affected"],
            "hostnames": result["hostnames"],
        },
    )
