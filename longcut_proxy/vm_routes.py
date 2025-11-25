import json
import orjson
import logging
import os
import time
from datetime import datetime, timedelta, timezone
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
vm_heartbeat_dict = Dict.from_name(
    "longcut-vm-latest-heartbeat", create_if_missing=True
)
# Dict to store one-shot VM control commands (sync / reboot / force_reboot)
vm_control_dict = Dict.from_name("longcut-vm-control", create_if_missing=True)
# Dict to store confirmation codes for bulk VM control actions
vm_confirmation_codes_dict = Dict.from_name(
    "longcut-vm-confirmation-codes", create_if_missing=True
)
logger.info("VM Modal Dicts initialized successfully")


@vm_router.get("/vm/{hostname}")
async def get_vm_status(hostname: str):
    """
    Retrieve VM status derived from latest heartbeat with TTL check.
    """
    heartbeat_data = await vm_heartbeat_dict.get.aio(hostname)

    if not heartbeat_data:
        raise HTTPException(
            status_code=404, detail=f"No heartbeat data found for VM {hostname}"
        )

    # Parse timestamp and check if stale
    current_time = datetime.now(timezone.utc)
    ttl_threshold = timedelta(seconds=VM_HEARTBEAT_TTL)

    try:
        timestamp_str = heartbeat_data["timestamp"]
        # Handle both ISO format with/without timezone
        if timestamp_str.endswith("Z"):
            timestamp_str = timestamp_str.replace("Z", "+00:00")
        heartbeat_time = datetime.fromisoformat(timestamp_str)
        # Ensure timezone-aware comparison
        if heartbeat_time.tzinfo is None:
            heartbeat_time = heartbeat_time.replace(tzinfo=timezone.utc)
        is_stale = (current_time - heartbeat_time) > ttl_threshold
    except (ValueError, KeyError):
        is_stale = True
        heartbeat_time = None

    # Derive state from heartbeat
    state = heartbeat_data.get("state", "dead")
    if is_stale:
        state = "dead"  # Override state if heartbeat is stale

    status = {
        "hostname": hostname,
        "state": state,
        "is_stale": is_stale,
        "last_heartbeat": heartbeat_data.get("timestamp"),
        "instance": heartbeat_data.get("instance"),
        "metadata": heartbeat_data.get("metadata", {}),
    }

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

        await vm_heartbeat_dict.put.aio(hostname, heartbeat_data)

        # Check for pending one-shot control commands
        # Use atomic pop to avoid race conditions - only one heartbeat gets the command
        control = await pop_or_none(vm_control_dict, hostname) or {}
        should_sync = bool(control.get("should_sync", False))
        should_reboot = bool(control.get("should_reboot", False))
        force_reboot = bool(control.get("force_reboot", False))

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
async def get_vm_heartbeat(hostname: str, running_count: int = 0):
    """Get the most recent hartbeat from a VM."""
    try:
        heartbeat_entry = await vm_heartbeat_dict.get.aio(hostname)

        logger.info(f"Heartbeat entry for {hostname}: {heartbeat_entry}")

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
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve heartbeat: {str(e)}"
        )


