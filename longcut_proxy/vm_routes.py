import logging
import os
import time
from datetime import datetime
from typing import Dict as TypeDict
from typing import Literal, Optional, Tuple

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from modal import Dict
from pydantic import BaseModel

vm_router = APIRouter()
logger = logging.getLogger(__name__)

# VM heartbeat TTL (2 minutes in seconds)
VM_HEARTBEAT_TTL = 120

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
    status: Literal["stopped", "idle", "running"]
    be_id: str = ""
    task_id: str = ""
    job_id: str = ""
    is_session: bool = False
    is_temp: bool = False


class VMStatusResponse(BaseModel):
    hostname: str
    ec2_instance_id: str
    status: Literal["stopped", "idle", "running"]
    be_id: str
    task_id: str
    job_id: str
    is_session: bool
    is_temp: bool
    last_updated: str


# Initialize Modal Dicts for VM state management
try:
    # Dict to store VM status by hostname
    vm_status_dict = Dict.from_name("longcut-vm-status", create_if_missing=True)
    # Dict to map VM hostname to session_id
    vm_to_session_dict = Dict.from_name("longcut-vm-to-session", create_if_missing=True)
    # Dict to map session_id to VM hostname
    session_to_vm_dict = Dict.from_name("longcut-session-to-vm", create_if_missing=True)
    session_dict = Dict.from_name("longcut-sessions", create_if_missing=True)
    checkpoint_dict = Dict.from_name("longcut-checkpoints", create_if_missing=True)
    logger.info("VM Modal Dicts initialized successfully")
    is_using_modal = True
except Exception as e:
    logger.error(f"Failed to initialize VM Modal Dicts: {e}")
    # Fallback for local development
    vm_status_dict = {}
    vm_to_session_dict = {}
    session_to_vm_dict = {}
    session_dict = {}
    checkpoint_dict = {}
    is_using_modal = False
    logger.warning(
        "Using in-memory dicts as fallback for VM state - multi-container support disabled"
    )


def safe_dict_pop(dict_obj, key: str, default=None):
    """Safely remove key from dict, handling both Modal Dict and regular dict."""
    if is_using_modal:
        # Modal Dict pop() doesn't accept default parameter
        return dict_obj.pop(key) if key in dict_obj else default
    else:
        # Regular dict with default
        return dict_obj.pop(key, default)


def safe_dict_len(dict_obj) -> int:
    """Safely get length of dict, handling both Modal Dict and regular dict."""
    if is_using_modal:
        return dict_obj.len()
    else:
        return len(dict_obj)


def check_and_update_stale_vm(hostname: str, status_data: dict) -> dict:
    """
    Check if VM status is stale (older than TTL) and update to dead if so.
    
    Args:
        hostname: The VM hostname
        status_data: The current VM status dict
    
    Returns:
        Updated status_data (marked as dead if stale)
    """
    if not status_data or "last_updated" not in status_data:
        return status_data
    
    try:
        last_updated = datetime.fromisoformat(status_data["last_updated"])
        now = datetime.now()
        age_seconds = (now - last_updated).total_seconds()
        
        if age_seconds > VM_HEARTBEAT_TTL:
            logger.warning(
                f"VM {hostname} status is stale ({age_seconds:.0f}s old, TTL={VM_HEARTBEAT_TTL}s). "
                f"Marking as dead."
            )
            
            # Clear session mappings if this VM had a session
            if status_data.get("is_session") and status_data.get("job_id"):
                session_id = status_data.get("job_id")
                old_session = vm_to_session_dict.get(hostname)
                if old_session == session_id:
                    clear_vm_session_mappings(hostname)
                    logger.info(f"Cleared stale session mappings for VM {hostname}")
            
            # Update status to dead
            status_data.update({
                "status": "stopped",
                "state": "dead",
                "be_id": "",
                "task_id": "",
                "job_id": "",
                "is_session": False,
                "is_temp": False,
            })
            
            # Persist the dead status
            vm_status_dict[hostname] = status_data
            
    except (ValueError, TypeError) as e:
        logger.error(f"Error parsing timestamp for VM {hostname}: {e}")
    
    return status_data


