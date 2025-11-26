"""Task endpoints - CRUD operations for benchmark tasks.

This module contains all REST API endpoints for task management:

READ Operations:
- GET /v1/tasks - List tasks with pagination and tag filtering (OR logic)
- GET /v1/tasks/tags - List all unique tags
- GET /v1/tasks/{task_id} - Get ACTIVE task by task_id
- GET /v1/tasks/{task_id}/all - Get all versions of a task_id (ACTIVE + INACTIVE)
- GET /v1/tasks/by-uuid/{uuid} - Get task by UUID (always includes INACTIVE)

CREATE/UPDATE/DELETE Operations:
- POST /v1/tasks - Create a new task with file uploads
- PATCH /v1/tasks/{task_id} - Update an existing task with file uploads
- DELETE /v1/tasks/{task_id} - Soft delete a task (marks as INACTIVE)

Task Retrieval Strategy:
- task_id is the primary interface: GET /tasks/{task_id} returns only ACTIVE tasks
- UUID is for deep investigation: GET /by-uuid/{uuid} always includes INACTIVE tasks
- Use /tasks/{task_id}/all to see all versions (ACTIVE + INACTIVE) of a task_id

Active/Inactive Status:
- Tasks are never hard-deleted; they are marked as INACTIVE (soft delete)
- GET /tasks (list) accepts `include_inactive` parameter (default: false)
- GET /tasks/{task_id} always returns only ACTIVE tasks
- GET /by-uuid/{uuid} always includes INACTIVE tasks (for debugging)
- GET /tasks/{task_id}/all returns all versions regardless of status

Design principles:
- Each endpoint handles ONE operation (Single Responsibility)
- Use Ocean SDK exclusively for data access
- Return appropriate HTTP status codes (200, 201, 204, 400, 404, 409, 500)
- Support pagination and filtering
- File uploads use multipart/form-data with JSON strings for complex fields
"""

import json
import logging
import os
import shutil
from typing import List, Optional

from fastapi import APIRouter, File, Form, Header, Query, UploadFile
from fastapi.responses import JSONResponse
from fundamental_ocean import Ocean
from fundamental_ocean.models import TaskStatus

from benchmarking.service.api.v1.models import (
    TaskDetail,
    TaskListItem,
    TaskListResponse,
)
from benchmarking.service.auth import AuthenticationError, require_auth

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
        None, description="Filter by tags (tasks must have ANY of the provided tags)"
    ),
    include_inactive: bool = Query(
        False, description="Include inactive (soft-deleted) tasks"
    ),
    authorization: Optional[str] = Header(None),
):
    """
    List all benchmark tasks with pagination.

    Returns a paginated list of benchmark tasks from the Ocean data lake.
    Supports filtering by tags and pagination.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Plural noun for collection (/tasks)
    - Lowercase with hyphens for multi-word paths
    - Query parameters for filtering and pagination
    - Returns appropriate HTTP status codes (200 for success)

    **Query Parameters:**
    - page: Page number (1-indexed, default: 1)
    - page_size: Items per page (1-100, default: 20)
    - tags: List of tags to filter by - returns tasks that have ANY of the provided tags (OR logic)
    - include_inactive: Include inactive (soft-deleted) tasks (default: false)

    **Tag Filtering Examples:**
    - ?tags=spreadsheet - Tasks with the 'spreadsheet' tag
    - ?tags=spreadsheet&tags=pivot - Tasks with EITHER 'spreadsheet' OR 'pivot' tag (OR logic)
    - No tags parameter - Returns all tasks (respecting include_inactive)

    **Note on passing multiple tags:**
    Use multiple `tags` query parameters: ?tags=value1&tags=value2&tags=value3

    **Status Filtering:**
    - By default, only ACTIVE tasks are returned
    - Use ?include_inactive=true to include both ACTIVE and INACTIVE tasks
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        # Calculate offset from page number
        offset = (page - 1) * page_size

        with Ocean() as ocean:
            # Query tasks using Ocean SDK
            if tags and len(tags) > 0:
                # Use query_by_tags for tag filtering with OR logic (require_all=False)
                tasks = ocean.tasks.query_by_tags(
                    tags=tags,
                    require_all=False,  # OR logic - task must have ANY of the tags
                    include_inactive=include_inactive,
                    limit=page_size + 1,  # Get one extra to check has_more
                    offset=offset,
                )
            else:
                # Use regular query for non-tag filtering
                tasks = ocean.tasks.query(
                    include_inactive=include_inactive,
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
                        uuid=task.uuid,
                        description=task.description,
                        tags=task.tags or [],
                        status=task.status.value if task.status else None,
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


@router.get("/by-uuid/{uuid}", response_model=TaskDetail)
async def get_task_by_uuid(
    uuid: str,
    authorization: Optional[str] = Header(None),
):
    """
    Get details of a specific task by UUID.

    Returns detailed information about a single task using its UUID. This endpoint is designed
    for deep investigation and debugging, so it always returns tasks regardless of status
    (both ACTIVE and INACTIVE).

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Sub-resource pattern for alternative ID lookup
    - Returns 404 if resource not found
    - Returns 200 with resource data if found
    - Always includes INACTIVE tasks (no filtering by status)

    **Path Parameters:**
    - uuid: The unique task UUID (e.g., "123e4567-e89b-12d3-a456-426614174000")

    **Note:**
    Unlike GET /tasks/{task_id}, this endpoint always returns tasks regardless of ACTIVE/INACTIVE
    status. The UUID is the primary key for deep investigation and debugging purposes.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Query task by UUID using Ocean SDK - always include inactive for UUID lookups
            task = ocean.tasks.get_by_uuid(uuid, include_inactive=True)

            if not task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "uuid": uuid,
                    },
                )

            return _task_to_detail(task)

    except Exception as e:
        logger.error(f"Error getting task by UUID {uuid}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get task", "detail": str(e)},
        )


