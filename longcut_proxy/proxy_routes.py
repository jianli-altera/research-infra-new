import asyncio
import json
import logging
import os
import queue
import secrets
import time
import traceback
import httpx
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
    agent_url: Optional[str] = None
    experiment: Optional[str] = None


class SendMessageRequest(BaseModel):
    session_id: str
    message: dict
    timeout_seconds: Optional[int] = 300  # 5 minute default timeout


class DeleteSessionsRequest(BaseModel):
    regex: str = "*"
    confirmation_code: Optional[str] = None


class EndSessionRequest(BaseModel):
    session_id: str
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
session_initial_checkpoint_dict = Dict.from_name(
    "longcut-session-initial-checkpoint", create_if_missing=True
)
checkpoint_dict = Dict.from_name("longcut-checkpoints", create_if_missing=True)
session_heartbeat_dict = Dict.from_name(
    "longcut-session-heartbeat", create_if_missing=True
)
confirmation_codes_dict = Dict.from_name(
    "longcut-confirmation-codes", create_if_missing=True
)

# Initialize Modal Queue with partition support
# Each session_id gets its own partition, ensuring message ordering within sessions
message_queue = Queue.from_name("longcut-message-queue", create_if_missing=True)
response_queue = Queue.from_name("longcut-response-queue", create_if_missing=True)
result_queue = Queue.from_name("longcut-result-queue", create_if_missing=True)

# Store tool_call_id to session_id mapping for routing responses
tool_session_map = Dict.from_name("longcut-tool-session-map", create_if_missing=True)

# Per-tool_call_id coordination for handling concurrent requests
# Architecture: Each session gets a background response_router_task that continuously
# drains the response_queue and routes messages to waiting callers based on tool_call_id.
# This eliminates race conditions when multiple concurrent calls wait for responses.
pending_tool_calls: dict[str, asyncio.Future] = {}
pending_tool_calls_lock = asyncio.Lock()
active_routers: set[str] = set()  # Track which sessions have active routers
active_routers_lock = asyncio.Lock()

logger.info("Modal Dicts and Queue initialized successfully")


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
async def create_tool_call_mapping(session_id: str) -> str:
    """
    Create a new tool_call_id and map it to a session.

    Args:
        session_id: The session to map to

    Returns:
        The generated tool_call_id
    """
    tool_call_id = str(uuid.uuid4())
    await tool_session_map.put.aio(tool_call_id, session_id)
    logger.debug(f"Created tool mapping: {tool_call_id} -> {session_id}")
    return tool_call_id


async def cleanup_session(session_id: str, reason: str = "unknown") -> None:
    """
    Completely clean up a session and all its mappings.

    Args:
        session_id: The session to clean up
        reason: Reason for cleanup (for logging)
    """
    logger.info(f"Cleaning up session {session_id} with reason: {reason}")

    # Cancel any pending futures for this session to fail fast instead of timing out
    async with pending_tool_calls_lock:
        cancelled_count = 0
        for tool_call_id in list(pending_tool_calls.keys()):
            # Check if this tool_call_id belongs to this session
            mapped_session_id = await tool_session_map.get.aio(tool_call_id)
            if mapped_session_id == session_id:
                future = pending_tool_calls.pop(tool_call_id, None)
                if future and not future.done():
                    future.set_exception(
                        HTTPException(
                            status_code=410,
                            detail=f"Session {session_id} was deleted: {reason}",
                        )
                    )
                    cancelled_count += 1
        if cancelled_count > 0:
            logger.info(
                f"Cancelled {cancelled_count} pending futures for session {session_id}"
            )

    await pop_or_none(session_initial_checkpoint_dict, session_id)
    await pop_or_none(session_heartbeat_dict, session_id)
    await pop_or_none(session_dict, session_id)
    await pop_or_none(session_to_vm_dict, session_id)
    await pop_or_none(checkpoint_dict, session_id)

    logger.info(f"Removed session {session_id} from session_dict")
    logger.info(f"Session {session_id} cleaned up (reason: {reason})")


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


async def create_shutdown_sse(session_id: str, reason: str = "Session terminated"):
    tool_call_id = await create_tool_call_mapping(session_id)
    shutdown_event = {"tool_call_id": tool_call_id, "status": "done", "reason": reason}
    logger.info(f"Sending shutdown signal for session {session_id}: {reason}")

    return tool_call_id, format_sse("agent-status", shutdown_event)


