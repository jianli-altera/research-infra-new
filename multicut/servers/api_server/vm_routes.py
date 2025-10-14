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
from multicut.servers.vm_provider.aws_provider.aws_vm_provider import (
    AWSVMProvider,
    get_aws_vm_provider,
)
from multicut.servers.vm_provider.data_models import InstanceListResponse

logger = logging.getLogger(__name__)
vm_router = APIRouter(prefix="/vm")

# Configuration for VM liveness and status reporting
vm_lease_ttl = 40  # seconds - for liveness detection
vm_status_report_interval = 60  # seconds - how often status reports expected


class VMCreateRequest(BaseModel):
    vm_id: str
    instance_type: str = "t3.large"
    region: str = "us-west-1"
    security_group_ids: list[str] | None = None
    subnet_id: str | None = None
    key_name: str | None = None
    tags: dict[str, str] | None = None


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
    if await vm_store.contains.aio(request.vm_id):
        raise HTTPException(
            status_code=400, detail=f"VM {request.vm_id} already exists"
        )

    # Get the global AWS provider
    try:
        aws_provider: AWSVMProvider = get_aws_vm_provider()
        vm_data = aws_provider.create_windows_vm(
            vm_id=request.vm_id,
            instance_type=request.instance_type,
            region=request.region,
        )
        return ORJSONResponse(status_code=201, content=vm_data)
    except Exception as e:
        logger.error(f"Failed to get AWS provider: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"AWS provider not available: {str(e)}"
        )


@vm_router.get("/providers/{provider_id}/instances")
async def list_aws_instances(provider_id: str = "aws", key_name: str | None = None):
    """List AWS EC2 instances managed by this system"""
    if provider_id != "aws":
        raise HTTPException(
            status_code=400, detail=f"Provider {provider_id} not supported"
        )
    try:
        # Get the global AWS provider
        aws_provider = get_aws_vm_provider()

        # List instances with optional filters
        instances_info: InstanceListResponse = aws_provider.list_instances(
            key_name_filter=key_name
        )

        logger.info(f"Listed {instances_info.total} AWS instances")
        return ORJSONResponse(status_code=200, content=instances_info.model_dump())

    except Exception as e:
        logger.error(f"Failed to list AWS instances: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to list AWS instances: {str(e)}"
        )


@vm_router.get("/{vm_id}")
async def get_vm(vm_id: str):
    """Get VM status and details"""
    if not await vm_store.contains.aio(vm_id):
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = (await vm_store.get.aio(vm_id)).copy()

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
    async for vm_data in vm_store.values.aio():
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
    if not await vm_store.contains.aio(vm_id):
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = await vm_store.get.aio(vm_id)
    aws_instance_id = vm_data.get("aws_instance_id")

    if not aws_instance_id:
        raise HTTPException(
            status_code=400, detail=f"VM {vm_id} has no AWS instance ID"
        )

    try:
        # Get the global AWS provider
        aws_provider = get_aws_vm_provider()

        # Start the AWS instance
        success = aws_provider.start_instance(aws_instance_id)

        if success:
            vm_data["status"] = "running"
            await vm_store.put.aio(vm_id, vm_data)
            logger.info(f"Started VM {vm_id} (AWS instance {aws_instance_id})")
            return ORJSONResponse(status_code=200, content=vm_data)
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to start AWS instance {aws_instance_id}",
            )

    except Exception as e:
        logger.error(f"Failed to start VM {vm_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start VM: {str(e)}")


@vm_router.post("/{vm_id}/stop")
async def stop_vm(vm_id: str):
    """Stop a VM"""
    if not await vm_store.contains.aio(vm_id):
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = await vm_store.get.aio(vm_id)
    aws_instance_id = vm_data.get("aws_instance_id")

    if not aws_instance_id:
        raise HTTPException(
            status_code=400, detail=f"VM {vm_id} has no AWS instance ID"
        )

    try:
        # Get the global AWS provider
        aws_provider = get_aws_vm_provider()

        # Stop the AWS instance
        success = aws_provider.stop_instance(aws_instance_id)

        if success:
            vm_data["status"] = "stopped"
            await vm_store.put.aio(vm_id, vm_data)
            logger.info(f"Stopped VM {vm_id} (AWS instance {aws_instance_id})")
            return ORJSONResponse(status_code=200, content=vm_data)
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to stop AWS instance {aws_instance_id}",
            )

    except Exception as e:
        logger.error(f"Failed to stop VM {vm_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to stop VM: {str(e)}")


@vm_router.delete("/{vm_id}")
async def delete_vm(vm_id: str):
    """Terminate and delete a VM"""
    if not await vm_store.contains.aio(vm_id):
        raise HTTPException(status_code=404, detail=f"VM {vm_id} not found")

    vm_data = await vm_store.get.aio(vm_id)
    if vm_data["sessions"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete VM {vm_id}: has {len(vm_data['sessions'])} active sessions",
        )

    aws_instance_id = vm_data.get("aws_instance_id")

    if aws_instance_id:
        try:
            # Get the global AWS provider
            aws_provider = get_aws_vm_provider()

            # Terminate the AWS instance
            success = aws_provider.terminate_instance(aws_instance_id)

            if success:
                logger.info(f"Terminated AWS instance {aws_instance_id} for VM {vm_id}")
            else:
                logger.warning(
                    f"Failed to terminate AWS instance {aws_instance_id} for VM {vm_id}"
                )

        except Exception as e:
            logger.error(
                f"Failed to terminate AWS instance {aws_instance_id} for VM {vm_id}: {str(e)}"
            )
            # Continue with local cleanup even if AWS termination fails

    await vm_store.delete.aio(vm_id)
    logger.info(f"Deleted VM {vm_id}")

    return ORJSONResponse(
        status_code=200,
        content={"message": f"VM {vm_id} deleted", "vm_id": vm_id},
    )
