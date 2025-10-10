"""
Multicut API Server
Simple MVP FastAPI server with VM, session, and agent routes
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

from multicut.servers.api_server.internal_routes import internal_router
from multicut.servers.api_server.session_routes import session_router
from multicut.servers.api_server.vm_routes import vm_router
from multicut.servers.scheduler.scheduler import Scheduler
from multicut.servers.vm_provider.aws_provider.aws_vm_provider import (
    get_aws_vm_provider,
    reset_aws_vm_provider,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "us-west-1")

# Global instances
scheduler = Scheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager - starts scheduler and AWS provider on startup, stops on shutdown"""

    # Startup: initialize AWS provider
    logger.info(f"Initializing AWS provider for region {AWS_REGION}...")
    try:
        get_aws_vm_provider()
        logger.info("AWS provider initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize AWS provider: {e}")
        reset_aws_vm_provider()

    # Startup: start scheduler in background
    logger.info("Starting scheduler...")
    scheduler_task = asyncio.create_task(scheduler.start())

    yield

    # Shutdown: stop scheduler
    logger.info("Stopping scheduler...")
    await scheduler.stop()
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass

    # Shutdown: cleanup AWS provider
    logger.info("Cleaning up AWS provider...")
    reset_aws_vm_provider()


app = FastAPI(
    title="Multicut API Server",
    description="Control plane for VMs, spreadsheet sessions, and node agents",
    version="0.1.0",
    lifespan=lifespan,
)

# Include routers (they already have their own prefixes)
app.include_router(vm_router, tags=["vm"])
app.include_router(session_router, tags=["session"])
app.include_router(internal_router, tags=["internal"])


@app.get("/")
async def root():
    return ORJSONResponse(
        status_code=200,
        content={
            "service": "multicut-api-server",
            "version": "0.1.0",
            "timestamp": datetime.utcnow().isoformat(),
        },
    )


@app.get("/health")
async def health():
    """Health check endpoint with AWS provider status"""
    aws_provider = get_aws_vm_provider()
    health_status = {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "aws_provider": "available" if aws_provider is not None else "unavailable",
    }

    # Test AWS provider if available
    if aws_provider is not None:
        try:
            # Simple test to verify AWS connectivity
            aws_provider.ec2_client.describe_regions()
            health_status["aws_connectivity"] = "ok"
        except Exception as e:
            health_status["aws_connectivity"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

    status_code = 200 if health_status["status"] == "ok" else 503
    return ORJSONResponse(status_code=status_code, content=health_status)
