"""Pydantic models for Render scaling API."""

from pydantic import BaseModel, Field


# Resource specification models
class ServiceSpec(BaseModel):
    """Specification for service resources."""

    num_instances: int = Field(ge=1, description="Number of service instances")
    plan: str = Field(description="Render service plan (e.g., 'pro_max', 'standard')")


class DatabaseSpec(BaseModel):
    """Specification for Postgres database resources."""

    plan: str = Field(description="Render database plan (e.g., 'pro_4gb', 'basic_1gb')")


class RedisSpec(BaseModel):
    """Specification for Redis (Key Value) resources."""

    plan: str = Field(description="Render Key Value plan (e.g., 'pro', 'starter')")


# Request models
class CreateDeploymentRequest(BaseModel):
    """Request to create a new deployment."""

    pr_url: str = Field(
        description="GitHub PR URL (e.g., https://github.com/owner/repo/pull/123)"
    )
    service: ServiceSpec
    database: DatabaseSpec
    redis: RedisSpec
    repo: str | None = Field(None, description="Git repository URL (optional override)")


# Response models
class ResourceInfo(BaseModel):
    """Information about created resources."""

    database_id: str
    redis_id: str
    service_id: str


class CreateDeploymentResponse(BaseModel):
    """Response after creating a deployment."""

    environment_id: str
    environment_name: str
    pr_number: int
    branch: str
    status: str
    resources: ResourceInfo


class DeleteDeploymentResponse(BaseModel):
    """Response after deleting a deployment."""

    environment_id: str
    status: str = "deleted"


class ResourceDetails(BaseModel):
    """Detailed information about a resource."""

    id: str
    plan: str | None = None
    connection_string: str | None = None


class DeploymentInfo(BaseModel):
    """Information about a deployment."""

    environment_id: str
    environment_name: str
    pr_number: int | None = None
    database: ResourceDetails | None = None
    redis: ResourceDetails | None = None
    service: ResourceDetails | None = None


class ScaleServiceRequest(BaseModel):
    """Request to scale a service."""

    num_instances: int = Field(ge=1, description="Number of service instances")


class ScaleServiceResponse(BaseModel):
    """Response after scaling a service."""

    service_id: str
    num_instances: int
    status: str = "updated"
