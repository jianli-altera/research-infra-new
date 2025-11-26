import asyncio
import logging
import os
from typing import List, Optional

import modal

# distributed_lock removed - database operations are already atomic
from fastapi import APIRouter, Body, File, Form, Header, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from benchmarking.service.auth import require_auth, AuthenticationError
from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.constants import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
)
from benchmarking.service.database import BenchmarkDatabase
from benchmarking.service.utils import extract_user_from_auth_header

# Create router instance
test_handler_router = APIRouter()
db = BenchmarkDatabase()


# Helper function to fix file paths
def fix_file_paths(test_case):
    """
    Fix file paths to ensure they start with /benchmarks prefix.
    Modifies test_case in place and returns it.
    """

    def fix_file_path(file_path):
        if not file_path:
            return file_path
        if file_path.startswith("/benchmarks"):
            return file_path
        return f"/benchmarks{file_path}"

    if test_case.get("initial_file"):
        test_case["initial_file"] = fix_file_path(test_case["initial_file"])
    if test_case.get("reference_file"):
        test_case["reference_file"] = fix_file_path(test_case["reference_file"])
    if test_case.get("supplementary_files"):
        test_case["supplementary_files"] = [
            fix_file_path(supp_file) for supp_file in test_case["supplementary_files"]
        ]
    return test_case


# Pydantic models for request bodies
class SetTagsRequest(BaseModel):
    tags: List[str]