def clear_session_and_checkpoint_data(session_id: str) -> None:
    """
    Clear session and associated checkpoint data.

    Args:
        session_id: The session ID to clear data for
    """
    if not session_id:
        return

    # Get session data before removing it
    session_data = session_dict.get(session_id) if session_id in session_dict else None

    # Clear session from dict
    if session_id in session_dict:
        session_dict.pop(session_id)
        logger.info(f"Cleared session data for {session_id}")

    # Clear associated checkpoint if it exists
    if session_data and "initial_checkpoint_id" in session_data:
        checkpoint_id = session_data["initial_checkpoint_id"]
        if checkpoint_id and checkpoint_id in checkpoint_dict:
            checkpoint_dict.pop(checkpoint_id)
            logger.info(f"Cleared checkpoint {checkpoint_id} for session {session_id}")


def clear_vm_session_mappings(hostname: str) -> Optional[str]:
    """
    Clear all session mappings for a VM.

    Args:
        hostname: The VM hostname to clear mappings for

    Returns:
        The session_id that was cleared, or None if no mapping existed
    """
    old_session = safe_dict_pop(vm_to_session_dict, hostname)
    if old_session:
        safe_dict_pop(session_to_vm_dict, old_session)
        logger.info(
            f"Cleared session mappings for VM {hostname} (was in session {old_session})"
        )

        # Clean up session and checkpoint data
        clear_session_and_checkpoint_data(old_session)

    return old_session


def update_vm_session_mappings(hostname: str, session_id: str) -> None:
    """
    Update bidirectional VM-session mappings, clearing any old mappings first.

    Args:
        hostname: The VM hostname
        session_id: The new session ID to map
    """
    if not session_id:
        return

    # Clear any previous session mapping for this VM
    old_session = vm_to_session_dict.get(hostname)
    if old_session and old_session != session_id:
        # Remove old mapping from session_to_vm
        safe_dict_pop(session_to_vm_dict, old_session)
        logger.info(
            f"Cleared old session mapping: VM {hostname} was in session {old_session}"
        )

    # Set new bidirectional mappings
    vm_to_session_dict[hostname] = session_id
    session_to_vm_dict[session_id] = hostname
    logger.info(f"VM {hostname} mapped to session {session_id}")

@vm_router.get("/vm/{hostname}")
async def get_vm_status(
    hostname: str,
):
    """
    Retrieve VM status and session mapping information.
    """

    try:
        # Get VM status from our records
        status_data = vm_status_dict.get(hostname)

        if not status_data:
            raise HTTPException(
                status_code=404, detail=f"No status found for VM {hostname}"
            )

        # Check if status is stale and update if necessary
        status_data = check_and_update_stale_vm(hostname, status_data)

        # Start with a copy of the current status
        response_data = dict(status_data)

        return JSONResponse(status_code=200, content=response_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving VM status for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM status: {str(e)}"
        )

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
    """Receive heartbeat from VM and update its status."""
    try:
        logger.info(
            f"VM {hostname} heartbeat: state={heartbeat.state}, instance={heartbeat.instance}"
        )

        # Map zweihander state to our status enum
        status_map = {
            "idle": "idle",
            "running": "running",
            "draining": "running",  # Still working
            "syncing": "running",   # Still working
            "stopping": "idle",     # Transitioning to idle
            "dead": "stopped",
        }
        status = status_map.get(heartbeat.state, "idle")

        # Get current VM status or create new one
        current_status = vm_status_dict.get(hostname, {})
        old_status = current_status.get("status", "idle")
        was_running_job = current_status.get("job_id", "") != ""

        # Extract job info from current status
        job_id = current_status.get("job_id", "")
        task_id = current_status.get("task_id", "")
        be_id = current_status.get("be_id", "")
        is_session = current_status.get("is_session", False)
        is_temp = current_status.get("is_temp", False)

        # Determine if we're actively running jobs based on metadata
        running_count = (heartbeat.metadata or {}).get("running_count", 0)
        
        # If no running jobs and state is idle, clean up job info
        if running_count == 0 and heartbeat.state == "idle" and was_running_job:
            # Clean up session mappings if this was a session job
            if is_session and job_id:
                old_session = vm_to_session_dict.get(hostname)
                if old_session == job_id:
                    clear_vm_session_mappings(hostname)
                    logger.info(
                        f"Cleaned up session mappings for {job_id} on idle VM {hostname}"
                    )
            
            # Clear job info when transitioning to idle with no jobs
            job_id = ""
            task_id = ""
            be_id = ""
            is_session = False
            is_temp = False

        # Update VM status
        updated_status = {
            "hostname": hostname,
            "ec2_instance_id": current_status.get("ec2_instance_id", ""),
            "status": status,
            "be_id": be_id,
            "task_id": task_id,
            "job_id": job_id,
            "is_session": is_session,
            "is_temp": is_temp,
            "last_updated": heartbeat.timestamp,
            "instance": heartbeat.instance,
            "state": heartbeat.state,
            "metadata": heartbeat.metadata or {},
        }

        vm_status_dict[hostname] = updated_status

        return JSONResponse(
            status_code=200,
            content={"message": "Heartbeat received", "status": updated_status},
        )

    except Exception as e:
        logger.error(f"Error processing heartbeat from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process heartbeat: {str(e)}"
        )


