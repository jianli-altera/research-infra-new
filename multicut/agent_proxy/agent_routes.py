"""
Agent Routes - Mimics longcut server endpoints using Modal.Dict instead of Redis
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional

import orjson
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from modal import Dict, Queue  # type: ignore

from multicut.agent_proxy.data_models import (
    ClientToolResult,
    CustomEvent,
    StreamRunRequest,
    UserInfo,
)

logger = logging.getLogger(__name__)

# Initialize Modal Dicts for distributed state
tool_results_dict = Dict.from_name("agent-tool-results", create_if_missing=True)
custom_events_dict = Dict.from_name("agent-custom-events", create_if_missing=True)
checkpoint_dict = Dict.from_name("agent-checkpoints", create_if_missing=True)
user_files_dict = Dict.from_name("agent-user-files", create_if_missing=True)

# Initialize Modal Queue for custom events
custom_events_queue = Queue.from_name(
    "agent-custom-events-queue", create_if_missing=True
)


agent_router = APIRouter(prefix="/agents")
run_router = APIRouter(prefix="/runs")


async def get_user(
    authorization: Optional[str] = Header(None),
) -> UserInfo:
    """
    Extract user information from bearer token.

    Expected header:
    - Authorization: Bearer <session_id>

    The bearer token is used as the session_id/identity.
    """
    if not authorization:
        # No authorization header, return anonymous user
        return UserInfo(
            identity="anonymous",
            is_authenticated=False,
            email=None,
            name=None,
        )

    # Extract bearer token
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header format. Expected 'Bearer <token>'",
        )

    token = authorization[7:]  # Remove "Bearer " prefix

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token",
        )

    # Use the token as the session_id/identity
    return UserInfo(
        identity=token,
        is_authenticated=True,
        email=f"{token}@multicut.ai",
        name=f"Session {token}",
    )


def get_checkpoint_path(checkpoint_id: str) -> str:
    """Generate checkpoint file path"""
    return f"checkpoint_{checkpoint_id}.xlsx"


def construct_storage_key(user_id: str, file_path: str) -> str:
    """Construct a valid storage key from user ID and file path"""
    # Sanitize user ID for storage
    safe_user_id = user_id.replace("|", "_").replace("@", "_at_").replace(".", "_")
    return f"{safe_user_id}/{file_path}"


@agent_router.get("/")
async def root():
    """Root endpoint"""
    return {"version": "1.0.1"}


@agent_router.get("/whoami")
async def whoami(user: UserInfo = Depends(get_user)):
    """Get current user info"""
    return user


@agent_router.post("/{tool_call_id}/exec")
async def post_result(
    tool_call_id: str,
    result: ClientToolResult,
    user: UserInfo = Depends(get_user),
):
    """Agent posts the result of a tool execution here"""
    logger.info(f"Received result for tool_call_id {tool_call_id}")

    # Store result in Modal Dict
    result_data = {
        "content": result.content,
        "artifact": result.artifact,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_id": user.identity,
    }

    await tool_results_dict.put.aio(tool_call_id, result_data)

    logger.info(f"Tool result stored for tool_call_id {tool_call_id}")
    return {"message": "Result sent"}


@agent_router.get("/{tool_call_id}/exec")
async def get_result(
    tool_call_id: str,
    timeout: int = 300,
    user: UserInfo = Depends(get_user),
):
    """Wait for tool execution result (blocking)"""
    logger.info(f"Waiting for result for tool call ID: {tool_call_id}")

    # Poll for result with timeout
    start_time = datetime.now()
    while (datetime.now() - start_time).total_seconds() < timeout:
        result_data = await tool_results_dict.get.aio(tool_call_id)

        if result_data:
            # Clean up the result after retrieval
            await tool_results_dict.pop.aio(tool_call_id, None)

            logger.info(f"Result received for tool call ID: {tool_call_id}")
            return ClientToolResult(
                content=result_data["content"], artifact=result_data["artifact"]
            )

        await asyncio.sleep(0.1)  # Poll every 100ms

    raise HTTPException(
        status_code=408, detail=f"Timeout waiting for tool call {tool_call_id}"
    )


@agent_router.get("/{checkpoint_id}/checkpoint")
async def get_checkpoint(checkpoint_id: str, user: UserInfo = Depends(get_user)):
    """Get checkpoint file"""
    try:
        file_path = get_checkpoint_path(checkpoint_id)
        storage_key = construct_storage_key(user.identity, file_path)

        file_data = await user_files_dict.get.aio(storage_key)

        if not file_data:
            raise HTTPException(status_code=404, detail="Checkpoint not found")

        return Response(
            content=file_data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={file_path}"},
        )
    except Exception as e:
        logger.error(f"Error getting checkpoint {checkpoint_id}: {e}")
        raise HTTPException(status_code=404, detail="Checkpoint not found")


@agent_router.post("/{checkpoint_id}/checkpoint")
async def post_checkpoint(
    checkpoint_id: str,
    file: UploadFile = File(...),
    user: UserInfo = Depends(get_user),
):
    """Save checkpoint file"""
    try:
        file_bytes = await file.read()
        file_path = get_checkpoint_path(checkpoint_id)
        storage_key = construct_storage_key(user.identity, file_path)

        await user_files_dict.put.aio(storage_key, file_bytes)

        logger.info(f"Checkpoint saved for user {user.identity}: {file_path}")
        return {"message": "Checkpoint saved"}
    except Exception as e:
        logger.error(f"Error saving checkpoint {checkpoint_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload file: {str(e)}")


@agent_router.post("/upload")
async def upload_attachment(
    file: UploadFile = File(...),
    file_id: str = Form(...),
    user: UserInfo = Depends(get_user),
):
    """Upload a file for the authenticated user"""
    try:
        file_bytes = await file.read()
        storage_key = construct_storage_key(user.identity, file_id)

        # Store file data
        await user_files_dict.put.aio(storage_key, file_bytes)

        logger.info(f"File uploaded for user {user.identity}: {file_id}")

        return {
            "file_id": file_id,
            "mime_type": file.content_type,
            "filename": file.filename,
        }
    except Exception as e:
        logger.error(f"Error uploading file {file_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload file: {str(e)}")


@agent_router.get("/{client_id}/events")
async def stream_events(client_id: str, user: UserInfo = Depends(get_user)):
    """Stream custom events for a specific client via Server-Sent Events (SSE)"""

    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events from Modal Queue"""

        # Send initial connection event
        yield f"data: {orjson.dumps({'type': 'connection', 'status': 'connected'}).decode()}\n\n"

        try:
            while True:
                # Try to get event from queue
                try:
                    event_data = await custom_events_queue.get.aio(
                        partition=client_id, timeout=1, block=False
                    )

                    if event_data:
                        try:
                            yield f"event: {event_data['name']}\n"
                            yield f"data: {orjson.dumps(event_data['data']).decode()}\n\n"
                            logger.info(
                                f"Event '{event_data['name']}' sent to client {client_id}"
                            )
                        except Exception as e:
                            error_msg = orjson.dumps(
                                {
                                    "type": "error",
                                    "message": f"Invalid event data: {str(e)}",
                                }
                            ).decode()
                            yield f"data: {error_msg}\n\n"
                    else:
                        # Send heartbeat if no events
                        yield "heartbeat: \n\n"

                except Exception:
                    # No events available, send heartbeat
                    yield "heartbeat: \n\n"

                await asyncio.sleep(0.1)

        except asyncio.CancelledError:
            yield f"data: {orjson.dumps({'type': 'connection', 'status': 'disconnected'}).decode()}\n\n"
            return
        except Exception as e:
            logger.error(f"Error in event stream for client {client_id}: {e}")
            yield f"data: {orjson.dumps({'type': 'error', 'message': str(e)}).decode()}\n\n"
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
async def post_custom_event(
    client_id: str,
    event: CustomEvent,
    user: UserInfo = Depends(get_user),
):
    """Post a custom event to the queue for a specific client"""
    try:
        event_data = {
            "name": event.name,
            "data": event.data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": user.identity,
        }

        # Put event in queue with client_id as partition
        await custom_events_queue.put.aio(event_data, partition=client_id, block=False)

        logger.info(f"Custom event '{event.name}' posted for client {client_id}")

        return {
            "message": "Event posted",
            "event_name": event.name,
            "client_id": client_id,
        }
    except Exception as e:
        logger.error(f"Error posting event for client {client_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to post event: {str(e)}")