@test_handler_router.post("/create-test")
async def create_test_case(
    task_id: str = Form(...),
    user_query: str = Form(...),
    initial_file: Optional[UploadFile] = File(None),
    supplementary_files: List[UploadFile] = File([]),
    golden_file: Optional[UploadFile] = File(None),
    golden_query: Optional[str] = Form(None),
    tags: List[str] = Form(default=[]),
    authorization: Optional[str] = Header(None),
):
    """Create a new test case with file uploads"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    print(f"Creating test case with tags: {tags}")
    import re
    import shutil

    # Validate task_id format
    if not re.match(r"^[a-zA-Z0-9_-]+$", task_id):
        return JSONResponse(
            status_code=400,
            content={
                "error": "Task ID can only contain letters, numbers, underscores, and dashes"
            },
        )

    # Extract username from authorization header (optional)
    username = extract_user_from_auth_header(authorization)

    # Check if test already exists
    existing_test = await db.get_test_case(task_id)
    if existing_test:
        return JSONResponse(
            status_code=400,
            content={"error": f"Task ID '{task_id}' already exists"},
        )

    # Create directory for the test files
    test_dir = f"/data/benchmarks/ten_tests/{task_id}"
    os.makedirs(test_dir, exist_ok=True)
    # Process initial file
    initial_file_path = ""
    if initial_file and initial_file.filename:
        initial_file_path = f"/ten_tests/{task_id}/{initial_file.filename}"
        full_path = f"/data/benchmarks{initial_file_path}"
        with open(full_path, "wb") as f:
            shutil.copyfileobj(initial_file.file, f)

    # Process supplementary files
    supplementary_file_paths = []
    for supp_file in supplementary_files:
        if supp_file.filename:
            supp_path = f"/ten_tests/{task_id}/{supp_file.filename}"
            full_path = f"/data/benchmarks{supp_path}"
            with open(full_path, "wb") as f:
                shutil.copyfileobj(supp_file.file, f)

            supplementary_file_paths.append(supp_path)

    # Handle golden file if provided
    golden_file_path = None
    if golden_file and golden_file.filename:
        golden_path = f"/ten_tests/{task_id}/{golden_file.filename}"
        full_golden_path = f"/data/benchmarks{golden_path}"
        with open(full_golden_path, "wb") as f:
            shutil.copyfileobj(golden_file.file, f)

        # i'm going to crash out
        golden_file_path = golden_path

    # Note: golden_diff will be generated asynchronously after saving to database
    # WHY????????????? just launch a worker here????
    # WHY IS THERE A PREFIX TEN_TESTS ??????????

    # Create test case entry
    test_case = {
        "task_id": task_id,
        "user_query": user_query,
        "initial_file": initial_file_path,
        "reference_file": golden_file_path or "",
        "verifiers_dict": {"check_content": True, "check_formatting": True},
        "supplementary_files": supplementary_file_paths,
    }

    # Add golden query if provided
    if golden_query:
        test_case["golden_query"] = golden_query

    # Add tags (always include, even if empty list), sanitize by stripping whitespace, lowercasing, replacing spaces/hyphens with underscores, and removing empty strings
    tag_list = []
    for t in tags or []:
        if t.strip():
            # Handle comma-separated tags (for FastAPI UI compatibility)
            if "," in t:
                # Split by comma and process each tag
                comma_separated_tags = [tag.strip() for tag in t.split(",")]
                for tag in comma_separated_tags:
                    if tag.strip():
                        tag_list.append(
                            tag.strip().lower().replace(" ", "_").replace("-", "_")
                        )
            else:
                # Single tag
                tag_list.append(t.strip().lower().replace(" ", "_").replace("-", "_"))
    test_case["tags"] = tag_list

    # Add metadata with username
    test_case["metadata"] = {}
    if username:
        test_case["metadata"]["username"] = username

    # Save to database
    success = await db.create_test_case(test_case)
    if not success:
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to save test case"},
        )

    # Generate golden diff asynchronously if both files exist
    if initial_file_path and golden_file_path:
        try:
            # modal_func = modal.Function.from_name(
            #     SHORTCUT_RUNNER_APP_NAME, "process_golden_diff_for_task"
            # )
            # modal_func.spawn(task_id)
            logging.info(
                f"Skipping golden diff generation for new test '{task_id}', currently disabled"
            )
        except Exception as e:
            logging.error(
                f"Failed to spawn golden diff generation for test '{task_id}': {e}"
            )
            # Continue anyway - the test is created, diff can be generated later

    # Apply file path fix before returning
    fix_file_paths(test_case)

    return JSONResponse(
        content={
            "success": True,
            "test_case": test_case,
            "message": f"Test case '{task_id}' created successfully",
        }
    )


@test_handler_router.put("/update-test/{task_id}")
async def update_test_case(
    task_id: str,
    user_query: Optional[str] = Form(None),
    golden_query: Optional[str] = Form(None),
    initial_file: Optional[UploadFile] = File(None),
    supplementary_files: Optional[List[UploadFile]] = File(None),
    golden_file: Optional[UploadFile] = File(None),
    tags: Optional[List[str]] = Form(None),
    authorization: Optional[str] = Header(None),
):
    """Update an existing test case. Only provided fields will be updated."""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import shutil

    # Debug logging
    print(f"Updating test '{task_id}' with tags: {tags}")

    # Get existing test case
    test_to_update = await db.get_test_case(task_id)
    if not test_to_update:
        return JSONResponse(
            status_code=404,
            content={"error": f"Test case '{task_id}' not found"},
        )

    test_dir = f"/data/benchmarks/ten_tests/{task_id}"
    os.makedirs(test_dir, exist_ok=True)

    # Build updates dict
    updates = {}

    # Update user query if provided
    if user_query is not None:
        updates["user_query"] = user_query
        logging.info(f"Updated user_query for test '{task_id}'")

    # Update golden query if provided
    if golden_query is not None:
        updates["golden_query"] = golden_query
        logging.info(f"Updated golden_query for test '{task_id}'")

    # Update tags if provided (None means don't update, empty list means clear)
    if tags is not None:
        # Handle comma-separated tags (for FastAPI UI compatibility)
        sanitized_tags = []
        for t in tags:
            if t.strip():
                if "," in t:
                    # Split by comma and process each tag
                    comma_separated_tags = [tag.strip() for tag in t.split(",")]
                    for tag in comma_separated_tags:
                        if tag.strip():
                            sanitized_tags.append(
                                tag.strip().lower().replace(" ", "_").replace("-", "_")
                            )
                else:
                    # Single tag
                    sanitized_tags.append(
                        t.strip().lower().replace(" ", "_").replace("-", "_")
                    )
        updates["tags"] = sanitized_tags
        logging.info(f"Updated tags for test '{task_id}': {sanitized_tags}")

    # Replace initial file if provided
    if initial_file and initial_file.filename:
        # Delete old file if exists in all locations
        if test_to_update.get("initial_file"):
            old_path = f"/data/benchmarks{test_to_update['initial_file']}"
            if os.path.exists(old_path):
                os.remove(old_path)
                logging.info(
                    f"Deleted old initial_file for test '{task_id}': {test_to_update['initial_file']}"
                )
        # Save new file to all locations
        initial_file_path = f"/ten_tests/{task_id}/{initial_file.filename}"
        full_path = f"/data/benchmarks{initial_file_path}"
        with open(full_path, "wb") as f:
            shutil.copyfileobj(initial_file.file, f)

        updates["initial_file"] = initial_file_path
        logging.info(
            f"Updated initial_file for test '{task_id}': {initial_file.filename}"
        )

    # Replace supplementary files if provided
    if supplementary_files:
        # Delete old files from all locations
        old_files_count = len(test_to_update.get("supplementary_files", []))
        for old_file in test_to_update.get("supplementary_files", []):
            old_path = f"/data/benchmarks{old_file}"
            if os.path.exists(old_path):
                os.remove(old_path)

        if old_files_count > 0:
            logging.info(
                f"Deleted {old_files_count} old supplementary_files for test '{task_id}'"
            )

        # Save new files to all locations
        new_paths = []
        for supp_file in supplementary_files:
            if supp_file.filename:
                supp_path = f"/ten_tests/{task_id}/{supp_file.filename}"
                full_path = f"/data/benchmarks{supp_path}"
                with open(full_path, "wb") as f:
                    shutil.copyfileobj(supp_file.file, f)

                new_paths.append(supp_path)
        updates["supplementary_files"] = new_paths
        logging.info(
            f"Updated supplementary_files for test '{task_id}': {len(new_paths)} files"
        )

    # Replace golden file if provided
    if (
        golden_file
        and golden_file.filename
        and "golden" in golden_file.filename.lower()
    ):
        # Delete old file if exists from all locations
        if test_to_update.get("reference_file"):
            old_path = f"/data/benchmarks{test_to_update['reference_file']}"
            if os.path.exists(old_path):
                os.remove(old_path)
                logging.info(
                    f"Deleted old golden_file for test '{task_id}': {test_to_update['reference_file']}"
                )

        # Save new file to all locations
        golden_path = f"/ten_tests/{task_id}/{golden_file.filename}"
        full_golden_path = f"/data/benchmarks{golden_path}"
        with open(full_golden_path, "wb") as f:
            shutil.copyfileobj(golden_file.file, f)

        updates["reference_file"] = golden_path
        logging.info(
            f"Updated golden_file for test '{task_id}': {golden_file.filename}"
        )

    # Update in database
    success = await db.update_test_case(task_id, updates)
    if not success:
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to update test case"},
        )

    # Regenerate golden diff if either file was updated
    should_regenerate_diff = "initial_file" in updates or "reference_file" in updates

    if should_regenerate_diff:
        try:
            # modal_func = modal.Function.from_name(
            #     SHORTCUT_RUNNER_APP_NAME, "process_golden_diff_for_task"
            # )
            # modal_func.spawn(task_id)
            logging.info(
                f"Spawned golden diff regeneration for updated test '{task_id}'"
            )
        except Exception as e:
            logging.error(
                f"Failed to spawn golden diff regeneration for test '{task_id}': {e}"
            )
            # Continue anyway - the test is updated, diff can be regenerated later

    # Get updated test for response
    test_to_update = await db.get_test_case(task_id)

    # Apply file path fix before returning
    fix_file_paths(test_to_update)

    logging.info(f"Successfully saved all updates for test '{task_id}'")

    return JSONResponse(
        content={
            "success": True,
            "test_case": test_to_update,
            "message": f"Test case '{task_id}' updated successfully",
        }
    )


@test_handler_router.delete("/delete-test/{task_id}")
async def delete_test_case(task_id: str, authorization: Optional[str] = Header(None)):
    """Delete a test case and its associated files"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import shutil

    # Get test for response before deleting
    test_to_delete = await db.get_test_case(task_id)
    if not test_to_delete:
        return JSONResponse(
            status_code=404,
            content={"error": f"Test case '{task_id}' not found"},
        )

    # Delete the test directory and all its files from all locations
    test_dir = f"/data/benchmarks/ten_tests/{task_id}"

    try:
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir)
    except Exception as e:
        # Log error but continue - files might already be gone
        print(f"Warning: Could not delete directory {test_dir}: {e}")

    # Delete from database
    success = await db.delete_test_case(task_id)
    if not success:
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to delete test case"},
        )

    # Apply file path fix before returning
    fix_file_paths(test_to_delete)

    return JSONResponse(
        content={
            "success": True,
            "message": f"Test case '{task_id}' deleted successfully",
            "deleted_test": test_to_delete,
        }
    )


