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
# Dict to map VM hostname to session_id
vm_to_session_dict = Dict.from_name("longcut-vm-to-session", create_if_missing=True)
# Dict to map session_id to VM hostname
session_to_vm_dict = Dict.from_name("longcut-session-to-vm", create_if_missing=True)
session_dict = Dict.from_name("longcut-sessions", create_if_missing=True)
checkpoint_dict = Dict.from_name("longcut-checkpoints", create_if_missing=True)
# Dict to store VM traces (heartbeats, logs, errs combined)
vm_trace_dict = Dict.from_name("longcut-vm-traces", create_if_missing=True)
# Dicts to store most recent heartbeat/log/err per VM
vm_latest_heartbeat_dict = Dict.from_name("longcut-vm-latest-heartbeat", create_if_missing=True)
vm_latest_log_dict = Dict.from_name("longcut-vm-latest-log", create_if_missing=True)
vm_latest_err_dict = Dict.from_name("longcut-vm-latest-err", create_if_missing=True)
# Dict to store per-job traces
job_trace_dict = Dict.from_name("longcut-job-traces", create_if_missing=True)
# Dict to store one-shot VM control commands (sync / reboot / force_reboot)
vm_control_dict = Dict.from_name("longcut-vm-control", create_if_missing=True)
# Dict to store confirmation codes for bulk VM control actions
vm_confirmation_codes_dict = Dict.from_name(
    "longcut-vm-confirmation-codes", create_if_missing=True
)
logger.info("VM Modal Dicts initialized successfully")
is_using_modal = True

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


def add_to_vm_trace(hostname: str, entry_type: str, data: dict, received_timestamp: str) -> None:
    """
    Add an entry to the VM trace. Old entries are cleaned up lazily on read, not on write.
    
    Args:
        hostname: The VM hostname
        entry_type: Type of entry ('heartbeat', 'log', or 'err')
        data: The entry data
        received_timestamp: Timestamp when entry was received by proxy
    """
    # Get existing trace or create new one
    trace_key = hostname
    trace_data = vm_trace_dict.get(trace_key, {"hostname": hostname, "entries": []})
    
    # Create trace entry
    entry = {
        "type": entry_type,
        "received_at": received_timestamp,
        "data": data,
    }
    
    # Add to trace
    trace_data["entries"].append(entry)
    trace_data["last_updated"] = received_timestamp
    
    # Store updated trace (no filtering on write - that's done lazily on read)
    vm_trace_dict[trace_key] = trace_data
    
    logger.debug(f"Added {entry_type} to trace for {hostname}")

def derive_vm_status(hostname: str) -> Optional[dict]:
    """
    Derive VM status from latest heartbeat, logs, and session mappings.
    
    Returns None if no data exists for this VM.
    """
    # Get latest heartbeat
    heartbeat_entry = vm_latest_heartbeat_dict.get(hostname)
    if not heartbeat_entry:
        return None
    
    heartbeat = heartbeat_entry["data"]
    received_at = heartbeat_entry["received_at"]
    
    # Check if heartbeat is stale
    try:
        heartbeat_time = datetime.fromisoformat(received_at)
        age_seconds = (datetime.now() - heartbeat_time).total_seconds()
        is_stale = age_seconds > VM_HEARTBEAT_TTL
    except (ValueError, TypeError):
        is_stale = True
    
    # Get session mapping if exists
    session_id = vm_to_session_dict.get(hostname)
    
    # Find latest job log to get job details
    latest_log = vm_latest_log_dict.get(hostname)
    job_info = {}
    if latest_log and latest_log["data"].get("category") == "job":
        metadata = latest_log["data"].get("metadata", {})
        job_info = metadata.get("job", {})
    
    # Build status
    status = {
        "hostname": hostname,
        "state": "dead" if is_stale else heartbeat.get("state", "dead"),
        "is_stale": is_stale,
        "last_heartbeat": received_at,
        "heartbeat_age_seconds": age_seconds if not is_stale else None,
        "instance": heartbeat.get("instance", ""),
        "session_id": session_id or "",
        "current_job": {
            "job_id": job_info.get("job_id", ""),
            "task_id": job_info.get("task_id", ""),
            "be_id": job_info.get("be_id", ""),
            "is_session": job_info.get("is_session", False),
            "is_temp": job_info.get("is_temp", False),
        } if job_info else None,
        "metadata": heartbeat.get("metadata", {}),
    }
    
    return status


