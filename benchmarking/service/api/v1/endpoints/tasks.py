"""Task endpoints - CRUD operations for benchmark tasks.

This module contains all REST API endpoints for task management:
- GET /v1/tasks - List tasks with pagination and optional tag filtering
- GET /v1/tasks/{taskId} - Get specific task details

Design principles:
- Each endpoint handles ONE operation (Single Responsibility)
- Use Ocean SDK exclusively for data access
- Return appropriate HTTP status codes (200, 404, 500)
- Support pagination and filtering
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean

from benchmarking.service.api.v1.models import (
    TaskDetail,
    TaskListItem,
    TaskListResponse,
)
from benchmarking.service.auth import require_auth, AuthenticationError

logger = logging.getLogger(__name__)

# Router for task endpoints
# Prefix is applied in main router
router = APIRouter()


# ============================================================================
# READ Operations
# ============================================================================


@router.get("/tags", response_model=List[str])
async def list_tags(
    authorization: Optional[str] = Header(None),
):
    """
    Get list of all unique tags from tasks.

    Returns a sorted list of unique tags extracted from all tasks in the database.
    This is useful for populating filter dropdowns or understanding available tags.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Collection endpoint for aggregated data
    - Returns 200 with list of tag strings

    **Implementation Note:**
    Uses PostgreSQL's jsonb_array_elements_text to extract individual tags
    from the JSONB tags array field, then performs DISTINCT to get unique values.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Query to extract and deduplicate all tags from tasks
            query = """
            SELECT DISTINCT jsonb_array_elements_text(tags) as tag
            FROM benchmark_test_cases
            WHERE tags IS NOT NULL
            ORDER BY tag
            """

            result = ocean.db.execute(query)
            tags = [row["tag"] for row in result if row.get("tag")]

            return tags

    except Exception as e:
        logger.error(f"Error listing tags: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list tags", "detail": str(e)},
        )


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    tags: Optional[List[str]] = Query(
        None, description="Filter by tags (comma-separated)"
    ),
    tag_operator: str = Query(
        "AND", description="Tag filter operator: 'AND' or 'OR' (default: AND)"
    ),
    authorization: Optional[str] = Header(None),
):
    """
    List all benchmark tasks with pagination.

    Returns a paginated list of benchmark tasks from the Ocean data lake.
    Supports filtering by multiple tags with AND/OR logic and pagination.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Plural noun for collection (/tasks)
    - Lowercase with hyphens for multi-word paths
    - Query parameters for filtering and pagination
    - Returns appropriate HTTP status codes (200 for success)

    **Query Parameters:**
    - page: Page number (1-indexed, default: 1)
    - page_size: Items per page (1-100, default: 20)
    - tags: List of tags to filter by (e.g., ?tags=spreadsheet&tags=pivot)
    - tag_operator: How to combine tags - 'AND' (default, task must have all tags) or 'OR' (task must have any tag)

    **Tag Filtering Examples:**
    - ?tags=spreadsheet&tags=pivot - Tasks with BOTH spreadsheet AND pivot tags (default AND logic)
    - ?tags=spreadsheet&tags=pivot&tag_operator=OR - Tasks with EITHER spreadsheet OR pivot tag
    - ?tags=spreadsheet - Single tag (operator doesn't matter)

    **Design Note:** Default is AND because OR logic can be achieved by making multiple API calls
    and merging results on the client side, while AND logic cannot be replicated client-side.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        # Validate tag_operator
        tag_operator_upper = tag_operator.upper()
        if tag_operator_upper not in ["AND", "OR"]:
            return JSONResponse(
                status_code=400,
                content={
                    "error": "Invalid tag_operator",
                    "detail": f"tag_operator must be 'AND' or 'OR', got '{tag_operator}'",
                },
            )

        # Calculate offset from page number
        offset = (page - 1) * page_size

        with Ocean() as ocean:
            # Query tasks using Ocean SDK
            if tags and len(tags) > 0:
                # Use query_by_tags for tag filtering
                require_all = tag_operator_upper == "AND"
                tasks = ocean.tasks.query_by_tags(
                    tags=tags,
                    require_all=require_all,
                    limit=page_size + 1,  # Get one extra to check has_more
                    offset=offset,
                )
            else:
                # Use regular query for non-tag filtering
                tasks = ocean.tasks.query(
                    limit=page_size + 1,
                    offset=offset,
                )

            # Check if there are more results
            has_more = len(tasks) > page_size
            if has_more:
                tasks = tasks[:page_size]  # Remove the extra item

            # Transform to response model (using TaskListItem with minimal fields)
            task_items = []
            for task in tasks:
                task_items.append(
                    TaskListItem(
                        task_id=task.task_id or "",
                        description=task.description,
                        tags=task.tags or [],
                        created_at=task.created_at,
                        updated_at=task.updated_at,
                    )
                )

            # Note: We don't include total count as it requires expensive COUNT(*) queries
            # Clients should use has_more for pagination instead

            return TaskListResponse(
                tasks=task_items,
                page=page,
                page_size=page_size,
                has_more=has_more,
            )

    except Exception as e:
        logger.error(f"Error listing tasks: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to list tasks", "detail": str(e)},
        )


@router.get("/{task_id}", response_model=TaskDetail)
async def get_task(
    task_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Get details of a specific task.

    Returns detailed information about a single task including description,
    tags, files, and metadata.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Path parameter for resource ID
    - Returns 404 if resource not found
    - Returns 200 with resource data if found

    **Path Parameters:**
    - task_id: The unique task identifier (e.g., "Task_35")
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Query task by ID using Ocean SDK
            task = ocean.tasks.get(task_id)

            if not task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                    },
                )

            # Return task detail
            return TaskDetail(
                task_id=task.task_id or "",
                description=task.description,
                tags=task.tags or [],
                source=task.source,
                split=task.split,
                initial_files=_normalize_files(task.initial_files),
                reference_data_files=_normalize_files(task.reference_data_files),
                golden_files=task.golden_files or [],
                extracted_ranges=task.extracted_ranges or [],
                golden_query_hash=task.golden_query_hash,
                golden_query=task.golden_query,
                golden_diff=task.golden_diff,
                created_at=task.created_at,
                updated_at=task.updated_at,
                metadata=task.metadata or {},
                verifiers_dict=task.verifiers_dict or {},
                supplementary_files=task.supplementary_files or [],
                verification_script_path=task.verification_script_path,
            )

    except Exception as e:
        logger.error(f"Error getting task {task_id}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get task", "detail": str(e)},
        )


# ============================================================================
# Helper Functions
# ============================================================================


def _normalize_files(files: Optional[str | List[str]]) -> List[str]:
    """Normalize file fields to list format.

    The Task model supports both str and list[str] for initial_files and reference_data_files.
    This helper ensures we always return a list.
    """
    if not files:
        return []
    if isinstance(files, str):
        return [files]
    return files
