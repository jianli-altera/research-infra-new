"""
Agent Routes - Thin wrapper around session routes
Maps agent → session concepts
"""

from fastapi import APIRouter

agent_router = APIRouter(prefix="/agents")


@agent_router.get("/{session_id}/events")
async def agent_events(session_id: str):
    """SSE endpoint for agent (would implement SSE here)"""
    # TODO: Implement SSE similar to longcut_proxy /{session_id}/events
    pass


@agent_router.post("/{tool_call_id}/exec")
async def exec_agent_command(tool_call_id: str):
    """Agent posts command result (would implement here)"""
    # TODO: Implement similar to longcut_proxy /{tool_call_id}/exec
    pass


@agent_router.post("/sessions/{session_id}/message")
async def send_message_to_agent(session_id: str, message: dict):
    """Send message to agent (would implement here)"""
    # TODO: Implement similar to longcut_proxy /sessions/{agent_id}/message
    pass
