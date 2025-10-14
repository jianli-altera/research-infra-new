"""
Event Queue - Distributed queue using Modal Queue for session events
Handles persistent event distribution to cutlet agents across server restarts

Uses Modal Queue partitions:
- Each VM gets its own partition (keyed by vm_id)
- Scheduler has its own partition
- All use the same underlying Modal Queue object
"""

import logging
from typing import Optional

import modal

logger = logging.getLogger(__name__)

# Single Modal Queue with partitions for all VMs and scheduler
_events_queue: Optional[modal.Queue] = None


def get_events_queue() -> modal.Queue:
    """
    Get or create the global events Modal Queue

    This queue uses partitions to separate events for different VMs and the scheduler.
    Queues are persistent across server restarts and shared across containers.
    """
    global _events_queue

    if _events_queue is None:
        logger.info("Creating Modal Queue for multicut events")
        _events_queue = modal.Queue.from_name("multicut-events", create_if_missing=True)

    return _events_queue


async def notify_vm(vm_id: str, event: dict):
    """
    Send event to VM's partition in the Modal Queue

    This replaces the SSE watch subscriber mechanism with persistent queues
    that survive server restarts.

    Args:
        vm_id: VM identifier (used as partition key)
        event: Event dict to send to the VM
    """
    try:
        queue = get_events_queue()
        # Use vm_id as partition key
        await queue.put.aio(event, partition=vm_id)
        logger.info(
            f"Sent event to VM {vm_id} partition - event type: {event.get('type')}"
        )
    except Exception as e:
        logger.error(
            f"Failed to send event to VM {vm_id} partition: {e}", exc_info=True
        )


async def enqueue_session_request(session_request: dict):
    """
    Enqueue a session creation request for the scheduler to process

    Uses the "scheduler" partition in the global events queue.
    """
    try:
        queue = get_events_queue()
        # Use "scheduler" as partition key
        await queue.put.aio(session_request, partition="scheduler")
        logger.info(f"Enqueued session request: {session_request.get('session_id')}")
    except Exception as e:
        logger.error(f"Failed to enqueue session request: {e}", exc_info=True)
