import asyncio
import json
import logging
import os
import queue
import secrets
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, AsyncGenerator, Optional

import aioboto3
import orjson
from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from fastapi.responses import ORJSONResponse, StreamingResponse
from modal import Dict, Queue
from pydantic import BaseModel

logger = logging.getLogger(__name__)

from longcut_proxy.db import BenchmarkDatabase
from longcut_proxy.utils import pop_or_none 
from longcut_proxy.vm_routes import derive_vm_status

db = BenchmarkDatabase()

# Session status enum for better type safety
class SessionStatus(str, Enum):
    PENDING = "pending"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ENDED = "ended"

class RegisterSessionRequest(BaseModel):
    session_id: str
    task_id: str
    api_url: Optional[str] = None
    experiment: Optional[str] = None

class SendMessageRequest(BaseModel):
    session_id: str
    message: dict
    timeout_seconds: Optional[int] = 300  # 5 minute default timeout

class DeleteSessionsRequest(BaseModel):
    regex: str = "*"
    confirmation_code: Optional[str] = None


class EndSessionRequest(BaseModel):
    timeout_seconds: Optional[int] = 300


class ResetSessionRequest(BaseModel):
    session_id: str


class ClientToolResult(BaseModel):
    content: dict  # Tool results to return to the agent
    artifact: dict | None = None  # Additional artifacts not shown the agent


class QueuedMessage(BaseModel):
    """Messages that go through the queue system"""

    tool_call_id: str
    session_id: str
    message_type: str  # 'request' or 'response'
    payload: dict


# No need for Checkpoint model since it's FormData with binary file

proxy_router = APIRouter()

# Initialize Modal Dicts for distributed state
session_dict = Dict.from_name("longcut-sessions", create_if_missing=True)
session_to_vm_dict = Dict.from_name("longcut-session-to-vm", create_if_missing=True)
vm_status_dict = Dict.from_name("longcut-vm-status", create_if_missing=True)
session_initial_checkpoint_dict = Dict.from_name("longcut-session-initial-checkpoint", create_if_missing=True)
checkpoint_dict = Dict.from_name("longcut-checkpoints", create_if_missing=True)
session_heartbeat_dict = Dict.from_name("longcut-session-heartbeat", create_if_missing=True)
confirmation_codes_dict = Dict.from_name(
    "longcut-confirmation-codes", create_if_missing=True
)

# Initialize Modal Queue with partition support
# Each session_id gets its own partition, ensuring message ordering within sessions
message_queue = Queue.from_name("longcut-message-queue", create_if_missing=True)
response_queue = Queue.from_name("longcut-response-queue", create_if_missing=True)
result_queue = Queue.from_name("longcut-result-queue", create_if_missing=True)

# Store tool_call_id to session_id mapping for routing responses
tool_session_map = Dict.from_name(
    "longcut-tool-session-map", create_if_missing=True
)

logger.info("Modal Dicts and Queue initialized successfully")


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def create_tool_call_mapping(session_id: str) -> str:
    """
    Create a new tool_call_id and map it to a session.

    Args:
        session_id: The session to map to

    Returns:
        The generated tool_call_id
    """
    tool_call_id = str(uuid.uuid4())
    tool_session_map[tool_call_id] = session_id
    logger.debug(f"Created tool mapping: {tool_call_id} -> {session_id}")
    return tool_call_id


def cleanup_session(session_id: str, reason: str = "unknown") -> None:
    """
    Completely clean up a session and all its mappings.

    Args:
        session_id: The session to clean up
        reason: Reason for cleanup (for logging)
    """
    logger.info(f"Cleaning up session {session_id} with reason: {reason}")

    pop_or_none(session_initial_checkpoint_dict, session_id)
    pop_or_none(session_heartbeat_dict, session_id)
    pop_or_none(session_dict, session_id)
    pop_or_none(session_to_vm_dict, session_id)
    pop_or_none(checkpoint_dict, session_id)

    logger.info(f"Removed session {session_id} from session_dict")
    logger.info(
        f"Session {session_id} cleaned up (reason: {reason})"
    )