# NOTE: this may not be needed as we are using the LangGraph/Longcut server streaming API.
@run_router.post("/stream")
async def stream_run(
    request: StreamRunRequest,
    user: UserInfo = Depends(get_user),
):
    """
    Stream agent execution results via Server-Sent Events (SSE).

    This endpoint mimics the LangGraph/Longcut server streaming API.
    """

    async def event_stream() -> AsyncGenerator[str, None]:
        """Generate SSE events for agent execution"""
        try:
            # Get client_id from config
            client_id = request.config.configurable.get("client_id", "unknown")

            # Send initial metadata event
            metadata = {
                "run_id": f"run_{client_id}_{datetime.now().timestamp()}",
                "thread_id": client_id,
            }
            yield "event: metadata\n"
            yield f"data: {orjson.dumps(metadata).decode()}\n\n"

            # Process messages
            for message in request.input.messages:
                # Echo the input message
                message_event = {
                    "type": "message",
                    "message": {
                        "id": message.id,
                        "type": message.type,
                        "content": [c.model_dump() for c in message.content],
                        "additional_kwargs": message.additional_kwargs,
                    },
                }
                yield "event: messages\n"
                yield f"data: {orjson.dumps(message_event).decode()}\n\n"

            # Simulate agent processing
            logger.info(f"Processing agent request for client {client_id}")

            # Send a processing status update
            status_event = {
                "type": "status",
                "status": "processing",
                "message": "Agent is processing your request",
            }
            yield "event: values\n"
            yield f"data: {orjson.dumps(status_event).decode()}\n\n"

            # In a real implementation, this would invoke the actual agent
            # For now, we'll simulate a simple response
            await asyncio.sleep(0.5)

            # Send agent response
            response_message = {
                "type": "message",
                "message": {
                    "id": f"msg_{datetime.now().timestamp()}",
                    "type": "ai",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Received your request: {request.input.messages[0].content[0].text}",
                        }
                    ],
                    "additional_kwargs": {},
                },
            }
            yield "event: messages\n"
            yield f"data: {orjson.dumps(response_message).decode()}\n\n"

            # Send completion event
            completion_event = {
                "type": "end",
                "status": "completed",
            }
            yield "event: end\n"
            yield f"data: {orjson.dumps(completion_event).decode()}\n\n"

            logger.info(f"Completed agent request for client {client_id}")

        except asyncio.CancelledError:
            logger.info("Stream cancelled for client")
            yield "event: error\n"
            yield f"data: {orjson.dumps({'type': 'cancelled', 'message': 'Stream cancelled'}).decode()}\n\n"
        except Exception as e:
            logger.error(f"Error in agent stream: {e}")
            yield "event: error\n"
            yield f"data: {orjson.dumps({'type': 'error', 'message': str(e)}).decode()}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Access-Control-Allow-Origin": "*",
        },
    )
