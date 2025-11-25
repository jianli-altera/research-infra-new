#!/usr/bin/env python3
"""
Test client for the Longcut Proxy API.
Allows starting, stopping, and getting session information.
"""

from datetime import datetime
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://fairies-dev--longcut-proxy-longcut-proxy-api.modal.run"


class LongcutProxyClient:
    """Client for interacting with the Longcut Proxy API."""

    def __init__(
        self,
        base_url: str = BASE_URL,
    ):
        """
        Initialize the client with the base URL.

        Args:
            base_url: The base URL of the proxy API
        """
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(
            {"Content-Type": "application/json", "Accept": "application/json"}
        )

    def start_session(
        self, session_id: str, task_id: str, print_all: bool = True
    ) -> dict:
        """
        Start a new session with the proxy.

        Args:
            session_id: Optional session ID, generates UUID if not provided

        Returns:
            Response from the API
        """
        if not session_id:
            session_id = f"test-session-{uuid.uuid4().hex[:8]}"

        print(f"🚀 Starting session: {session_id}")

        response = self.session.post(
            f"{self.base_url}/session",
            json={"session_id": session_id, "task_id": task_id},
        )

        if response.status_code == 200:
            if print_all:
                print(f"✅ Session started successfully: {session_id}")
            return {
                "success": True,
                "session_id": session_id,
                "response": response.json(),
            }
        else:
            if print_all:
                print(f"❌ Failed to start session: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def stop_session(self, session_id: str, print_all: bool = True) -> dict:
        """
        Stop an existing session.
        This sends an agent-status "done" event and waits for VM acknowledgment.

        Args:
            session_id: The session ID to stop

        Returns:
            Response from the API
        """
        print(f"🛑 Stopping session: {session_id}")
        print("   Sending agent-status 'done' signal to VM...")

        response = self.session.post(
            f"{self.base_url}/session/{session_id}/end", json={"session_id": session_id}
        )

        if response.status_code == 200:
            data = response.json()
            if "warning" in data:
                if print_all:
                    print(f"⚠️  Session stopped with warning: {session_id}")
                    print(f"   Warning: {data.get('warning')}")
            else:
                if print_all:
                    print(f"✅ Session stopped successfully: {session_id}")
                    print("   VM acknowledged shutdown")
            return {"success": True, "response": data}
        elif response.status_code == 404:
            if print_all:
                print(f"⚠️  Session not found: {session_id}")
            return {"success": False, "error": "Session not found"}
        else:
            if print_all:
                print(f"❌ Failed to stop session: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def reset_session(self, session_id: str, print_all: bool = True) -> dict:
        response = self.session.post(
            f"{self.base_url}/session/{session_id}/reset",
            json={"session_id": session_id},
        )
        if response.status_code == 200:
            if print_all:
                print(f"✅ Session reset successfully: {session_id}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to reset session: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_task_definition(self, task_id: str, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/task/{task_id}")
        if response.status_code == 200:
            if print_all:
                print(f"✅ Task definition found: {response.json()}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get task definition: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_session(self, session_id: str, print_all: bool = True) -> dict:
        """
        Get information about a session.

        Args:
            session_id: The session ID to query

        Returns:
            Session information or error
        """
        print(f"🔍 Getting session info: {session_id}")

        response = self.session.get(
            f"{self.base_url}/get_session", params={"session_id": session_id}
        )

        if response.status_code == 200:
            session_data = response.json().get("session", {})
            if print_all:
                print(f"✅ Session found: {session_id}")
                print(f"   Status: {session_data.get('status')}")
                print(f"   Created: {session_data.get('created_at')}")
                print(
                    f"   Initial checkpoint ID: {session_data.get('initial_checkpoint_id')}"
                )
                print(f"   Messages in queue: {len(session_data.get('messages', []))}")
            return {"success": True, "session": session_data}
        elif response.status_code == 404:
            if print_all:
                print(f"❌ Session not found: {session_id}")
            return {"success": False, "error": "Session not found"}
        else:
            if print_all:
                print(f"❌ Failed to get session: {response.status_code}")

            return {"success": False, "error": response.text}

    def send_message(self, sid: str, timeout: int = 60) -> dict:
        """Test sending an execute_code message in the format the addin expects."""

        print("=" * 60)
        print("🚀 TESTING EXECUTE_CODE SSE FORMAT")
        print("=" * 60)

        script_dir = Path(__file__).parent

        with open(script_dir / "send_code", "r") as f:
            msg = f.read()

        # Prepare an execute_code message in the exact format the addin expects
        execute_code_message = {
            "type": "execute-code",  # This will trigger the "execute-code" SSE event
            "code": msg,
        }

        print("\n2️⃣ Sending execute_code message:")
        print(json.dumps(execute_code_message, indent=2))
        print("\nNote: This will timeout after 10 seconds if no VM is connected")
        print("The proxy will send this as an SSE event:")
        print("  event: execute-code")
        print('  data: {"tool_call_id": "...", "code": "..."}')
        print("")

        # Send the message
        response = requests.post(
            f"{BASE_URL}/send_message",
            json={
                "session_id": sid,
                "message": execute_code_message,
                "timeout_seconds": 30,
            },
        )

        if response.status_code == 408:
            print("⏱️ Request timed out (expected if no VM is connected)")
        elif response.status_code == 200:
            result = response.json()
            print("✅ Received response from VM!")
            print(f"   Tool Call ID: {result.get('tool_call_id')}")
            print(f"   Result: {json.dumps(result.get('result'), indent=2)}")
        else:
            print(f"❌ Unexpected response: {response.status_code}")
            print(f"   {response.text}")

        print("\n" + "=" * 60)
        print("✨ Test complete!")
        print("=" * 60)

    def list_sessions(self, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/get_sessions")
        if response.status_code == 200:
            sessions = response.json()["sessions"]
            if print_all:
                print(f"✅ Found {len(sessions)} sessions")
                for session in sessions:
                    session_id = session["session_id"]
                    status = session["status"]

                    # Truncate session_id if too long (max 30 chars with ellipsis)
                    if len(session_id) > 30:
                        display_id = session_id[:27] + "..."
                    else:
                        display_id = session_id

                    # Format last receipt time in local timezone
                    last_receipt = session.get(
                        "last_message_received_at", session.get("created_at", "N/A")
                    )
                    if (
                        not last_receipt
                        or last_receipt == "N/A"
                        or last_receipt == "None"
                    ):
                        formatted_time = "N/A"
                    else:
                        print(last_receipt)
                        formatted_time = datetime.fromisoformat(
                            str(last_receipt)
                        ).replace(tzinfo=ZoneInfo("UTC"))

                    print(
                        f"   {display_id:40s} | {status:12s} | Last: {formatted_time}"
                    )
            return {"success": True, "sessions": sessions}
        else:
            if print_all:
                print(f"❌ Failed to list sessions: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def cleanup_sessions(self, print_all: bool = True) -> dict:
        response = self.session.post(f"{self.base_url}/session/all/cleanup")
        if response.status_code == 200:
            result_json = response.json()
            if print_all:
                cleaned_count = len(result_json.get("cleaned_sessions", []))
                if cleaned_count > 0:
                    print(f"🧹 Cleaned up {cleaned_count} stale sessions")
                    for session in result_json.get("cleaned_sessions", []):
                        status = session.get("status", "unknown")
                        print(f"   ❌ {session['session_id']}: was {status}")
                else:
                    print("✨ No stale sessions to clean up - everything looks good!")
            return {"success": True, "result": result_json}
        else:
            if print_all:
                print(f"❌ Failed to cleanup sessions: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def delete_sessions(
        self,
        regex: str = "*",
        confirmation_code: Optional[str] = None,
        print_all: bool = True,
    ) -> dict:
        """
        Delete sessions matching a regex pattern (two-phase with confirmation).

        Args:
            regex: Regex pattern to match session IDs. Use "*" to match all sessions.
            confirmation_code: Confirmation code from the first call (optional)
            print_all: Whether to print detailed output

        Returns:
            Response dictionary
        """
        response = self.session.post(
            f"{self.base_url}/delete_sessions",
            json={"regex": regex, "confirmation_code": confirmation_code},
        )

        if response.status_code == 200:
            result_json = response.json()
            if print_all:
                # Phase 1: Confirmation request
                if result_json.get("status") == "confirmation_required":
                    print("⚠️  DELETION CONFIRMATION REQUIRED")
                    print("=" * 60)
                    print(f"Regex pattern: {result_json.get('regex', regex)}")
                    print(
                        f"Sessions to delete: {result_json.get('sessions_to_delete', 0)}"
                    )

                    matching_sessions = result_json.get("matching_sessions", [])
                    if matching_sessions:
                        print("\n📋 Sessions that will be deleted:")
                        for session_id in matching_sessions:
                            print(f"   • {session_id}")

                    print(
                        f"\n🔑 Confirmation code: {result_json.get('confirmation_code')}"
                    )
                    print(f"⏰ Expires at: {result_json.get('expires_at')}")
                    print("\n💡 To confirm deletion, run:")
                    print(
                        f"   python -m test_client delete {regex} {result_json.get('confirmation_code')}"
                    )
                    print("=" * 60)

                # Phase 1 alternative: No matches
                elif result_json.get("status") == "no_matches":
                    print(
                        f"ℹ️  No sessions match the regex pattern: {result_json.get('regex')}"
                    )

                # Phase 2: Deletion completed
                elif result_json.get("status") == "success":
                    print("✅ DELETION COMPLETED")
                    print("=" * 60)

                    print(f"Regex pattern: {result_json.get('regex', regex)}")
                    print(f"\n📊 Shutdown Summary:")
                    print(
                        f"   💚 Graceful shutdowns: {result_json.get('graceful_shutdowns', 0)}"
                    )
                    print(
                        f"   ⚠️  Forced shutdowns: {result_json.get('forced_shutdowns', 0)}"
                    )

                    if result_json.get("deleted_sessions"):
                        print("\n📋 Deleted Sessions:")
                        for session in result_json["deleted_sessions"]:
                            method = session.get("shutdown_method", "unknown")
                            emoji = "💚" if method == "graceful" else "⚠️"
                            output = (
                                f" → {session.get('output_file')}"
                                if session.get("output_file")
                                else ""
                            )
                            print(
                                f"   {emoji} {session['session_id']}: {method}{output}"
                            )

                    if result_json.get("failed_graceful_sessions"):
                        print(
                            f"\n⚠️  Failed graceful shutdowns: {result_json['failed_graceful_sessions']}"
                        )

                    print("=" * 60)
                else:
                    print(f"✅ Response: {result_json}")

            return {"success": True, "response": result_json}
        else:
            if print_all:
                print(f"❌ Failed to complete request: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_status(self, hostname: str, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/vm/{hostname}")
        if response.status_code == 200:
            if print_all:
                print(f"✅ VM status found: {response.json()}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM status: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_link(self, hostname: str, print_all: bool = True) -> dict:
        """Get the direct Fleet Manager link for a VM."""
        response = self.session.get(f"{self.base_url}/vm/{hostname}/link")
        if response.status_code == 200:
            data = response.json()
            link = data.get("link")
            if print_all:
                print(f"✅ VM link found for {hostname}:")
                print(f"   {link}")
            return {"success": True, "link": link, "response": data}
        else:
            if print_all:
                print(f"❌ Failed to get VM link: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_sync(self, hostname: str, print_all: bool = True) -> dict:
        response = self.session.post(f"{self.base_url}/vm/{hostname}/sync")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ Scheduled sync for {hostname}")
                print(f"   Action: {data.get('action')}")
                print(f"   Issued at: {data.get('issued_at')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to schedule sync: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_reboot(self, hostname: str, print_all: bool = True) -> dict:
        response = self.session.post(f"{self.base_url}/vm/{hostname}/reboot")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ Scheduled reboot for {hostname}")
                print(f"   Action: {data.get('action')}")
                print(f"   Issued at: {data.get('issued_at')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to schedule reboot: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_force_reboot(self, hostname: str, print_all: bool = True) -> dict:
        response = self.session.post(f"{self.base_url}/vm/{hostname}/force_reboot")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ Scheduled FORCE reboot for {hostname}")
                print(f"   Action: {data.get('action')}")
                print(f"   Issued at: {data.get('issued_at')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to schedule force reboot: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_sync_all(
        self, confirmation_code: Optional[str] = None, print_all: bool = True
    ) -> dict:
        payload = {"confirmation_code": confirmation_code} if confirmation_code else {}
        response = self.session.post(f"{self.base_url}/vm/sync_all", json=payload)
        if response.status_code == 200:
            data = response.json()
            if print_all:
                status = data.get("status")
                if status == "confirmation_required":
                    print("⚠️  SYNC CONFIRMATION REQUIRED")
                    print("=" * 60)
                    print(f"Action: {data.get('action')}")
                    print(f"Targets: {data.get('targets', 0)}")
                    print(f"\n🔑 Confirmation code: {data.get('confirmation_code')}")
                    print(f"⏰ Expires at: {data.get('expires_at')}")
                    print("\n💡 To confirm, run:")
                    print(
                        f"   python -m test_client vm_sync_all {data.get('confirmation_code')}"
                    )
                    print("=" * 60)
                elif status == "scheduled":
                    print("✅ SYNC SCHEDULED")
                    print(f"Affected VMs: {data.get('affected', 0)}")
                elif status == "no_targets":
                    print("ℹ️  No VMs currently known (no recent heartbeats)")
                else:
                    print(f"✅ Response: {data}")
            return {"success": True, "response": data}
        else:
            if print_all:
                print(f"❌ Failed to schedule sync_all: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_reboot_all(
        self, confirmation_code: Optional[str] = None, print_all: bool = True
    ) -> dict:
        payload = {"confirmation_code": confirmation_code} if confirmation_code else {}
        response = self.session.post(f"{self.base_url}/vm/reboot_all", json=payload)
        if response.status_code == 200:
            data = response.json()
            if print_all:
                status = data.get("status")
                if status == "confirmation_required":
                    print("⚠️  REBOOT CONFIRMATION REQUIRED")
                    print("=" * 60)
                    print(f"Action: {data.get('action')}")
                    print(f"Targets: {data.get('targets', 0)}")
                    print(f"\n🔑 Confirmation code: {data.get('confirmation_code')}")
                    print(f"⏰ Expires at: {data.get('expires_at')}")
                    print("\n💡 To confirm, run:")
                    print(
                        f"   python -m test_client vm_reboot_all {data.get('confirmation_code')}"
                    )
                    print("=" * 60)
                elif status == "scheduled":
                    print("✅ REBOOT SCHEDULED")
                    print(f"Affected VMs: {data.get('affected', 0)}")
                elif status == "no_targets":
                    print("ℹ️  No VMs currently known (no recent heartbeats)")
                else:
                    print(f"✅ Response: {data}")
            return {"success": True, "response": data}
        else:
            if print_all:
                print(f"❌ Failed to schedule reboot_all: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def vm_force_reboot_all(
        self, confirmation_code: Optional[str] = None, print_all: bool = True
    ) -> dict:
        payload = {"confirmation_code": confirmation_code} if confirmation_code else {}
        response = self.session.post(
            f"{self.base_url}/vm/force_reboot_all", json=payload
        )
        if response.status_code == 200:
            data = response.json()
            if print_all:
                status = data.get("status")
                if status == "confirmation_required":
                    print("⚠️  FORCE REBOOT CONFIRMATION REQUIRED")
                    print("=" * 60)
                    print(f"Action: {data.get('action')}")
                    print(f"Targets: {data.get('targets', 0)}")
                    print(f"\n🔑 Confirmation code: {data.get('confirmation_code')}")
                    print(f"⏰ Expires at: {data.get('expires_at')}")
                    print("\n💡 To confirm, run:")
                    print(
                        f"   python -m test_client vm_force_reboot_all {data.get('confirmation_code')}"
                    )
                    print("=" * 60)
                elif status == "scheduled":
                    print("✅ FORCE REBOOT SCHEDULED")
                    print(f"Affected VMs: {data.get('affected', 0)}")
                elif status == "no_targets":
                    print("ℹ️  No VMs currently known (no recent heartbeats)")
                else:
                    print(f"✅ Response: {data}")
            return {"success": True, "response": data}
        else:
            if print_all:
                print(f"❌ Failed to schedule force_reboot_all: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_all_vm_stats(self, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/vm/all/stats")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM Stats:")
                print(f"   Total VMs: {data.get('total_vms', 0)}")
                print(f"   Active VMs: {data.get('active_vms', 0)}")
                print(f"   Stale VMs: {data.get('stale_vms', 0)}")
                print(f"\n   State Breakdown:")
                for state, count in data.get("state_breakdown", {}).items():
                    print(f"     {state}: {count}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get all VM stats: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_by_session(self, session_id: str, print_all: bool = True) -> dict:
        """Get VM information for a session (via session-to-vm mapping)."""
        response = self.session.get(f"{self.base_url}/session/{session_id}/vm")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM found for session {session_id}:")
                print(f"   Hostname: {data.get('hostname')}")
                print(f"   Instance: {data.get('vm_status', {}).get('instance')}")
                print(f"   State: {data.get('vm_status', {}).get('state')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM by session: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_heartbeat(self, hostname: str, print_all: bool = True) -> dict:
        """Get the most recent heartbeat from a VM."""
        response = self.session.get(f"{self.base_url}/vm/{hostname}/heartbeat")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM heartbeat found for {hostname}:")
                print(f"   Timestamp: {data.get('timestamp')}")
                print(f"   State: {data.get('state')}")
                print(f"   Instance: {data.get('instance')}")
                if data.get("metadata"):
                    print(f"   Metadata: {json.dumps(data.get('metadata'), indent=4)}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM heartbeat: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def send_fake_heartbeat(
        self,
        hostname: str,
        state: str = "idle",
        metadata: Optional[dict] = None,
        instance: str = "test-instance",
        print_all: bool = True,
    ) -> dict:
        """
        Send a fake heartbeat to the server for testing.

        Args:
            hostname: VM hostname
            state: VM state (idle, running, draining, syncing, stopping, dead)
            metadata: Optional metadata dict
            instance: Instance identifier
            print_all: Whether to print output
        """
        heartbeat_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "state": state,
            "metadata": metadata or {},
            "instance": instance,
        }

        response = self.session.post(
            f"{self.base_url}/vm/{hostname}/heartbeat", json=heartbeat_data
        )

        if print_all:
            if response.status_code == 200:
                print(f"✅ Heartbeat sent to {hostname} (state: {state})")
                print(f"   Full response:")
                print(json.dumps(response.json(), indent=2))
            else:
                print(f"❌ Failed to send heartbeat: {response.status_code}")
                print(f"   Response: {response.text}")

        return {
            "success": response.status_code == 200,
            "response": response.json()
            if response.status_code == 200
            else response.text,
        }

    def demo_performance(self, num_messages: int = 10) -> dict:
        """
        Run a performance demo that:
        1. Creates a session
        2. Sends N messages and collects timing metrics
        3. Resets the session
        4. Ends the session

        Args:
            num_messages: Number of messages to send (default 10)

        Returns:
            Performance metrics dictionary
        """
        print("\n" + "=" * 70)
        print("🚀 PERFORMANCE DEMO")
        print("=" * 70)

        # Generate session ID
        session_id = f"test_client-{uuid.uuid4().hex[:8]}"
        task_id = "say_hi"

        # Start overall timer
        demo_start = time.perf_counter()

        # 1. Start session
        print(f"\n1️⃣  Creating session: {session_id}")
        session_start = time.perf_counter()
        start_result = self.start_session(session_id, task_id, print_all=False)
        session_duration = time.perf_counter() - session_start

        if not start_result.get("success"):
            print(f"❌ Failed to start session: {start_result.get('error')}")
            return {"success": False, "error": start_result.get("error")}

        print(f"   ✅ Session created in {session_duration:.3f}s")

        # Wait for VM to connect (poll until status is "connected")
        print(f"\n2️⃣  Waiting for VM to connect...")
        connect_start = time.perf_counter()
        connect_timeout = 30  # 30 second timeout
        connected = False

        while time.perf_counter() - connect_start < connect_timeout:
            try:
                check_result = self.get_session(session_id, print_all=False)
                if check_result.get("success"):
                    status = check_result.get("session", {}).get("status")
                    if status == "connected":
                        connected = True
                        connect_duration = time.perf_counter() - connect_start
                        print(f"   ✅ VM connected in {connect_duration:.3f}s")
                        break
                    else:
                        print(f"   ⏳ Status: {status}, waiting...")
                        time.sleep(0.5)
                else:
                    time.sleep(0.5)
            except Exception as e:
                print(f"   ⚠️  Error checking status: {e}")
                time.sleep(0.5)

        if not connected:
            print(f"   ❌ VM failed to connect within {connect_timeout}s")
            return {"success": False, "error": "VM connection timeout"}

        # 2. Send messages and collect metrics
        print(f"\n3️⃣  Sending {num_messages} messages...")
        messages_start = time.perf_counter()

        execute_times = []
        checkpoint_times = []
        roundtrip_times = []

        for i in range(num_messages):
            msg_start = time.perf_counter()

            # Send execute-code message
            execute_code_message = {
                "type": "execute-code",
                "code": f'console.log("Message {i + 1}");',
            }

            try:
                response = self.session.post(
                    f"{self.base_url}/send_message",
                    json={
                        "session_id": session_id,
                        "message": execute_code_message,
                        "timeout_seconds": 30,
                    },
                )

                msg_duration = time.perf_counter() - msg_start
                roundtrip_times.append(msg_duration)

                if response.status_code == 200:
                    result = response.json()
                    payload = result.get("result", {})
                    artifact = payload.get("artifact", {})

                    # Extract performance metrics
                    exec_time = artifact.get("perf_execute_code_execute", 0)
                    checkpoint_time = artifact.get("perf_execute_code_checkpoint", 0)

                    execute_times.append(exec_time)
                    checkpoint_times.append(checkpoint_time)

                    print(
                        f"   Message {i + 1:2d}: roundtrip={msg_duration * 1000:7.2f}ms  exec={exec_time:7.2f}ms  checkpoint={checkpoint_time:7.2f}ms"
                    )
                else:
                    print(f"   Message {i + 1:2d}: ❌ Failed ({response.status_code})")

            except Exception as e:
                print(f"   Message {i + 1:2d}: ❌ Error: {e}")

        messages_duration = time.perf_counter() - messages_start

        # Calculate statistics
        if execute_times:
            avg_exec = sum(execute_times) / len(execute_times)
            avg_checkpoint = sum(checkpoint_times) / len(checkpoint_times)
            avg_roundtrip = sum(roundtrip_times) / len(roundtrip_times)

            print(f"\n   📊 Statistics:")
            print(f"      Avg roundtrip:  {avg_roundtrip * 1000:7.2f}ms")
            print(f"      Avg execution:  {avg_exec:7.2f}ms")
            print(f"      Avg checkpoint: {avg_checkpoint:7.2f}ms")
            print(
                f"      Avg total time: {(avg_exec + avg_checkpoint + avg_roundtrip):.3f}ms"
            )

        # 3. Reset session
        print(f"\n4️⃣  Resetting session...")
        reset_start = time.perf_counter()
        reset_result = self.reset_session(session_id, print_all=False)
        reset_duration = time.perf_counter() - reset_start

        if reset_result.get("success"):
            print(f"   ✅ Session reset in {reset_duration:.3f}s")
        else:
            print(f"   ⚠️  Reset failed: {reset_result.get('error')}")

        # 4. End session
        print(f"\n5️⃣  Ending session...")
        end_start = time.perf_counter()
        end_result = self.stop_session(session_id, print_all=False)
        end_duration = time.perf_counter() - end_start

        if end_result.get("success"):
            print(f"   ✅ Session ended in {end_duration:.3f}s")
        else:
            print(f"   ⚠️  End failed: {end_result.get('error')}")

        # Total time
        demo_duration = time.perf_counter() - demo_start

        # Summary
        print(f"\n" + "=" * 70)
        print("📊 PERFORMANCE SUMMARY")
        print("=" * 70)
        print(f"Session ID:           {session_id}")
        print(f"Messages sent:        {num_messages}")
        print(f"Successful messages:  {len(execute_times)}")
        print(f"\nTiming Breakdown:")
        print(f"  Session creation:   {session_duration:.3f}s")
        print(f"  VM connection:      {connect_duration:.3f}s")
        print(f"  Message sending:    {messages_duration:.3f}s")
        print(f"  Session reset:      {reset_duration:.3f}s")
        print(f"  Session end:        {end_duration:.3f}s")
        print(f"  Total time:         {demo_duration:.3f}s")

        if execute_times:
            print(f"\nExecution Metrics:")
            print(f"  Avg roundtrip:      {avg_roundtrip * 1000:.2f}ms")
            print(f"  Avg execution:      {avg_exec:.2f}ms")
            print(f"  Avg checkpoint:     {avg_checkpoint:.2f}ms")
            print(f"  Messages/second:    {len(execute_times) / messages_duration:.2f}")

        print("=" * 70)

        return {
            "success": True,
            "session_id": session_id,
            "num_messages": num_messages,
            "successful_messages": len(execute_times),
            "timings": {
                "total": demo_duration,
                "session_creation": session_duration,
                "vm_connection": connect_duration,
                "messages": messages_duration,
                "reset": reset_duration,
                "end": end_duration,
            },
            "metrics": {
                "avg_roundtrip_ms": avg_roundtrip * 1000 if execute_times else 0,
                "avg_execution_ms": avg_exec if execute_times else 0,
                "avg_checkpoint_ms": avg_checkpoint if execute_times else 0,
                "messages_per_second": len(execute_times) / messages_duration
                if execute_times and messages_duration > 0
                else 0,
            },
        }

    def get_vm_running(self, also_list_idle: bool = False) -> dict:
        """
        Show VM status summary based on heartbeat data.
        Note: Job tracking has been removed - VMs now only report state via heartbeat.
        """
        # Fetch overall VM stats
        response = self.session.get(f"{self.base_url}/vm/all/stats")
        if response.status_code != 200:
            print(f"❌ Failed to get VM stats: {response.status_code}")
            print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

        stats = response.json()
        vms = stats.get("vms", [])

        running_vms: list[dict] = []
        idle_vms: list[dict] = []
        other_vms: list[dict] = []

        for vm in vms:
            hostname = vm.get("hostname", "unknown")
            state = vm.get("state", "unknown")
            last_heartbeat = vm.get("last_heartbeat", "unknown")
            is_stale = vm.get("is_stale", False)
            metadata = vm.get("metadata", {})

            vm_info = {
                "hostname": hostname,
                "state": state,
                "last_heartbeat": last_heartbeat,
                "is_stale": is_stale,
                "metadata": metadata,
            }

            if state == "running":
                running_vms.append(vm_info)
            else:
                other_vms.append(vm_info)

        # List running VMs
        if running_vms:
            print(f"\n🏃 RUNNING VMS ({len(running_vms)})")
            print("-" * 60)
            for vm in running_vms:
                stale_flag = " [STALE]" if vm.get("is_stale") else ""
                print(
                    f"  {vm['hostname']:15s}: {(vm['state'] + (f' ({vm["metadata"]["running_count"]})' if vm['metadata']['running_count'] else '')):11s} (last: {vm['last_heartbeat']}){stale_flag}"
                )

        # List state
        if other_vms:
            print(f"\n⚙️  STATES ({len(other_vms)})")
            print("-" * 60)
            other_states = {}
            for vm in vms:
                state = vm["state"]
                other_states[state] = other_states.get(state, 0) + 1
            for state, count in sorted(other_states.items()):
                print(f"  • {state.capitalize()}: {count}")

        print("\n🖥️  VM STATUS SUMMARY")
        print("=" * 60)
        print(f"Total VMs tracked: {stats.get('total_vms', 0)}")
        print(f"Active VMs: {stats.get('active_vms', 0)}")
        print(f"Stale VMs: {stats.get('stale_vms', 0)}")
        print("")

        # Print state breakdown
        state_breakdown = stats.get("state_breakdown", {})
        print("State Breakdown:")
        for state, count in sorted(state_breakdown.items()):
            print
            (f"  • {state.capitalize()}: {count}")
        print("")

        if not running_vms and not idle_vms and not other_vms:
            print("\n⚠️  No VMs currently tracked")

        return {
            "success": True,
            "running": running_vms,
            "idle": idle_vms,
            "other": other_vms,
            "stats": stats,
        }


def main():
    """Main CLI interface."""

    if len(sys.argv) < 2:
        print("Basic Usage:")
        print("  python -m test_client start [session_id] [task_id]")
        print("  python -m test_client stop <session_id>")
        print("  python -m test_client get <session_id>")
        print("  python -m test_client send <session_id>")
        print("  python -m test_client reset <session_id>")
        print("  python -m test_client task <task_id>")
        print(
            "  python -m test_client demo [num_messages]         # Run performance demo (default 10)"
        )
        print("")
        print("Bulk Commands:")
        print("  python -m test_client list")
        print(
            "  python -m test_client cleanup                     # Clean up disconnected/stale sessions"
        )
        print(
            "  python -m test_client delete [regex]              # Request deletion (use * for all)"
        )
        print("  python -m test_client delete [regex] <code>       # Confirm deletion")
        print("")
        print("VM Commands:")
        print("  python -m test_client vm <hostname>")
        print("  python -m test_client vm_link <hostname>")
        print("  python -m test_client vm_of <session_id>")
        print("  python -m test_client vm_stats")
        print("  python -m test_client vm_running")
        print("  python -m test_client vm_sync <hostname>")
        print("  python -m test_client vm_reboot <hostname>")
        print("  python -m test_client vm_force_reboot <hostname>")
        print("  python -m test_client vm_sync_all [confirmation_code]")
        print("  python -m test_client vm_reboot_all [confirmation_code]")
        print("  python -m test_client vm_force_reboot_all [confirmation_code]")
        print("")
        print("VM Heartbeat Commands:")
        print("  python -m test_client vm_heartbeat <hostname>")
        print(
            "  python -m test_client test_heartbeat <hostname> [state]  # Send fake heartbeat"
        )

        sys.exit(1)

    client = LongcutProxyClient(BASE_URL)
    command = sys.argv[1].lower()

    if command == "start":
        if len(sys.argv) < 4:
            print("❌ Error: session_id and task_id required for start command")
            sys.exit(1)
        session_id = sys.argv[2]
        task_id = sys.argv[3]
        result = client.start_session(session_id, task_id)
        if result.get("success"):
            print(f"\n💡 Session ID: {result['session_id']}")

    elif command == "stop":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for stop command")
            sys.exit(1)
        session_id = sys.argv[2]
        client.stop_session(session_id)

    elif command == "get":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for get command")
            sys.exit(1)
        session_id = sys.argv[2]
        result = client.get_session(session_id)
        if result.get("success"):
            print("\n📋 Full session data:")
            print(json.dumps(result["session"], indent=2))

    elif command == "reset":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for reset command")
            sys.exit(1)
        session_id = sys.argv[2]
        client.reset_session(session_id)

    elif command == "send":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for send command")
            sys.exit(1)
        session_id = sys.argv[2]
        client.send_message(session_id)

    elif command == "list":
        if len(sys.argv) > 2:
            print("❌ Error: list command takes no arguments")
            sys.exit(1)
        client.list_sessions()

    elif command == "cleanup":
        if len(sys.argv) > 2:
            print("❌ Error: cleanup command takes no arguments")
            sys.exit(1)
        client.cleanup_sessions()

    elif command == "delete":
        if len(sys.argv) == 2:
            # No arguments: delete all (request phase with "*")
            print("❌ Error: regex pattern required")
            print("💡 Use: python -m test_client delete [regex]")
            print("   Examples:")
            print("     delete *              # Delete all sessions")
            print("     delete test-.*        # Delete sessions starting with 'test-'")
            print("     delete .*-prod-.*     # Delete sessions containing '-prod-'")
            sys.exit(1)
        elif len(sys.argv) == 3:
            # Regex provided (request phase)
            regex = sys.argv[2]
            client.delete_sessions(regex=regex)
        elif len(sys.argv) == 4:
            # Regex + confirmation code (confirmation phase)
            regex = sys.argv[2]
            confirmation_code = sys.argv[3]
            client.delete_sessions(regex=regex, confirmation_code=confirmation_code)
        else:
            print("❌ Error: delete command takes 1 or 2 arguments")
            print("💡 Usage:")
            print("   python -m test_client delete [regex]         # Request deletion")
            print("   python -m test_client delete [regex] <code>  # Confirm deletion")
            sys.exit(1)

    elif command == "task":
        if len(sys.argv) < 3:
            print("❌ Error: task_id required for task command")
            sys.exit(1)
        task_id = sys.argv[2]
        client.get_task_definition(task_id)

    elif command == "demo":
        num_messages = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        if num_messages < 1:
            print("❌ Error: num_messages must be at least 1")
            sys.exit(1)
        client.demo_performance(num_messages)

    elif command == "vm":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_status(hostname)

    elif command == "vm_link":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_link command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_link(hostname)

    elif command == "vm_sync":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_sync command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.vm_sync(hostname)

    elif command == "vm_reboot":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_reboot command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.vm_reboot(hostname)

    elif command == "vm_force_reboot":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_force_reboot command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.vm_force_reboot(hostname)

    elif command == "vm_sync_all":
        code = sys.argv[2] if len(sys.argv) > 2 else None
        client.vm_sync_all(confirmation_code=code)

    elif command == "vm_reboot_all":
        code = sys.argv[2] if len(sys.argv) > 2 else None
        client.vm_reboot_all(confirmation_code=code)

    elif command == "vm_force_reboot_all":
        code = sys.argv[2] if len(sys.argv) > 2 else None
        client.vm_force_reboot_all(confirmation_code=code)

    elif command == "vm_of":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for vm_of command")
            sys.exit(1)
        session_id = sys.argv[2]
        result = client.get_vm_by_session(session_id)
        if result.get("success"):
            hostname = (result.get("response") or {}).get("hostname")
            if hostname:
                client.get_vm_link(hostname)

    elif command == "vm_stats":
        if len(sys.argv) > 2:
            print("❌ Error: vm_stats command takes no arguments")
            sys.exit(1)
        client.get_all_vm_stats()

    elif command == "vm_running":
        if len(sys.argv) > 2:
            print("❌ Error: running command takes no arguments")
            sys.exit(1)
        client.get_vm_running()

    elif command == "vm_heartbeat":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_heartbeat command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_heartbeat(hostname)

    elif command == "test_heartbeat":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for test_heartbeat command")
            print("💡 Usage: python -m test_client test_heartbeat <hostname> [state]")
            print("   Valid states: idle, running, draining, syncing, stopping, dead")
            sys.exit(1)
        hostname = sys.argv[2]
        state = sys.argv[3] if len(sys.argv) > 3 else "idle"
        client.send_fake_heartbeat(hostname, state)

    else:
        print(f"❌ Unknown command: {command}")
        print(
            "   Available commands: start, stop, get, send, reset, list, delete, task, demo, vm, vm_link, vm_of, vm_stats, vm_running, vm_heartbeat, test_heartbeat"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
