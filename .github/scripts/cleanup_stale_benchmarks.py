#!/usr/bin/env python3
"""
Cleanup script for stale Modal benchmark apps.

This script identifies and stops Modal apps matching test patterns
(bench-test-*, verify-api-test-*) that are older than a specified
cutoff time, and cleans up their associated queues.

Handles both shortcut and fairies workspaces.
"""

import json
import subprocess
import sys
from datetime import datetime, timezone
from typing import List, Dict, Tuple, Optional


def run_modal_command(
    command: List[str], env: str, profile: Optional[str] = None
) -> str:
    """Run a modal CLI command and return its output."""
    if profile:
        # Activate profile before running command
        subprocess.run(
            ["modal", "profile", "activate", profile], capture_output=True, check=False
        )

    cmd = ["modal"] + command + ["--env", env]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return result.stdout if result.returncode == 0 else ""
    except Exception as e:
        print(f"⚠ Warning: Failed to run command {' '.join(cmd)}: {e}", file=sys.stderr)
        return ""


def get_apps(env: str, profile: Optional[str] = None) -> List[Dict]:
    """Get list of all Modal apps in JSON format."""
    output = run_modal_command(["app", "list", "--json"], env, profile)
    if not output:
        return []

    try:
        apps = json.loads(output)
        return apps if isinstance(apps, list) else []
    except json.JSONDecodeError:
        return []


def get_queues(env: str, profile: Optional[str] = None) -> List[Dict]:
    """Get list of all Modal queues in JSON format."""
    output = run_modal_command(["queue", "list", "--json"], env, profile)
    if not output:
        return []

    try:
        queues = json.loads(output)
        return queues if isinstance(queues, list) else []
    except json.JSONDecodeError:
        return []


def is_stale_app(
    app: Dict, cutoff_timestamp: int, workspace: str = "shortcut"
) -> Tuple[bool, str]:
    """
    Check if an app is stale based on creation time.

    Returns:
        Tuple of (is_stale, status_message)
    """
    name = app.get("Description", "")

    # Check test benchmark apps based on workspace
    if workspace == "shortcut":
        if not (name.startswith("bench-test-") or name.startswith("verify-api-test-")):
            return False, "not_test_app"
    elif workspace == "fairies":
        # Session API apps in fairies workspace
        if not name.startswith("bench-test-") or "spreadsheet-session" not in name:
            return False, "not_test_app"

    created_at = app.get("Created at", "")
    if not created_at:
        return True, "stale"  # No timestamp = assume stale

    try:
        # Parse timestamp from Modal's format (e.g., "2025-09-23 17:01:12-07:00")
        app_time = datetime.fromisoformat(created_at)
        app_timestamp = int(app_time.timestamp())

        if app_timestamp < cutoff_timestamp:
            return True, "stale"
        else:
            return False, "recent"
    except Exception:
        # If we can't parse the time, assume it's stale to be safe
        return True, "stale"


def stop_app(app_name: str, env: str, profile: Optional[str] = None) -> bool:
    """Stop a Modal app."""
    if profile:
        subprocess.run(
            ["modal", "profile", "activate", profile], capture_output=True, check=False
        )

    result = subprocess.run(
        ["modal", "app", "stop", "--env", env, app_name],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def delete_queue(queue_name: str, env: str, profile: Optional[str] = None) -> bool:
    """Delete a Modal queue."""
    if profile:
        subprocess.run(
            ["modal", "profile", "activate", profile], capture_output=True, check=False
        )

    result = subprocess.run(
        [
            "modal",
            "queue",
            "delete",
            "--yes",
            "--allow-missing",
            "--env",
            env,
            queue_name,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def cleanup_app_queues(app_name: str, env: str, profile: Optional[str] = None) -> int:
    """
    Clean up queues associated with a benchmark app.

    Returns:
        Number of queues cleaned up
    """
    if not app_name.startswith("bench-test-"):
        return 0

    queue_pattern = f"runner-q-{app_name}"
    print(f"  🧹 Cleaning up queues for {app_name}...")

    queues = get_queues(env, profile)
    cleaned = 0

    for queue in queues:
        queue_name = queue.get("Name", "")
        if queue_pattern in queue_name:
            print(f"    Deleting queue: {queue_name}")
            if delete_queue(queue_name, env, profile):
                cleaned += 1
            else:
                print(f"    ⚠ Warning: Failed to delete queue {queue_name}")

    return cleaned


def cleanup_workspace(
    env: str, cutoff_timestamp: int, workspace_name: str, profile: Optional[str] = None
) -> Tuple[int, int]:
    """Clean up stale apps in a specific workspace."""
    cutoff_date = datetime.fromtimestamp(cutoff_timestamp, tz=timezone.utc)

    print(f"\n{'=' * 60}")
    print(f"🔍 Cleaning up {workspace_name} workspace")
    print(f"   Environment: {env}")
    if profile:
        print(f"   Profile: {profile}")
    print(f"   Cutoff time: {cutoff_date.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print("=" * 60)

    apps = get_apps(env, profile)

    if not apps:
        print(f"ℹ️  No apps found in {workspace_name}")
        return 0, 0

    stopped_apps = 0
    cleaned_queues = 0

    for app in apps:
        app_name = app.get("Description", "")
        created_at = app.get("Created at", "")

        is_stale, status = is_stale_app(app, cutoff_timestamp, workspace_name)

        if status == "not_test_app":
            continue

        if is_stale:
            print(f"🗑️  Stopping stale app: {app_name} (created: {created_at})")
            if stop_app(app_name, env, profile):
                print(f"✓ Successfully stopped {app_name}")
                stopped_apps += 1

                # Clean up associated queues
                queues_cleaned = cleanup_app_queues(app_name, env, profile)
                cleaned_queues += queues_cleaned
            else:
                print(
                    f"⚠ Warning: Failed to stop {app_name} (may not exist or already stopped)"
                )
        else:
            print(f"ℹ️  Keeping recent app: {app_name} (created: {created_at})")

    print(
        f"📊 {workspace_name} Summary: Stopped {stopped_apps} apps, cleaned {cleaned_queues} queues"
    )
    return stopped_apps, cleaned_queues


def main():
    """Main cleanup function."""
    if len(sys.argv) != 3:
        print("Usage: cleanup_stale_benchmarks.py <env> <cutoff_timestamp>")
        sys.exit(1)

    env = sys.argv[1]
    cutoff_timestamp = int(sys.argv[2])

    total_apps = 0
    total_queues = 0

    # Clean up shortcut workspace (benchmark and verification apps)
    apps, queues = cleanup_workspace(env, cutoff_timestamp, "shortcut", "shortcut")
    total_apps += apps
    total_queues += queues

    # Clean up fairies workspace (session API apps)
    apps, queues = cleanup_workspace("dev", cutoff_timestamp, "fairies", "fairies")
    total_apps += apps
    total_queues += queues

    print()
    print("=" * 60)
    print("✅ All cleanup complete!")
    print(f"📊 Total Summary: Stopped {total_apps} apps, cleaned {total_queues} queues")


if __name__ == "__main__":
    main()
