#!/usr/bin/env python3
"""
Cleanup script for benchmark test Modal apps.

This script stops all Modal apps matching the bench-test-{run_id} patterns
after benchmark tests complete. It handles both shortcut and fairies workspaces.
"""

import json
import subprocess
import sys
from typing import List, Dict, Optional


def run_modal_command(command: List[str], env: str, profile: Optional[str] = None) -> str:
    """Run a modal CLI command and return its output."""
    cmd = ["modal"]
    if profile:
        # Activate profile before running command
        activate_result = subprocess.run(
            ["modal", "profile", "activate", profile],
            capture_output=True,
            text=True,
            check=False
        )
        if activate_result.returncode != 0:
            print(f"⚠ Warning: Failed to activate profile {profile}", file=sys.stderr)
            return ""

    cmd = cmd + command + ["--env", env]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False
        )
        return result.stdout if result.returncode == 0 else ""
    except Exception as e:
        print(f"⚠ Warning: Failed to run command {' '.join(cmd)}: {e}", file=sys.stderr)
        return ""


def get_apps(env: str, profile: Optional[str] = None) -> tuple[bool, List[Dict]]:
    """Get list of all Modal apps in JSON format."""
    output = run_modal_command(["app", "list", "--json"], env, profile)
    if not output:
        return (False, [])

    try:
        apps = json.loads(output)
        if isinstance(apps, list):
            return (True, apps)
        return (False, [])
    except json.JSONDecodeError:
        return (False, [])


def stop_app(app_name: str, env: str, profile: Optional[str] = None) -> bool:
    """Stop a Modal app."""
    if profile:
        # Activate profile before stopping
        subprocess.run(
            ["modal", "profile", "activate", profile],
            capture_output=True,
            check=False
        )

    result = subprocess.run(
        ["modal", "app", "stop", "--env", env, app_name],
        capture_output=True,
        text=True,
        check=False
    )
    return result.returncode == 0


def cleanup_workspace(env: str, run_id: str, patterns: List[str], workspace_name: str, profile: Optional[str] = None) -> int:
    """Clean up apps in a specific workspace."""
    print(f"\n{'=' * 60}")
    print(f"🔍 Cleaning up {workspace_name} workspace")
    print(f"   Environment: {env}")
    if profile:
        print(f"   Profile: {profile}")
    print("   Patterns:")
    for pattern in patterns:
        print(f"      - {pattern}")
    print("=" * 60)

    success, apps = get_apps(env, profile)

    if not success:
        print(f"❌ Error: Could not retrieve app list from {workspace_name}")
        print("   Check Modal CLI configuration and credentials")
        return 0

    apps_to_stop = []

    # Find all apps matching our patterns
    for app in apps:
        app_name = app.get('Description', '')
        for pattern in patterns:
            if app_name.startswith(pattern):
                apps_to_stop.append(app_name)
                break

    if not apps_to_stop:
        print(f"ℹ️  No apps found matching patterns in {workspace_name}")
        return 0

    print(f"Found {len(apps_to_stop)} app(s) to stop:")
    for app_name in apps_to_stop:
        print(f"  - {app_name}")
    print()

    # Stop each app
    stopped_apps = 0
    for app_name in apps_to_stop:
        print(f"🗑️  Stopping app: {app_name}")
        if stop_app(app_name, env, profile):
            print(f"✓ Successfully stopped {app_name}")
            stopped_apps += 1
        else:
            print(f"⚠ Warning: Failed to stop {app_name} (may not exist or already stopped)")

    print(f"📊 {workspace_name} Summary: Stopped {stopped_apps} of {len(apps_to_stop)} apps")
    return stopped_apps


def main():
    """Main cleanup function."""
    if len(sys.argv) != 3:
        print("Usage: cleanup_benchmark_test_apps.py <env> <run_id>")
        sys.exit(1)

    env = sys.argv[1]
    run_id = sys.argv[2]

    total_stopped = 0

    # Clean up shortcut workspace (benchmark and verification apps)
    shortcut_patterns = [
        f"bench-test-{run_id}",
        f"bench-test-api-{run_id}"
    ]
    total_stopped += cleanup_workspace(env, run_id, shortcut_patterns, "shortcut", "shortcut")

    # Clean up fairies workspace (session API apps)
    fairies_patterns = [f"bench-test-{run_id}-spreadsheet-session"]
    total_stopped += cleanup_workspace(
        "dev", run_id, fairies_patterns, "fairies", "fairies"
    )

    print()
    print("=" * 60)
    print("✅ All cleanup complete!")
    print(f"📊 Total Summary: Stopped {total_stopped} app(s) across all workspaces")


if __name__ == "__main__":
    main()
