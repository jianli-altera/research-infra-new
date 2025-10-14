"""
Scheduler - Assigns sessions to VMs (like k8s scheduler)

The scheduler:
- Watches for session creation requests from the scheduler_queue
- Selects a VM using a scheduling algorithm (round-robin)
- Places the session on the selected VM by updating session_store
- Notifies the VM via watch API
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from multicut.servers.api_server.data_stores import session_store, vm_store
from multicut.servers.api_server.event_queue import (
    get_events_queue,
    notify_vm,
)

logger = logging.getLogger(__name__)

# Session readiness timeout - if session doesn't become active within this time, reschedule
SESSION_READINESS_TIMEOUT = 60  # seconds

# Session health check - if active session doesn't send heartbeat within this time, it's unhealthy
SESSION_HEARTBEAT_TIMEOUT = 30  # seconds (matches session_lease_ttl)


class Scheduler:
    """
    Scheduler - Assigns sessions to VMs using round-robin
    Like k8s scheduler: watches for unscheduled pods and binds them to nodes
    """

    def __init__(self):
        self.running = False
        self.vm_index = 0  # For round-robin scheduling

    async def start(self):
        """Start the scheduler"""
        logger.info("Starting scheduler...")
        self.running = True

        try:
            # Run both scheduling loop and session monitoring in parallel
            await asyncio.gather(
                self._schedule_loop(),
                self._session_monitor_loop(),
            )
        except Exception as e:
            logger.error(f"Error in scheduler: {e}", exc_info=True)
        finally:
            self.running = False

    async def stop(self):
        """Stop the scheduler"""
        logger.info("Stopping scheduler...")
        self.running = False

    async def _schedule_loop(self):
        """Main scheduling loop - consumes from scheduler partition in Modal queue"""
        logger.info("Scheduler loop started, waiting for session requests...")

        queue = get_events_queue()
        while self.running:
            try:
                # Wait for session request from scheduler partition
                session_request = await queue.get.aio(partition="scheduler")
                logger.info(
                    f"Processing session request: {session_request.get('session_id')}"
                )

                # Schedule the session
                await self._schedule_session(session_request)

            except Exception as e:
                logger.error(f"Error processing session request: {e}", exc_info=True)

    async def _schedule_session(self, session_request: dict):
        """
        Schedule a session to a VM using round-robin

        In k8s: scheduler binds pod to node by setting pod.spec.nodeName
        Here: scheduler sets session.vm_id and notifies the VM
        """
        session_id = session_request.get("session_id")
        spreadsheet_type = session_request.get("spreadsheet_type", "excel")
        init_file_url = session_request.get("init_file_url")
        api_url = session_request.get("api_url")
        agent_url = session_request.get("agent_url")

        # Select a VM using round-robin
        vm_id = await self._select_vm_round_robin()

        if not vm_id:
            logger.error(
                f"No available VMs to schedule session {session_id} - requeueing"
            )
            # Requeue the request
            await asyncio.sleep(2)  # Wait before retrying
            queue = get_events_queue()
            await queue.put.aio(session_request, partition="scheduler")
            return

        logger.info(f"Scheduling session {session_id} to VM {vm_id}")

        # Create session entry in session_store
        session_data = {
            "session_id": session_id,
            "vm_id": vm_id,
            "status": "creating",
            "spreadsheet_type": spreadsheet_type,
            "created_at": datetime.utcnow().isoformat(),
            "last_lease": None,
            "init_file_url": init_file_url,
            "api_url": api_url,
            "agent_url": agent_url,
        }

        await session_store.put.aio(session_id, session_data)

        # Add session to VM's session list
        if await vm_store.contains.aio(vm_id):
            vm_data = await vm_store.get.aio(vm_id)
            vm_data["sessions"].append(session_id)
            await vm_store.put.aio(vm_id, vm_data)

        logger.info(f"Session {session_id} scheduled to VM {vm_id}")

        # Notify the VM via watch API (sends START event)
        await notify_vm(
            vm_id,
            {
                "type": "START",
                "session": session_data,
            },
        )

    async def _select_vm_round_robin(self) -> Optional[str]:
        """
        Select a VM using round-robin scheduling

        Returns the vm_id of the selected VM, or None if no VMs available
        """
        # Get list of alive VMs
        alive_vms = []
        async for vm_id, vm_data in vm_store.items.aio():
            if vm_data.get("status") == "running":
                # Check if VM is alive (has recent lease)
                if vm_data.get("last_lease"):
                    alive_vms.append(vm_id)

        if not alive_vms:
            logger.warning("No alive VMs available for scheduling")
            return None

        # Round-robin selection
        selected_vm = alive_vms[self.vm_index % len(alive_vms)]
        self.vm_index += 1

        logger.debug(f"Selected VM {selected_vm} (round-robin index: {self.vm_index})")
        return selected_vm

    async def _session_monitor_loop(self):
        """
        Monitor sessions for both readiness timeout and health issues
        - Check if sessions are stuck in "creating" state (timeout)
        - Check if active sessions have stale heartbeats (unhealthy)
        """
        logger.info("Scheduler: Starting session monitor loop")

        while self.running:
            try:
                # Check for readiness timeouts (creating → timeout)
                await self._check_session_timeouts()

                # Check for unhealthy active sessions (stale heartbeats)
                await self._check_session_health()
            except Exception as e:
                logger.error(f"Scheduler: Error in session monitor: {e}", exc_info=True)

            # Check every 10 seconds
            await asyncio.sleep(10)

        logger.info("Scheduler: Session monitor stopped")

    async def _check_session_timeouts(self):
        """
        Check for sessions that haven't become active within timeout
        Reschedule or mark as failed
        """
        now = datetime.utcnow()

        # Check each session in the store
        session_items = []
        async for session_id, session_data in session_store.items.aio():
            session_items.append((session_id, session_data))

        for session_id, session_data in session_items:
            session_status = session_data.get("status")

            # Only check sessions in creating state
            if session_status != "creating":
                continue

            # Check if session is stuck in "creating" state
            created_at = session_data.get("created_at")
            if not created_at:
                continue

            created_time = datetime.fromisoformat(created_at)
            time_elapsed = (now - created_time).total_seconds()

            if time_elapsed > SESSION_READINESS_TIMEOUT:
                logger.warning(
                    f"Scheduler: Session {session_id} timeout after {time_elapsed:.1f}s (status: {session_status})"
                )
                await self._handle_failed_session(session_id, session_data, "timeout")

    async def _check_session_health(self):
        """
        Check health of active sessions
        Detect sessions with stale heartbeats and take action
        """
        now = datetime.utcnow()

        session_items = []
        async for session_id, session_data in session_store.items.aio():
            session_items.append((session_id, session_data))

        for session_id, session_data in session_items:
            status = session_data.get("status")

            # Only monitor active sessions
            if status != "active":
                continue

            last_lease = session_data.get("last_lease")
            if not last_lease:
                # Active session without heartbeat is unusual but may be transitioning
                # Give it some time before taking action
                continue

            # Check if heartbeat is stale
            last_lease_time = datetime.fromisoformat(last_lease)
            time_since_heartbeat = (now - last_lease_time).total_seconds()

            if time_since_heartbeat > SESSION_HEARTBEAT_TIMEOUT:
                logger.warning(
                    f"Scheduler: Session {session_id} has stale heartbeat "
                    f"({time_since_heartbeat:.1f}s since last heartbeat, timeout: {SESSION_HEARTBEAT_TIMEOUT}s)"
                )
                # Handle unhealthy session by rescheduling
                await self._handle_failed_session(
                    session_id, session_data, "stale_heartbeat"
                )

    async def _handle_failed_session(
        self, session_id: str, session_data: dict, reason: str
    ):
        """
        Handle a failed session - clean up and requeue

        Args:
            session_id: The session ID
            session_data: The session data from session_store
            reason: Reason for failure (e.g., "timeout", "stale_heartbeat")
        """
        old_vm_id = session_data.get("vm_id")
        logger.warning(
            f"Scheduler: Handling failed session {session_id} on VM {old_vm_id} (reason: {reason})"
        )

        # Clean up old placement
        if await vm_store.contains.aio(old_vm_id):
            vm_data = await vm_store.get.aio(old_vm_id)
            if session_id in vm_data["sessions"]:
                vm_data["sessions"].remove(session_id)
                await vm_store.put.aio(old_vm_id, vm_data)

        # Notify old VM to stop the session (send DELETED event)
        await notify_vm(
            old_vm_id,
            {
                "type": "DELETED",
                "session": session_data,
            },
        )

        # Requeue the session request - let normal scheduling flow handle it
        logger.info(
            f"Scheduler: Requeueing failed session {session_id} (reason: {reason})"
        )
        session_request = {
            "session_id": session_id,
            "spreadsheet_type": session_data.get("spreadsheet_type", "excel"),
            "init_file_url": session_data.get("init_file_url"),
            "api_url": session_data.get("api_url"),
            "agent_url": session_data.get("agent_url"),
        }
        queue = get_events_queue()
        await queue.put.aio(session_request, partition="scheduler")

        # Mark session as pending in session_store
        session_data["status"] = "pending"
        session_data["vm_id"] = None
        session_data["last_lease"] = None
        await session_store.put.aio(session_id, session_data)
