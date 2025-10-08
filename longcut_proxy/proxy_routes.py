import asyncio
import json
import logging
import os
import queue
import secrets
import time
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, AsyncGenerator, Optional

import boto3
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
    session_id: str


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
checkpoint_dict = Dict.from_name("longcut-checkpoints", create_if_missing=True)
session_initial_checkpoint_dict = Dict.from_name("longcut-session-initial-checkpoint", create_if_missing=True)
confirmation_codes_dict = Dict.from_name(
    "longcut-confirmation-codes", create_if_missing=True
)

# Initialize Modal Queue with partition support
# Each session_id gets its own partition, ensuring message ordering within sessions
message_queue = Queue.from_name("longcut-message-queue", create_if_missing=True)

# Store tool_call_id to session_id mapping for routing responses
tool_session_map = Dict.from_name(
    "longcut-tool-session-map", create_if_missing=True
)

logger.info("Modal Dicts and Queue initialized successfully")


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def cleanup_all_tool_mappings_for_session(session_id: str) -> int:
    """
    Remove ALL tool_call_id mappings that point to a given session_id.
    Returns the count of mappings removed.

    This is necessary because a single session can have many tool_call_ids:
    - initial_checkpoint_id
    - tool_call_ids from send_message calls
    - tool_call_ids from end_session calls
    - tool_call_ids from reset_session calls
    """
    removed_count = 0
    tool_ids_to_remove = []

    # Find all tool_call_ids that map to this session
    # We need to iterate through the entire map to find them
    try:
        # Modal Dict and regular dict both support items()
        for tool_id, mapped_session_id in tool_session_map.items():
            if mapped_session_id == session_id:
                tool_ids_to_remove.append(tool_id)
    except Exception as e:
        logger.warning(f"Error iterating tool_session_map for cleanup: {e}")

    # Remove all found mappings
    for tool_id in tool_ids_to_remove:
        pop_or_none(tool_session_map, tool_id)
        removed_count += 1

    if removed_count > 0:
        logger.info(
            f"Cleaned up {removed_count} tool mappings for session {session_id}"
        )

    return removed_count


def get_session_with_validation(
    session_id: str, required_status: Optional[SessionStatus] = None
) -> dict:
    """
    Get a session and validate its status.

    Args:
        session_id: The session ID to retrieve
        required_status: Optional required status for the session

    Returns:
        The session dict

    Raises:
        HTTPException: If session not found or status mismatch
    """
    session = session_dict.get(session_id)

    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    if required_status and session.get("status") != required_status.value:
        current_status = session.get("status", "unknown")
        raise HTTPException(
            status_code=400,
            detail=f"Session must be {required_status.value} (current: {current_status})",
        )

    return session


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
    # Clean up ALL tool mappings for this session
    mappings_removed = cleanup_all_tool_mappings_for_session(session_id)

    # Remove the session initial checkpoint mapping
    pop_or_none(session_initial_checkpoint_dict, session_id)

    # Remove the session
    pop_or_none(session_dict, session_id)
    logger.info(
        f"Session {session_id} cleaned up (reason: {reason}, mappings removed: {mappings_removed})"
    )


def format_sse_message(event_type: str, data: Any) -> str:
    """
    Format a message as Server-Sent Event.

    Args:
        event_type: The SSE event type
        data: The data to send (will be JSON serialized)

    Returns:
        Formatted SSE string
    """
    if isinstance(data, str):
        json_data = data
    else:
        json_data = orjson.dumps(data).decode("utf-8")

    return f"event: {event_type}\ndata: {json_data}\n\n"


def normalize_tool_name(name: str) -> str:
    """
    Normalize tool/message type names by replacing hyphens with underscores.
    This allows us to handle both hyphenated and underscore variants consistently.
    """
    if not name:
        return ""
    return name.replace("-", "_")


async def send_shutdown_signal(
    session_id: str, reason: str = "Session terminated"
) -> str:
    """
    Send a proper shutdown signal as SSE.

    Args:
        session_id: The session ID (for logging)
        reason: Reason for shutdown

    Returns:
        SSE formatted shutdown event
    """
    tool_call_id = create_tool_call_mapping(session_id)

    shutdown_event = {"tool_call_id": tool_call_id, "status": "done", "reason": reason}

    logger.info(f"Sending shutdown signal for session {session_id}: {reason}")
    return format_sse_message("agent-status", shutdown_event)