def initialize_job_trace(job_id: str, job_info: dict, hostname: str) -> None:
    """
    Initialize a job trace when a job starts.
    
    Args:
        job_id: The job ID
        job_info: Job metadata from the log
        hostname: VM hostname running the job
    """
    job_trace_dict[job_id] = {
        "job_id": job_id,
        "hostname": hostname,
        "be_id": job_info.get("be_id", ""),
        "task_id": job_info.get("task_id", ""),
        "is_session": job_info.get("is_session", False),
        "is_temp": job_info.get("is_temp", False),
        "started_at": datetime.now().isoformat(),
        "ended_at": None,
        "result": None,
        "entries": [],
    }
    logger.info(f"Initialized job trace for {job_id}")


def add_to_job_trace(job_id: str, entry_type: str, data: dict, timestamp: str) -> None:
    """
    Add an entry to a job trace.
    
    Args:
        job_id: The job ID
        entry_type: Type of entry ('log', 'err', 'heartbeat')
        data: The entry data
        timestamp: Timestamp when entry was received
    """
    job_trace = job_trace_dict.get(job_id)
    if not job_trace:
        return
    
    entry = {
        "type": entry_type,
        "timestamp": timestamp,
        "data": data,
    }
    
    job_trace["entries"].append(entry)
    job_trace_dict[job_id] = job_trace


def get_gcs_prefix(job_info: dict) -> str:
    """
    Get the GCS prefix for a job following the same pattern as orch.py.
    
    Args:
        job_info: Job metadata dict with be_id, task_id, job_id, is_session, is_temp
        
    Returns:
        GCS prefix path (without /data mount prefix)
    """
    job_id = job_info.get("job_id", "")
    task_id = job_info.get("task_id", "")
    be_id = job_info.get("be_id", "")
    is_session = job_info.get("is_session", False)
    is_temp = job_info.get("is_temp", False)
    
    if is_temp:
        return f"temp/{task_id}/{job_id}/"
    elif is_session:
        return f"rl_env/{be_id}/{task_id}/{job_id}/"
    else:
        return f"benchmark_runs/{be_id}/{task_id}/{job_id}/"


def serialize_job_trace_to_gcs(job_id: str) -> None:
    """
    Serialize a job trace to GCS as run.json.
    
    Args:
        job_id: The job ID to serialize
    """
    job_trace = job_trace_dict.get(job_id)
    if not job_trace:
        logger.warning(f"No job trace found for {job_id}, skipping serialization")
        return
    
    try:
        # Get GCS prefix
        prefix = get_gcs_prefix(job_trace)
        
        # Construct full path with /data mount prefix
        gcs_path = Path("/data") / prefix / "run.json"
        
        # Ensure directory exists
        gcs_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write to GCS
        with open(gcs_path, "w") as f:
            json.dump(job_trace, f, indent=2)
        
        logger.info(f"Serialized job trace for {job_id} to {gcs_path}")
        
        # Clean up job trace from memory
        job_trace_dict.pop(job_id)
        
    except Exception as e:
        logger.error(f"Failed to serialize job trace for {job_id}: {e}")


