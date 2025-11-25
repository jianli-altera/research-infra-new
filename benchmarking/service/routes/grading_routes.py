"""
Grading routes for benchmark UI.
Handles saving and retrieving grading data for benchmark tasks.
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from benchmarking.service.auth import require_auth, AuthenticationError
from benchmarking.service.database import BenchmarkDatabase

grading_router = APIRouter(prefix="/grading", tags=["grading"])

# API key for Google Sheets access (simple security)
SHEETS_API_KEY = "GCP_BRIDGE_KEY"  # Uses same secret as before


class GradingData(BaseModel):
    environment: str
    tester_name: str
    benchmark_id: str
    task_id: str
    run_number: int
    tags: list
    tabs_graded: int
    accuracy_completeness_score: int
    accuracy_cell_contents_score: int
    accuracy_cell_placement_score: int
    accuracy_comments: str
    format_column_widths_score: int
    format_alignment_score: int
    format_decimal_places_score: int
    format_colors_score: int
    format_negative_numbers_score: int
    format_thousands_separator_score: int
    format_comments: str


@grading_router.get("")
async def get_grading(
    benchmark_id: str,
    task_id: Optional[str] = None,
    run_number: Optional[int] = None,
    tester_name: Optional[str] = None,
    authorization: Optional[str] = Header(None),
):
    """
    Get grading data.
    - If only benchmark_id provided: return grading counts grouped by task/run
    - If all params provided: return specific grading data
    """
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    db = BenchmarkDatabase()

    # Bulk fetch: only benchmark_id provided
    if not task_id and run_number is None and not tester_name:
        return await db.get_grading_bulk(benchmark_id)

    # Single grading fetch: all parameters required
    if not task_id or run_number is None or not tester_name:
        raise HTTPException(
            status_code=400,
            detail="Missing required parameters for single grading fetch",
        )

    return await db.get_grading_single(benchmark_id, task_id, run_number, tester_name)


@grading_router.post("")
async def save_grading(
    grading_data: GradingData,
    authorization: Optional[str] = Header(None),
):
    """Save or update grading data using UPSERT"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    db = BenchmarkDatabase()
    result = await db.save_grading(grading_data.model_dump())
    return result


# Google Sheets Integration Endpoints


class QueryRequest(BaseModel):
    api_key: str
    query: str


@grading_router.post("/query")
async def execute_query(
    request: QueryRequest,
    authorization: Optional[str] = Header(None),
):
    """Execute read-only SQL query (for Google Sheets)"""
    # Require authentication
    try:
        require_auth(authorization)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    import os

    # Validate API key
    if request.api_key != os.getenv(SHEETS_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")

    # Basic SQL injection protection - only allow SELECT
    query_upper = request.query.strip().upper()
    if not query_upper.startswith("SELECT"):
        raise HTTPException(status_code=400, detail="Only SELECT queries allowed")

    # Block dangerous keywords
    dangerous = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "CREATE", "TRUNCATE"]
    if any(keyword in query_upper for keyword in dangerous):
        raise HTTPException(status_code=400, detail="Query contains forbidden keywords")

    try:
        db = BenchmarkDatabase()
        result = await db.execute_raw_query(request.query)
        return result
    except Exception as e:
        return {"error": str(e), "rows": []}


@grading_router.get("/health")
async def health_check():
    """Health check for Google Sheets"""
    try:
        db = BenchmarkDatabase()
        # Simple query to verify connection
        result = await db.execute_raw_query("SELECT 1 as test")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
