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

# Simple cache for AWS status checks (instance_id -> (status, timestamp))
_aws_status_cache: TypeDict[str, Tuple[str, float]] = {}
AWS_CACHE_TTL = 30  # Cache AWS status for 30 seconds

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
    job_type: Literal["none", "run", "session"] = "none"
    benchmark_or_experiment_id: str = ""
    task_id: str = ""
    run_or_session_id: str = ""


class VMStatusResponse(BaseModel):
    hostname: str
    ec2_instance_id: str
    status: Literal["stopped", "idle", "running"]
    job_type: Literal["none", "run", "session"]
    benchmark_or_experiment_id: str
    task_id: str
    run_or_session_id: str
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


def sync_vm_status_with_aws(hostname: str, status_data: dict) -> Tuple[dict, bool]:
    """
    Check AWS for actual VM status and sync our records if needed.

    Args:
        hostname: The VM hostname
        status_data: Current status data from our records

    Returns:
        Tuple of (updated_status_data, was_updated)
    """
    if not ec2_client or not status_data.get("ec2_instance_id"):
        return status_data, False

    try:
        aws_status = get_ec2_instance_status(status_data["ec2_instance_id"])
        if not aws_status:
            return status_data, False

        # Create a copy to avoid modifying the original
        updated_data = dict(status_data)
        updated_data["aws_actual_status"] = aws_status

        # If AWS says stopped/terminated but our records don't, update them
        if (
            aws_status in ["stopped", "terminated"]
            and status_data.get("status") != "stopped"
        ):
            logger.warning(
                f"VM {hostname} is {aws_status} in AWS but our records show {status_data.get('status')} "
                f"- updating to stopped"
            )

            # Update our records to reflect AWS reality
            updated_data["status"] = "stopped"
            updated_data["job_type"] = "none"
            updated_data["last_updated"] = datetime.utcnow().isoformat()
            vm_status_dict[hostname] = updated_data

            # Clear any session mappings since VM is dead
            clear_vm_session_mappings(hostname)

            return updated_data, True

        elif aws_status == "running" and status_data.get("status") == "stopped":
            logger.info(
                f"VM {hostname} is running in AWS but our records show stopped (VM may have restarted)"
            )

        return updated_data, False

    except Exception as e:
        logger.error(f"Failed to check AWS status for {hostname}: {e}")
        status_data["aws_check_error"] = str(e)
        return status_data, False


def get_ec2_instance_status(instance_id: str, use_cache: bool = True) -> Optional[str]:
    """
    Get the actual status of an EC2 instance from AWS with caching.

    Args:
        instance_id: The EC2 instance ID to check
        use_cache: Whether to use cached results (default: True)

    Returns:
        'running', 'stopped', 'stopping', 'pending', 'terminated', or None if error
    """
    if not ec2_client:
        logger.warning("EC2 client not initialized, skipping AWS status check")
        return None

    # Check cache first
    if use_cache and instance_id in _aws_status_cache:
        cached_status, cache_time = _aws_status_cache[instance_id]
        if time.time() - cache_time < AWS_CACHE_TTL:
            logger.debug(f"Using cached AWS status for {instance_id}: {cached_status}")
            return cached_status

    try:
        response = ec2_client.describe_instances(InstanceIds=[instance_id])

        if response["Reservations"] and response["Reservations"][0]["Instances"]:
            instance = response["Reservations"][0]["Instances"][0]
            aws_state = instance["State"]["Name"]

            # Map AWS states to our simplified states
            if aws_state == "running":
                status = "running"
            elif aws_state in ["stopped", "stopping", "terminated"]:
                status = "stopped"
            elif aws_state in ["pending"]:
                status = "running"  # Treat as running since it's starting up
            else:
                status = aws_state

            # Cache the result
            _aws_status_cache[instance_id] = (status, time.time())
            return status

        return None

    except ClientError as e:
        if e.response["Error"]["Code"] == "InvalidInstanceID.NotFound":
            logger.error(f"Instance {instance_id} not found in AWS")
            status = "terminated"
            _aws_status_cache[instance_id] = (status, time.time())
            return status
        else:
            logger.error(f"Error checking EC2 instance {instance_id}: {e}")
            return None
    except Exception as e:
        logger.error(f"Unexpected error checking EC2 status for {instance_id}: {e}")
        return None