@vm_router.get("/vm/{hostname}")
async def get_vm_status(hostname: str):
    """
    Retrieve VM status derived from latest heartbeat and logs.
    """
    try:
        status = derive_vm_status(hostname)
        
        if not status:
            raise HTTPException(
                status_code=404, detail=f"No data found for VM {hostname}"
            )

        return ORJSONResponse(status_code=200, content=status)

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
    """Receive heartbeat from VM and store it."""
    try:
        received_at = datetime.now().isoformat()
        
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
        
        # Add to trace and store as latest
        add_to_vm_trace(hostname, "heartbeat", heartbeat_data, received_at)
        vm_latest_heartbeat_dict[hostname] = {
            "data": heartbeat_data,
            "received_at": received_at,
        }

        # Check for pending one-shot control commands
        control = vm_control_dict.get(hostname, {})
        should_sync = bool(control.get("should_sync", False))
        should_reboot = bool(control.get("should_reboot", False))
        force_reboot = bool(control.get("force_reboot", False))

        # Clear one-shot commands after they're read so the VM acts once
        if should_sync or should_reboot or force_reboot:
            try:
                vm_control_dict.pop(hostname)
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


@vm_router.post("/vm/{hostname}/log")
async def post_vm_log(hostname: str, log_entry: VMLogRequest):
    """Receive log from VM and store it."""
    try:
        received_at = datetime.now().isoformat()
        
        logger.info(
            f"VM {hostname} log [{log_entry.category}]: {log_entry.message}"
        )

        # If this is a job log with session info, manage session mappings and job traces
        if log_entry.category == "job" and log_entry.metadata:
            job_info = log_entry.metadata.get("job", {})
            
            if job_info:
                job_id = job_info.get("job_id", "")
                is_session = job_info.get("is_session", False)
                is_starting = "started" in log_entry.message.lower()
                is_result = "result" in log_entry.message.lower()

                # Initialize job trace when job starts
                if is_starting and job_id:
                    initialize_job_trace(job_id, job_info, hostname)
                    logger.info(f"Job {job_id} started on VM {hostname}")

                # Handle session mapping lifecycle
                if is_session and job_id:
                    if is_starting:
                        # Session job starting - create mapping
                        update_vm_session_mappings(hostname, job_id)
                        logger.info(f"Session {job_id} started on VM {hostname}")
                    elif is_result:
                        # Session job finishing - clear mapping
                        old_session = vm_to_session_dict.get(hostname)
                        if old_session == job_id:
                            clear_vm_session_mappings(hostname)
                            logger.info(f"Session {job_id} completed on VM {hostname}")

                # Add log to job trace
                if job_id:
                    add_to_job_trace(job_id, "log", log_entry.metadata, received_at)

                # Serialize job trace when job ends
                if is_result and job_id:
                    # Update job trace with end time and result
                    job_trace = job_trace_dict.get(job_id)
                    if job_trace:
                        result_info = log_entry.metadata.get("result", {})
                        job_trace["ended_at"] = received_at
                        job_trace["result"] = result_info.get("result", "unknown")
                        job_trace_dict[job_id] = job_trace
                        
                    # Serialize to GCS
                    serialize_job_trace_to_gcs(job_id)
                    logger.info(f"Job {job_id} ended, trace serialized")

        # Store log data
        log_data = {
            "timestamp": log_entry.timestamp,
            "category": log_entry.category,
            "message": log_entry.message,
            "metadata": log_entry.metadata or {},
            "instance": log_entry.instance,
        }
        
        add_to_vm_trace(hostname, "log", log_data, received_at)
        vm_latest_log_dict[hostname] = {
            "data": log_data,
            "received_at": received_at,
        }
        

        return ORJSONResponse (
            status_code=200,
            content={"message": "Log received"},
        )

    except Exception as e:
        logger.error(f"Error processing log from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process log: {str(e)}"
        )


