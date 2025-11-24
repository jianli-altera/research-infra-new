import csv
import io
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Header, Query
from fastapi.responses import JSONResponse, StreamingResponse

from benchmarking.service.auth import AuthenticationError, require_auth
from benchmarking.service.database import BenchmarkDatabase

# Create router instance
visualization_router = APIRouter()


@visualization_router.get("/runs/{benchmark_id}/task-details-csv")
async def get_task_details_csv(
    benchmark_id: str,
    api_url: str = Query(
        ...,
        description="Base API URL for file links (must match MODAL_API_BASE_URL from frontend)",
    ),
    authorization: Optional[str] = Header(None),
):
    """
    Generate CSV report with detailed task information for a benchmark run.

    Args:
        benchmark_id: The benchmark run ID
        api_url: Base API URL for constructing file links (required - should be MODAL_API_BASE_URL from frontend)

    Returns CSV with columns:
    - task_name: Task ID
    - benchmark_score: Score from programmatic validation
    - baseline_score: Latest baseline score
    - task_query: User query from test case
    - input_file_url: URL to initial file
    - output_file_url: URL to agent output
    - golden_file_url: URL to reference file
    - trace_url: LangSmith trace URL for the longcut run
    - programmatic_details_file: Path to annotated/colored output file
    - programmatic_details_share_link: Public shareable link to annotated file
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    db = BenchmarkDatabase()

    try:
        # Batch fetch all required data
        programmatic_scores = await db.get_programmatic_scores(run_id=benchmark_id)

        if not programmatic_scores:
            return JSONResponse(
                status_code=404,
                content={
                    "error": f"No programmatic scores found for benchmark {benchmark_id}"
                },
            )

        # Extract unique task IDs and batch fetch test cases
        task_ids = list(
            set(
                score.get("original_task_id") or score.get("task_id")
                for score in programmatic_scores
            )
        )
        test_cases_map = await db.get_test_cases_by_ids(task_ids)

        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(
            [
                "task_name",
                "benchmark_score",
                "task_query",
                "input_file_url",
                "output_file_url",
                "golden_file_url",
                "trace_url",
                "programmatic_details_file",
                "programmatic_details_share_link",
            ]
        )

        # Process each task sequentially
        for task_score in programmatic_scores:
            task_id = task_score.get("original_task_id") or task_score.get("task_id")
            score = task_score.get("score", "")

            # Get test case details
            test_case = test_cases_map.get(task_id, {})
            user_query = (
                test_case.get("user_query", "").replace("\n", " ").replace("\r", " ")
            )
            initial_file = test_case.get("initial_file", "")
            reference_file = test_case.get("reference_file", "")

            # Build file URLs using api_url from frontend (should match MODAL_API_BASE_URL)
            input_url = (
                f"{api_url}/files//data/benchmarks/{quote(initial_file)}"
                if initial_file
                else ""
            )
            golden_url = (
                f"{api_url}/files//data/benchmarks/{quote(reference_file)}"
                if reference_file
                else ""
            )

            # Get output file from metadata
            metadata = task_score.get("metadata", {})
            output_file = metadata.get("output_file", "")
            output_url = f"{api_url}/files/{quote(output_file)}" if output_file else ""

            # Extract individual trial run_id from output_file path for LangSmith trace
            # Path format: /data/benchmark_runs/{benchmark_id}/{task_id}/{individual_run_id}/output.xlsx
            individual_run_id = ""
            trace_url = ""
            if output_file:
                try:
                    # Split path and extract the run_id (4th segment after split)
                    path_parts = output_file.split("/")
                    # Expected: ['', 'data', 'benchmark_runs', benchmark_id, task_id, run_id, 'output.xlsx']
                    if len(path_parts) >= 6 and path_parts[2] == "benchmark_runs":
                        individual_run_id = path_parts[5]
                        # Build LangSmith trace URL using the same format as LongcutCard.tsx line 536
                        trace_url = (
                            f"https://smith.langchain.com/o/41811a76-9a59-4ac5-8510-83250ff90014/projects/p/58287e7b-8026-4886-89df-97f92d61024c"
                            f"?searchModel=%7B%22filter%22%3A%22and%28eq%28is_root%2C+true%29%2C+and%28eq%28metadata_key%2C+%5C%22client_id%5C%22%29%2C+eq%28metadata_value%2C+%5C%22{individual_run_id}%5C%22%29%29%29%22%7D"
                            f"&columnVisibilityModel=%7B%22feedback_stats%22%3Afalse%2C%22reference_example%22%3Afalse%2C%22inputs%22%3Atrue%2C%22outputs%22%3Atrue%2C%22error%22%3Atrue%2C%22start_time%22%3Atrue%2C%22latency%22%3Atrue%2C%22in_dataset%22%3Afalse%2C%22last_queued_at%22%3Afalse%2C%22total_tokens%22%3Atrue%2C%22total_cost%22%3Afalse%2C%22first_token_time%22%3Atrue%2C%22tags%22%3Afalse%2C%22metadata%22%3Atrue%2C%22reference_example_id%22%3Afalse%7D"
                            f"&timeModel=%7B%22duration%22%3A%227d%22%7D"
                        )
                except (IndexError, AttributeError):
                    # Handle cases where path format is unexpected
                    pass

            # Extract programmatic details from metadata (saved in main.py line 1374-1375)
            programmatic_details = metadata.get("programmatic_details", "")
            programmatic_share_link = metadata.get("details_share_link", "")

            # Write row
            writer.writerow(
                [
                    task_id,
                    score,
                    user_query,
                    input_url,
                    output_url,
                    golden_url,
                    trace_url,
                    programmatic_details,
                    programmatic_share_link,
                ]
            )

        # Get CSV content and prepare response
        csv_content = output.getvalue()
        output.close()

        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=benchmark_{benchmark_id}_details.csv"
            },
        )

    except Exception as e:
        return JSONResponse(
            status_code=500, content={"error": f"Failed to generate CSV: {str(e)}"}
        )


def _get_modal_function_stats():
    """
    Helper function to fetch modal function statistics.

    Returns:
        Tuple of (results dict, errors dict)
    """
    import modal

    from benchmarking.service.constants import get_shortcut_runner_app_name

    # List of modal functions to track
    function_names = [
        "run_shortcut",
        "run_longcut",
        "verification",
        "summarize_programmatic_score",
    ]

    results = {}
    errors = {}

    for name in function_names:
        try:
            f = modal.Function.from_name(get_shortcut_runner_app_name(), name)
            stats = f.get_current_stats()

            # Convert FunctionStats object to dict
            results[name] = {
                "backlog": stats.backlog,
                "num_total_runners": stats.num_total_runners,
            }
        except Exception as e:
            # Track errors but continue getting stats for other functions
            errors[name] = str(e)

    return results, errors


@visualization_router.get("/modal-function-details")
async def get_modal_function_details(authorization: Optional[str] = Header(None)):
    """
    Return details of key modal functions in the app.

    Gets current statistics (queue and runner counts) for tracked Modal functions
    registered in the benchmarking app.

    Returns:
        JSON dict mapping function names to their current statistics
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    results, errors = _get_modal_function_stats()

    # Return results even if some functions failed
    response = {"functions": results}
    if errors:
        response["errors"] = errors

    return JSONResponse(content=response)