@vm_router.post("/vm/{hostname}/log")
async def post_vm_log(hostname: str, log_entry: VMLogRequest):
    """Receive log from VM and process job information."""
    try:
        logger.info(
            f"VM {hostname} log [{log_entry.category}]: {log_entry.message}"
        )

        # If this is a job log, extract and update job information
        if log_entry.category == "job" and log_entry.metadata:
            job_info = log_entry.metadata.get("job", {})
            
            if job_info:
                # Extract job details
                job_id = job_info.get("job_id", "")
                task_id = job_info.get("task_id", "")
                be_id = job_info.get("be_id", "")
                is_session = job_info.get("is_session", False)

                # Get current status
                current_status = vm_status_dict.get(hostname, {})

                # Determine if job is starting or finishing
                is_starting = "started" in log_entry.message.lower()
                is_result = "result" in log_entry.message.lower()

                # Extract is_temp from job_info
                is_temp = job_info.get("is_temp", False)

                # Handle job lifecycle for reverse indices
                if is_result:
                    # Job is finishing - clean up indices
                    if is_session and job_id:
                        # Clear session mappings for completed session
                        old_session = vm_to_session_dict.get(hostname)
                        if old_session == job_id:
                            clear_vm_session_mappings(hostname)
                            logger.info(
                                f"Cleared session mappings for completed session {job_id} on VM {hostname}"
                            )
                    
                    # Update VM status to idle with no active job
                    updated_status = {
                        "hostname": hostname,
                        "ec2_instance_id": current_status.get("ec2_instance_id", ""),
                        "status": "idle",
                        "be_id": "",
                        "task_id": "",
                        "job_id": "",
                        "is_session": False,
                        "is_temp": False,
                        "last_updated": log_entry.timestamp,
                        "instance": log_entry.instance,
                    }
                else:
                    # Job is starting or running - update with job info
                    updated_status = {
                        "hostname": hostname,
                        "ec2_instance_id": current_status.get("ec2_instance_id", ""),
                        "status": "running",
                        "be_id": be_id,
                        "task_id": task_id,
                        "job_id": job_id,
                        "is_session": is_session,
                        "is_temp": is_temp,
                        "last_updated": log_entry.timestamp,
                        "instance": log_entry.instance,
                    }
                    
                    # Update session mappings if this is a session job starting
                    if is_session and job_id and is_starting:
                        update_vm_session_mappings(hostname, job_id)
                        logger.info(
                            f"Updated session mappings: VM {hostname} -> session {job_id}"
                        )

                vm_status_dict[hostname] = updated_status

                logger.info(
                    f"Updated VM {hostname} status from job log: "
                    f"job_id={job_id}, task_id={task_id}, be_id={be_id}, "
                    f"is_session={is_session}, is_temp={is_temp}, "
                    f"is_starting={is_starting}, is_result={is_result}"
                )

        return JSONResponse(
            status_code=200,
            content={"message": "Log received", "category": log_entry.category},
        )

    except Exception as e:
        logger.error(f"Error processing log from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process log: {str(e)}"
        )


@vm_router.post("/vm/{hostname}/err")
async def post_vm_err(hostname: str, error_entry: VMLogRequest):
    """Receive error from VM and log it."""
    try:
        logger.error(
            f"VM {hostname} error [{error_entry.category}]: {error_entry.message}"
        )

        # Optionally update VM status to indicate error state
        current_status = vm_status_dict.get(hostname, {})
        if current_status:
            current_status["last_error"] = {
                "timestamp": error_entry.timestamp,
                "category": error_entry.category,
                "message": error_entry.message,
                "metadata": error_entry.metadata,
            }
            vm_status_dict[hostname] = current_status

        return JSONResponse(
            status_code=200,
            content={"message": "Error received", "category": error_entry.category},
        )

    except Exception as e:
        logger.error(f"Error processing error from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process error: {str(e)}"
        )


