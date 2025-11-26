"""Aggregates all benchmark run endpoints into a single router.

This router combines all sub-routers for benchmark run operations:
- Collection endpoints (list, filters)
- Single run detail
- Task-specific detail

The routers are included in a specific order to ensure proper route matching:
1. Specific literal paths (/creators, /agent-server-urls)
2. Two-segment paths (/{benchmark_run_id}/{task_id})
3. One-segment paths (/{benchmark_run_id})
4. Root path (/)
"""

from fastapi import APIRouter

from benchmarking.service.api.v1.endpoints.benchmark_runs import (
    create,
    delete,
    detail,
    list,
    task_detail,
)

# Create main router for all benchmark run endpoints
router = APIRouter()

# Include routers in order of specificity (most specific first)
# This ensures FastAPI matches routes correctly
#
# IMPORTANT: Literal paths MUST come before path parameters!
# FastAPI processes routes in order, so /creators must be registered
# before /{benchmark_run_id} or the parameter will match "creators"

# 1. Collection endpoints with literal paths (/creators, /agent-server-urls)
#    MUST be first so they don't get caught by path parameters
router.include_router(list.router, tags=["benchmark-runs"])

# 2. Create endpoint (POST /)
#    Included after list router to ensure both GET and POST on / are available
router.include_router(create.router, tags=["benchmark-runs"])

# 3. Task detail (two-segment path - /{benchmark_run_id}/{task_id})
#    Must be before single segment to avoid conflicts
router.include_router(task_detail.router, tags=["benchmark-runs", "tasks"])

# 4. Delete endpoint (DELETE /{benchmark_run_id})
#    Must be after literal paths and two-segment paths, alongside detail
router.include_router(delete.router, tags=["benchmark-runs"])

# 5. Run detail (one-segment path - /{benchmark_run_id})
#    Must be after literal paths and two-segment paths
router.include_router(detail.router, tags=["benchmark-runs"])