@router.get("/{task_id}/all", response_model=List[TaskDetail])
async def get_all_task_versions(
    task_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Get all versions of a task_id (both ACTIVE and INACTIVE).

    Returns a list of all tasks (both ACTIVE and INACTIVE) that share the same task_id.
    This is useful for viewing all versions of a task that has been deleted and recreated,
    or for auditing purposes.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Sub-resource pattern for related collection (/all)
    - Returns 404 if no tasks found with this task_id
    - Always returns a list of TaskDetail objects

    **Path Parameters:**
    - task_id: The task identifier (e.g., "Task_35")

    **Response:**
    - List[TaskDetail]: All versions of the task (ACTIVE and INACTIVE), ordered by created_at

    **Note:**
    Each version will have a different UUID. Use GET /tasks/{task_id} to get just
    the current ACTIVE version.

    **IMPORTANT:** This route must be defined BEFORE /{task_id} to prevent FastAPI from
    matching "/Task_35/all" as task_id="Task_35/all" on the more general route.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Query all tasks (ACTIVE and INACTIVE) by ID
            tasks = ocean.tasks.query(task_id=task_id, include_inactive=True)

            if not tasks:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                    },
                )

            return [_task_to_detail(task) for task in tasks]

    except Exception as e:
        logger.error(f"Error getting all versions for {task_id}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get all task versions", "detail": str(e)},
        )


@router.get("/{task_id}", response_model=TaskDetail)
async def get_task(
    task_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Get a specific task by task_id.

    Returns the ACTIVE task with the given task_id. Returns 404 if no active task exists.

    **REST API Conventions:**
    - GET method for reading/retrieving resources
    - Path parameter for resource ID
    - Returns 404 if no ACTIVE task found
    - Always returns a single TaskDetail object

    **Path Parameters:**
    - task_id: The task identifier (e.g., "Task_35")

    **Note:**
    To retrieve all versions of a task (including both ACTIVE and INACTIVE records),
    use GET /tasks/{task_id}/all instead.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Get ACTIVE task by ID
            task = ocean.tasks.get(task_id, include_inactive=False)

            if not task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                    },
                )

            return _task_to_detail(task)

    except Exception as e:
        logger.error(f"Error getting task {task_id}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to get task", "detail": str(e)},
        )


# ============================================================================
# CREATE Operations
# ============================================================================


