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
    notify_watch_subscribers,
    scheduler_queue,
)

logger = logging.getLogger(__name__)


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
            await self._schedule_loop()
        except Exception as e:
            logger.error(f"Error in scheduler: {e}", exc_info=True)
        finally:
            self.running = False

    async def stop(self):
        """Stop the scheduler"""
        logger.info("Stopping scheduler...")
        self.running = False

    async def _schedule_loop(self):
        """Main scheduling loop - consumes from scheduler_queue"""
        logger.info("Scheduler loop started, waiting for session requests...")

        while self.running:
            try:
                # Wait for session request from queue
                session_request = await scheduler_queue.get()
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
        vm_id = self._select_vm_round_robin()

        if not vm_id:
            logger.error(
                f"No available VMs to schedule session {session_id} - requeueing"
            )
            # Requeue the request
            await asyncio.sleep(2)  # Wait before retrying
            await scheduler_queue.put(session_request)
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
            "last_status_report": None,
            "init_file_url": init_file_url,
            "api_url": api_url,
            "agent_url": agent_url,
        }

        session_store[session_id] = session_data

        # Add session to VM's session list
        if vm_id in vm_store:
            vm_store[vm_id]["sessions"].append(session_id)

        logger.info(f"Session {session_id} scheduled to VM {vm_id}")

        # Notify the VM via watch API (sends START event)
        await notify_watch_subscribers(
            vm_id,
            {
                "type": "START",
                "session": session_data,
            },
        )

    def _select_vm_round_robin(self) -> Optional[str]:
        """
        Select a VM using round-robin scheduling

        Returns the vm_id of the selected VM, or None if no VMs available
        """
        # Get list of alive VMs
        alive_vms = []
        for vm_id, vm_data in vm_store.items():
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