def get_output_file_path(session: dict) -> str:
    """
    Construct the output file path for a session.

    Args:
        session: The session dict

    Returns:
        The output file path
    """
    experiment = session.get("experiment", "test")
    task_id = session.get("task_id", "unknown")
    session_id = session.get("session_id", "unknown")

    return f"rl_env/{experiment}/{task_id}/{session_id}/output.xlsx"


async def gracefully_end_session(
    session_id: str, session_data: dict, timeout: int = 10
) -> dict:
    """
    Attempt to gracefully end a session by notifying the VM.

    Args:
        session_id: The session ID to end
        session_data: The session data dict
        timeout: Timeout in seconds for VM acknowledgment

    Returns:
        Dict with shutdown details
    """
    result = {
        "session_id": session_id,
        "status": session_data.get("status"),
        "created_at": session_data.get("created_at"),
        "deleted_at": datetime.utcnow().isoformat(),
        "shutdown_method": "forced",
        "output_file": None,
    }

    try:
        # Only try to gracefully end connected sessions
        if session_data.get("status") != SessionStatus.CONNECTED.value:
            return result

        # Create tool call for tracking
        tool_call_id = create_tool_call_mapping(session_id)

        # Create the agent-status message
        end_session_message = {
            "type": "agent_status",
            "status": "done",
            "tool_call_id": tool_call_id,
            "session_id": session_id,
        }

        # Add message to session queue
        session_data["messages"].append(end_session_message)
        session_dict[session_id] = session_data

        logger.info(f"Sending graceful shutdown signal to session {session_id}")

        # Wait for acknowledgment
        vm_result = await wait_for_response(
            session_id, tool_call_id, timeout_seconds=timeout
        )

        # Successfully ended
        result["shutdown_method"] = "graceful"
        result["output_file"] = get_output_file_path(session_data)
        result["vm_result"] = vm_result

        logger.info(f"Session {session_id} gracefully ended")

        # Clean up mappings
        pop_or_none(tool_session_map, tool_call_id)

    except asyncio.TimeoutError:
        logger.warning(f"Session {session_id} did not acknowledge shutdown in time")
        result["shutdown_method"] = "forced_timeout"
    except Exception as e:
        logger.error(f"Error gracefully ending session {session_id}: {e}")
        result["shutdown_method"] = "forced_error"
        result["error"] = str(e)

    return result


async def setup_aws_resources(
    session_id: str, task_id: str, experiment: str, api_url: str, initial_file: str
) -> None:
    """
    Set up AWS resources (SQS/DDB) for a new session.

    Args:
        session_id: The session ID
        task_id: The task ID
        experiment: The experiment name
        api_url: The API URL to use
        initial_file: The initial Excel file name
    """
    # Assume role with web identity
    sts = boto3.client("sts", region_name="us-west-1")
    creds_response = sts.assume_role_with_web_identity(
        RoleArn="arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner",
        RoleSessionName="longcut-zweihander-modal-runner",
        WebIdentityToken=os.getenv("MODAL_IDENTITY_TOKEN"),
    )["Credentials"]

    logger.info("Assumed role with web identity")

    # Convert STS credentials format to boto3 client format
    boto3_creds = {
        "aws_access_key_id": creds_response["AccessKeyId"],
        "aws_secret_access_key": creds_response["SecretAccessKey"],
        "aws_session_token": creds_response["SessionToken"],
    }

    # Send message to SQS
    sqs = boto3.client("sqs", region_name="us-west-1", **boto3_creds)
    sqs.send_message(
        QueueUrl="https://sqs.us-west-1.amazonaws.com/411731113094/longcut-zweihander-sqs.fifo",
        MessageGroupId=session_id,
        MessageDeduplicationId=session_id,
        MessageBody=orjson.dumps(
            {
                "files": [], 
                "prompts": ["say hi in cell a1"]
            }
        ).decode("utf-8"),
        MessageAttributes={
            "initial_sheet": {"DataType": "String", "StringValue": initial_file},
            "be_id": {"DataType": "String", "StringValue": experiment},
            "task_id": {"DataType": "String", "StringValue": task_id},
            "api_url": {"DataType": "String", "StringValue": api_url},
            "agent_url": {
                "DataType": "String",
                "StringValue": "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run",
            },
            "session": {"DataType": "String", "StringValue": "true"},
        },
    )

    # Update DynamoDB
    ddb = boto3.client("dynamodb", region_name="us-west-1", **boto3_creds)
    ddb.put_item(
        TableName="longcut-zweihander-ddb",
        Item={
            "run": {"S": session_id},
            "status": {"S": "QUEUED"},
        },
    )

    logger.info(f"AWS resources set up for session {session_id} (SQS and DDB updated)")