@router.post("", response_model=TaskDetail, status_code=201)
async def create_task(
    task_id: str = Form(...),
    description: str = Form(...),
    tags: List[str] = Form(default=[]),
    source: Optional[str] = Form(None),
    initial_file: Optional[UploadFile] = File(None),
    golden_file: Optional[UploadFile] = File(None),
    supplementary_files: List[UploadFile] = File([]),
    metadata: Optional[str] = Form(None),  # JSON string
    authorization: Optional[str] = Header(None),
):
    """
    Create a new benchmark task with file uploads.

    Creates a new task with the provided data and file uploads. The task will be created with ACTIVE status.

    **REST API Conventions:**
    - POST method with multipart/form-data for file uploads
    - Returns 201 (Created) on success
    - Returns created resource in response body
    - Returns 400 for validation errors
    - Returns 409 if task_id already exists as ACTIVE

    **Form Fields:**
    - task_id: Required, unique task identifier (e.g., "Task_123")
    - description: Required, task description/user query
    - tags: Optional, list of tags (pass multiple: tags=tag1&tags=tag2)
    - source: Optional, task source (e.g., 'longcut', 'shortcut')
    - initial_file: Optional, initial input file upload
    - golden_file: Optional, golden/expected output file upload
    - supplementary_files: Optional, list of supplementary file uploads
    - metadata: Optional, JSON string of additional metadata (e.g., '{"key": "value"}')

    **Note on metadata:**
    Since this endpoint accepts file uploads via multipart/form-data, the metadata field
    must be provided as a JSON-formatted string. Example: '{"author": "John", "version": 2}'
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Parse and validate metadata JSON
    metadata_dict, error_response = _parse_metadata_json(metadata)
    if error_response:
        return error_response

    try:
        with Ocean() as ocean:
            # Check if task_id already exists as ACTIVE
            existing_task = ocean.tasks.get(task_id, include_inactive=False)
            if existing_task:
                return JSONResponse(
                    status_code=409,
                    content={
                        "error": "Task already exists",
                        "task_id": task_id,
                        "detail": "An ACTIVE task with this task_id already exists. Use PATCH to update it or DELETE it first.",
                    },
                )

            # Process file uploads
            initial_file_path = _save_uploaded_file(initial_file, task_id)
            golden_file_path = _save_uploaded_file(golden_file, task_id)
            supplementary_file_paths = _save_supplementary_files(
                supplementary_files, task_id
            )

            # Create the task
            created_task = ocean.tasks.create(
                task_id=task_id,
                description=description,
                tags=tags,
                source=source,
                initial_files=[initial_file_path] if initial_file_path else None,
                reference_data_files=[golden_file_path] if golden_file_path else None,
                metadata=metadata_dict,
                supplementary_files=supplementary_file_paths,
            )

            return _task_to_detail(created_task)

    except Exception as e:
        logger.error(f"Error creating task: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to create task", "detail": str(e)},
        )


# ============================================================================
# UPDATE Operations
# ============================================================================


@router.patch("/{task_id}", response_model=TaskDetail)
async def update_task(
    task_id: str,
    description: Optional[str] = Form(None),
    tags: Optional[List[str]] = Form(None),
    source: Optional[str] = Form(None),
    initial_file: Optional[UploadFile] = File(None),
    golden_file: Optional[UploadFile] = File(None),
    supplementary_files: Optional[List[UploadFile]] = File(None),
    metadata: Optional[str] = Form(None),  # JSON string
    authorization: Optional[str] = Header(None),
):
    """
    Update an existing benchmark task with optional file uploads.

    Updates the ACTIVE task with the given task_id. Only fields provided will be updated.

    **REST API Conventions:**
    - PATCH method with multipart/form-data for partial updates with file uploads
    - Path parameter for resource ID
    - Returns 200 with updated resource
    - Returns 404 if no ACTIVE task found
    - Only updates provided fields (partial update)

    **Path Parameters:**
    - task_id: The task identifier (e.g., "Task_35")

    **Form Fields (all optional):**
    - description: Task description/user query
    - tags: List of tags (pass multiple: tags=tag1&tags=tag2)
    - source: Task source
    - initial_file: Initial input file upload (replaces existing)
    - golden_file: Golden/expected output file upload (replaces existing)
    - supplementary_files: Supplementary file uploads (replaces existing)
    - metadata: JSON string of additional metadata (e.g., '{"key": "value"}')

    **Note on metadata:**
    Since this endpoint accepts file uploads via multipart/form-data, the metadata field
    must be provided as a JSON-formatted string. Example: '{"author": "John", "version": 2}'
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Parse and validate metadata JSON (None means not provided, {} means empty)
    metadata_dict = None
    if metadata:
        metadata_dict, error_response = _parse_metadata_json(metadata)
        if error_response:
            return error_response

    try:
        with Ocean() as ocean:
            # Get current task to check it exists
            current_task = ocean.tasks.get(task_id, include_inactive=False)
            if not current_task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                        "detail": "No ACTIVE task found with this task_id",
                    },
                )

            # Process file uploads if provided
            initial_file_path = _save_uploaded_file(initial_file, task_id)
            golden_file_path = _save_uploaded_file(golden_file, task_id)
            supplementary_file_paths = _save_supplementary_files(
                supplementary_files, task_id
            )

            # Update the task
            updated_task = ocean.tasks.update(
                task_id,
                description=description,
                tags=tags,
                source=source,
                initial_files=[initial_file_path] if initial_file_path else None,
                reference_data_files=[golden_file_path] if golden_file_path else None,
                metadata=metadata_dict,
                supplementary_files=supplementary_file_paths,
            )

            if not updated_task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                        "detail": "No ACTIVE task found with this task_id",
                    },
                )

            return _task_to_detail(updated_task)

    except Exception as e:
        logger.error(f"Error updating task {task_id}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to update task", "detail": str(e)},
        )


