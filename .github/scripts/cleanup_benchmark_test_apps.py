#!/usr/bin/env python3
"""
Cleanup script for benchmark test Modal apps.

This script stops all Modal apps matching the bench-test-{run_id} and
verify-api-test-{run_id} patterns after benchmark tests complete.
"""

import json
import subprocess
import sys
from typing import List, Dict


def run_modal_command(command: List[str], env: str) -> str:
    """Run a modal CLI command and return its output."""
    cmd = ["modal"] + command + ["--env", env]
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


def get_apps(env: str) -> tuple[bool, List[Dict]]:
    """Get list of all Modal apps in JSON format."""
    output = run_modal_command(["app", "list", "--json"], env)
    if not output:
        return (False, [])

    try:
        apps = json.loads(output)
        if isinstance(apps, list):
            return (True, apps)
        return (False, [])
    except json.JSONDecodeError:
        return (False, [])


def stop_app(app_name: str, env: str) -> bool:
    """Stop a Modal app."""
    result = subprocess.run(
        ["modal", "app", "stop", "--env", env, app_name],
        capture_output=True,
        text=True,
        check=False
    )
    return result.returncode == 0


def main():
    """Main cleanup function."""
    if len(sys.argv) != 3:
        print("Usage: cleanup_benchmark_test_apps.py <env> <run_id>")
        sys.exit(1)

    env = sys.argv[1]
    run_id = sys.argv[2]

    # Match both benchmark and verification apps
    patterns = [
        f"bench-test-{run_id}",
        f"bench-test-api-{run_id}"
    ]

    print(f"🔍 Searching for benchmark test apps matching patterns:")
    for pattern in patterns:
        print(f"   - {pattern}")
    print(f"   Environment: {env}")
    print("=" * 60)

    success, apps = get_apps(env)

    if not success:
        print("❌ Error: Could not retrieve app list from Modal")
        print("   Check Modal CLI configuration and credentials")
        sys.exit(1)

    apps_to_stop = []

    # Find all apps matching our patterns
    for app in apps:
        app_name = app.get('Description', '')
        for pattern in patterns:
            if app_name.startswith(pattern):
                apps_to_stop.append(app_name)
                break

    if not apps_to_stop:
        print(f"ℹ️  No apps found matching benchmark test patterns")
        print("   This might be expected if the deploy step was skipped.")
        sys.exit(0)

    print(f"Found {len(apps_to_stop)} app(s) to stop:")
    for app_name in apps_to_stop:
        print(f"  - {app_name}")
    print()

    # Stop each app
    stopped_apps = 0
    for app_name in apps_to_stop:
        print(f"🗑️  Stopping app: {app_name}")
        if stop_app(app_name, env):
            print(f"✓ Successfully stopped {app_name}")
            stopped_apps += 1
        else:
            print(f"⚠ Warning: Failed to stop {app_name} (may not exist or already stopped)")

    print()
    print("=" * 60)
    print("✅ Cleanup complete!")
    print(f"📊 Summary: Stopped {stopped_apps} of {len(apps_to_stop)} apps")


if __name__ == "__main__":
    main()