async def wait_for_response(
    session_id: str, tool_call_id: str, timeout_seconds = 300
) -> dict:
    """
    Wait for a response message in the session's queue partition.
    This replaces the future-based waiting mechanism.
    """

    start_time = time.time()

    while True:
        elapsed = (time.time() - start_time)
        if elapsed > timeout_seconds:
            raise asyncio.TimeoutError(
                f"Timeout waiting for response after {timeout_seconds} seconds"
            )

        try:
            # Get message from the session's partition with a short timeout
            # The partition ensures we only see messages for this session
            message = await asyncio.wait_for(
                asyncio.to_thread(
                    message_queue.get,
                    block=True,
                    timeout=1, 
                    partition=session_id,  # Use partition parameter, not partition_key
                ),
                timeout=1.5
            )

            if message and isinstance(message, dict):
                # Check if this is the response we're waiting for
                if (
                    message.get("message_type") == "response"
                    and message.get("tool_call_id") == tool_call_id
                ):
                    logger.info(f"Received response for tool_call_id {tool_call_id}")
                    return message.get("payload", {})
                else:
                    # Not our message, put it back for someone else
                    # This shouldn't happen often due to partitioning
                    logger.debug(
                        f"Received message for different tool_call: {message.get('tool_call_id')}"
                    )
                    await asyncio.to_thread(
                        message_queue.put,
                        message,
                        block=False,  # Don't block when putting back
                        partition=session_id,  # Use partition parameter, not partition_key
                    )

        except asyncio.TimeoutError:
            # No message available, continue polling
            continue
        except queue.Empty:
            # Queue is empty (normal condition when polling), continue
            continue
        except Exception as e:
            logger.exception(f"Error getting message from queue: {e}")
            await asyncio.sleep(0.5)  # Brief pause on error


PROTECTED_SESSION_IDS = [
    "all"
]