@visualization_router.get("/modal-function-details/stream")
async def stream_modal_function_details(authorization: Optional[str] = Header(None)):
    """
    Stream modal function statistics via Server-Sent Events (SSE).

    Returns real-time updates of Modal function statistics every 2 seconds.
    Client should use EventSource API to connect.

    Returns:
        SSE stream with JSON data events containing function statistics
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import asyncio
    import json

    async def event_generator():
        """Generate SSE events with modal function statistics."""
        try:
            while True:
                # Fetch current stats
                results, errors = _get_modal_function_stats()

                # Build response payload
                response = {"functions": results}
                if errors:
                    response["errors"] = errors

                # Format as SSE event
                # SSE format: "data: <json>\n\n"
                yield f"data: {json.dumps(response)}\n\n"

                # Wait 2 seconds before next update
                await asyncio.sleep(2)

        except asyncio.CancelledError:
            # Client disconnected, clean up gracefully
            yield f"data: {json.dumps({'status': 'closed'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable buffering in nginx
        },
    )


@visualization_router.get("/modal-url")
async def get_modal_url_endpoint(authorization: Optional[str] = Header(None)):
    """
    Return the URL of the Modal app.

    Returns:
        JSON dict with the Modal app URL
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    from benchmarking.service.main import get_modal_url

    url = get_modal_url()
    return JSONResponse(content={"modal_url": url})