@test_handler_router.post("/delete-tests-batch")
async def delete_test_cases_batch(
    task_ids: List[str] = Body(..., embed=True),
    authorization: Optional[str] = Header(None),
):
    """
    Batch delete multiple test cases and their associated files in a single operation.

    Args:
        task_ids: List of task IDs to delete

    Returns:
        JSON response with deletion results
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import shutil

    if not task_ids:
        return JSONResponse(
            content={
                "success": True,
                "message": "No tests to delete",
                "deleted_count": 0,
                "deleted_tests": [],
            }
        )

    # Get test cases before deleting for response
    tests_to_delete = []
    for task_id in task_ids:
        test = await db.get_test_case(task_id)
        if test:
            tests_to_delete.append(test)

    # Delete files for all tests
    file_deletion_errors = []
    for task_id in task_ids:
        test_dir = f"/data/benchmarks/ten_tests/{task_id}"
        try:
            if os.path.exists(test_dir):
                shutil.rmtree(test_dir)
        except Exception as e:
            # Log error but continue - files might already be gone
            file_deletion_errors.append({"task_id": task_id, "error": str(e)})
            logging.warning(f"Could not delete directory {test_dir}: {e}")

    # Delete from database in batch
    result = await db.delete_test_cases_batch(task_ids)

    if not result["success"]:
        return JSONResponse(
            status_code=500,
            content={
                "error": "Failed to delete test cases from database",
                "deleted_count": 0,
            },
        )

    # Apply file path fix to all deleted tests
    for test in tests_to_delete:
        fix_file_paths(test)

    return JSONResponse(
        content={
            "success": True,
            "message": f"Successfully deleted {result['deleted_count']} test case(s)",
            "deleted_count": result["deleted_count"],
            "deleted_tests": tests_to_delete,
            "file_deletion_errors": file_deletion_errors
            if file_deletion_errors
            else None,
        }
    )


@test_handler_router.put("/set-test-tags/{task_id}")
async def set_test_tags(
    task_id: str,
    request: SetTagsRequest = Body(...),
    authorization: Optional[str] = Header(None),
):
    """
    Set (replace) all tags for a test case.

    This endpoint completely replaces the tags for a test with the provided list.
    To clear all tags, send an empty list.

    Args:
        task_id: The test case ID
        request: JSON body with 'tags' field containing list of tags

    Returns:
        JSON response with success status and updated test case
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Check if test exists
    test_case = await db.get_test_case(task_id)
    if not test_case:
        return JSONResponse(
            status_code=404,
            content={"error": f"Test case '{task_id}' not found"},
        )

    # Set the tags using dedicated function
    success = await db.set_test_tags(task_id, request.tags)
    if not success:
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to set tags"},
        )

    # Get updated test for response
    updated_test = await db.get_test_case(task_id)

    # Apply file path fix before returning
    fix_file_paths(updated_test)

    return JSONResponse(
        content={
            "success": True,
            "test_case": updated_test,
            "message": f"Tags set successfully for test '{task_id}'",
        }
    )


