"""
VM Routes - Control plane for AWS Windows VM resources
Simple MVP implementation for VM lifecycle management
"""

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import ORJSONResponse
from pydantic import BaseModel

from multicut.servers.api_server.data_stores import vm_store

logger = logging.getLogger(__name__)
vm_router = APIRouter(prefix="/vm")

# Configuration for VM liveness and status reporting
vm_lease_ttl = 40  # seconds - for liveness detection
vm_status_report_interval = 60  # seconds - how often status reports expected


class VMCreateRequest(BaseModel):
    vm_id: str
    instance_type: str = "t3.medium"
    region: str = "us-west-1"


class VMStatusResponse(BaseModel):
    vm_id: str
    status: Literal["creating", "running", "stopped", "terminated"]
    instance_type: str
    region: str
    created_at: str
    sessions: list[str] = []


class VMStatusReportRequest(BaseModel):
    """Periodic status report with detailed metadata (like NodeStatus in k8s)"""

    metadata: dict | None = None


@vm_router.post("")
async def create_vm(request: VMCreateRequest):
    """Create a new Windows VM in AWS"""
    if request.vm_id in vm_store:
        raise HTTPException(
            status_code=400, detail=f"VM {request.vm_id} already exists"
        )

    vm_data = {
        "vm_id": request.vm_id,
        "status": "creating",
        "instance_type": request.instance_type,
        "region": request.region,
        "created_at": datetime.utcnow().isoformat(),
        "last_lease": None,  # lightweight heartbeat timestamp
        "last_status_report": None,  # full status report timestamp
        "sessions": [],
    }

    vm_store[request.vm_id] = vm_data
    logger.info(f"Created VM {request.vm_id}")

    return ORJSONResponse(status_code=201, content=vm_data)


@vm_router.get("/{vm_id}")
async def get_vm(vm_id: str):
    """Get VM status and details"""
    if vm_id not in vm_store:
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = vm_store[vm_id].copy()

    # Check if lease is stale (determines liveness)
    if vm_data.get("last_lease"):
        last_lease = datetime.fromisoformat(vm_data["last_lease"])
        is_alive = (datetime.utcnow() - last_lease).total_seconds() <= vm_lease_ttl
        vm_data["is_alive"] = is_alive
    else:
        vm_data["is_alive"] = False

    return ORJSONResponse(status_code=200, content=vm_data)


@vm_router.get("")
async def list_vms():
    """List all VMs with liveness info"""
    vms = []
    for vm_data in vm_store.values():
        vm = vm_data.copy()
        # Check if lease is stale (determines liveness)
        if vm.get("last_lease"):
            last_lease = datetime.fromisoformat(vm["last_lease"])
            is_alive = (datetime.utcnow() - last_lease).total_seconds() <= vm_lease_ttl
            vm["is_alive"] = is_alive
        else:
            vm["is_alive"] = False
        vms.append(vm)

    return ORJSONResponse(
        status_code=200,
        content={"total": len(vms), "vms": vms},
    )


@vm_router.post("/{vm_id}/start")
async def start_vm(vm_id: str):
    """Start a VM"""
    if vm_id not in vm_store:
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_store[vm_id]["status"] = "running"
    logger.info(f"Started VM {vm_id}")

    return ORJSONResponse(status_code=200, content=vm_store[vm_id])


@vm_router.post("/{vm_id}/stop")
async def stop_vm(vm_id: str):
    """Stop a VM"""
    if vm_id not in vm_store:
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_store[vm_id]["status"] = "stopped"
    logger.info(f"Stopped VM {vm_id}")

    return ORJSONResponse(status_code=200, content=vm_store[vm_id])


@vm_router.delete("/{vm_id}")
async def delete_vm(vm_id: str):
    """Terminate and delete a VM"""
    if vm_id not in vm_store:
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = vm_store[vm_id]
    if vm_data["sessions"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete VM {vm_id}: has {len(vm_data['sessions'])} active sessions",
        )

    del vm_store[vm_id]
    logger.info(f"Deleted VM {vm_id}")

    return ORJSONResponse(
        status_code=200,
        content={"message": f"VM {vm_id} deleted", "vm_id": vm_id},
    )