@vm_router.get("/vm/session/{session_id}")
async def get_vm_by_session(session_id: str):
    """Get VM hostname associated with a session."""

    try:
        hostname = session_to_vm_dict.get(session_id)

        if not hostname:
            raise HTTPException(
                status_code=404, detail=f"No VM found for session {session_id}"
            )

        # Also get the VM's full status
        status_data = vm_status_dict.get(hostname)
        
        # Check if status is stale and update if necessary
        if status_data:
            status_data = check_and_update_stale_vm(hostname, status_data)

        return JSONResponse(
            status_code=200,
            content={
                "session_id": session_id,
                "hostname": hostname,
                "vm_status": status_data,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving VM for session {session_id}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM for session: {str(e)}"
        )

@vm_router.delete("/vm/stats/all")
async def delete_all_vm_stats():
    """Delete all VM stats."""
    vm_status_dict.clear()
    vm_to_session_dict.clear()
    session_to_vm_dict.clear()
    session_dict.clear()
    checkpoint_dict.clear()
    return JSONResponse(status_code=200, content={"message": "All VM stats deleted"})

@vm_router.get("/vm/stats/all")
async def get_all_vm_stats():
    """Get statistics about all VMs (for monitoring/debugging)."""

    try:
        total_vms = safe_dict_len(vm_status_dict)
        active_sessions = safe_dict_len(vm_to_session_dict)

        # Initialize counters
        status_counts = {"stopped": 0, "idle": 0, "running": 0}
        session_counts = {"session": 0, "benchmark": 0, "idle": 0}
        temp_counts = {"temp": 0, "permanent": 0}
        vm_details = []

        # Helper function to process VM data
        def process_vm_data(hostname: str, vm_data: dict) -> None:
            """Process a single VM's data for statistics."""
            if not vm_data:
                return

            # Check if VM status is stale and update if necessary
            vm_data = check_and_update_stale_vm(hostname, vm_data)

            # Increment counters safely
            status = vm_data.get("status", "unknown")
            is_session = vm_data.get("is_session", False)
            is_temp = vm_data.get("is_temp", False)
            has_job = vm_data.get("job_id", "") != ""

            if status in status_counts:
                status_counts[status] += 1

            # Count job types
            if not has_job:
                session_counts["idle"] += 1
            elif is_session:
                session_counts["session"] += 1
            else:
                session_counts["benchmark"] += 1

            # Count temp vs permanent
            if has_job:
                if is_temp:
                    temp_counts["temp"] += 1
                else:
                    temp_counts["permanent"] += 1

            # Build VM detail record
            vm_details.append(
                {
                    "hostname": hostname,
                    "instance_id": vm_data.get("ec2_instance_id"),
                    "status": status,
                    "job_id": vm_data.get("job_id"),
                    "task_id": vm_data.get("task_id"),
                    "be_id": vm_data.get("be_id"),
                    "is_session": is_session,
                    "is_temp": is_temp,
                    "last_activity": vm_data.get("last_updated"),
                }
            )

        # Process all VMs based on dict type
        if is_using_modal:
            # Modal Dict requires fetching keys first
            hostnames = list(vm_status_dict.keys())
            for hostname in hostnames:
                vm_data = vm_status_dict.get(hostname)
                process_vm_data(hostname, vm_data)
        else:
            # Regular dict can iterate directly
            for hostname, vm_data in vm_status_dict.items():
                process_vm_data(hostname, vm_data)

        # Sort VM details by last activity for easier monitoring
        vm_details.sort(key=lambda x: x.get("last_activity", ""), reverse=True)

        return JSONResponse(
            status_code=200,
            content={
                "total_vms": total_vms,
                "active_sessions": active_sessions,
                "status_breakdown": status_counts,
                "job_type_breakdown": session_counts,
                "temp_breakdown": temp_counts,
                "vms": vm_details,
                "is_using_modal": is_using_modal,
            },
        )

    except Exception as e:
        logger.error(f"Error retrieving VM statistics: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM statistics: {str(e)}"
        )