@vm_router.post("/vm/{hostname}/err")
async def post_vm_err(hostname: str, error_entry: VMLogRequest):
    """Receive error from VM and store it."""
    try:
        received_at = datetime.now().isoformat()
        
        logger.error(
            f"VM {hostname} error [{error_entry.category}]: {error_entry.message}"
        )

        # If this is a job error, add to job trace
        if error_entry.category == "job" and error_entry.metadata:
            job_info = error_entry.metadata.get("job", {})
            if job_info:
                job_id = job_info.get("job_id", "")
                if job_id:
                    add_to_job_trace(job_id, "err", error_entry.metadata, received_at)

        # Store error data
        err_data = {
            "timestamp": error_entry.timestamp,
            "category": error_entry.category,
            "message": error_entry.message,
            "metadata": error_entry.metadata or {},
            "instance": error_entry.instance,
        }
        
        add_to_vm_trace(hostname, "err", err_data, received_at)
        vm_latest_err_dict[hostname] = {
            "data": err_data,
            "received_at": received_at,
        }
        
        return ORJSONResponse(
            status_code=200,
            content={"message": "Error received"},
        )

    except Exception as e:
        logger.error(f"Error processing error from {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to process error: {str(e)}"
        )


@vm_router.get("/vm/{hostname}/heartbeat")
async def get_vm_heartbeat(hostname: str):
    """Get the most recent heartbeat from a VM."""
    try:
        heartbeat_entry = vm_latest_heartbeat_dict.get(hostname)
        
        if not heartbeat_entry:
            raise HTTPException(
                status_code=404, detail=f"No heartbeat found for VM {hostname}"
            )
        
        return ORJSONResponse(
            status_code=200,
            content={
                "hostname": hostname,
                "heartbeat": heartbeat_entry["data"],
                "received_at": heartbeat_entry["received_at"],
            },
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving heartbeat for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve heartbeat: {str(e)}"
        )


@vm_router.get("/vm/{hostname}/log")
async def get_vm_log(hostname: str):
    """Get the most recent log from a VM."""
    try:
        log_entry = vm_latest_log_dict.get(hostname)
        
        if not log_entry:
            raise HTTPException(
                status_code=404, detail=f"No log found for VM {hostname}"
            )
        
        return ORJSONResponse(
            status_code=200,
            content={
                "hostname": hostname,
                "log": log_entry["data"],
                "received_at": log_entry["received_at"],
            },
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving log for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve log: {str(e)}"
        )


@vm_router.get("/vm/{hostname}/err")
async def get_vm_err(hostname: str):
    """Get the most recent error from a VM."""
    try:
        err_entry = vm_latest_err_dict.get(hostname)
        
        if not err_entry:
            raise HTTPException(
                status_code=404, detail=f"No error found for VM {hostname}"
            )
        
        return ORJSONResponse(
            status_code=200,
            content={
                "hostname": hostname,
                "error": err_entry["data"],
                "received_at": err_entry["received_at"],
            },
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving error for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve error: {str(e)}"
        )


@vm_router.get("/vm/{hostname}/trace")
async def get_vm_trace(hostname: str):
    """Get the full trace (heartbeats, logs, errs) for a VM."""
    try:
        trace_data = vm_trace_dict.get(hostname)
        
        if not trace_data:
            raise HTTPException(
                status_code=404, detail=f"No trace found for VM {hostname}"
            )
        
        # Clean up old entries before returning
        now = datetime.now()
        cutoff_time = now.timestamp() - VM_TRACE_TTL
        
        filtered_entries = []
        for entry in trace_data.get("entries", []):
            try:
                entry_time = datetime.fromisoformat(entry["received_at"]).timestamp()
                if entry_time >= cutoff_time:
                    filtered_entries.append(entry)
            except (ValueError, TypeError):
                # Keep entries with invalid timestamps
                filtered_entries.append(entry)
        
        trace_data["entries"] = filtered_entries
        trace_data["entry_count"] = len(filtered_entries)
        
        return ORJSONResponse(
            status_code=200,
            content=trace_data,
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving trace for {hostname}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve trace: {str(e)}"
        )


