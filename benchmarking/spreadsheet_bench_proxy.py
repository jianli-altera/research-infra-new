"""
modal profile activate shortcut && modal deploy benchmarking/spreadsheet_bench_proxy.py --env longdev
"""

import asyncio
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import List, Optional

import httpx
import modal
import requests
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from fundamental_ocean.modal_utils.app_names import create_env_secret
from benchmarking.deployment.modal_constants import (
    BENCHMARK_SERVICE,
    EXTERNAL_BENCHMARK_API,
)
from benchmarking.deployment.modal_utils import get_app_name, get_modal_url

EXTERNAL_API_TAG = "external_benchmark_api"

# Use environment-aware app naming
APP_NAME = get_app_name(EXTERNAL_BENCHMARK_API)
app = modal.App(name=APP_NAME)

# Dynamically construct benchmark-service URL based on environment
# In dev: https://shortcut-longdev--{username}-benchmark-service-benchmark-api.modal.run
# In prod: https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run
MAIN_API = get_modal_url(BENCHMARK_SERVICE, "benchmark-api")


# API Models
class TaskDefinitionInput(BaseModel):
    task_id: str
    query: str
    input_file: Optional[str] = None  # references file in same request


class JobSubmitResponse(BaseModel):
    job_id: str
    status: str
    created_at: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str  # queued | running | completed | failed
    created_at: str
    completed_at: Optional[str] = None
    total_tasks: int
    completed_tasks: int


class TaskCreateRequest(BaseModel):
    task_id: str
    query: str


class TaskCreateResponse(BaseModel):
    task_id: str
    created_at: str


class BenchmarkStartRequest(BaseModel):
    task_ids: List[str]


@app.function(
    image=modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject("benchmarking/pyproject.toml")
    .pip_install_from_pyproject("fundamental-ocean/pyproject.toml")
    .pip_install(
        "websockets>=11.0.0",
        "python-multipart",  # Required for FastAPI multipart/form-data
        "fastapi>=0.116.0",
        "httpx>=0.24.0",
    )
    .add_local_python_source("fundamental_ocean")
    .add_local_python_source("benchmarking"),
    secrets=create_env_secret(),
    min_containers=1,
    timeout=1800,
)
@modal.asgi_app()
def main():
    web_app = FastAPI(title="Spreadsheet Benchmark Proxy API")
    web_app.include_router(v1_router)
    return web_app


# v1 API Router
v1_router = APIRouter(prefix="/v1/benchmark")


# ============================================================================
# API ENDPOINTS
# ============================================================================


