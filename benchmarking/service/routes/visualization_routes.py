import csv
import io
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import quote

from benchmarking.service.database import BenchmarkDatabase
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from benchmarking.type.event import ScoreDataPoint

# Create router instance
visualization_router = APIRouter()


class VisualizationResponse(BaseModel):
    """Response containing score data points and metadata"""

    data_points: List[ScoreDataPoint]
    available_tags: List[str]
    available_tasks: List[str]
    available_models: List[str]


@visualization_router.get("/visualization/scores")
async def get_benchmark_scores(
    task_id: Optional[str] = Query(None, description="Filter by specific task ID"),
    tags: Optional[List[str]] = Query(
        None, description="Filter by tags (OR operation)"
    ),
    model: Optional[str] = Query(None, description="Filter by model"),
    date_from: Optional[str] = Query(None, description="Start date (ISO format)"),
    date_to: Optional[str] = Query(None, description="End date (ISO format)"),
    days_back: int = Query(30, description="Number of days of historical data"),
    run_id: Optional[str] = Query(None, description="Filter by specific run ID"),
) -> JSONResponse:
    """
    Get benchmark score data for visualization.

    Fetches real data from the database by default.
    Falls back to dummy data if database is not available, empty, or use_dummy=True.
    Supports filtering by task, tags, model, and date range.
    """
    db = BenchmarkDatabase()

    all_data = []

    # Try to fetch real data from database first
    try:
        # Convert date strings to datetime objects
        from_date = None
        to_date = None

        if date_from:
            from_date = datetime.fromisoformat(date_from.replace("Z", "+00:00"))
        elif not date_to:
            # Default to days_back if no specific date range
            from_date = datetime.now(timezone.utc) - timedelta(days=days_back)

        if date_to:
            to_date = datetime.fromisoformat(date_to.replace("Z", "+00:00"))

        print(
            f"🔵 Fetching scores from database, task_id: {task_id}, model: {model}, tags: {tags}, date_from: {from_date}, date_to: {to_date}, run_id: {run_id}"
        )
        # Fetch from database
        db_results = await db.get_scores(
            task_id=task_id,
            date_from=from_date,
            date_to=to_date,
            model=model,
            tags=tags,
            run_id=run_id,
            limit=10000,  # Increased limit for better visualization
        )

        # Convert database results to our format
        for row in db_results:
            # Note: We don't have all TaskDefinition fields in the database,
            # so we'll use empty/default values for missing required fields
            data_point = ScoreDataPoint(
                # Required TaskDefinition fields (use defaults for missing)
                request_id=row["run_id"] or "",
                original_task_id=row["original_task_id"] or "",
                task_id=f"{row['original_task_id']}_{row.get('trial_number', 0)}",  # Construct task_id
                trial_number=row.get("trial_number", 0),
                num_verification_runs=1,  # Default value since not stored
                task_description="",  # Not stored in database
                spreadsheet_template_file="",  # Not stored in database
                reference_data_files=[],  # Not stored in database
                model=row["model"] or "unknown",
                tags=row["tags"] if row["tags"] else [],
                # ScoreDataPoint specific fields
                score=float(row["score"]),
                timestamp=row["timestamp"].isoformat()
                if isinstance(row["timestamp"], datetime)
                else row["timestamp"],
                verifier_run_number=row.get("verification_run_number", 0),
                execution_time_ms=row["execution_time_ms"],
                target_url=row["target_url"],
                golden_reason=row["golden_reason"],
                metadata={
                    "created_at": row.get("created_at", "").isoformat()
                    if isinstance(row.get("created_at"), datetime)
                    else row.get("created_at", ""),
                },
            )
            all_data.append(data_point)

        print(f"✅ Fetched {len(all_data)} scores from database")
    except Exception as e:
        print(f"❌ Error fetching from database: {e}")

    # Database query already applied filters, no need for additional filtering
    # unless we're using dummy data
    filtered_data = all_data

    # Extract unique values for filter options
    all_tags = set()
    all_tasks = set()
    all_models = set()

    for dp in all_data:
        all_tags.update(dp.tags)
        all_tasks.add(dp.original_task_id)
        all_models.add(dp.model)

    response = VisualizationResponse(
        data_points=filtered_data,
        available_tags=sorted(list(all_tags)),
        available_tasks=sorted(list(all_tasks)),
        available_models=sorted(list(all_models)),
    )

    return JSONResponse(content=response.model_dump())


@visualization_router.get("/visualization/baselines")
async def get_baselines(
    task_id: Optional[str] = Query(None, description="Filter by specific task ID"),
    tags: Optional[List[str]] = Query(
        None, description="Filter by tags (OR operation)"
    ),
    target_url: Optional[str] = Query(
        None, description="Will pull most recent scores for this target_url"
    ),
) -> JSONResponse:
    """
    Get baseline scores for tasks.

    Returns the most recent score for each task, optionally filtered by:
    - task_id: specific task
    - tags: tasks with any of the specified tags
    - target_url: scores for a specific deployment/model URL

    Returns a dictionary with task_id as key and score as value.
    """
    db = BenchmarkDatabase()
    baselines = await db.get_baselines(
        task_id=task_id, tags=tags, target_url=target_url
    )
    return JSONResponse(content=baselines)


@visualization_router.get("/runs/{benchmark_id}/task-details-csv")
async def get_task_details_csv(
    benchmark_id: str,
    api_url: str = Query(
        ...,
        description="Base API URL for file links (must match MODAL_API_BASE_URL from frontend)",
    ),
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

        baselines = await db.get_baselines()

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
                "baseline_score",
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
            baseline_score = baselines.get(task_id, "")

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
                    baseline_score,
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