# ============================================================================
# ROUTE HANDLERS
# ============================================================================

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
            status_code=200,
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
    initial_file = os.path.basename(task_info["initial_file"])

    # Create session
    current_time = datetime.utcnow().isoformat()
    session_dict[request.session_id] = {
        "session_id": request.session_id,
        "task_id": request.task_id,
        "experiment": experiment,
        "status": SessionStatus.PENDING.value,
        "messages": [],  # Message queue for SSE
        "created_at": current_time,
        "last_message_received_at": current_time,
    }

    # Set up AWS resources
    await setup_aws_resources(
        session_id=request.session_id,
        task_id=request.task_id,
        experiment=experiment,
        api_url=api_url,
        initial_file=initial_file,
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
    try:
        session = get_session_with_validation(session_id)
        return ORJSONResponse(status_code=200, content={"session": session})
    except HTTPException as e:
        return ORJSONResponse(status_code=e.status_code, content={"message": e.detail})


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
    """
    Clean up disconnected, stale, and pending sessions.
    This is a maintenance endpoint to clean up any zombie sessions.
    
    Cleanup criteria:
    - Non-connected sessions (disconnected, ended)
    - Pending sessions older than 1 hour
    - Connected sessions with no messages received in 15 minutes
    """
    cleaned_sessions = []
    sessions_to_remove = []
    current_time = datetime.utcnow()

    # Identify sessions to clean up
    for session_id, session in session_dict.items():
        status = session.get("status")
        should_remove = False
        reason = ""

        # Clean up non-connected sessions that aren't pending
        if status not in [SessionStatus.CONNECTED.value, SessionStatus.PENDING.value]:
            should_remove = True
            reason = f"status={status}"

        # Clean up very old pending sessions (> 1 hour)
        elif status == SessionStatus.PENDING.value:
            created_at = session.get("created_at")
            if created_at:
                try:
                    created_time = datetime.fromisoformat(created_at)
                    age_seconds = (current_time - created_time).total_seconds()
                    if age_seconds > 3600:  # 1 hour
                        should_remove = True
                        reason = f"stale pending ({int(age_seconds / 60)} minutes old)"
                except Exception as e:
                    logger.error(
                        f"Error parsing created_at for session {session_id}: {e}"
                    )
        
        # Clean up connected sessions with no recent messages (> 15 minutes)
        elif status == SessionStatus.CONNECTED.value:
            last_message_at = session.get("last_message_received_at")
            if last_message_at:
                try:
                    last_message_time = datetime.fromisoformat(last_message_at)
                    idle_seconds = (current_time - last_message_time).total_seconds()
                    if idle_seconds > 900:  # 15 minutes
                        should_remove = True
                        reason = f"idle for {int(idle_seconds / 60)} minutes (no messages)"
                except Exception as e:
                    logger.error(
                        f"Error parsing last_message_received_at for session {session_id}: {e}"
                    )

        if should_remove:
            sessions_to_remove.append((session_id, session, reason))

    # Clean up identified sessions
    for session_id, session, reason in sessions_to_remove:
        cleanup_session(session_id, reason)

        cleaned_sessions.append(
            {
                "session_id": session_id,
                "status": session.get("status"),
                "created_at": session.get("created_at"),
                "cleaned_at": current_time.isoformat(),
                "reason": reason,
            }
        )

    logger.info(f"Cleaned up {len(cleaned_sessions)} stale sessions")

    return ORJSONResponse(
        status_code=200,
        content={
            "message": f"Cleaned up {len(cleaned_sessions)} stale sessions",
            "cleaned_sessions": cleaned_sessions,
        },
    )

@proxy_router.post("/delete_sessions")
async def delete_sessions(request: DeleteSessionsRequest):
    return await delete_all_sessions(request)

@proxy_router.delete("/session/all")
async def delete_all_sessions(request: DeleteSessionsRequest):
    """
    Two-phase deletion for safety with regex filtering:
    1. First call (with regex, no confirmation_code): generates a temporary confirmation code
    2. Second call (with same regex + confirmation_code): deletes matching sessions

    Regex patterns:
    - "*" matches all sessions (treated as ".*" regex)
    - Any other string is treated as a regex pattern matching session IDs
    
    Confirmation codes expire after 5 minutes for security and are tied to the regex pattern.
    """
    import re
    
    current_time = datetime.utcnow()
    
    # Convert "*" to ".*" for "match all" convenience
    regex_pattern = request.regex if request.regex != "*" else ".*"
    
    # Compile regex to validate it and use for matching
    try:
        pattern = re.compile(regex_pattern)
    except re.error as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid regex pattern: {str(e)}"
        )

    if not request.confirmation_code:
        # Phase 1: Generate confirmation code and show matching sessions
        # Clean up expired confirmation codes first
        expired_codes = [
            code
            for code, data in confirmation_codes_dict.items()
            if data.get("expires_at")
            and datetime.fromisoformat(data["expires_at"]) < current_time
        ]
        for code in expired_codes:
            pop_or_none(confirmation_codes_dict, code)

        # Find sessions matching the regex pattern
        matching_sessions = []
        for session_id, session_data in session_dict.items():
            if pattern.search(session_id):
                matching_sessions.append({
                    "session_id": session_id,
                    "status": session_data.get("status", "unknown"),
                    "created_at": session_data.get("created_at", "unknown")
                })
        
        session_count = len(matching_sessions)
        
        if session_count == 0:
            return ORJSONResponse(
                status_code=200,
                content={
                    "status": "no_matches",
                    "message": f"No sessions match the regex pattern: {request.regex}",
                    "regex": request.regex,
                    "matching_sessions": []
                }
            )

        # Generate new confirmation code
        confirmation_code = secrets.token_urlsafe(16)
        expiry_time = current_time + timedelta(minutes=5)

        # Store the confirmation code with expiration AND the regex pattern
        confirmation_codes_dict[confirmation_code] = {
            "created_at": current_time.isoformat(),
            "expires_at": expiry_time.isoformat(),
            "action": "delete_sessions_regex",
            "regex": request.regex,  # Store the original regex pattern
            "requestor": "api_user",
        }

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
                "session_details": matching_sessions
            },
        )

    else:
        # Phase 2: Validate confirmation code and delete sessions
        code_data = confirmation_codes_dict.get(request.confirmation_code)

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
            pop_or_none(confirmation_codes_dict, request.confirmation_code)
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
        for session_id, session_data in session_dict.items():
            if pattern.search(session_id):
                matching_session_items.append((session_id, session_data))

        if matching_session_items:
            logger.info(
                f"Attempting graceful shutdown of {len(matching_session_items)} sessions matching regex '{request.regex}'..."
            )

            # Run all graceful shutdowns in parallel
            shutdown_tasks = [
                gracefully_end_session(session_id, session_data)
                for session_id, session_data in matching_session_items
            ]

            # Wait for all shutdowns to complete (or timeout)
            deleted_sessions = await asyncio.gather(*shutdown_tasks)
        else:
            deleted_sessions = []

        # Now forcefully clear matching sessions from memory
        for session_id, _ in matching_session_items:
            cleanup_session(session_id, "bulk_delete_regex")

        # Remove the used confirmation code
        pop_or_none(confirmation_codes_dict, request.confirmation_code)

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
    try:
        # Validate session exists and is connected
        session = get_session_with_validation(session_id)

        if session.get("status") != SessionStatus.CONNECTED.value:
            # Clean up non-connected session immediately
            cleanup_session(session_id, "not_connected")
            return ORJSONResponse(
                status_code=200,
                content={
                    "message": f"Session ended (was {session.get('status')})",
                    "session_id": session_id,
                },
            )

        # Attempt graceful shutdown
        result = await gracefully_end_session(session_id, session, timeout=30)

        # Clean up the session
        cleanup_session(session_id, "ended_by_request")

        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Session ended successfully",
                "session_id": session_id,
                "output_file": result.get("output_file"),
                "shutdown_method": result.get("shutdown_method"),
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error ending session: {e}")

        # Force cleanup on error
        cleanup_session(session_id, f"error: {str(e)}")

        raise HTTPException(status_code=500, detail=f"Error ending session: {str(e)}")


