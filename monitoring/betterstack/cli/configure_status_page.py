#!/usr/bin/env python3
"""
Status page configuration for Better Stack.

This module handles the creation and configuration of a Better Stack
status page, including adding monitors to the page and organizing them
into logical sections.

Usage:
    # Create or update status page
    python status_page.py

    # Dry run mode
    python status_page.py --dry-run
"""

import argparse
import json
import sys
from pathlib import Path

from monitoring.betterstack.config import BetterStackClient
from monitoring.betterstack.status_page import setup_status_page


def main():
    """Main status page setup."""
    parser = argparse.ArgumentParser(description="Configure Better Stack status page")
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview changes without applying them"
    )

    args = parser.parse_args()

    print("=" * 60)
    print("BETTER STACK STATUS PAGE SETUP")
    print("=" * 60)

    if args.dry_run:
        print("\n⚠️  DRY RUN MODE - No changes will be applied\n")

    # Initialize client
    try:
        client = BetterStackClient(dry_run=args.dry_run)
    except ValueError as e:
        print(f"\n✗ Error: {e}")
        sys.exit(1)

    # Load monitor IDs from exported file
    print("\nLoading monitor IDs from monitor_ids.json...")

    monitor_ids_path = Path(__file__).parent.parent.parent / "shared" / "monitor_ids.json"

    monitor_ids = {}
    heartbeat_ids = {}

    if monitor_ids_path.exists():
        with open(monitor_ids_path, "r") as f:
            data = json.load(f)

        # Extract monitor IDs
        for config_id, info in data.get("monitors", {}).items():
            monitor_ids[config_id] = info["betterstack_id"]

        # Extract heartbeat IDs
        for config_id, info in data.get("heartbeats", {}).items():
            heartbeat_ids[config_id] = info["betterstack_id"]

        print(f"Loaded {len(monitor_ids)} monitors and {len(heartbeat_ids)} heartbeats")
    else:
        print(f"⚠️  Monitor IDs file not found: {monitor_ids_path}")
        print("Run 'python -m betterstack.cli.update_monitors' first to generate monitor IDs")
        sys.exit(1)

    # Set up status page
    page_id = setup_status_page(client, monitor_ids, heartbeat_ids)

    print("\n" + "=" * 60)
    print("STATUS PAGE SETUP COMPLETE")
    print("=" * 60)

    if args.dry_run:
        print("\n⚠️  This was a dry run. No changes were applied.")
    else:
        print("\n✓ Status page is live!")
        print("\nNext steps:")
        print("1. Visit your status page")
        print("2. Customize branding/logo if needed")
        print("3. Test password protection")
        print("4. Share with team for review")


if __name__ == "__main__":
    main()