async def create_restore_sse(
    session_id: str,
    initial_checkpoint_id: str,
) -> str:
    tool_call_id = await create_tool_call_mapping(session_id)
    restore_event = {
        "tool_call_id": tool_call_id,
        "status": "restore",
        "initial_checkpoint_id": initial_checkpoint_id,
    }
    logger.info(
        f"Sending restore signal for session {session_id}: {initial_checkpoint_id}"
    )
    return tool_call_id, format_sse("restore", restore_event)


async def send_sqs_job(
    session_id: str,
    task_id: str,
    experiment: str,
    initial_file: str,
    prompt: str,
    file_names: list[str],
    api_url: str | None,
    agent_url: str | None,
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
            "StringValue": "https://fairies-dev--longcut-proxy-longcut-proxy-api.modal.run",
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
            MessageBody=orjson.dumps({"files": file_names, "prompts": [prompt]}).decode(
                "utf-8"
            ),
            MessageAttributes=payload,
        )

    # Update DynamoDB
    async with session.client(
        "dynamodb", region_name="us-west-1", **boto3_creds
    ) as ddb:
        await ddb.put_item(
            TableName="longcut-zweihander-ddb",
            Item={
                "run": {"S": session_id},
                "status": {"S": "QUEUED"},
            },
        )

    logger.info(f"AWS resources set up for session {session_id} (SQS and DDB updated)")


async def ensure_router_running(session_id: str) -> None:
    """
    Ensure a response router is running for the given session.
    Idempotent - safe to call multiple times.
    """
    async with active_routers_lock:
        if session_id not in active_routers:
            asyncio.create_task(response_router_task(session_id))
            logger.info(f"Started response router task for session {session_id}")


async def response_router_task(session_id: str):
    """
    Background task that continuously drains the response queue and routes
    messages to the correct waiting tool call based on tool_call_id.
    One router per session to handle session-partitioned queues.
    """
    # Register this router
    async with active_routers_lock:
        if session_id in active_routers:
            logger.warning(
                f"Router already exists for session {session_id}, exiting duplicate"
            )
            return
        active_routers.add(session_id)

    logger.info(f"Starting response router for session {session_id}")

    # Track messages we've seen to avoid infinite retry loops
    message_retry_counts: dict[str, int] = {}
    MAX_RETRIES = 5

    try:
        while True:
            # Check if session still exists
            if not await session_dict.get.aio(session_id):
                logger.info(
                    f"Session {session_id} no longer exists, stopping response router"
                )
                break

            try:
                # Non-blocking check with short timeout
                message = await response_queue.get.aio(
                    partition=session_id, timeout=3, block=True
                )

                if not message:
                    continue

                tool_call_id = message.get("tool_call_id")
                if not tool_call_id:
                    logger.warning(f"Response message missing tool_call_id: {message}")
                    continue

                # Route to the correct waiter
                async with pending_tool_calls_lock:
                    future = pending_tool_calls.get(tool_call_id)

                if future and not future.done():
                    future.set_result(message)
                    logger.debug(f"Routed response for tool_call_id {tool_call_id}")
                    # Clear retry count on success
                    message_retry_counts.pop(tool_call_id, None)
                else:
                    # No waiter found - may have timed out or not registered yet
                    retry_count = message_retry_counts.get(tool_call_id, 0)

                    if retry_count >= MAX_RETRIES:
                        # Drop message after max retries to prevent infinite loops
                        logger.warning(
                            f"Dropping response for tool_call_id {tool_call_id} after {retry_count} retries. "
                            f"Waiter likely timed out or never registered."
                        )
                        message_retry_counts.pop(tool_call_id, None)
                    else:
                        # Put back and retry with exponential backoff
                        message_retry_counts[tool_call_id] = retry_count + 1
                        backoff = 0.1 * (2**retry_count)  # 0.1s, 0.2s, 0.4s, 0.8s, 1.6s
                        logger.debug(
                            f"No waiter for tool_call_id {tool_call_id} (retry {retry_count + 1}/{MAX_RETRIES}), "
                            f"putting message back with {backoff:.1f}s backoff"
                        )
                        await response_queue.put.aio(message, partition=session_id)
                        await asyncio.sleep(backoff)

            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Error in response router for session {session_id}: {e}")
                await asyncio.sleep(1)  # Back off on errors

    except Exception as e:
        logger.error(f"Response router crashed for session {session_id}: {e}")
    finally:
        # Unregister this router
        async with active_routers_lock:
            active_routers.discard(session_id)
        logger.info(f"Response router stopped for session {session_id}")