@vm_router.get("/vm/session/{session_id}")
async def get_vm_by_session(session_id: str):
    """Get VM
    import orjson hostname associated with a session."""
    try:
        hostname = session_to_vm_dict.get(session_id)

        if not hostname:
            raise HTTPException(
                status_code=404, detail=f"No VM found for session {session_id}"
            )

        # Get derived VM status
        vm_status = derive_vm_status(hostname)

        return ORJSONResponse (
            status_code=200,
            content={
                "session_id": session_id,
                "hostname": hostname,
                "vm_status": vm_status,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving VM for session {session_id}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM for session: {str(e)}"
        )

@vm_router.get("/job/{job_id}/trace")
async def get_job_trace(job_id: str):
    """Get the trace for a specific job."""
    try:
        job_trace = job_trace_dict.get(job_id)
        
        if not job_trace:
            raise HTTPException(
                status_code=404, detail=f"No trace found for job {job_id}"
            )
        
        return ORJSONResponse(
            status_code=200,
            content=job_trace,
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving job trace for {job_id}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve job trace: {str(e)}"
        )


@vm_router.get("/job/traces/all")
async def get_all_job_traces():
    """Get all active job traces."""
    try:
        if is_using_modal:
            job_ids = list(job_trace_dict.keys())
        else:
            job_ids = list(job_trace_dict.keys())
        
        traces = []
        for job_id in job_ids:
            job_trace = job_trace_dict.get(job_id)
            if job_trace:
                traces.append({
                    "job_id": job_id,
                    "hostname": job_trace.get("hostname", ""),
                    "be_id": job_trace.get("be_id", ""),
                    "task_id": job_trace.get("task_id", ""),
                    "is_session": job_trace.get("is_session", False),
                    "started_at": job_trace.get("started_at", ""),
                    "ended_at": job_trace.get("ended_at"),
                    "result": job_trace.get("result"),
                    "entry_count": len(job_trace.get("entries", [])),
                })
        
        return ORJSONResponse(
            status_code=200,
            content={
                "total_jobs": len(traces),
                "jobs": traces,
            },
        )
    
    except Exception as e:
        logger.error(f"Error retrieving all job traces: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve job traces: {str(e)}"
        )


@vm_router.delete("/vm/stats/all")
async def delete_all_vm_stats():
    """Delete all VM data."""
    vm_to_session_dict.clear()
    session_to_vm_dict.clear()
    session_dict.clear()
    checkpoint_dict.clear()
    vm_trace_dict.clear()
    vm_latest_heartbeat_dict.clear()
    vm_latest_log_dict.clear()
    vm_latest_err_dict.clear()
    job_trace_dict.clear()
    return ORJSONResponse(status_code=200, content={"message": "All VM data deleted"})

@vm_router.get("/vm/stats/all")
async def get_all_vm_stats():
    """Get statistics about all VMs derived from latest data."""
    try:
        # Get all VM hostnames from latest heartbeat dict
        if is_using_modal:
            hostnames = list(vm_latest_heartbeat_dict.keys())
        else:
            hostnames = list(vm_latest_heartbeat_dict.keys())
        
        # Initialize counters
        state_counts = {"idle": 0, "running": 0, "draining": 0, "syncing": 0, "stopping": 0, "dead": 0}
        job_type_counts = {"session": 0, "benchmark": 0, "idle": 0}
        temp_counts = {"temp": 0, "permanent": 0}
        vm_details = []

        # Process each VM
        for hostname in hostnames:
            vm_status = derive_vm_status(hostname)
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

        return ORJSONResponse(
            status_code=200,
            content={
                "total_vms": len(hostnames),
                "active_sessions": safe_dict_len(vm_to_session_dict),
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
    vm_status = derive_vm_status(hostname)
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
        return list(vm_latest_heartbeat_dict.keys())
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
        vm_confirmation_codes_dict.pop(code)
        raise HTTPException(status_code=403, detail="Confirmation code expired")

    hostnames: list[str] = data.get("hostnames", [])  # type: ignore[assignment]
    for hn in hostnames:
        if action == "sync_all":
            _set_vm_control(hn, "sync")
        elif action == "reboot_all":
            _set_vm_control(hn, "reboot")
        elif action == "force_reboot_all":
            _set_vm_control(hn, "force_reboot")

    vm_confirmation_codes_dict.pop(code)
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
