"""
modal deploy benchmarking/spreadsheet_bench_proxy.py --env longdev
"""

import io
import json
import zipfile
from datetime import datetime, timezone
from typing import List, Optional

import modal
import requests
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = modal.App(name="external-benchmark-api")
MAIN_API = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"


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


@app.function(
    image=modal.Image.debian_slim(python_version="3.12")
    .pip_install_from_pyproject("pyproject.toml")
    .pip_install(
        "websockets>=11.0.0",
        "python-multipart",  # Required for FastAPI multipart/form-data
        "fastapi>=0.116.0",
    ),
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


@v1_router.post("/jobs", tags=["v1"], response_model=JobSubmitResponse, status_code=202)
async def submit_benchmark_job(
    tasks_json: UploadFile = File(..., description="JSON file with task definitions"),
    files: List[UploadFile] = File(default=[], description="Excel input files"),
) -> JobSubmitResponse:
    """
    Submit a benchmark job with task definitions and input files.

    The tasks.json should contain an array of task definitions:
    [
        {
            "task_id": "task_001",
            "query": "Calculate Q3 revenue by region",
            "input_file": "input_001.xlsx"  // optional, references file in this request
        },
        ...
    ]

    Note: Task IDs will automatically have timestamps appended.
    All tasks are automatically tagged with "external_benchmark_api".
    """
    try:
        # Parse tasks.json
        tasks_content = await tasks_json.read()
        tasks = json.loads(tasks_content)

        if not isinstance(tasks, list):
            raise HTTPException(
                status_code=400,
                detail="tasks.json must contain an array of task definitions",
            )

        # Create a mapping of filename -> file content
        file_map = {}
        for file in files:
            content = await file.read()
            file_map[file.filename] = content

        # Generate timestamp for this batch
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

        # Create test cases for each task
        created_task_ids = []
        failed_tasks = []

        for task in tasks:
            task_id_base = task.get("task_id")
            query = task.get("query")
            input_file_ref = task.get("input_file")

            if not task_id_base or not query:
                failed_tasks.append({"task": task, "error": "Missing task_id or query"})
                continue

            # Append timestamp to task_id
            task_id = f"{task_id_base}_{timestamp}"

            # Prepare multipart form data for create-test endpoint
            form_data = {
                "task_id": task_id,
                "user_query": query,
                "tags": ["external_benchmark_api"],  # Automatically add tag
            }

            files_to_upload = {}

            # Add input file if referenced
            if input_file_ref and input_file_ref in file_map:
                files_to_upload["initial_file"] = (
                    input_file_ref,
                    io.BytesIO(file_map[input_file_ref]),
                )

            # Create test case
            try:
                resp = requests.post(
                    f"{MAIN_API}/create-test",
                    data=form_data,
                    files=files_to_upload if files_to_upload else None,
                )

                if resp.status_code == 200:
                    created_task_ids.append(task_id)
                else:
                    failed_tasks.append({"task_id": task_id_base, "error": resp.json()})
            except Exception as e:
                failed_tasks.append({"task_id": task_id_base, "error": str(e)})

        if not created_task_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to create any test cases: {failed_tasks}",
            )

        # Start benchmark with created task IDs
        benchmark_resp = requests.post(
            f"{MAIN_API}/start-benchmark",
            json={
                "tests": {task_id: 1 for task_id in created_task_ids},
                "programmatic_only": True,  # Default to programmatic-only for external API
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

    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=400, detail=f"Invalid JSON in tasks.json: {str(e)}"
        )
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
        completed_programmatic = data.get("completed_programmatic", 0)

        # For programmatic-only jobs, we only care about programmatic completion
        completed_tasks = completed_programmatic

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

        # Get programmatic scores (will include all completed tasks)
        scores_resp = requests.get(f"{MAIN_API}/runs/{job_id}/programmatic-scores")
        if scores_resp.status_code != 200:
            # If no scores yet, return empty zip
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

        scores_data = scores_resp.json()

        # Create in-memory zip file
        zip_buffer = io.BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            # Download each output file and add to zip
            for score in scores_data.get("programmatic_scores", []):
                task_id = score.get("task_id", "")
                metadata = score.get("metadata", {})
                output_file_path = metadata.get("output_file", "")

                # Download output file if available
                if output_file_path:
                    try:
                        file_resp = requests.get(f"{MAIN_API}/files/{output_file_path}")
                        if file_resp.status_code == 200:
                            zip_file.writestr(
                                f"output_{task_id}.xlsx", file_resp.content
                            )
                    except Exception as e:
                        print(f"Failed to download output file for {task_id}: {e}")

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
