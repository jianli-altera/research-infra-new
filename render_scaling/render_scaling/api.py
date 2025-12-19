"""FastAPI application for Render scaling API."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from render_scaling.deployment_manager import DeploymentManager
from render_scaling.models import (
    CreateDeploymentRequest,
    CreateDeploymentResponse,
    DeleteDeploymentResponse,
    DeploymentInfo,
    ScaleServiceRequest,
    ScaleServiceResponse,
)
from render_scaling.render_client import RenderAPIError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    logger.info("Starting Render Scaling API")
    yield
    logger.info("Shutting down Render Scaling API")


# Initialize FastAPI app
app = FastAPI(
    title="Render Scaling API",
    description="Dynamic scaling system for Render benchmark environments",
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize deployment manager
deployment_manager = DeploymentManager()


@app.post("/deployments/create", response_model=CreateDeploymentResponse)
async def create_deployment(request: CreateDeploymentRequest):
    """
    Create a new deployment with environment, database, redis, and service.

    This will:
    1. Create a Render environment
    2. Create a Postgres database and Redis instance in parallel
    3. Fetch connection strings for both
    4. Create a web service with all environment variables

    If any step fails, the environment and all resources will be automatically cleaned up.
    """
    try:
        logger.info(f"Creating deployment for PR: {request.pr_url}")
        result = await deployment_manager.create_deployment(request)
        logger.info(f"Deployment created: {result.environment_id}")
        return result
    except RenderAPIError as e:
        logger.error(f"Render API error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.delete("/deployments/{environment_id}", response_model=DeleteDeploymentResponse)
async def delete_deployment(environment_id: str):
    """
    Delete a deployment and all associated resources.

    This will cascade delete:
    - The environment
    - The Postgres database
    - The Redis instance
    - The web service

    This operation is irreversible.
    """
    try:
        logger.info(f"Deleting deployment: {environment_id}")
        result = await deployment_manager.delete_deployment(environment_id)
        logger.info(f"Deployment deleted: {environment_id}")
        return result
    except RenderAPIError as e:
        logger.error(f"Render API error: {e}")
        raise HTTPException(status_code=404 if "404" in str(e) else 500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/deployments", response_model=list[DeploymentInfo])
async def list_deployments():
    """
    List all deployment environments.

    Returns a list of all environments in the project that match the benchmark naming pattern.
    """
    try:
        logger.info("Listing deployments")
        result = await deployment_manager.list_deployments()
        logger.info(f"Found {len(result)} deployments")
        return result
    except RenderAPIError as e:
        logger.error(f"Render API error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/deployments/{environment_id}", response_model=DeploymentInfo)
async def get_deployment(environment_id: str):
    """
    Get detailed information about a specific deployment.

    Returns environment details including resource IDs.
    """
    try:
        logger.info(f"Getting deployment: {environment_id}")
        result = await deployment_manager.get_deployment(environment_id)
        logger.info(f"Retrieved deployment: {environment_id}")
        return result
    except RenderAPIError as e:
        logger.error(f"Render API error: {e}")
        raise HTTPException(status_code=404 if "404" in str(e) else 500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.patch("/deployments/{environment_id}/scale", response_model=ScaleServiceResponse)
async def scale_deployment(environment_id: str, request: ScaleServiceRequest):
    """
    Scale a deployment's service (update num_instances or plan).

    This allows you to:
    - Increase or decrease the number of service instances
    - Change the service plan (e.g., from 'standard' to 'pro_max')

    At least one of num_instances or plan must be specified.
    """
    try:
        logger.info(
            f"Scaling deployment: {environment_id}, "
            f"num_instances={request.num_instances}"
        )
        result = await deployment_manager.scale_service(environment_id, request)
        logger.info(f"Deployment scaled: {environment_id}")
        return result
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except RenderAPIError as e:
        logger.error(f"Render API error: {e}")
        raise HTTPException(status_code=404 if "404" in str(e) else 500, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "healthy", "service": "render-scaling"}