# Legacy endpoint for backward compatibility
@test_handler_router.get("/tests")
async def get_all_test_cases(authorization: Optional[str] = Header(None)):
    """Get all test cases from database"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    test_cases = await db.get_test_cases_paginated(page=1, page_size=10000)

    # Apply file path fix to all test cases
    for test_case in test_cases:
        fix_file_paths(test_case)

    # Return in the same format as the JSONL had (array of tests)
    return JSONResponse(content=test_cases)


@test_handler_router.get("/benchmark/tasks")
async def get_benchmark_tasks(
    page: int = Query(1),
    page_size: int = Query(DEFAULT_PAGE_SIZE),
    tags: List[str] = Query(default=[]),
    search: str = Query(default=None),
    authorization: Optional[str] = Header(None),
):
    """
    Get test cases from database with pagination and optional filtering

    Args:
        page: Page number (1-indexed)
        page_size: Number of items per page (default: 100, max: 100)
        tags: Optional list of tags to filter by (query param can be repeated: ?tags=tag1&tags=tag2)
              Uses OR mode - returns tests that have ANY of the specified tags
        search: Optional search string to filter by task_id, user_query, or tags (case-insensitive)

    Returns:
        JSON with test cases and pagination info (has_next, has_prev)
        Note: Total count is not included to improve performance
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Log incoming request parameters
    logging.info(
        f"GET /benchmark/tasks endpoint called with: page={page}, page_size={page_size}, tags={tags}, search={search}, type(tags)={type(tags)}"
    )

    # Validate pagination parameters
    page = max(1, page)
    page_size = max(1, min(MAX_PAGE_SIZE, page_size))  # Cap at 500 to prevent abuse

    logging.info(
        f"After validation: page={page}, page_size={page_size}, tags={tags}, search={search}"
    )

    # Get paginated results directly from database with optional filtering
    # Pass None if tags list is empty
    tags_to_filter = tags if tags and len(tags) > 0 else None
    search_to_filter = search if search and search.strip() else None
    paginated_test_cases = await db.get_test_cases_paginated(
        page=page, page_size=page_size, tags=tags_to_filter, search=search_to_filter
    )

    logging.info(f"Database returned {len(paginated_test_cases)} tests")

    # Apply file path fix to paginated test cases
    for test_case in paginated_test_cases:
        fix_file_paths(test_case)

    # Calculate pagination metadata based on results returned
    # If we got a full page, assume there might be more
    has_next = len(paginated_test_cases) == page_size

    # Return paginated response without total_count
    return JSONResponse(
        content={
            "tests": paginated_test_cases,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "has_next": has_next,
                "has_prev": page > 1,
            },
        }
    )