def normalize_tool_name(name: str) -> str:
    """
    Normalize tool/message type names by replacing hyphens with underscores.
    This allows us to handle both hyphenated and underscore variants consistently.
    """
    if not name:
        return ""
    return name.replace("-", "_")

def format_sse(event_type: str, data: Any) -> str:
    """
    Format a message as Server-Sent Event.
    """
    if isinstance(data, str):
        json_data = data
    else:
        json_data = orjson.dumps(data).decode("utf-8")

    return f"event: {event_type}\ndata: {json_data}\n\n"

async def create_shutdown_sse(
    session_id: str, reason: str = "Session terminated"
) -> str:
    tool_call_id = create_tool_call_mapping(session_id)
    shutdown_event = {"tool_call_id": tool_call_id, "status": "done", "reason": reason}
    logger.info(f"Sending shutdown signal for session {session_id}: {reason}")

    return tool_call_id, format_sse("agent-status", shutdown_event)

async def create_restore_sse(
    session_id: str,
    initial_checkpoint_id: str,
) -> str:
    tool_call_id = create_tool_call_mapping(session_id)
    restore_event = {"tool_call_id": tool_call_id, "status": "restore", "initial_checkpoint_id": initial_checkpoint_id}
    logger.info(f"Sending restore signal for session {session_id}: {initial_checkpoint_id}")
    return tool_call_id, format_sse("restore", restore_event)

async def send_sqs_job(
    session_id: str, task_id: str, experiment: str, initial_file: str, prompt: str, file_names: list[str], api_url: str | None, agent_url: str | None
) -> None:
    """
    Set up AWS resources (SQS/DDB) for a new session.

    Args:
        session_id: The session ID
        task_id: The task ID
        experiment: The experiment name
        prompt: The prompt to use
        api_url: The API URL to use
        initial_file: The initial Excel file name
    """
    # Create aioboto3 session
    session = aioboto3.Session()
    
    # Assume role with web identity
    async with session.client("sts", region_name="us-west-1") as sts:
        creds_response = await sts.assume_role_with_web_identity(
            RoleArn="arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
            RoleSessionName="longcut-zweihander-modal-runner",
            WebIdentityToken=os.getenv("MODAL_IDENTITY_TOKEN"),
        )
    
    logger.info("Assumed role with web identity")
    
    creds = creds_response["Credentials"]
    
    # Convert STS credentials format to aioboto3 client format
    boto3_creds = {
        "aws_access_key_id": creds["AccessKeyId"],
        "aws_secret_access_key": creds["SecretAccessKey"],
        "aws_session_token": creds["SessionToken"],
    }

    payload = {
        "initial_sheet": {"DataType": "String", "StringValue": initial_file},
        "be_id": {"DataType": "String", "StringValue": experiment},
        "task_id": {"DataType": "String", "StringValue": task_id},
        "agent_url": {
            "DataType": "String",
            "StringValue": "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run",
        },
        "session": {"DataType": "String", "StringValue": "true"},
    }

    if api_url:
        payload["api_url"] = {"DataType": "String", "StringValue": api_url}
    if agent_url:
        payload["agent_url"] = {"DataType": "String", "StringValue": agent_url}

    # Send message to SQS
    async with session.client("sqs", region_name="us-west-1", **boto3_creds) as sqs:
        await sqs.send_message(
            QueueUrl="https://sqs.us-west-1.amazonaws.com/411731113094/longcut-zweihander-sqs.fifo",
            MessageGroupId=session_id,
            MessageDeduplicationId=session_id,
            MessageBody=orjson.dumps(
                {
                    "files": file_names, 
                    "prompts": [prompt]
                }
            ).decode("utf-8"),
            MessageAttributes=payload,
        )

    # Update DynamoDB
    async with session.client("dynamodb", region_name="us-west-1", **boto3_creds) as ddb:
        await ddb.put_item(
            TableName="longcut-zweihander-ddb",
            Item={
                "run": {"S": session_id},
                "status": {"S": "QUEUED"},
            },
        )

    logger.info(f"AWS resources set up for session {session_id} (SQS and DDB updated)")