@vm_router.get("/vm/all/stats")
async def get_all_vm_stats():
    """Get statistics about all VMs derived from heartbeat data with TTL."""
    try:
        # Initialize counters
        state_counts = {
            "idle": 0,
            "running": 0,
            "draining": 0,
            "syncing": 0,
            "stopping": 0,
            "dead": 0,
        }
        vm_details = []
        current_time = datetime.now(timezone.utc)
        ttl_threshold = timedelta(seconds=VM_HEARTBEAT_TTL)

        # Process each VM - get both keys and values at once
        async for hostname, heartbeat_data in vm_heartbeat_dict.items.aio():
            if not heartbeat_data:
                continue

            # Parse timestamp and check if stale
            try:
                timestamp_str = heartbeat_data["timestamp"]
                # Handle both ISO format with/without timezone
                if timestamp_str.endswith("Z"):
                    timestamp_str = timestamp_str.replace("Z", "+00:00")
                heartbeat_time = datetime.fromisoformat(timestamp_str)
                # Ensure timezone-aware comparison
                if heartbeat_time.tzinfo is None:
                    heartbeat_time = heartbeat_time.replace(tzinfo=timezone.utc)
                is_stale = (current_time - heartbeat_time) > ttl_threshold
            except (ValueError, KeyError):
                is_stale = True
                heartbeat_time = None

            # Derive state from heartbeat
            state = heartbeat_data.get("state", "dead")
            if is_stale:
                state = "dead"  # Override state if heartbeat is stale

            # Count states
            if state in state_counts:
                state_counts[state] += 1

            # Extract metadata
            metadata = heartbeat_data.get("metadata", {})

            # Build VM detail
            vm_details.append(
                {
                    "hostname": hostname,
                    "state": state,
                    "is_stale": is_stale,
                    "last_heartbeat": heartbeat_data.get("timestamp"),
                    "instance": heartbeat_data.get("instance"),
                    "metadata": metadata,
                }
            )

        # Sort by last heartbeat (most recent first)
        vm_details.sort(key=lambda x: x.get("last_heartbeat", ""), reverse=True)

        # Calculate totals
        total = len(vm_details)
        active = (
            state_counts["idle"] + state_counts["running"] + state_counts["draining"]
        )
        stale = sum(1 for vm in vm_details if vm["is_stale"])

        return ORJSONResponse(
            status_code=200,
            content={
                "total_vms": total,
                "active_vms": active,
                "stale_vms": stale,
                "state_breakdown": state_counts,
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


async def _set_vm_control(hostname: str, action: str) -> None:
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
    await vm_control_dict.put.aio(
        hostname, {**payload, "issued_at": datetime.now().isoformat()}
    )


@vm_router.get("/vm/{hostname}/link")
async def get_vm_link(hostname: str):
    """Get the AWS console link for a VM."""
    heartbeat_data = await vm_heartbeat_dict.get.aio(hostname)
    if not heartbeat_data:
        raise HTTPException(status_code=404, detail=f"VM {hostname} not found")
    instance_id = heartbeat_data.get("instance")

    return ORJSONResponse(
        status_code=200,
        content={
            "link": f"https://us-west-1.console.aws.amazon.com/systems-manager/fleet-manager/remote-desktop?nodeIds={instance_id}&region=us-west-1&authType=USER_CREDENTIALS"
        },
    )


@vm_router.post("/vm/{hostname}/sync")
async def sync_vm(hostname: str):
    await _set_vm_control(hostname, "sync")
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
    await _set_vm_control(hostname, "reboot")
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
    await _set_vm_control(hostname, "force_reboot")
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


async def _list_all_known_vms() -> list[str]:
    try:
        return [hostname async for hostname in vm_heartbeat_dict.keys.aio()]
    except Exception:
        return []


async def _generate_bulk_confirmation(action: str) -> dict:
    current_time = datetime.utcnow()
    hostnames = await _list_all_known_vms()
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
    await vm_confirmation_codes_dict.put.aio(
        code,
        {
            "created_at": current_time.isoformat(),
            "expires_at": expires_at.isoformat(),
            "action": action,
            "hostnames": hostnames,
        },
    )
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


async def _validate_and_apply_bulk(code: str, action: str) -> dict:
    current_time = datetime.utcnow()
    data = await vm_confirmation_codes_dict.get.aio(code)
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
        await pop_or_none(vm_confirmation_codes_dict, code)
        raise HTTPException(status_code=403, detail="Confirmation code expired")

    hostnames: list[str] = data.get("hostnames", [])  # type: ignore[assignment]
    for hn in hostnames:
        if action == "sync_all":
            await _set_vm_control(hn, "sync")
        elif action == "reboot_all":
            await _set_vm_control(hn, "reboot")
        elif action == "force_reboot_all":
            await _set_vm_control(hn, "force_reboot")

    await pop_or_none(vm_confirmation_codes_dict, code)
    return {"affected": len(hostnames), "hostnames": hostnames}


@vm_router.post("/vm/sync_all")
async def sync_all_vms(request: BulkControlRequest):
    action = "sync_all"
    if not request.confirmation_code:
        return ORJSONResponse(
            status_code=200, content=await _generate_bulk_confirmation(action)
        )
    result = await _validate_and_apply_bulk(request.confirmation_code, action)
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
        return ORJSONResponse(
            status_code=200, content=await _generate_bulk_confirmation(action)
        )
    result = await _validate_and_apply_bulk(request.confirmation_code, action)
    return ORJSONResponse(
        status_code=200,
        content={
            "status": "scheduled",
            "action": action,
            "affected": result["affected"],
            "hostnames": result["hostnames"],
        },
    )


@vm_router.post("/vm/force_reboot_all")
async def force_reboot_all_vms(request: BulkControlRequest):
    action = "force_reboot_all"
    if not request.confirmation_code:
        return ORJSONResponse(
            status_code=200, content=await _generate_bulk_confirmation(action)
        )
    result = await _validate_and_apply_bulk(request.confirmation_code, action)
    return ORJSONResponse(
        status_code=200,
        content={
            "status": "scheduled",
            "action": action,
            "affected": result["affected"],
            "hostnames": result["hostnames"],
        },
    )
