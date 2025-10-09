"""
Event Queue - Watch API implementation for session events
Handles SSE streaming of session lifecycle events to cutlet agents
"""

import asyncio
import logging

logger = logging.getLogger(__name__)

# Watch mechanism - tracks subscribers for each vm_id
# In k8s, watch API streams changes via chunked HTTP (similar to SSE)
watch_subscribers = {}  # vm_id -> list of asyncio.Queue objects

# Scheduler queue - for session placement requests
# Scheduler consumes from this queue and assigns sessions to VMs
scheduler_queue = asyncio.Queue()


async def notify_watch_subscribers(vm_id: str, event: dict):
    """Notify all watch subscribers for this VM about a session change"""
    if vm_id not in watch_subscribers:
        return

    # Send event to all subscribers
    dead_queues = []
    for queue in watch_subscribers[vm_id]:
        try:
            await queue.put(event)
        except Exception:
            dead_queues.append(queue)

    # Clean up dead queues
    for queue in dead_queues:
        watch_subscribers[vm_id].remove(queue)


async def enqueue_session_request(session_request: dict):
    """Enqueue a session creation request for the scheduler to process"""
    await scheduler_queue.put(session_request)
    logger.info(f"Enqueued session request: {session_request.get('session_id')}")
