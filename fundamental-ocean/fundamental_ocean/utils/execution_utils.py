"""Utilities for execution analysis and status checking."""

# Statuses that indicate the execution is still in progress
IN_PROGRESS_STATUSES = {
    "agent_running",
    "running",
    "verifying",
    "analysing",
    "in_progress",
    "not_started",
}

# Statuses that indicate the execution failed (not incomplete, just failed)
FAILED_STATUSES = {
    "failed",
    "error",
    "agent_failed",
    "verification_failed",
    "analysis_failed",
    "cancelled",
}


def is_execution_incomplete(
    conversation_parts: list[dict] | None,
    status: str | None = None,
) -> bool:
    """
    Check if a completed execution was actually interrupted before the agent finished.

    An execution is considered incomplete if:
    1. The execution status is "completed" (not running or failed)
    2. AND one of:
       - There are no conversation_parts
       - The last message is not from the assistant (type != "ai")
       - The last AI message has no text content
       - The last AI message has a pending tool_use block

    This specifically identifies executions that were MARKED as completed but
    were actually interrupted. Running or failed executions are NOT incomplete.

    Args:
        conversation_parts: List of conversation messages from the execution.
            Each message should have a "type" field ("human" or "ai").
        status: The execution status (e.g., "completed", "agent_running", "failed").

    Returns:
        True if the execution appears to have been interrupted despite being
        marked as completed. False for running, failed, or genuinely complete executions.
    """
    # Normalize status to lowercase for comparison
    normalized_status = (status or "").lower()

    # Don't mark running executions as incomplete - they're still in progress
    if normalized_status in IN_PROGRESS_STATUSES:
        return False

    # Don't mark failed executions as incomplete - they failed, not interrupted
    if normalized_status in FAILED_STATUSES:
        return False

    # For completed executions, check the conversation for signs of interruption
    if not conversation_parts or len(conversation_parts) == 0:
        # No conversation data - can't determine, assume incomplete
        return True

    last_message = conversation_parts[-1]

    # If last message is not from AI, execution was interrupted
    if last_message.get("type") != "ai":
        return True

    # Inspect the content blocks to detect interruption.
    #
    # Why content inspection instead of response_metadata.stop_reason?
    # - The stop_reason field is often missing from response_metadata entirely
    # - When missing, checking `stop_reason == "tool_use"` incorrectly passes
    # - Content inspection directly validates what's actually in the response
    #
    # A complete execution should have:
    # - At least one text block with actual content
    # - No pending tool_use blocks (which indicate mid-tool-call interruption)
    content = last_message.get("content", [])
    has_text = False
    has_tool_use = False

    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text" and block.get("text"):
                    has_text = True
                elif block.get("type") == "tool_use":
                    has_tool_use = True
    elif isinstance(content, str) and content:
        # Content can sometimes be a plain string
        has_text = True

    # No text content means the agent was interrupted before responding
    if not has_text:
        return True

    # A tool_use block means the agent was interrupted mid-tool-call
    if has_tool_use:
        return True

    return False