@test_handler_router.get("/tags")
async def get_all_tags(authorization: Optional[str] = Header(None)):
    """Get all tags from database"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    tags = await db.get_all_tags()
    return JSONResponse(content=tags)


@test_handler_router.get("/tests/{task_id}")
async def get_test_case_by_id(
    task_id: str, authorization: Optional[str] = Header(None)
):
    """Get a test case from database"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    test_case = await db.get_test_case(task_id)

    if not test_case:
        return JSONResponse(
            status_code=404,
            content={"error": f"Test case '{task_id}' not found"},
        )

    # Apply file path fix
    fix_file_paths(test_case)

    return JSONResponse(content=test_case)


@test_handler_router.post("/tests-by-tags")
async def get_test_cases_by_tags(
    tags: List[str] = Form(...), authorization: Optional[str] = Header(None)
):
    """Get test cases from database"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    test_cases = await db.get_test_cases_paginated(tags=tags, page=1, page_size=10000)

    # Apply file path fix to all test cases
    for test_case in test_cases:
        fix_file_paths(test_case)

    return JSONResponse(content=test_cases)


@test_handler_router.delete("/delete-tests-by-tags")
async def delete_test_cases_by_tags(
    tags: List[str] = Form(...),
    require_all: bool = Form(False),
    authorization: Optional[str] = Header(None),
):
    """
    Batch delete test cases that have specific tags, including their files

    Args:
        tags: List of tags to match
        require_all: If True, delete only cases that have ALL tags.
                    If False, delete cases that have ANY of the tags.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import shutil

    # First, get all test cases that match the tags
    test_cases_to_delete = await db.get_test_cases_paginated(tags=tags, page_size=10000)

    if not test_cases_to_delete:
        return JSONResponse(
            content={
                "success": True,
                "message": "No test cases found with the specified tags",
                "deleted_count": 0,
                "deleted_tests": [],
            }
        )

    # Extract all task IDs
    task_ids = [test["task_id"] for test in test_cases_to_delete]

    # Delete files for all tests
    file_deletion_errors = []
    for task_id in task_ids:
        test_dir = f"/data/benchmarks/ten_tests/{task_id}"
        try:
            if os.path.exists(test_dir):
                shutil.rmtree(test_dir)
                logging.info(f"Deleted directory for test '{task_id}'")
        except Exception as e:
            # Log error but continue - files might already be gone
            logging.warning(f"Could not delete directory {test_dir}: {e}")
            file_deletion_errors.append({"task_id": task_id, "error": str(e)})

    # Delete from database in batch - much faster!
    result = await db.delete_test_cases_batch(task_ids)

    if not result["success"]:
        return JSONResponse(
            status_code=500,
            content={
                "error": "Failed to delete test cases from database",
                "deleted_count": 0,
            },
        )

    # Log the operation
    tag_match = "ALL" if require_all else "ANY"
    deleted_count = result["deleted_count"]
    logging.info(
        f"Batch deleted {deleted_count} test cases with {tag_match} tags: {tags}"
    )

    # Apply file path fix to all deleted test cases before returning
    for test_case in test_cases_to_delete:
        fix_file_paths(test_case)

    return JSONResponse(
        content={
            "success": True,
            "message": f"Deleted {deleted_count} test cases with {tag_match} of tags: {tags}",
            "deleted_count": deleted_count,
            "deleted_tests": test_cases_to_delete,
            "file_deletion_errors": file_deletion_errors
            if file_deletion_errors
            else None,
        }
    )