async def wait_for_queue(q: Queue, session_id: str, timeout_seconds=300) -> dict:
    """
    Generically waits for a message in a queue.
    """
    message = ""
    try:
        message = await q.get.aio(
            partition=session_id, timeout=timeout_seconds, block=True
        )
    except queue.Empty:
        raise asyncio.TimeoutError(
            f"Timeout waiting for message for {timeout_seconds} in queue {q.name}"
        )
    except Exception as e:
        logger.exception(f"Error getting message from queue {q.name}: {e}")
        raise

    if message:
        return message
    else:
        return ""


async def wait_for_tool_call(
    session_id: str, tool_call_id: str, timeout_seconds=300
) -> dict:
    """
    Wait for a response queue message from VM for tool call.
    Uses per-tool_call_id futures to handle concurrent calls correctly.
    """
    # Ensure response router is running for this session
    # This handles cases where sessions were connected before deployment
    await ensure_router_running(session_id)

    # Create a future for this specific tool call
    future = asyncio.get_event_loop().create_future()

    async with pending_tool_calls_lock:
        pending_tool_calls[tool_call_id] = future

    try:
        # Wait for the response router to deliver the message
        message = await asyncio.wait_for(future, timeout=timeout_seconds)

        if (
            message.get("message_type") == "response"
            and message.get("tool_call_id") == tool_call_id
        ):
            logger.info(f"Received response for tool_call_id {tool_call_id}")
            return message.get("payload", {})
        else:
            logger.error(
                f"Received unexpected message for tool_call_id {tool_call_id}: {message}"
            )
            raise HTTPException(
                status_code=400,
                detail=f"Received unexpected response for tool_call_id {tool_call_id}",
            )

    except asyncio.TimeoutError:
        logger.warning(
            f"Timeout waiting for tool_call_id {tool_call_id} after {timeout_seconds}s"
        )
        raise asyncio.TimeoutError(
            f"Timeout waiting for tool_call_id {tool_call_id} after {timeout_seconds}s"
        )
    finally:
        # Clean up the future from the pending dict
        async with pending_tool_calls_lock:
            pending_tool_calls.pop(tool_call_id, None)


async def wait_for_result(session_id: str, timeout_seconds=300) -> dict:
    """
    Waits for VM result queue message.
    """
    return await wait_for_queue(result_queue, session_id, timeout_seconds)