@proxy_router.post("/reset_session")
async def reset_session(request: ResetSessionRequest):
    return await reset_session(request.session_id)


@proxy_router.post("/session/{session_id}/reset")
async def reset_session_id(session_id: str):
    """
    Reset a session to its initial checkpoint.
    Sends a restore event to the VM with the initial checkpoint ID.
    """

    session = get_session_with_validation(session_id, SessionStatus.CONNECTED)

    # Validate session exists and is connected
    initial_checkpoint_id = session_initial_checkpoint_dict.get(session_id)
    if not initial_checkpoint_id:
        raise HTTPException(
            status_code=400, detail="Session has no initial checkpoint to restore to"
        )

    # Verify checkpoint exists in storage
    checkpoint = checkpoint_dict.get(initial_checkpoint_id)
    if not checkpoint:
        raise HTTPException(
            status_code=400,
            detail=f"Initial checkpoint {initial_checkpoint_id} not found in storage",
        )

    # Create tool call for tracking
    tool_call_id = create_tool_call_mapping(session_id)

    # Create the restore message
    restore_message = {
        "type": "restore",
        "tool_call_id": tool_call_id,
        "checkpoint_id": initial_checkpoint_id,
        "session_id": session_id,
    }

    # Add message to session queue
    session["messages"].append(restore_message)
    session_dict[session_id] = session

    logger.info(
        f"Sending restore command for session {session_id} to checkpoint {initial_checkpoint_id}"
    )

    try:
        # Wait for the restore operation to complete
        result = await wait_for_response(
            session_id, tool_call_id, timeout_seconds=30
        )

        logger.info(
            f"Session {session_id} successfully reset to initial checkpoint"
        )

        # Clean up mapping
        pop_or_none(tool_session_map, tool_call_id)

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
            status_code=408, detail="Timeout waiting for restore confirmation"
        )
    except Exception as e:
        logger.error(f"Error resetting session: {e}")
        pop_or_none(tool_session_map, tool_call_id)

        raise HTTPException(
            status_code=500, detail=f"Error resetting session: {str(e)}"
        )

@proxy_router.post("/send_message")
async def send_message(request: SendMessageRequest):
    return await session_send(request.session_id, request)


