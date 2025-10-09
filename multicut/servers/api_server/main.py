"""
Multicut API Server
Simple MVP FastAPI server with VM, session, and agent routes
"""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

from multicut.servers.api_server.vm_routes import vm_router
from multicut.servers.api_server.session_routes import session_router
from multicut.servers.api_server.agent_routes import agent_router
from multicut.servers.api_server.internal_routes import internal_router
from multicut.servers.scheduler.scheduler import Scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global scheduler instance
scheduler = Scheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager - starts scheduler on startup, stops on shutdown"""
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


app = FastAPI(
    title="Multicut API Server",
    description="Control plane for VMs, spreadsheet sessions, and node agents",
    version="0.1.0",
    lifespan=lifespan,
)

# Include routers (they already have their own prefixes)
app.include_router(vm_router, tags=["vm"])
app.include_router(session_router, tags=["session"])
app.include_router(agent_router, tags=["agent"])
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
    return ORJSONResponse(status_code=200, content={"status": "ok"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