# ============================================================================
# DELETE Operations
# ============================================================================


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: str,
    authorization: Optional[str] = Header(None),
):
    """
    Delete a benchmark task (soft delete).

    Marks the ACTIVE task with the given task_id as INACTIVE. This is a soft delete -
    the task remains in the database but won't appear in default queries.

    **REST API Conventions:**
    - DELETE method for resource deletion
    - Path parameter for resource ID
    - Returns 204 (No Content) on success
    - Returns 404 if no ACTIVE task found
    - Soft delete (status change) rather than hard delete

    **Path Parameters:**
    - task_id: The task identifier (e.g., "Task_35")

    **Note:**
    This is a soft delete operation. The task will be marked as INACTIVE but remains in the database.
    Use GET /tasks/{task_id}/all to see all versions (both ACTIVE and INACTIVE).
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        with Ocean() as ocean:
            # Check if ACTIVE task exists
            existing_task = ocean.tasks.get(task_id, include_inactive=False)
            if not existing_task:
                return JSONResponse(
                    status_code=404,
                    content={
                        "error": "Task not found",
                        "task_id": task_id,
                        "detail": "No ACTIVE task found with this task_id",
                    },
                )

            # Soft delete the task (mark as INACTIVE)
            success = ocean.tasks.update_status(task_id, TaskStatus.INACTIVE)

            if not success:
                return JSONResponse(
                    status_code=500,
                    content={"error": "Failed to delete task", "task_id": task_id},
                )

            # Return 204 No Content (standard for successful DELETE)
            return JSONResponse(status_code=204, content=None)

    except Exception as e:
        logger.error(f"Error deleting task {task_id}: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to delete task", "detail": str(e)},
        )


# ============================================================================
# Helper Functions
# ============================================================================

# Base directory for file storage
_FILE_STORAGE_BASE = "/data/benchmarks"
_FILE_PATH_PREFIX = "/ten_tests"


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


def _task_to_detail(task) -> TaskDetail:
    """Convert a TaskResponse to TaskDetail.

    Centralizes the conversion logic to ensure consistent field mapping
    across all endpoints that return TaskDetail.
    """
    return TaskDetail(
        task_id=task.task_id or "",
        uuid=task.uuid,
        description=task.description,
        tags=task.tags or [],
        status=task.status.value if task.status else None,
        source=task.source,
        initial_files=_normalize_files(task.initial_files),
        golden_files=_normalize_files(task.reference_data_files),
        created_at=task.created_at,
        updated_at=task.updated_at,
        metadata=task.metadata or {},
        supplementary_files=task.supplementary_files or [],
    )


def _save_uploaded_file(upload_file: UploadFile, task_id: str) -> Optional[str]:
    """Save an uploaded file to the task's directory.

    Args:
        upload_file: The uploaded file from FastAPI
        task_id: The task ID (used for directory structure)

    Returns:
        The relative file path (e.g., "/ten_tests/Task_123/file.xlsx") or None if no file
    """
    if not upload_file or not upload_file.filename:
        return None

    # Create directory if needed
    test_dir = f"{_FILE_STORAGE_BASE}{_FILE_PATH_PREFIX}/{task_id}"
    os.makedirs(test_dir, exist_ok=True)

    # Save file
    relative_path = f"{_FILE_PATH_PREFIX}/{task_id}/{upload_file.filename}"
    full_path = f"{_FILE_STORAGE_BASE}{relative_path}"
    with open(full_path, "wb") as f:
        shutil.copyfileobj(upload_file.file, f)

    return relative_path


def _save_supplementary_files(
    files: Optional[List[UploadFile]], task_id: str
) -> Optional[List[str]]:
    """Save multiple supplementary files.

    Args:
        files: List of uploaded files
        task_id: The task ID (used for directory structure)

    Returns:
        List of relative file paths, or None if no files
    """
    if not files:
        return None

    paths = []
    for upload_file in files:
        path = _save_uploaded_file(upload_file, task_id)
        if path:
            paths.append(path)

    return paths if paths else None


def _parse_metadata_json(
    metadata: Optional[str],
) -> tuple[Optional[dict], Optional[JSONResponse]]:
    """Parse and validate metadata JSON string.

    Args:
        metadata: JSON string to parse

    Returns:
        Tuple of (parsed_dict, error_response). If error_response is not None,
        return it immediately from the endpoint.
    """
    if not metadata:
        return {}, None

    try:
        metadata_dict = json.loads(metadata)
        if not isinstance(metadata_dict, dict):
            return None, JSONResponse(
                status_code=400,
                content={
                    "error": "Invalid metadata format",
                    "detail": "metadata must be a JSON object (dictionary), not an array or primitive",
                },
            )
        return metadata_dict, None
    except json.JSONDecodeError as e:
        return None, JSONResponse(
            status_code=400,
            content={
                "error": "Invalid JSON in metadata field",
                "detail": str(e),
            },
        )
