from typing import Optional

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse, StreamingResponse

from benchmarking.service.auth import AuthenticationError, require_auth

# Create router instance
visualization_router = APIRouter()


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
        "run_benchmark_task",
        "run_verification",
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