PROTECTED_SESSION_IDS = ["all"]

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
    if await session_dict.get.aio(request.session_id):
        existing_status = (await session_dict.get.aio(request.session_id)).get(
            "status", "unknown"
        )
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

    # Set up AWS resources
    await send_sqs_job(
        session_id=request.session_id,
        task_id=request.task_id,
        experiment=experiment,
        api_url=api_url,
        initial_file=task_info["initial_file"],
        prompt=task_info["user_query"],
        file_names=task_info["supplementary_files"],
        agent_url=request.agent_url,
    )

    await session_dict.put.aio(
        request.session_id,
        {
            "session_id": request.session_id,
            "task_id": request.task_id,
            "experiment": experiment,
            "status": SessionStatus.PENDING.value,
            "created_at": current_time,
            "last_message_received_at": current_time,
        },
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
    session = await session_dict.get.aio(session_id)
    session_heartbeat = await session_heartbeat_dict.get.aio(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return ORJSONResponse(
        status_code=200,
        content={"session": session, "session_heartbeat": session_heartbeat},
    )


@proxy_router.get("/get_sessions")
async def get_sessions():
    return await get_all_sessions()


@proxy_router.get("/session/all")
async def get_all_sessions():
    """Get all session statuses."""
    sessions = [session async for session in session_dict.values.aio()]
    for session in sessions:
        session["last_message_received_at"] = await session_heartbeat_dict.get.aio(
            session.get("session_id")
        )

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
    statuses = {}

    async for session_id, session in session_dict.items.aio():
        await cleanup_session(
            session_id, f"cleanup_all_sessions call for session {session_id}"
        )
        statuses[session.get("status")] = statuses.get(session.get("status"), 0) + 1

    return ORJSONResponse(
        status_code=200,
        content={
            "statuses": statuses,
            "message": f"Cleaned up {len(statuses)} sessions",
        },
    )


@proxy_router.post("/delete_sessions")
async def delete_sessions(request: DeleteSessionsRequest):
    return await delete_all_sessions(request)


@proxy_router.delete("/session/all")
async def delete_all_sessions(request: DeleteSessionsRequest):
    import re

    current_time = datetime.utcnow()

    # Convert "*" to ".*" for "match all" convenience
    regex_pattern = request.regex if request.regex != "*" else ".*"

    # Compile regex to validate it and use for matching
    try:
        pattern = re.compile(regex_pattern)
    except re.error as e:
        raise HTTPException(status_code=400, detail=f"Invalid regex pattern: {str(e)}")

    if not request.confirmation_code:
        # Phase 1: Generate confirmation code and show matching sessions
        # Clean up expired confirmation codes first
        expired_codes = [
            code
            async for code, data in confirmation_codes_dict.items.aio()
            if data.get("expires_at")
            and datetime.fromisoformat(data["expires_at"]) < current_time
        ]
        for code in expired_codes:
            await pop_or_none(confirmation_codes_dict, code)

        # Find sessions matching the regex pattern
        matching_sessions = []
        async for session_id, session_data in session_dict.items.aio():
            if pattern.search(session_id):
                matching_sessions.append(
                    {
                        "session_id": session_id,
                        "status": session_data.get("status", "unknown"),
                        "created_at": session_data.get("created_at", "unknown"),
                    }
                )

        session_count = len(matching_sessions)

        if session_count == 0:
            return ORJSONResponse(
                status_code=200,
                content={
                    "status": "no_matches",
                    "message": f"No sessions match the regex pattern: {request.regex}",
                    "regex": request.regex,
                    "matching_sessions": [],
                },
            )

        # Generate new confirmation code
        confirmation_code = secrets.token_urlsafe(16)
        expiry_time = current_time + timedelta(minutes=5)

        # Store the confirmation code with expiration AND the regex pattern
        await confirmation_codes_dict.put.aio(
            confirmation_code,
            {
                "created_at": current_time.isoformat(),
                "expires_at": expiry_time.isoformat(),
                "action": "delete_sessions_regex",
                "regex": request.regex,  # Store the original regex pattern
                "requestor": "api_user",
            },
        )

        logger.warning(
            f"Delete sessions confirmation requested. {session_count} sessions matching regex '{request.regex}' will be affected."
        )

        return ORJSONResponse(
            status_code=200,
            content={
                "status": "confirmation_required",
                "message": f"⚠️ WARNING: This will delete {session_count} sessions matching regex '{request.regex}'! To confirm, call this endpoint again with the confirmation code and the SAME regex.",
                "confirmation_code": confirmation_code,
                "expires_at": expiry_time.isoformat(),
                "regex": request.regex,
                "sessions_to_delete": session_count,
                "matching_sessions": [s["session_id"] for s in matching_sessions],
                "session_details": matching_sessions,
            },
        )

    else:
        # Phase 2: Validate confirmation code and delete sessions
        code_data = await confirmation_codes_dict.get.aio(request.confirmation_code)

        if not code_data:
            logger.error(
                f"Invalid confirmation code attempted: {request.confirmation_code}"
            )
            raise HTTPException(
                status_code=403,
                detail="Invalid confirmation code. Please request a new one.",
            )

        # Check if code has expired
        expires_at = datetime.fromisoformat(code_data["expires_at"])
        if current_time > expires_at:
            await pop_or_none(confirmation_codes_dict, request.confirmation_code)
            logger.warning(
                f"Expired confirmation code used: {request.confirmation_code}"
            )
            raise HTTPException(
                status_code=403,
                detail="Confirmation code has expired. Please request a new one.",
            )

        # Validate that the regex matches the one stored in the confirmation code
        stored_regex = code_data.get("regex")
        if stored_regex != request.regex:
            logger.error(
                f"Regex mismatch: confirmation code expects '{stored_regex}' but got '{request.regex}'"
            )
            raise HTTPException(
                status_code=403,
                detail=f"Regex pattern mismatch. The confirmation code was generated for regex '{stored_regex}'. Please use the same regex pattern or request a new confirmation code.",
            )

        # Code is valid and regex matches - proceed with deletion
        # Filter sessions based on the regex pattern
        matching_session_items = []
        async for session_id, session_data in session_dict.items.aio():
            if pattern.search(session_id):
                matching_session_items.append((session_id, session_data))

        if matching_session_items:
            logger.info(
                f"Attempting graceful shutdown of {len(matching_session_items)} sessions matching regex '{request.regex}'..."
            )

            # Run all graceful shutdowns in parallel
            shutdown_tasks = [
                end_session_id(session_id) for session_id in matching_session_items
            ]

            # Wait for all shutdowns to complete (or timeout)
            deleted_sessions = await asyncio.gather(*shutdown_tasks)
        else:
            deleted_sessions = []

        # Now forcefully clear matching sessions from memory
        for session_id, _ in matching_session_items:
            await cleanup_session(session_id, "bulk_delete_regex")

        # Remove the used confirmation code
        await pop_or_none(confirmation_codes_dict, request.confirmation_code)

        # Count graceful vs forced shutdowns
        graceful_count = sum(
            1 for s in deleted_sessions if s.get("shutdown_method") == "graceful"
        )
        forced_count = len(deleted_sessions) - graceful_count

        logger.warning(
            f"🔥 DELETED {len(deleted_sessions)} sessions matching regex '{request.regex}' (💚 {graceful_count} graceful, ⚠️ {forced_count} forced)"
        )

        return ORJSONResponse(
            status_code=200,
            content={
                "status": "success",
                "message": f"Successfully deleted {len(deleted_sessions)} sessions matching regex '{request.regex}' ({graceful_count} graceful, {forced_count} forced)",
                "regex": request.regex,
                "deleted_sessions": deleted_sessions,
                "graceful_shutdowns": graceful_count,
                "forced_shutdowns": forced_count,
                "timestamp": current_time.isoformat(),
            },
        )


@proxy_router.post("/end_session")
async def end_session(request: EndSessionRequest):
    return await end_session_id(request.session_id)


@proxy_router.post("/session/{session_id}/end")
async def end_session_id(session_id: str):
    """
    End a session by notifying the VM and waiting for acknowledgment.
    Sends an agent-status event with status="done" and waits for the VM to confirm.
    """

    session = await session_dict.get.aio(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    if session.get("status") != SessionStatus.CONNECTED.value:
        await cleanup_session(
            session_id, f"Cleaning up {session.get('status')} session"
        )
        return ORJSONResponse(
            status_code=200,
            content={
                "message": f"Session wasn't connected (it was {session.get('status')}), so it was deleted instead"
            },
        )

    logger.info(f"Gracefully ending session {session_id}")

    try:
        tool_call_id, sse = await create_shutdown_sse(session_id)
        await message_queue.put.aio(sse, block=False, partition=session_id)

        logger.info(f"Sending graceful shutdown signal to session {session_id}")

        # Wait for acknowledgment
        result = await wait_for_queue(result_queue, session_id, 60)

        # Successfully ended
        await cleanup_session(session_id, "Cleaning up connected session")
        logger.info(f"Session {session_id} gracefully ended")
        return ORJSONResponse(
            status_code=200,
            content={
                "message": f"Session {session_id} gracefully ended",
                "output_file": result.get("output_file"),
                "vm_result": result,
                "session_id": session_id,
                "shutdown_method": "graceful",
            },
        )

    except asyncio.TimeoutError:
        logger.warning(f"Session {session_id} did not acknowledge shutdown in time")
        return ORJSONResponse(
            status_code=408,
            content={
                "message": f"Session {session_id} did not acknowledge shutdown in time"
            },
        )
    except Exception as e:
        logger.error(
            f"Error gracefully ending session {session_id}: {traceback.format_exc()}"
        )
        return ORJSONResponse(
            status_code=500,
            content={"message": f"Error gracefully ending session {session_id}: {e}"},
        )


@proxy_router.post("/reset_session")
async def reset_session(request: ResetSessionRequest):
    return await reset_session(request)


@proxy_router.post("/session/{session_id}/reset")
async def reset_session_id(session_id: str):
    """
    Reset a session to its initial checkpoint.
    Sends a restore event to the VM with the initial checkpoint ID.
    """

    if not await session_dict.get.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    initial_checkpoint_id = await session_initial_checkpoint_dict.get.aio(session_id)
    if not initial_checkpoint_id:
        raise HTTPException(
            status_code=400, detail="Session has no initial checkpoint to restore to"
        )

    tool_call_id = await create_tool_call_mapping(session_id)
    sse = format_sse(
        "restore",
        {"tool_call_id": tool_call_id, "checkpoint_id": initial_checkpoint_id},
    )
    # Add message to session queue
    await message_queue.put.aio(sse, block=False, partition=session_id)

    logger.info(
        f"Sending restore command for session {session_id} to checkpoint {initial_checkpoint_id}"
    )

    try:
        # Wait for the restore operation to complete
        result = await wait_for_tool_call(session_id, tool_call_id, timeout_seconds=30)
        logger.info(f"Session {session_id} successfully reset to initial checkpoint")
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
        await pop_or_none(await tool_session_map.get.aio(tool_call_id))

        raise HTTPException(
            status_code=408, detail=f"Timeout waiting for restore confirmation"
        )
    except Exception as e:
        logger.error(f"Error resetting session: {e}")
        await pop_or_none(await tool_session_map.get.aio(tool_call_id))

        raise HTTPException(
            status_code=500, detail=f"Error resetting session: {str(e)}"
        )


class SessionCallbackRequest(BaseModel):
    status: str
    job: dict
    perf: dict
    logs: dict
    output_file: str


@proxy_router.post("/session/{session_id}/callback")
async def session_callback(session_id: str, request: SessionCallbackRequest):
    payload = {
        **request.model_dump(),
        "session_id": session_id,
    }

    await result_queue.put.aio(payload, block=True, partition=session_id)

    logger.info(f"Session callback for {session_id}")
    logger.info(payload)

    # we do a double layer callback actually
    # modal ALWAYS needs to know who ended it
    # but we allow for someone else to also get the result if that makes sense

    callback_url = request.job.get("callback_url", "")
    logger.info(f"Callback url for {session_id}: {callback_url}")

    if callback_url and callback_url != "":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    f"{callback_url}/session/{session_id}/callback", json=payload
                )
        except Exception as e:
            logger.error(f"Error calling callback url {callback_url}: {e}")
            pass  # not a big deal if this fails


@proxy_router.post("/send_message")
async def send_message(request: SendMessageRequest):
    return await session_send(request.session_id, request)


@proxy_router.post("/session/{session_id}/message")
async def session_send(session_id: str, request: SendMessageRequest):
    """Send a message to the VM and wait for the response."""

    # Validate session exists and is connected
    if not await session_dict.get.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    # Create tool call for tracking
    tool_call_id = await create_tool_call_mapping(session_id)
    event_type = request.message.pop("type")
    payload = {
        **request.message,
        "tool_call_id": tool_call_id,
        "session_id": session_id,
    }

    sse = format_sse(event_type, payload)

    await message_queue.put.aio(sse, block=False, partition=session_id)
    await session_heartbeat_dict.put.aio(
        session_id, datetime.now(timezone.utc).isoformat()
    )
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


@proxy_router.get("/task_definition")
async def task_definition(task_id: str):
    return await get_task(task_id)


@proxy_router.get("/task/{task_id}")
async def get_task(task_id: str):
    logger.info(f"Getting task definition for {task_id}")
    return ORJSONResponse(status_code=200, content=db.get_test_case(task_id))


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
        session = await session_dict.get.aio(session_id)

        if not session:
            # Session doesn't exist - send shutdown signal to VM
            logger.warning(
                f"VM tried to connect to non-existent session {session_id}, sending shutdown signal"
            )

            # Generate a tool_call_id for the shutdown signal
            tool_call_id = await create_tool_call_mapping(session_id)
            # Send agent-status done event to properly shutdown the VM
            shutdown_event = {"tool_call_id": tool_call_id, "status": "done"}
            yield format_sse("agent-status", shutdown_event)
            # Also send error for clarity
            yield format_sse(
                "error", {"message": "Session not found - VM should shut down"}
            )
            return

        if session["status"] != "pending":
            yield format_sse("error", {"message": "Session already connected"})
            return

        yield format_sse("connected", {"session_id": session_id})

        # Update session status and prepare initial checkpoint
        session["status"] = "connected"
        await session_dict.put.aio(session_id, session)

        # Start response router task for this session
        await ensure_router_running(session_id)

        # Generate initial checkpoint ID and map it
        initial_checkpoint_id = await create_tool_call_mapping(session_id)
        await session_initial_checkpoint_dict.put.aio(session_id, initial_checkpoint_id)

        logger.info(
            f"Created initial checkpoint ID {initial_checkpoint_id} for session {session_id}"
        )

        # Trigger initial checkpoint capture
        initial_checkpoint_event = {
            "tool_call_id": initial_checkpoint_id,
            "status": "ready",
        }
        yield format_sse("agent-status", initial_checkpoint_event)
        logger.info(f"Sent initial checkpoint trigger for session {session_id}")

        # Keep connection alive and send messages
        heartbeat_count = 0
        try:
            while True:
                message = ""
                try:
                    message = await wait_for_queue(
                        message_queue, session_id, timeout_seconds=3
                    )
                except asyncio.TimeoutError:
                    pass
                except Exception as e:
                    logger.error(
                        f"Error getting message from queue {message_queue.name}: {e}"
                    )
                    raise asyncio.CancelledError("error getting message from queue")

                if message:
                    yield message
                    logger.info(
                        f'SSE message "{message[:29]}..." sent for session {session_id}'
                    )

                # Send heartbeat every 10 polls and check status
                heartbeat_count += 1
                if heartbeat_count % 10 == 0:
                    yield format_sse("heartbeat", {"timestamp": heartbeat_count})

                    if not await session_dict.get.aio(session_id):
                        raise AssertionError
        except AssertionError:
            logger.info(
                f"Session {session_id} deleted while VM connected, sending shutdown signal"
            )

            # Generate tool_call_id for tracking
            tool_call_id = await create_tool_call_mapping(session_id)
            # Send agent-status done event to properly shutdown the VM
            shutdown_event = {"tool_call_id": tool_call_id, "status": "done"}
            yield format_sse("agent-status", shutdown_event)
            yield format_sse(
                "close", {"message": "Session terminated - please shut down"}
            )
        except asyncio.CancelledError:
            # Connection closed by VM - clean up the session
            logger.warning(
                f"VM disconnected from session {session_id}, session removed"
            )
            yield format_sse(
                "close", {"message": "Connection closed - session terminated"}
            )
        except Exception as e:
            logger.error(f"SSE error for session {session_id}: {e}")
            yield format_sse("error", {"message": str(e)})
        finally:
            await cleanup_session(session_id)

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
    session_id = await tool_session_map.get.aio(tool_call_id)

    if not session_id:
        logger.warning(f"No session mapping for tool_call_id {tool_call_id}")
        return ORJSONResponse(
            status_code=404,
            content={"message": f"No session found for tool_call_id {tool_call_id}"},
        )

    await pop_or_none(tool_session_map, tool_call_id)

    # Check if this is an initial checkpoint response
    if await session_initial_checkpoint_dict.get.aio(session_id) == tool_call_id:
        # This is the initial checkpoint confirmation, clean up the mapping
        # We keep the checkpoint_id ourselves but remove from tool_session_map
        logger.info(
            f"Initial checkpoint confirmed for session {session_id}, cleaning up mapping"
        )
        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Initial checkpoint acknowledged",
                "tool_call_id": tool_call_id,
                "session_id": session_id,
            },
        )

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
            f"Toolcall result for session {session_id}, tool_call_id {tool_call_id}"
        )

        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Toolcall result queued",
                "tool_call_id": tool_call_id,
                "session_id": session_id,
            },
        )
    except Exception as e:
        logger.error(f"Error fetching toolcall result: {e}")
        return ORJSONResponse(
            status_code=500,
            content={"message": f"Failed to fetch toolcall result: {str(e)}"},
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
    session_id = await tool_session_map.get.aio(tool_call_id)

    if tool_call_id != await session_initial_checkpoint_dict.get.aio(session_id):
        logger.warning(f"Tool_call_id {tool_call_id} is not the initial checkpoint")
        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Received but checkpoint not saved - not the initial checkpoint"
            },
        )

    try:
        # Read the file content
        content = await file.read()

        # Store in Modal Dict with metadata
        await checkpoint_dict.put.aio(
            tool_call_id,
            {
                "data": content,  # Binary data
                "filename": file.filename or "checkpoint.xlsx",
                "content_type": file.content_type
                or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
                "size": len(content),
            },
        )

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
    checkpoint = await checkpoint_dict.get.aio(tool_call_id)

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
