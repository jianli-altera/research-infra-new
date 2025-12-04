import mimetypes
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Header, Query
from fastapi.responses import FileResponse, JSONResponse

from benchmarking.service.auth import AuthenticationError, require_auth
from benchmarking.service.db.database import BenchmarkDatabase

helper_router = APIRouter()


def safe_join(directory: str, *pathnames: str) -> str | None:
    """Safely join paths, returning None if result escapes directory"""
    base = Path(directory).resolve()
    path = base.joinpath(*pathnames).resolve()
    if base in path.parents or base == path:
        return str(path)
    return None


@helper_router.get("/health")
async def health():
    """Health check endpoint with connection pool status"""
    pool_stats = BenchmarkDatabase.get_pool_stats()
    return {"status": "ok", "database_pool": pool_stats}


@helper_router.get("/files/{file_path:path}")
async def serve_file(
    file_path: str,
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None, description="JWT token for browser file access"),
):
    """Serve files from the GCP bucket through Modal

    Supports authentication via:
    - Authorization header (Bearer token or ApiKey)
    - Query parameter 'token' (for direct browser links)
    """

    # Require authentication (supports both header and query param)
    try:
        require_auth(authorization, token)
    except AuthenticationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    # Validate file extension
    allowed_extensions = {".webm", ".json", ".xlsx", ".pdf"}
    if Path(file_path).suffix.lower() not in allowed_extensions:
        return JSONResponse(status_code=400, content={"error": "File type not allowed"})

    # Remove /data prefix if present
    if file_path.startswith("/data/"):
        file_path = file_path[6:]  # Remove "/data/"
    elif file_path.startswith("data/"):
        file_path = file_path[5:]  # Remove "data/"

    # Use safe_join to prevent path traversal (breaks taint chain)
    safe_path = safe_join("/data", file_path)
    if not safe_path:
        return JSONResponse(status_code=400, content={"error": "Invalid file path"})

    # Check if file exists
    if not os.path.exists(safe_path):
        return JSONResponse(
            status_code=404, content={"error": f"File not found: {file_path}"}
        )

    # Determine content type
    content_type, _ = mimetypes.guess_type(safe_path)

    # Return the file
    return FileResponse(
        path=safe_path,
        media_type=content_type or "application/octet-stream",
        filename=Path(safe_path).name,
    )