async def wait_for_queue(queue: Queue, session_id: str,  timeout_seconds = 300) -> dict:
    """
    Generically waits for a message in a queue.
    """
    try:
        message = await queue.get.aio(
            partition=session_id, 
            timeout=timeout_seconds,
            block=True
        )
    except queue.Empty:
        return HTTPException(status_code=408, detail=f"Timeout waiting for message for {timeout_seconds} in queue {queue.name}")
    except Exception as e:
        logger.exception(f"Error getting message from queue {queue.name}: {e}")
        raise 

    if message and isinstance(message, dict):
        return message
    else:
        return {}

async def wait_for_tool_call(
    session_id: str, tool_call_id: str, timeout_seconds = 300
) -> dict:
    """
    Wait for a response queue message from VM for tool call.
    """
    message = await wait_for_queue(message_queue, session_id, timeout_seconds)
    if (
        message.get("message_type") == "response"
        and message.get("tool_call_id") == tool_call_id
    ):
        logger.info(f"Received response for tool_call_id {tool_call_id}")
        return message.get("payload", {})
    else:
        raise HTTPException(status_code=400, detail=f"Received response for tool_call_id {tool_call_id} but it was not the expected response")

async def wait_for_result(session_id: str, timeout_seconds = 300) -> dict:
    """
    Waits for VM result queue message.
    """
    return await wait_for_queue(result_queue, session_id, timeout_seconds)

PROTECTED_SESSION_IDS = [
    "all"
]

# ============================================================================
# ROUTE HANDLERS
# ============================================================================

# TODO: Deprecate
@proxy_router.post("/register_session")
async def register_session(request: RegisterSessionRequest):
    """Register a new session. Must be called before sending messages."""
    return await post_session(request)

@proxy_router.post("/session")
async def post_session(request: RegisterSessionRequest):
    """Register a new session. Must be called before sending messages."""

    # check protected session id names
    if request.session_id in PROTECTED_SESSION_IDS:
        raise HTTPException(
            status_code=403, detail=f"Session ID {request.session_id} is protected"
        )

    # Check if session already exists
    if request.session_id in session_dict:
        existing_status = session_dict[request.session_id].get("status", "unknown")
        return ORJSONResponse(
            status_code=400,
            content={
                "message": f"Session already registered. Current status: {existing_status}"
            },
        )

    # Fetch task information from database
    task_info = db.get_test_case(request.task_id)
    if not task_info or not task_info.get("initial_file"):
        raise HTTPException(
            status_code=400, detail="Task not found or initial file not found"
        )

    # Prepare session data
    experiment = request.experiment or "test"
    api_url = request.api_url or "https://automation.shortcut.ai"

    # Create session
    current_time = datetime.utcnow().isoformat()
    session_dict[request.session_id] = {
        "session_id": request.session_id,
        "task_id": request.task_id,
        "experiment": experiment,
        "status": SessionStatus.PENDING.value,
        "created_at": current_time,
        "last_message_received_at": current_time,
    }

    # Set up AWS resources
    await send_sqs_job(
        session_id=request.session_id,
        task_id=request.task_id,
        experiment=experiment,
        api_url=api_url,
        initial_file=task_info["initial_file"],
        prompt=task_info["prompt"],
        file_names=task_info["file_names"],
        agent_url=request.agent_url,
    )

    logger.info(f"Session {request.session_id} registered successfully")

    return ORJSONResponse(
        status_code=200,
        content={
            "message": "Session registered",
            "session_id": request.session_id,
            "status": SessionStatus.PENDING.value,
        },
    )

