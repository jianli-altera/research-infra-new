"""Main router that aggregates all v1 API endpoints.

This module provides a clean entry point for including all v1 endpoints
in the main application. Add new endpoint routers here as they're created.

Usage in main.py:
    from benchmarking.service.api.v1.router import v1_router
    app.include_router(v1_router)
"""

from fastapi import APIRouter

from benchmarking.service.api.v1.endpoints import benchmark_runs, tasks, repository

# Create main v1 router with /v1 prefix
v1_router = APIRouter(prefix="/v1", tags=["v1"])

# Include all endpoint routers
# Each endpoint module handles its own resource (e.g., /benchmark-runs)
v1_router.include_router(
    benchmark_runs.router,
    prefix="/benchmark-runs",
    tags=["benchmark-runs"],
)

v1_router.include_router(
    tasks.router,
    prefix="/tasks",
    tags=["tasks"],
)

v1_router.include_router(
    repository.router,
    prefix="/repository",
    tags=["repository"],
)

# Future endpoints to add here:
# v1_router.include_router(executions.router, prefix="/executions", tags=["executions"])
# v1_router.include_router(verifications.router, prefix="/verifications", tags=["verifications"])