@proxy_router.post("/session/{session_id}/message")
async def session_send(session_id: str, request: SendMessageRequest):
    """Send a message to the VM and wait for the response."""

    # Validate session exists and is connected
    session = get_session_with_validation(session_id, SessionStatus.CONNECTED)

    # Create tool call for tracking
    tool_call_id = create_tool_call_mapping(session_id)

    # Add tool_call_id to the message for tracking
    message_with_id = {
        **request.message,
        "tool_call_id": tool_call_id,
        "session_id": session_id,
    }

    # Add message to session queue for SSE delivery
    session["messages"].append(message_with_id)
    session["last_message_received_at"] = datetime.utcnow().isoformat()
    session_dict[session_id] = session

    logger.info(
        f"Message queued for session {session_id} with tool_call_id {tool_call_id}"
    )

    try:
        # Wait for response
        result = await wait_for_response(
            session_id, tool_call_id, request.timeout_seconds
        )

        logger.info(f"Received result for tool_call_id {tool_call_id}")

        # Clean up mapping
        pop_or_none(tool_session_map, tool_call_id)

        return ORJSONResponse(
            status_code=200, content={"tool_call_id": tool_call_id, "result": result}
        )

    except asyncio.TimeoutError:
        logger.warning(f"Timeout waiting for result for tool_call_id {tool_call_id}")
        pop_or_none(tool_session_map, tool_call_id)

        raise HTTPException(
            status_code=408,
            detail=f"Timeout waiting for VM response after {request.timeout_seconds} seconds",
        )
    except Exception as e:
        logger.error(f"Error processing message: {e}")
        pop_or_none(tool_session_map, tool_call_id)

        raise HTTPException(
            status_code=500, detail=f"Error processing message: {str(e)}"
        )

@proxy_router.get("/task_definition")
async def task_definition(task_id: str):
    return await get_task()


@proxy_router.get("/task/{task_id}")
async def get_task(task_id: str):
    logger.info(f"Getting task definition for {task_id}")
    return ORJSONResponse(status_code=200, content=db.get_test_case(task_id))