@proxy_router.get("/get_session")
async def get_session(session_id: str):
    return await get_session_id(session_id)


@proxy_router.get("/session/{session_id}")
async def get_session_id(session_id: str):
    """Get a session by id."""
    session = session_dict.get(session_id)
    session_heartbeat = session_heartbeat_dict.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return ORJSONResponse(status_code=200, content={"session": session, "session_heartbeat": session_heartbeat})


@proxy_router.get("/get_sessions")
async def get_sessions():
    return await get_all_sessions()

@proxy_router.get("/session/all")
async def get_all_sessions():
    """Get all session statuses."""
    sessions = list(session_dict.values())

    # Sort by creation time (newest first)
    sessions.sort(key=lambda x: x.get("created_at", ""), reverse=True)

    return ORJSONResponse(
        status_code=200, content={"sessions": sessions, "total": len(sessions)}
    )

    
@proxy_router.post("/cleanup_sessions")
async def cleanup_sessions():
    return await cleanup_all_sessions()

@proxy_router.post("/session/all/cleanup")
async def cleanup_all_sessions():
    # TODO: rewrite
    pass

@proxy_router.post("/delete_sessions")
async def delete_sessions(request: DeleteSessionsRequest):
    return await delete_all_sessions(request)

@proxy_router.delete("/session/all")
async def delete_all_sessions(request: DeleteSessionsRequest):
    # TODO: rewrite
    pass

@proxy_router.post("/end_session")
async def end_session(request: EndSessionRequest):
    return await end_session_id(request.session_id)


@proxy_router.post("/session/{session_id}/end")
async def end_session_id(session_id: str, request: EndSessionRequest):
    """
    End a session by notifying the VM and waiting for acknowledgment.
    Sends an agent-status event with status="done" and waits for the VM to confirm.
    """

    session = session_dict.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    if session.get("status") != SessionStatus.CONNECTED.value:
        cleanup_session(session_id)
        return ORJSONResponse(status_code=200, content={"message": f"Session wasn't connected (it was {session.get('status')}), so it was deleted instead"})

    logger.info(f"Gracefully ending session {session_id}")

    try:
        tool_call_id, sse = create_shutdown_sse(session_id)
        message_queue.put(sse, block=False, partition=session_id)

        logger.info(f"Sending graceful shutdown signal to session {session_id}")

        # Wait for acknowledgment
        result = await wait_for_queue(result_queue, session_id, request.timeout_seconds)

        # Successfully ended
        cleanup_session(session_id, "end_session call")
        logger.info(f"Session {session_id} gracefully ended")
        return ORJSONResponse(
            status_code=200, 
            content={
                "message": f"Session {session_id} gracefully ended",
                "output_file": result.get("output_file"),
                "vm_result": result,
                "session_id": session_id,
                "shutdown_method": "graceful"
            }
        )

    except asyncio.TimeoutError:
        logger.warning(f"Session {session_id} did not acknowledge shutdown in time")
        return ORJSONResponse(status_code=408, content={"message": f"Session {session_id} did not acknowledge shutdown in time"})
    except Exception as e:
        logger.error(f"Error gracefully ending session {session_id}: {e}")
        return ORJSONResponse(status_code=500, content={"message": f"Error gracefully ending session {session_id}: {e}"})
    finally:
        pop_or_none(tool_session_map, tool_call_id)

@proxy_router.post("/reset_session")
async def reset_session(request: ResetSessionRequest):
    return await reset_session(request.session_id)