async def read_file_async(file_path):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: open(file_path, "rb").read())


async def prepare_test_files(test_case):
    task_id = test_case["task_id"]
    folder_name = task_id.replace("_", " ")

    files_to_add = []

    files_to_add.append(
        (f"{folder_name}/prompt.txt", test_case.get("user_query", "").encode())
    )

    tags = test_case.get("tags", [])
    tags_content = ", ".join(tags) if tags else ""
    files_to_add.append((f"{folder_name}/tags.txt", tags_content.encode()))

    if "golden_query" in test_case and test_case["golden_query"]:
        files_to_add.append(
            (f"{folder_name}/golden_query.txt", test_case["golden_query"].encode())
        )

    read_tasks = []
    file_paths_to_read = []

    if test_case.get("initial_file"):
        file_path = f"/data/benchmarks{test_case['initial_file']}"
        if os.path.exists(file_path):
            original_name = os.path.basename(file_path)
            if not any(
                kw in original_name.lower() for kw in ["init", "blank", "empty"]
            ):
                name_parts = original_name.rsplit(".", 1)
                if len(name_parts) == 2:
                    original_name = f"{name_parts[0]}_init.{name_parts[1]}"
                else:
                    original_name = f"{original_name}_init"
            file_paths_to_read.append((f"{folder_name}/{original_name}", file_path))
            read_tasks.append(read_file_async(file_path))

    if test_case.get("reference_file"):
        file_path = f"/data/benchmarks{test_case['reference_file']}"
        if os.path.exists(file_path):
            original_name = os.path.basename(file_path)
            if not any(kw in original_name.lower() for kw in ["golden", "complete"]):
                name_parts = original_name.rsplit(".", 1)
                if len(name_parts) == 2:
                    original_name = f"golden_{name_parts[0]}.{name_parts[1]}"
                else:
                    original_name = f"golden_{original_name}"
            file_paths_to_read.append((f"{folder_name}/{original_name}", file_path))
            read_tasks.append(read_file_async(file_path))

    for supp_file_path in test_case.get("supplementary_files", []):
        file_path = f"/data/benchmarks{supp_file_path}"
        if os.path.exists(file_path):
            original_name = os.path.basename(file_path)
            file_paths_to_read.append((f"{folder_name}/{original_name}", file_path))
            read_tasks.append(read_file_async(file_path))

    if read_tasks:
        file_contents = await asyncio.gather(*read_tasks)
        for (zip_path, _), content in zip(file_paths_to_read, file_contents):
            files_to_add.append((zip_path, content))

    return files_to_add


