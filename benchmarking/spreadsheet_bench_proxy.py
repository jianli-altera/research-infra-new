"""
modal deploy benchmarking/spreadsheet_bench_proxy.py --env longdev
"""

from typing import Any, Dict, List, Optional

import modal
import requests
from deployment.image import image
from fastapi import APIRouter, FastAPI, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = modal.App(name="spreadsheet-bench-proxy")
MAIN_API = "https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run"


class StartJobRequest(BaseModel):
    tags: List[str]
    repeat_count: int = 1


class StartJobResponse(BaseModel):
    job_id: str
    spawned: List[str]
    failed: List[Dict[str, Any]]
    total_runs: int


class JobStatusResponse(BaseModel):
    job_id: str
    total_tasks: int
    completed_tasks: int


class TaskResult(BaseModel):
    task_id: str
    status: str
    success: bool
    output_file: str
    total_time_ms: int


class JobResultsResponse(BaseModel):
    job_id: str
    results: List[TaskResult]
    count: int


class RegisterTaskResponse(BaseModel):
    success: bool
    test_case: Dict[str, Any]
    message: str


@app.function(image=image, min_containers=1, timeout=1800)
@modal.asgi_app()
def shortcut_proxy_api():
    web_app = FastAPI(title="Shortcut Proxy API")
    web_app.include_router(benchmark_router)
    return web_app


benchmark_router = APIRouter()


@benchmark_router.post(
    "/jobs/start-job", tags=["jobs"], response_model=StartJobResponse
)
async def start_job(request: StartJobRequest) -> StartJobResponse:
    resp = requests.post(
        f"{MAIN_API}/start-benchmark",
        json={
            "tags": request.tags,
            "repeat_count": request.repeat_count,
        },
    )
    data = resp.json()
    return StartJobResponse(
        job_id=data["request_id"],
        spawned=data["spawned"],
        failed=data["failed"],
        total_runs=data["total_runs"],
    )


@benchmark_router.get(
    "/jobs/{job_id}/status", tags=["jobs"], response_model=JobStatusResponse
)
async def get_job_status(job_id: str) -> JobStatusResponse:
    resp = requests.get(f"{MAIN_API}/runs/{job_id}/status")
    data = resp.json()
    completed_tasks = data.get("completed_stage1", 0) + data.get(
        "completed_programmatic", 0
    )
    return JobStatusResponse(
        job_id=data["run_id"],
        total_tasks=data["total_tasks"],
        completed_tasks=completed_tasks,
    )


@benchmark_router.get(
    "/jobs/{job_id}/results", tags=["jobs"], response_model=JobResultsResponse
)
async def get_job_results(job_id: str) -> JobResultsResponse:
    resp = requests.get(f"{MAIN_API}/runs/{job_id}/programmatic-scores")
    data = resp.json()
    results = []
    for score in data.get("programmatic_scores", []):
        metadata = score.get("metadata", {})
        results.append(
            TaskResult(
                task_id=score.get("task_id", ""),
                status="completed" if score.get("score") is not None else "failed",
                success=score.get("score", 0) >= 5.0,
                output_file=metadata.get("output_file", ""),
                total_time_ms=metadata.get("execution_time_ms", 0),
            )
        )
    return JobResultsResponse(
        job_id=data["run_id"], results=results, count=len(results)
    )


@benchmark_router.post(
    "/register-task", tags=["util"], response_model=RegisterTaskResponse
)
async def register_task(
    task_id: str = Form(...),
    user_query: str = Form(...),
    tags: List[str] = Form(default=[]),
    initial_file: Optional[UploadFile] = File(None),
    golden_file: Optional[UploadFile] = File(None),
) -> RegisterTaskResponse:
    files = {}
    if initial_file:
        files["initial_file"] = (initial_file.filename, initial_file.file)
    if golden_file:
        files["golden_file"] = (golden_file.filename, golden_file.file)

    resp = requests.post(
        f"{MAIN_API}/create-test",
        data={"task_id": task_id, "user_query": user_query, "tags": tags},
        files=files if files else None,
    )
    return RegisterTaskResponse(**resp.json())


@benchmark_router.get("/files/{file_path:path}", tags=["util"])
async def get_file(file_path: str):
    resp = requests.get(f"{MAIN_API}/files/{file_path}", stream=True)
    return StreamingResponse(
        resp.iter_content(chunk_size=8192),
        media_type=resp.headers.get("content-type", "application/octet-stream"),
    )