@proxy_router.post("/session/{session_id}/reset")
async def reset_session_id(session_id: str):
    """
    Reset a session to its initial checkpoint.
    Sends a restore event to the VM with the initial checkpoint ID.
    """

    if session_id not in session_dict:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    initial_checkpoint_id = session_initial_checkpoint_dict.get(session_id)
    if not initial_checkpoint_id:
        raise HTTPException(
            status_code=400, detail="Session has no initial checkpoint to restore to"
        )

    tool_call_id, sse = create_restore_sse(session_id, initial_checkpoint_id)
    # Add message to session queue
    message_queue.put(sse, block=False, partition=session_id)

    logger.info(
        f"Sending restore command for session {session_id} to checkpoint {initial_checkpoint_id}"
    )

    try:
        # Wait for the restore operation to complete
        result = await wait_for_tool_call(
            session_id, tool_call_id, timeout_seconds=30
        )
        logger.info(
            f"Session {session_id} successfully reset to initial checkpoint"
        )
        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Session reset to initial checkpoint",
                "session_id": session_id,
                "checkpoint_id": initial_checkpoint_id,
                "result": result,
            },
        )
    except asyncio.TimeoutError:
        logger.warning(
            f"Timeout waiting for restore confirmation for session {session_id}"
        )
        pop_or_none(tool_session_map, tool_call_id)

        raise HTTPException(
            status_code=408, detail=f"Timeout waiting for restore confirmation"
        )
    except Exception as e:
        logger.error(f"Error resetting session: {e}")
        pop_or_none(tool_session_map, tool_call_id)

        raise HTTPException(
            status_code=500, detail=f"Error resetting session: {str(e)}"
        )
    finally:
        pop_or_none(tool_session_map, tool_call_id)

@proxy_router.post("/send_message")
async def send_message(request: SendMessageRequest):
    return await session_send(request.session_id, request)


@proxy_router.post("/session/{session_id}/message")
async def session_send(session_id: str, request: SendMessageRequest):
    """Send a message to the VM and wait for the response."""

    # Validate session exists and is connected
    if session_id not in session_dict:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    # Create tool call for tracking
    tool_call_id = create_tool_call_mapping(session_id)
    event_type = request.message.pop('type')
    payload = {
        **request.message,
        "tool_call_id": tool_call_id,
        "session_id": session_id,
    }

    sse = format_sse(event_type, payload)

    message_queue.put(sse, block=False, partition=session_id)
    session_heartbeat_dict[session_id] = datetime.now(timezone.utc).isoformat()
    logger.info(
        f"Message queued for session {session_id} with tool_call_id {tool_call_id}"
    )

    try:
        # Wait for response
        result = await wait_for_tool_call(
            session_id, tool_call_id, request.timeout_seconds
        )

        logger.info(f"Received result for tool_call_id {tool_call_id}")

        return ORJSONResponse(
            status_code=200, content={"tool_call_id": tool_call_id, "result": result}
        )

    except asyncio.TimeoutError:
        logger.warning(f"Timeout waiting for result for tool_call_id {tool_call_id}")

        raise HTTPException(
            status_code=408,
            detail=f"Timeout waiting for VM response after {request.timeout_seconds} seconds",
        )
    except Exception as e:
        logger.error(f"Error processing message: {e}")

        raise HTTPException(
            status_code=500, detail=f"Error processing message: {str(e)}"
        )
    finally:
        pop_or_none(tool_session_map, tool_call_id)

@proxy_router.get("/task_definition")
async def task_definition(task_id: str):
    return await get_task(task_id)


@proxy_router.get("/task/{task_id}")
async def get_task(task_id: str):
    logger.info(f"Getting task definition for {task_id}")
    return ORJSONResponse(status_code=200, content=db.get_test_case(task_id))

