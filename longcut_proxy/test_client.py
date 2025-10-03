#!/usr/bin/env python3
"""
Test client for the Longcut Proxy API.
Allows starting, stopping, and getting session information.
"""

import json
import sys
import uuid
from pathlib import Path
from typing import Optional

import requests

BASE_URL = "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run"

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
            f"{self.base_url}/register_session",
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
            f"{self.base_url}/end_session", json={"session_id": session_id}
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
            f"{self.base_url}/reset_session", json={"session_id": session_id}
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
        response = self.session.get(
            f"{self.base_url}/task_definition", params={"task_id": task_id}
        )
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
                    print(f"   {session['session_id']}: {session['status']}")
            return {"success": True, "sessions": sessions}
        else:
            if print_all:
                print(f"❌ Failed to list sessions: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def cleanup_sessions(self, print_all: bool = True) -> dict:
        response = self.session.post(f"{self.base_url}/cleanup_sessions")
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
        self, regex: str = "*", confirmation_code: Optional[str] = None, print_all: bool = True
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
                    print(f"Sessions to delete: {result_json.get('sessions_to_delete', 0)}")
                    
                    matching_sessions = result_json.get("matching_sessions", [])
                    if matching_sessions:
                        print("\n📋 Sessions that will be deleted:")
                        for session_id in matching_sessions:
                            print(f"   • {session_id}")
                    
                    print(f"\n🔑 Confirmation code: {result_json.get('confirmation_code')}")
                    print(f"⏰ Expires at: {result_json.get('expires_at')}")
                    print("\n💡 To confirm deletion, run:")
                    print(f"   python -m test_client delete {regex} {result_json.get('confirmation_code')}")
                    print("=" * 60)
                
                # Phase 1 alternative: No matches
                elif result_json.get("status") == "no_matches":
                    print(f"ℹ️  No sessions match the regex pattern: {result_json.get('regex')}")
                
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

    def get_all_vm_stats(self, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/vm/stats/all")
        if response.status_code == 200:
            if print_all:
                print(f"✅ All VM stats found: {response.json()}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get all VM stats: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_by_session(self, session_id: str, print_all: bool = True) -> dict:
        response = self.session.get(f"{self.base_url}/vm/session/{session_id}")
        if response.status_code == 200:
            if print_all:
                print(f"✅ VM by session found: {response.json()}")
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
                print(f"   Received at: {data.get('received_at')}")
                print(f"   State: {data.get('heartbeat', {}).get('state')}")
                print(f"   Instance: {data.get('heartbeat', {}).get('instance')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM heartbeat: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_log(self, hostname: str, print_all: bool = True) -> dict:
        """Get the most recent log from a VM."""
        response = self.session.get(f"{self.base_url}/vm/{hostname}/log")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM log found for {hostname}:")
                print(f"   Received at: {data.get('received_at')}")
                print(f"   Category: {data.get('log', {}).get('category')}")
                print(f"   Message: {data.get('log', {}).get('message')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM log: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_err(self, hostname: str, print_all: bool = True) -> dict:
        """Get the most recent error from a VM."""
        response = self.session.get(f"{self.base_url}/vm/{hostname}/err")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM error found for {hostname}:")
                print(f"   Received at: {data.get('received_at')}")
                print(f"   Category: {data.get('error', {}).get('category')}")
                print(f"   Message: {data.get('error', {}).get('message')}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM error: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_trace(self, hostname: str, print_all: bool = True) -> dict:
        """Get the full trace (heartbeats, logs, errs) for a VM."""
        response = self.session.get(f"{self.base_url}/vm/{hostname}/trace")
        if response.status_code == 200:
            if print_all:
                data = response.json()
                print(f"✅ VM trace found for {hostname}:")
                print(f"   Total entries: {data.get('entry_count', 0)}")
                print(f"   Last updated: {data.get('last_updated')}")
                
                # Show summary by type
                entries = data.get('entries', [])
                type_counts = {}
                for entry in entries:
                    entry_type = entry.get('type', 'unknown')
                    type_counts[entry_type] = type_counts.get(entry_type, 0) + 1
                
                print(f"   Entry breakdown:")
                for entry_type, count in sorted(type_counts.items()):
                    print(f"     - {entry_type}: {count}")
            return {"success": True, "response": response.json()}
        else:
            if print_all:
                print(f"❌ Failed to get VM trace: {response.status_code}")
                print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

    def get_vm_running(self, also_list_idle: bool = False) -> dict:
        """
        Gets all VMs that are currently running jobs.
        Lists them organized by job type (sessions first, then runs).
        Format: HOSTNAME: RUN/SESSION ID
        """
        # Get all VM stats from the API
        response = self.session.get(f"{self.base_url}/vm/stats/all")

        if response.status_code != 200:
            print(f"❌ Failed to get VM stats: {response.status_code}")
            print(f"   Response: {response.text}")
            return {"success": False, "error": response.text}

        stats = response.json()
        vms = stats.get("vms", [])

        # Separate VMs by job type
        session_vms = []
        run_vms = []
        idle_vms = []

        for vm in vms:
            hostname = vm.get("hostname", "unknown")
            job_type = vm.get("job_type", "none")
            job_id = vm.get("job_id", "")
            status = vm.get("status", "unknown")
            task_id = vm.get("task_id", "unknown")
            instance_id = vm.get("instance_id", "unknown")
            last_activity = vm.get("last_activity", "unknown")

            if job_type == "session" and job_id:
                session_vms.append(
                    {
                        "hostname": hostname,
                        "job_id": job_id,
                        "task_id": task_id,
                        "instance_id": instance_id,
                        "last_activity": last_activity,
                    }
                )
            elif job_type == "run" and job_id:
                run_vms.append(
                    {
                        "hostname": hostname,
                        "job_id": job_id,
                        "task_id": task_id,
                        "instance_id": instance_id,
                        "last_activity": last_activity,
                    }
                )
            elif status == "idle":
                idle_vms.append(
                    {
                        "hostname": hostname,
                        "status": status,
                        "instance_id": instance_id,
                        "last_activity": last_activity,
                    }
                )

        # Display results
        print("\n🖥️  VM STATUS SUMMARY")
        print("=" * 60)
        print(f"Total VMs tracked: {stats.get('total_vms', 0)}")
        print(f"Active sessions: {stats.get('active_sessions', 0)}")
        print("")

        # Print job type breakdown
        job_breakdown = stats.get("job_type_breakdown", {})
        print("Job Type Breakdown:")
        print(f"  • Sessions: {job_breakdown.get('session', 0)}")
        print(f"  • Runs: {job_breakdown.get('run', 0)}")
        print(f"  • None/Idle: {job_breakdown.get('none', 0)}")
        print("")

        # Print status breakdown
        status_breakdown = stats.get("status_breakdown", {})
        print("Status Breakdown:")
        print(f"  • Running: {status_breakdown.get('running', 0)}")
        print(f"  • Idle: {status_breakdown.get('idle', 0)}")
        print(f"  • Stopped: {status_breakdown.get('stopped', 0)}")

        # List active sessions
        if session_vms:
            print("\n📊 ACTIVE SESSIONS")
            print("-" * 60)
            for vm in session_vms:
                print(f"  {vm['hostname']}: {vm['job_id']}")
                print(f"    Instance: {vm['instance_id']}")
                print(f"    Task: {vm['task_id']}")
                print(f"    Last activity: {vm['last_activity']}")
                print("")

        # List active runs
        if run_vms:
            print("\n🏃 ACTIVE RUNS")
            print("-" * 60)
            for vm in run_vms:
                print(f"  {vm['hostname']}: {vm['job_id']}")
                print(f"    Instance: {vm['instance_id']}")
                print(f"    Task: {vm['task_id']}")
                print(f"    Last activity: {vm['last_activity']}")
                print("")

        # List idle VMs
        if idle_vms and also_list_idle:
            print("\n😴 IDLE VMS")
            print("-" * 60)
            for vm in idle_vms:
                print(f"  {vm['hostname']}")
                print(f"    Instance: {vm['instance_id']}")
                print(f"    Status: {vm['status']}")
                print(f"    Last activity: {vm['last_activity']}")
                print("")

        if not session_vms and not run_vms and not idle_vms:
            print("\n⚠️  No VMs currently tracked or all VMs are stopped")

        return {
            "success": True,
            "session_vms": session_vms,
            "run_vms": run_vms,
            "idle_vms": idle_vms,
            "stats": stats,
        }


def main():
    """Main CLI interface."""

    # You can change this to your actual Modal URL
    BASE_URL = "https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run"

    if len(sys.argv) < 2:
        print("Basic Usage:")
        print("  python -m test_client start [session_id] [task_id]")
        print("  python -m test_client stop <session_id>")
        print("  python -m test_client get <session_id>")
        print("  python -m test_client send <session_id>")
        print("  python -m test_client reset <session_id>")
        print("  python -m test_client task <task_id>")
        print("")
        print("Bulk Commands:")
        print("  python -m test_client list")
        print(
            "  python -m test_client cleanup                     # Clean up disconnected/stale sessions"
        )
        print("  python -m test_client delete [regex]              # Request deletion (use * for all)")
        print("  python -m test_client delete [regex] <code>       # Confirm deletion")
        print("")
        print("VM Commands:")
        print("  python -m test_client vm <hostname>")
        print("  python -m test_client vm_of <session_id>")
        print("  python -m test_client vm_stats")
        print("  python -m test_client vm_running")
        print("")
        print("VM Trace Commands:")
        print("  python -m test_client vm_heartbeat <hostname>")
        print("  python -m test_client vm_log <hostname>")
        print("  python -m test_client vm_err <hostname>")
        print("  python -m test_client vm_trace <hostname>")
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

    elif command == "vm":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_status(hostname)

    elif command == "vm_of":
        if len(sys.argv) < 3:
            print("❌ Error: session_id required for vm_of command")
            sys.exit(1)
        session_id = sys.argv[2]
        client.get_vm_by_session(session_id)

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

    elif command == "vm_log":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_log command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_log(hostname)

    elif command == "vm_err":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_err command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_err(hostname)

    elif command == "vm_trace":
        if len(sys.argv) < 3:
            print("❌ Error: hostname required for vm_trace command")
            sys.exit(1)
        hostname = sys.argv[2]
        client.get_vm_trace(hostname)

    else:
        print(f"❌ Unknown command: {command}")
        print(
            "   Available commands: start, stop, get, send, reset, list, delete, task, vm, vm_of, vm_stats, vm_running, vm_heartbeat, vm_log, vm_err, vm_trace"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