# this endpoint is called by the vm to update its status on a run
@vm_router.post("/vm/{hostname}")
async def post_vm_status(hostname: str, request: VMPostStatusRequest):
    """Update VM status and manage session mappings."""

    try:
        # Create status object with timestamp
        status_data = {
            "hostname": hostname,
            "ec2_instance_id": request.ec2_instance_id,
            "status": request.status,
            "job_type": request.job_type,
            "benchmark_or_experiment_id": request.benchmark_or_experiment_id,
            "task_id": request.task_id,
            "run_or_session_id": request.run_or_session_id,
            "last_updated": datetime.utcnow().isoformat(),
        }

        # Store VM status
        vm_status_dict[hostname] = status_data

        # Handle session mappings based on job type
        if request.job_type == "session" and request.run_or_session_id:
            # Update to new session mapping
            update_vm_session_mappings(hostname, request.run_or_session_id)

        elif request.job_type in ["none", "run"] or not request.run_or_session_id:
            # Clear session mappings when VM is no longer in a session
            clear_vm_session_mappings(hostname)

        logger.info(
            f"VM status updated: {hostname} -> {request.status} "
            f"({request.job_type}: {request.run_or_session_id or 'none'})"
        )

        return JSONResponse(
            status_code=200,
            content={
                "message": f"VM status posted successfully from hostname {hostname}",
                "hostname": hostname,
                "status": request.status,
                "job_type": request.job_type,
                "session_mapped": bool(vm_to_session_dict.get(hostname)),
            },
        )

    except Exception as e:
        logger.error(f"Error updating VM status for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to update VM status: {str(e)}"
        )


@vm_router.get("/vm/{hostname}")
async def get_vm_status(
    hostname: str,
    check_aws: bool = Query(default=True, description="Check actual AWS EC2 status"),
):
    """
    Retrieve VM status and session mapping information.
    If check_aws=true, also polls AWS for the actual EC2 instance status.
    If AWS says the VM is stopped/terminated, automatically updates our records.
    """

    try:
        # Get VM status from our records
        status_data = vm_status_dict.get(hostname)

        if not status_data:
            raise HTTPException(
                status_code=404, detail=f"No status found for VM {hostname}"
            )

        # Start with a copy of the current status
        response_data = dict(status_data)

        # Check and sync with AWS if requested
        if check_aws:
            updated_data, was_updated = sync_vm_status_with_aws(hostname, status_data)
            response_data = updated_data
            if was_updated:
                response_data["status_updated_from_aws"] = True

        return JSONResponse(status_code=200, content=response_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving VM status for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM status: {str(e)}"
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


@vm_router.get("/vm/aws-status/{instance_id}")
async def get_aws_instance_status_direct(instance_id: str):
    """
    Directly poll AWS for an EC2 instance status. Simple and straightforward.
    """
    if not ec2_client:
        raise HTTPException(status_code=503, detail="EC2 client not available")

    try:
        aws_status = get_ec2_instance_status(instance_id)

        if aws_status is None:
            raise HTTPException(
                status_code=404,
                detail=f"Could not retrieve status for instance {instance_id}",
            )

        return JSONResponse(
            status_code=200,
            content={
                "instance_id": instance_id,
                "aws_status": aws_status,
                "checked_at": datetime.utcnow().isoformat(),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error polling AWS for instance {instance_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to poll AWS: {str(e)}")


@vm_router.get("/vm/stats/all")
async def get_all_vm_stats():
    """Get statistics about all VMs (for monitoring/debugging)."""

    try:
        total_vms = safe_dict_len(vm_status_dict)
        active_sessions = safe_dict_len(vm_to_session_dict)

        # Initialize counters
        status_counts = {"stopped": 0, "idle": 0, "running": 0}
        job_type_counts = {"none": 0, "run": 0, "session": 0}
        vm_details = []

        # Helper function to process VM data
        def process_vm_data(hostname: str, vm_data: dict) -> None:
            """Process a single VM's data for statistics."""
            if not vm_data:
                return

            # Increment counters safely
            status = vm_data.get("status", "unknown")
            job_type = vm_data.get("job_type", "none")

            if status in status_counts:
                status_counts[status] += 1

            if job_type in job_type_counts:
                job_type_counts[job_type] += 1

            # Build VM detail record
            vm_details.append(
                {
                    "hostname": hostname,
                    "instance_id": vm_data.get("ec2_instance_id"),
                    "status": status,
                    "job_type": job_type,
                    "job_id": vm_data.get("run_or_session_id"),
                    "task_id": vm_data.get("task_id"),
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
                "job_type_breakdown": job_type_counts,
                "vms": vm_details,
                "is_using_modal": is_using_modal,
            },
        )

    except Exception as e:
        logger.error(f"Error retrieving VM statistics: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM statistics: {str(e)}"
        )