@proxy_router.get("/vm/session/{session_id}")
async def get_vm_by_session(session_id: str):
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
            yield f"event: agent-status\ndata: {json.dumps(shutdown_event)}\n\n"

            # Also send error for clarity
            yield f"event: error\ndata: {json.dumps({'message': 'Session not found - VM should shut down'})}\n\n"
            return

        if session["status"] != "pending":
            yield f"event: error\ndata: {json.dumps({'message': 'Session already connected'})}\n\n"
            return

        # Send connection confirmation
        yield f"event: connected\ndata: {json.dumps({'session_id': session_id})}\n\n"

        # Update session status and prepare initial checkpoint
        session["status"] = "connected"

        # Generate initial checkpoint ID and map it
        checkpoint_id = create_tool_call_mapping(session_id)
        tool_session_map[checkpoint_id] = session_id
        session["initial_checkpoint_id"] = checkpoint_id
        session_initial_checkpoint_dict[session_id] = checkpoint_id
        logger.info(
            f"Created initial checkpoint ID {checkpoint_id} for session {session_id}"
        )

        # Save all session updates at once
        session_dict[session_id] = session

        # Trigger initial checkpoint capture
        initial_checkpoint_event = {"tool_call_id": checkpoint_id, "status": "ready"}
        yield f"event: agent-status\ndata: {json.dumps(initial_checkpoint_event)}\n\n"
        logger.info(f"Sent initial checkpoint trigger for session {session_id}")

        # TODO: if checkpoint is available, send it to the VM
        logger.info(f"VM connected to session {session_id}")

        # Keep connection alive and send messages
        heartbeat_count = 0
        try:
            while True:
                # Check if session still exists
                session = session_dict.get(session_id)
                if not session:
                    # Session was deleted while VM was connected - send proper shutdown signal
                    logger.info(
                        f"Session {session_id} deleted while VM connected, sending shutdown signal"
                    )

                    # Generate tool_call_id for tracking
                    tool_call_id = create_tool_call_mapping(session_id)

                    # Send agent-status done event to properly shutdown the VM
                    shutdown_event = {"tool_call_id": tool_call_id, "status": "done"}
                    yield f"event: agent-status\ndata: {json.dumps(shutdown_event)}\n\n"

                    # Then send close event
                    yield f"event: close\ndata: {json.dumps({'message': 'Session terminated - please shut down'})}\n\n"
                    break

                # Send queued messages
                if session["messages"]:
                    message = session["messages"].pop(0)

                    # Normalize tool names to handle both hyphen and underscore variants
                    msg_type = normalize_tool_name(message.get("type", ""))
                    tool_name = normalize_tool_name(message.get("tool", ""))

                    # Determine event type based on message content
                    event_type = "message"  # default

                    # Check for specific tool types that the addin expects
                    if msg_type == "execute_code" or tool_name == "execute_code":
                        event_type = "execute-code"
                        # Format the data as ExecuteCodeEvent
                        event_data = {
                            "tool_call_id": message.get("tool_call_id"),
                            "code": message.get(
                                "code", message.get("args", {}).get("code", "")
                            ),
                        }
                    elif (
                        msg_type == "add_edgar_files" or tool_name == "add_edgar_files"
                    ):
                        event_type = "add-edgar-files"
                        event_data = {
                            "files": message.get(
                                "files", message.get("args", {}).get("files", [])
                            )
                        }
                    elif (
                        msg_type == "clarifying_questions"
                        or tool_name == "clarifying_questions"
                    ):
                        event_type = "clarifying-questions"
                        event_data = message  # Pass through the whole message
                    elif (
                        msg_type == "update_todo_list"
                        or tool_name == "update_todo_list"
                    ):
                        event_type = "update-todo-list"
                        event_data = {
                            "todo_list": message.get(
                                "todo_list",
                                message.get("args", {}).get("todo_list", []),
                            )
                        }
                    elif msg_type == "agent_status":
                        event_type = "agent-status"
                        event_data = {
                            "tool_call_id": message.get("tool_call_id"),
                            "status": message.get("status", "running"),
                        }
                    elif msg_type == "restore":
                        event_type = "restore"
                        event_data = {
                            "tool_call_id": message.get("tool_call_id"),
                            "checkpoint_id": message.get("checkpoint_id"),
                        }
                    else:
                        # For any other message type, send as generic message
                        event_data = message

                    # Send the SSE event with the correct type
                    yield f"event: {event_type}\ndata: {json.dumps(event_data)}\n\n"

                    logger.info(
                        f"Sent {event_type} event to VM: {message.get('tool_call_id')}"
                    )

                    # Update session dict
                    session_dict[session_id] = session

                # Send heartbeat every 30 seconds
                heartbeat_count += 1
                if heartbeat_count % 30 == 0:
                    yield f"event: heartbeat\ndata: {json.dumps({'timestamp': heartbeat_count})}\n\n"

                await asyncio.sleep(1)

        except asyncio.CancelledError:
            # Connection closed by VM - clean up the session
            if session_id in session_dict:
                # Clean up ALL tool mappings for this session
                cleanup_all_tool_mappings_for_session(session_id)

                # Remove the session entirely - disconnected sessions can't reconnect anyway
                pop_or_none(session_dict, session_id)
                logger.warning(
                    f"VM disconnected from session {session_id}, session removed"
                )

            yield f"event: close\ndata: {json.dumps({'message': 'Connection closed - session terminated'})}\n\n"
        except Exception as e:
            logger.error(f"SSE error for session {session_id}: {e}")

            # Clean up session on error too
            if session_id in session_dict:
                # Clean up ALL tool mappings for this session
                cleanup_all_tool_mappings_for_session(session_id)

                # Remove the session - errored connections can't recover
                pop_or_none(session_dict, session_id)
                logger.error(f"Session {session_id} terminated due to SSE error")

            yield f"event: error\ndata: {json.dumps({'message': str(e)})}\n\n"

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
Now uses Modal Queue instead of futures.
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
        # We keep the checkpoint_id in the session data but remove from tool_session_map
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
        await asyncio.to_thread(
            message_queue.put,
            response_message,
            block=True,
            timeout=10.0,  # Give it 10 seconds to put the message
            partition=session_id,  # Use partition parameter, not partition_key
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
    session_id  = tool_session_map.get(tool_call_id)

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
            "uploaded_at": datetime.utcnow().isoformat(),
            "size": len(content),
        }

        logger.info(f"Checkpoint saved for {tool_call_id}, size: {len(content)} bytes")

        return ORJSONResponse(
            status_code=200,
            content={
                "message": "Checkpoint uploaded successfully",
                "tool_call_id": tool_call_id,
                "size": len(content),
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    except Exception as e:
        logger.error(f"Failed to save checkpoint: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to save checkpoint: {str(e)}"
        )


"""
Retrieve checkpoint - returns the saved Excel file for restoration.
"""


@proxy_router.get("/{tool_call_id}/checkpoint")
async def get_checkpoint(tool_call_id: str):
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
