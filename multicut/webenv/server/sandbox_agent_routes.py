"""
Lightweight Agent Routes for Sandbox - In-Memory Implementation

This module provides agent API routes that run inside the sandbox container.
Unlike the full agent_proxy implementation, this uses simple in-memory storage
since everything runs in a single process.

No Modal primitives (Dict/Queue) are needed, avoiding authentication issues.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import AsyncGenerator, Dict

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

# In-memory storage (per sandbox instance)
tool_results: Dict[str, dict] = {}
custom_events_queues: Dict[str, asyncio.Queue] = {}

agent_router = APIRouter(prefix="/agents")


def get_or_create_queue(client_id: str) -> asyncio.Queue:
    """Get or create an asyncio queue for a client"""
    if client_id not in custom_events_queues:
        custom_events_queues[client_id] = asyncio.Queue()
    return custom_events_queues[client_id]


@agent_router.get("/")
async def root():
    """Root endpoint"""
    return {"version": "1.0.0-sandbox"}


@agent_router.post("/{tool_call_id}/exec")
async def post_result(tool_call_id: str, result: dict):
    """Agent posts the result of a tool execution here"""
    logger.info(f"Received result for tool_call_id {tool_call_id}")

    # Store result in memory
    tool_results[tool_call_id] = {
        "content": result.get("content"),
        "artifact": result.get("artifact"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    logger.info(f"Tool result stored for tool_call_id {tool_call_id}")
    return {"message": "Result sent"}


@agent_router.get("/{tool_call_id}/exec")
async def get_result(tool_call_id: str, timeout: int = 90):
    """Wait for tool execution result (blocking)"""
    logger.info(f"Waiting for result for tool call ID: {tool_call_id}")

    # Poll for result with timeout
    start_time = datetime.now()
    while (datetime.now() - start_time).total_seconds() < timeout:
        if tool_call_id in tool_results:
            result_data = tool_results.pop(tool_call_id)
            logger.info(f"Result received for tool call ID: {tool_call_id}")
            return {
                "content": result_data["content"],
                "artifact": result_data["artifact"],
            }

        await asyncio.sleep(0.5)  # Poll every 500ms

    raise HTTPException(
        status_code=408, detail=f"Timeout waiting for tool call {tool_call_id}"
    )


@agent_router.get("/{client_id}/events")
async def stream_events(client_id: str):
    """Stream custom events for a specific client via Server-Sent Events (SSE)"""
    queue = get_or_create_queue(client_id)

    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events from in-memory queue"""
        logger.info(f"Streaming events for client {client_id}")

        # Send initial connection event
        yield f"data: {json.dumps({'type': 'connection', 'status': 'connected'})}\n\n"

        try:
            while True:
                try:
                    # Try to get event from queue with short timeout
                    event_data = await asyncio.wait_for(queue.get(), timeout=1.0)

                    yield f"event: {event_data['name']}\n"
                    yield f"data: {json.dumps(event_data['data'])}\n\n"
                    logger.info(
                        f"Event '{event_data['name']}' sent to client {client_id}"
                    )
                except asyncio.TimeoutError:
                    # No events available, send heartbeat
                    yield ": heartbeat\n\n"

                await asyncio.sleep(0.1)

        except asyncio.CancelledError:
            yield f"data: {json.dumps({'type': 'connection', 'status': 'disconnected'})}\n\n"
            return
        except Exception as e:
            logger.error(f"Error in event stream for client {client_id}: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            raise

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@agent_router.post("/{client_id}/events")
async def post_custom_event(client_id: str, event: dict):
    """Post a custom event to the queue for a specific client"""
    try:
        event_data = {
            "name": event.get("name"),
            "data": event.get("data"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # Put event in queue
        queue = get_or_create_queue(client_id)
        await queue.put(event_data)

        logger.info(f"Custom event '{event.get('name')}' posted for client {client_id}")

        return {
            "message": "Event posted",
            "event_name": event.get("name"),
            "client_id": client_id,
        }
    except Exception as e:
        logger.error(f"Error posting event for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to post event: {str(e)}")