@v1_router.post(
    "/tasks", tags=["v1"], response_model=TaskCreateResponse, status_code=201
)
async def create_task(
    task_id: str = File(..., description="Task ID"),
    query: str = File(..., description="Query for the task"),
    input_file: Optional[UploadFile] = File(
        None, description="Optional Excel input file"
    ),
) -> TaskCreateResponse:
    """
    Create a single task with optional file upload.

    Task ID will automatically have a timestamp appended.
    Task is automatically tagged with "external_benchmark_api".
    """
    try:
        # Generate timestamp
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        full_task_id = f"{task_id}_{timestamp}"

        # Prepare form data
        form_data = {
            "task_id": full_task_id,
            "user_query": query,
            "tags": [EXTERNAL_API_TAG],
        }

        files_to_upload = {}

        # Add input file if provided
        if input_file:
            content = await input_file.read()
            files_to_upload["initial_file"] = (
                input_file.filename,
                io.BytesIO(content),
            )

        # Create test case
        resp = requests.post(
            f"{MAIN_API}/create-test",
            data=form_data,
            files=files_to_upload if files_to_upload else None,
        )

        if resp.status_code != 200:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to create task: {resp.text}",
            )

        return TaskCreateResponse(
            task_id=full_task_id,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


@v1_router.post(
    "/jobs/start", tags=["v1"], response_model=JobSubmitResponse, status_code=202
)
async def start_benchmark() -> JobSubmitResponse:
    """
    Start a benchmark with all tasks tagged with "external_benchmark_api".
    """
    try:
        # Start benchmark with tag filter
        benchmark_resp = requests.post(
            f"{MAIN_API}/start-benchmark",
            json={
                "tags": [EXTERNAL_API_TAG],
                "require_all_tags": True,
                "programmatic_only": True,
                "agent_mode": "spreadsheetbench-agent",
                "target_url": "https://dev.tryshortcut.ai",
                "model": "claude-sonnet-4-5-20250929",
                "pr_link": "",
                "num_verification_runs": 1,
            },
        )

        if benchmark_resp.status_code != 200:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to start benchmark: {benchmark_resp.text}",
            )

        benchmark_data = benchmark_resp.json()
        job_id = benchmark_data["request_id"]

        return JobSubmitResponse(
            job_id=job_id,
            status="queued",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


@v1_router.get("/jobs/{job_id}", tags=["v1"], response_model=JobStatusResponse)
async def get_job_status_v1(job_id: str) -> JobStatusResponse:
    """Get the status of a benchmark job."""
    try:
        resp = requests.get(f"{MAIN_API}/runs/{job_id}/status")

        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        resp.raise_for_status()
        data = resp.json()

        # Determine overall status
        total_tasks = data.get("total_tasks", 0)
        completed_stage1 = data.get("completed_stage1", 0)

        # For programmatic-only jobs, we only care about stage1 completion
        completed_tasks = completed_stage1

        if completed_tasks == 0:
            status = "queued"
        elif completed_tasks < total_tasks:
            status = "running"
        elif completed_tasks >= total_tasks:
            status = "completed"
        else:
            status = "running"

        # Parse timestamps if available
        created_at = data.get("created_at", datetime.now(timezone.utc).isoformat())
        completed_at = None
        if status == "completed":
            completed_at = data.get(
                "completed_at", datetime.now(timezone.utc).isoformat()
            )

        return JobStatusResponse(
            job_id=job_id,
            status=status,
            created_at=created_at,
            completed_at=completed_at,
            total_tasks=total_tasks,
            completed_tasks=completed_tasks,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to get job status: {str(e)}"
        )


@v1_router.get("/jobs/{job_id}/results", tags=["v1"])
async def download_job_results(job_id: str):
    """
    Download available output files as a zip file.
    Returns all files that have been completed so far.
    """
    try:
        # Check if job exists
        status_resp = requests.get(f"{MAIN_API}/runs/{job_id}/status")
        if status_resp.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        # Get run details (will include all completed tasks)
        run_resp = requests.get(
            f"{MAIN_API}/runs/{job_id}",
            params={"include_metadata": False, "bypass_cache": False},
        )
        if run_resp.status_code != 200:
            # If run not found or error, return empty zip
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                pass  # Empty zip
            zip_buffer.seek(0)
            return StreamingResponse(
                io.BytesIO(zip_buffer.getvalue()),
                media_type="application/zip",
                headers={
                    "Content-Disposition": f"attachment; filename={job_id}_results.zip"
                },
            )

        run_data = run_resp.json()

        # Create in-memory zip file
        zip_buffer = io.BytesIO()

        # Download files concurrently with semaphore
        async def download_file(client, task_id, output_file_path, semaphore):
            async with semaphore:
                try:
                    url = f"{MAIN_API}/files/{output_file_path}"
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        return (task_id, resp.content)
                except Exception as e:
                    print(f"Failed to download output file for {task_id}: {e}")
            return None

        async def download_all_files():
            semaphore = asyncio.Semaphore(20)
            async with httpx.AsyncClient(timeout=60.0) as client:
                tasks = []
                for task in run_data.get("tasks", []):
                    task_id = task.get("task_id", "")
                    output_file_path = task.get("output_file", "")
                    if output_file_path:
                        tasks.append(
                            download_file(client, task_id, output_file_path, semaphore)
                        )
                return await asyncio.gather(*tasks)

        results = await download_all_files()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for result in results:
                if result:
                    task_id, content = result
                    zip_file.writestr(f"output_{task_id}.xlsx", content)

        # Prepare response
        zip_buffer.seek(0)

        return StreamingResponse(
            io.BytesIO(zip_buffer.getvalue()),
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename={job_id}_results.zip"
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate results: {str(e)}"
        )


@v1_router.get("/jobs/{job_id}/conversations", tags=["v1"])
async def download_job_conversations(job_id: str):
    """
    Download conversation history for all tasks as a zip file.
    Each task's conversation is saved as a JSON file containing the full dialogue.
    """
    try:
        # Check if job exists
        status_resp = requests.get(f"{MAIN_API}/runs/{job_id}/status")
        if status_resp.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

        # Get run details with metadata (includes conversation_parts)
        run_resp = requests.get(
            f"{MAIN_API}/runs/{job_id}",
            params={"include_metadata": True, "bypass_cache": True},
        )
        if run_resp.status_code != 200:
            # If run not found or error, return empty zip
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                pass  # Empty zip
            zip_buffer.seek(0)
            return StreamingResponse(
                io.BytesIO(zip_buffer.getvalue()),
                media_type="application/zip",
                headers={
                    "Content-Disposition": f"attachment; filename={job_id}_conversations.zip"
                },
            )

        run_data = run_resp.json()

        # Create in-memory zip file
        zip_buffer = io.BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            # Extract conversation parts from each task
            for task in run_data.get("tasks", []):
                task_id = task.get("task_id", "")
                conversation_parts = task.get("conversation_parts", [])

                # Only add if conversation exists
                if conversation_parts:
                    try:
                        # Create a formatted conversation JSON
                        conversation_data = {
                            "task_id": task_id,
                            "share_link": task.get("share_link", ""),
                            "success": task.get("success", False),
                            "conversation": conversation_parts,
                        }

                        # Convert to formatted JSON string
                        conversation_json = json.dumps(conversation_data, indent=2)

                        # Add to zip
                        zip_file.writestr(
                            f"conversation_{task_id}.json", conversation_json
                        )
                    except Exception as e:
                        print(f"Failed to process conversation for {task_id}: {e}")

        # Prepare response
        zip_buffer.seek(0)

        return StreamingResponse(
            io.BytesIO(zip_buffer.getvalue()),
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename={job_id}_conversations.zip"
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate conversations: {str(e)}"
        )


@v1_router.delete("/tasks", tags=["v1"], status_code=204)
async def delete_tasks_by_tag():
    """
    Delete all tasks tagged with "external_benchmark_api".
    """
    try:
        # First, get all tasks with the tag
        resp = requests.post(
            f"{MAIN_API}/tests-by-tags",
            data={"tags": [EXTERNAL_API_TAG]},
        )

        if resp.status_code != 200:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to retrieve tasks: {resp.text}",
            )

        tasks = resp.json()

        # Delete each task concurrently with semaphore
        async def delete_task(client, task_id, semaphore):
            async with semaphore:
                try:
                    url = f"{MAIN_API}/delete-test/{task_id}"
                    resp = await client.delete(url)
                    if resp.status_code != 200:
                        print(f"Failed to delete task {task_id}: {resp.text}")
                except Exception as e:
                    print(f"Error deleting task {task_id}: {e}")

        async def delete_all_tasks():
            semaphore = asyncio.Semaphore(20)
            async with httpx.AsyncClient(timeout=60.0) as client:
                delete_tasks = []
                for task in tasks:
                    task_id = task.get("task_id", "")
                    if task_id:
                        delete_tasks.append(delete_task(client, task_id, semaphore))
                await asyncio.gather(*delete_tasks)

        await delete_all_tasks()

        return None

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")


@v1_router.get("/tasks", tags=["v1"])
async def get_tasks_by_tag():
    """
    Get all tasks tagged with "external_benchmark_api".
    """
    try:
        resp = requests.post(
            f"{MAIN_API}/tests-by-tags",
            data={"tags": [EXTERNAL_API_TAG]},
        )

        if resp.status_code != 200:
            print(f"Failed to retrieve tasks: {resp}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to retrieve tasks: {resp.text}",
            )

        return resp.json()

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")
