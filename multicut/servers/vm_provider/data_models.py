"""
Data models for VM provider operations
"""

from typing import Dict, Optional

from pydantic import BaseModel


class InstanceInfo(BaseModel):
    """Pydantic model for EC2 instance information"""

    instance_id: str
    state: str
    instance_type: str
    ami_id: str
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    launch_time: str
    key_name: Optional[str] = None
    vm_id: Optional[str] = None
    tags: Dict[str, str] = {}


class InstanceListResponse(BaseModel):
    """Response model for listing instances"""

    total: int
    instances: list[InstanceInfo]
    region: str


class VMInstanceResponse(BaseModel):
    """Response model for VM creation"""

    instance_id: str
    vm_id: str
    state: str
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    launch_time: str
    ami_id: str
    instance_type: str
    region: str


class InstanceStatusResponse(BaseModel):
    """Response model for instance status"""

    instance_id: str
    state: str
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    launch_time: str
    ami_id: str
    instance_type: str