def add_test_to_zip(zip_file, test_case):
    """
    Add a single test case to a zip file with proper folder structure.
    This is the core function used by both single and batch exports.
    """
    task_id = test_case["task_id"]
    # Create folder name (replace underscores with spaces)
    folder_name = task_id.replace("_", " ")

    # 1. Add prompt.txt with the user query
    prompt_content = test_case.get("user_query", "")
    zip_file.writestr(f"{folder_name}/prompt.txt", prompt_content)

    # 2. Add tags.txt with comma-separated tags
    tags = test_case.get("tags", [])
    tags_content = ", ".join(tags) if tags else ""
    zip_file.writestr(f"{folder_name}/tags.txt", tags_content)

    # 3. Add golden_query.txt if it exists
    if "golden_query" in test_case and test_case["golden_query"]:
        zip_file.writestr(f"{folder_name}/golden_query.txt", test_case["golden_query"])

    # 4. Add initial file if it exists
    if test_case.get("initial_file"):
        file_path = f"/data/benchmarks{test_case['initial_file']}"
        if os.path.exists(file_path):
            # Get original filename
            original_name = os.path.basename(file_path)
            # Ensure it has a keyword like "init" in the name for consistency
            if not any(
                kw in original_name.lower() for kw in ["init", "blank", "empty"]
            ):
                name_parts = original_name.rsplit(".", 1)
                if len(name_parts) == 2:
                    original_name = f"{name_parts[0]}_init.{name_parts[1]}"
                else:
                    original_name = f"{original_name}_init"

            with open(file_path, "rb") as f:
                zip_file.writestr(f"{folder_name}/{original_name}", f.read())

    # 5. Add golden/reference file
    if test_case.get("reference_file"):
        file_path = f"/data/benchmarks{test_case['reference_file']}"
        if os.path.exists(file_path):
            # Get original filename and ensure it has "golden" in name
            original_name = os.path.basename(file_path)
            if not any(kw in original_name.lower() for kw in ["golden", "complete"]):
                # If it doesn't have golden/complete, add it
                name_parts = original_name.rsplit(".", 1)
                if len(name_parts) == 2:
                    original_name = f"golden_{name_parts[0]}.{name_parts[1]}"
                else:
                    original_name = f"golden_{original_name}"

            with open(file_path, "rb") as f:
                zip_file.writestr(f"{folder_name}/{original_name}", f.read())

    # 6. Add supplementary files
    for supp_file_path in test_case.get("supplementary_files", []):
        file_path = f"/data/benchmarks{supp_file_path}"
        if os.path.exists(file_path):
            original_name = os.path.basename(file_path)
            with open(file_path, "rb") as f:
                zip_file.writestr(f"{folder_name}/{original_name}", f.read())