@proxy_router.get("/session/{session_id}/vm")
async def get_session_vm(session_id: str):
    """Get VM
    import orjson hostname associated with a session."""
    try:
        hostname = session_to_vm_dict.get(session_id)

        if not hostname:
            raise HTTPException(
                status_code=404, detail=f"No VM found for session {session_id}"
            )

        # Get derived VM status
        vm_status = derive_vm_status(hostname)

        return ORJSONResponse (
            status_code=200,
            content={
                "session_id": session_id,
                "hostname": hostname,
                "vm_status": vm_status,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving VM for session {session_id}: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to retrieve VM for session: {str(e)}"
        )

"""
SSE endpoint for VMs to receive messages from the queue.
"""
@proxy_router.get("/{session_id}/events")
async def events(session_id: str):
    """
    SSE endpoint that VMs connect to for receiving messages.
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        # Check if session exists
        session = session_dict.get(session_id)

        if not session:
            # Session doesn't exist - send shutdown signal to VM
            logger.warning(
                f"VM tried to connect to non-existent session {session_id}, sending shutdown signal"
            )

            # Generate a tool_call_id for the shutdown signal
            tool_call_id = create_tool_call_mapping(session_id)
            # Send agent-status done event to properly shutdown the VM
            shutdown_event = {"tool_call_id": tool_call_id, "status": "done"}
            yield format_sse("agent-status", shutdown_event)
            # Also send error for clarity
            yield format_sse("error", {"message": "Session not found - VM should shut down"})
            return

        if session["status"] != "pending":
            yield format_sse("error", {"message": "Session already connected"})
            return

        yield format_sse("connected", {"session_id": session_id})

        # Update session status and prepare initial checkpoint
        session["status"] = "connected"
        session_dict[session_id] = session

        # Generate initial checkpoint ID and map it
        initial_checkpoint_id = create_tool_call_mapping(session_id)
        session_initial_checkpoint_dict[session_id] = initial_checkpoint_id

        logger.info(
            f"Created initial checkpoint ID {initial_checkpoint_id} for session {session_id}"
        )

        # Trigger initial checkpoint capture
        initial_checkpoint_event = {"tool_call_id": initial_checkpoint_id, "status": "ready"}
        yield format_sse("agent-status", initial_checkpoint_event)
        logger.info(f"Sent initial checkpoint trigger for session {session_id}")

        # Keep connection alive and send messages
        heartbeat_count = 0
        try:
            while True:
                try: 
                    message = await wait_for_queue(message_queue, session_id, timeout_seconds=3)
                except queue.Empty:
                    pass # need to run the functions under it
                except Exception as e:
                    logger.error(f"Error getting message from queue {message_queue.name}: {e}")
                    raise asyncio.CancelledError("error getting message from queue")

                yield message 
                logger.info(f"SSE message \"{message[:29]}...\" sent for session {session_id}")

                # Send heartbeat every 10 polls and check status
                heartbeat_count += 1
                if heartbeat_count % 10 == 0:
                    yield format_sse("heartbeat", {"timestamp": heartbeat_count})

                    if not session_id in session_dict:
                        raise AssertionError
        except AssertionError:
            logger.info(
                f"Session {session_id} deleted while VM connected, sending shutdown signal"
            )

            # Generate tool_call_id for tracking
            tool_call_id = create_tool_call_mapping(session_id)
            # Send agent-status done event to properly shutdown the VM
            shutdown_event = {"tool_call_id": tool_call_id, "status": "done"}
            yield format_sse("agent-status", shutdown_event)
            yield format_sse("close", {"message": "Session terminated - please shut down"})
        except asyncio.CancelledError:
            # Connection closed by VM - clean up the session
            logger.warning(f"VM disconnected from session {session_id}, session removed")
            yield format_sse("close", {"message": "Connection closed - session terminated"})
        except Exception as e:
            logger.error(f"SSE error for session {session_id}: {e}")
            yield format_sse("error", {"message": str(e)})
        finally:
            cleanup_session(session_id)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable Nginx buffering
        },
    )


"""
VM posts the result of a tool execution here.
"""
@proxy_router.post("/{tool_call_id}/exec")
async def exec(tool_call_id: str, result: ClientToolResult):
    logger.info(f"Received result for tool_call_id {tool_call_id}")

    # Look up session_id from mapping
    session_id = tool_session_map.get(tool_call_id)

    if not session_id:
        logger.warning(f"No session mapping for tool_call_id {tool_call_id}")
        return ORJSONResponse(
            status_code=404,
            content={"message": f"No session found for tool_call_id {tool_call_id}"},
        )

    # Check if this is an initial checkpoint response
    if session_initial_checkpoint_dict.get(session_id) == tool_call_id:
        # This is the initial checkpoint confirmation, clean up the mapping
        # We keep the checkpoint_id ourselves but remove from tool_session_map
        logger.info(
            f"Initial checkpoint confirmed for session {session_id}, cleaning up mapping"
        )
        pop_or_none(tool_session_map, tool_call_id)

    # Create response message
    response_message = {
        "tool_call_id": tool_call_id,
        "session_id": session_id,
        "message_type": "response",
        "payload": {
            "content": result.content,
            "artifact": result.artifact,
            "timestamp": datetime.utcnow().isoformat(),
        },
    }

    try:
        # Put response in the session's queue partition
        await response_queue.put.aio(
            response_message,
            partition=session_id,
        )

        logger.info(
            f"Result queued for session {session_id}, tool_call_id {tool_call_id}"
        )

        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Result queued",
                "tool_call_id": tool_call_id,
                "session_id": session_id,
            },
        )
    except Exception as e:
        logger.error(f"Error queueing result: {e}")
        return ORJSONResponse(
            status_code=500, content={"message": f"Failed to queue result: {str(e)}"}
        )


"""
Upload checkpoint - saves the Excel file state after tool execution.
The addin sends the entire Excel file as binary data in FormData.
"""
@proxy_router.post("/{tool_call_id}/checkpoint")
async def upload_checkpoint(tool_call_id: str, file: UploadFile = File(...)):
    logger.info(f"Received checkpoint upload for tool_call_id {tool_call_id}")

    # new - we only save if the tool_call_id is for the initial checkpoint
    # since checkpointing might be costly on the vm side of things and it's already quite long on the addin
    session_id = tool_session_map.get(tool_call_id)

    if tool_call_id != session_initial_checkpoint_dict.get(session_id):
        logger.warning(f"Tool_call_id {tool_call_id} is not the initial checkpoint")
        return ORJSONResponse(
            status_code=200,
            content={"message": "Received but checkpoint not saved - not the initial checkpoint"},
        )

    try:
        # Read the file content
        content = await file.read()

        # Store in Modal Dict with metadata
        checkpoint_dict[tool_call_id] = {
            "data": content,  # Binary data
            "filename": file.filename or "checkpoint.xlsx",
            "content_type": file.content_type
            or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "size": len(content),
        }

        logger.info(f"Checkpoint saved for {tool_call_id}, size: {len(content)} bytes")

        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Checkpoint uploaded successfully",
                "tool_call_id": tool_call_id,
                "size": len(content),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception as e:
        logger.error(f"Failed to save checkpoint: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to save checkpoint: {str(e)}"
        )

@proxy_router.get("/{tool_call_id}/checkpoint")
async def get_checkpoint(tool_call_id: str):
    """
    Retrieve checkpoint - returns the saved Excel file for restoration.
    """

    logger.info(f"Checkpoint retrieval requested for tool_call_id {tool_call_id}")
    # Retrieve from Modal Dict
    checkpoint = checkpoint_dict.get(tool_call_id)

    if not checkpoint:
        logger.warning(f"Checkpoint not found for {tool_call_id}")
        raise HTTPException(
            status_code=404,
            detail=f"Checkpoint not found for tool_call_id {tool_call_id}",
        )

    # Return the binary data as a file response
    return Response(
        content=checkpoint["data"],
        media_type=checkpoint.get("content_type", "application/octet-stream"),
        headers={
            "Content-Disposition": f'attachment; filename="{checkpoint.get("filename", "checkpoint.xlsx")}"',
            "Cache-Control": "no-cache",
        },
    )