@test_handler_router.get("/export-test/{task_id}")
async def export_test_case(
    task_id: str,
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None, description="JWT token for browser file access"),
):
    """Export a test case as a zip file with the proper folder structure

    Supports authentication via:
    - Authorization header (Bearer token or ApiKey)
    - Query parameter 'token' (for direct browser links)
    """
    # Require authentication (supports both header and query param)
    try:
        require_auth(authorization, token)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import io
    import zipfile

    from fastapi.responses import StreamingResponse

    # Get test case from database
    test_case = await db.get_test_case(task_id)
    if not test_case:
        return JSONResponse(
            status_code=404, content={"error": f"Test case '{task_id}' not found"}
        )

    # Create a BytesIO object to hold the zip file in memory
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        add_test_to_zip(zip_file, test_case)

    # Reset buffer position to beginning
    zip_buffer.seek(0)

    # Return the zip file as a streaming response
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={task_id}.zip"},
    )


@test_handler_router.post("/regenerate-golden-diffs")
async def regenerate_golden_diffs(
    test_ids: Optional[List[str]] = Form(None),
    authorization: Optional[str] = Header(None),
):
    """
    Regenerate golden diffs for existing tests

    Args:
        test_ids: Optional list of specific test IDs to regenerate.
                 If not provided, regenerates for all tests.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Get task IDs to process
    if test_ids:
        # Use provided IDs
        task_ids = test_ids
    else:
        # Get all test cases and extract their IDs
        tests = await db.get_all_test_cases()
        task_ids = [test.get("task_id") for test in tests if test.get("task_id")]

    # Spawn all Modal functions in parallel
    modal_func = modal.Function.from_name(
        get_shortcut_runner_app_name(), "process_golden_diff_for_task"
    )
    handles = []

    for task_id in task_ids:
        # Spawn the function without waiting
        handle = modal_func.spawn(task_id)
        handles.append(handle)
        logging.info(f"Spawned golden diff generation for task '{task_id}'")

    # Wait for all results to complete
    results = []
    for handle in handles:
        try:
            result = handle.get()
            results.append(result)
        except Exception as e:
            logging.error(f"Failed to get result from Modal function: {e}")
            # Create a minimal error result
            results.append(
                {
                    "task_id": "unknown",
                    "success": False,
                    "golden_diff": None,
                    "error": str(e),
                }
            )

    # Process results
    updated = []
    failed = []
    skipped = []

    for result in results:
        task_id = result.get("task_id", "unknown")

        if result.get("success"):
            updated.append({"task_id": task_id, "diff": result.get("golden_diff")})
        else:
            error = result.get("error", "Unknown error")
            if "Missing initial_file or reference_file" in error:
                skipped.append({"task_id": task_id, "reason": error})
            else:
                failed.append({"task_id": task_id, "error": error})

    return JSONResponse(
        content={
            "success": True,
            "message": f"Updated {len(updated)} diffs, {len(failed)} failed, {len(skipped)} skipped",
            "updated": updated,
            "failed": failed,
            "skipped": skipped,
            "total_processed": len(task_ids),
        }
    )


@test_handler_router.post("/export-tests-by-tags")
async def export_tests_by_tags(
    tags: List[str] = Form(...),
    require_all: bool = Form(False),
    authorization: Optional[str] = Header(None),
):
    """
    Export multiple test cases that match tags as a single zip file

    Args:
        tags: List of tags to match
        require_all: If True, export only cases that have ALL tags.
                    If False, export cases that have ANY of the tags.
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import io
    import zipfile

    from fastapi.responses import StreamingResponse

    # Get test cases that match the tags
    test_cases = await db.get_test_cases_paginated(tags=tags, page_size=10000)

    if not test_cases:
        return JSONResponse(
            status_code=404,
            content={"error": "No test cases found with the specified tags"},
        )

    file_prep_tasks = [prepare_test_files(test_case) for test_case in test_cases]
    all_files = await asyncio.gather(*file_prep_tasks)

    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for files_to_add in all_files:
            for zip_path, content in files_to_add:
                zip_file.writestr(zip_path, content)

    zip_buffer.seek(0)

    tag_str = "_".join(tags[:3])
    if len(tags) > 3:
        tag_str += f"_and_{len(tags) - 3}_more"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=tests_{tag_str}.zip"},
    )
