"""
Monitor synchronization script for Better Stack.

This script provides idempotent synchronization of monitors and heartbeats
from the shared configuration to Better Stack. It can be run manually or
via CI/CD to keep monitors in sync.

Features:
- Idempotent: Safe to run multiple times
- Dry-run mode: Preview changes without applying
- Export heartbeat URLs for Modal checks
- Detailed logging

Usage:
    # Dry run (preview changes)
    python monitors.py --dry-run

    # Apply changes
    python monitors.py

    # Force sync (even if unchanged)
    python monitors.py --force

    # Export only (no sync)
    python monitors.py --export-only
"""

import argparse
import sys
from pathlib import Path

from monitoring.betterstack.config import BetterStackClient
from monitoring.betterstack.endpoints import get_heartbeat_configs
from monitoring.betterstack.monitors import (
    export_heartbeat_urls,
    export_monitor_ids,
    sync_heartbeat_monitors,
    sync_http_monitors,
)


def main():
    """Main sync orchestration."""
    parser = argparse.ArgumentParser(description="Sync Better Stack monitors from configuration")
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview changes without applying them"
    )
    parser.add_argument("--force", action="store_true", help="Force updates even if unchanged")
    parser.add_argument(
        "--export-only", action="store_true", help="Only export heartbeat URLs (no sync)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Path to export heartbeat URLs (default: monitoring/shared/heartbeat_urls.json)",
    )

    args = parser.parse_args()

    # Resolve output path
    if args.output:
        output_path = Path(args.output).resolve()
    else:
        output_path = Path(__file__).parent.parent.parent / "shared" / "heartbeat_urls.json"

    print("=" * 60)
    print("BETTER STACK MONITOR SYNC")
    print("=" * 60)

    if args.dry_run:
        print("\n⚠️  DRY RUN MODE - No changes will be applied\n")

    # Initialize client
    try:
        client = BetterStackClient(dry_run=args.dry_run)
    except ValueError as e:
        print(f"\n✗ Error: {e}\n")
        print("Setup instructions:")
        print("1. Get your API key from https://betterstack.com/team/[team_id]/tokens")
        print("2. Set environment variable: export BETTERSTACK_API_KEY=your_key_here")
        print("3. Or create .env file in monitoring/betterstack/")
        sys.exit(1)

    # Sync monitors
    monitor_ids = {}
    heartbeat_data = {}

    if not args.export_only:
        monitor_ids = sync_http_monitors(client, force=args.force)
        heartbeat_data = sync_heartbeat_monitors(client, force=args.force)
    else:
        print("\n⚠️  Export-only mode: Skipping monitor sync")

        # Load existing heartbeats for export
        print("\nLoading existing heartbeats...")
        client_for_list = BetterStackClient()
        heartbeats = client_for_list.list_heartbeats()

        # Map names back to IDs from config
        heartbeat_configs = get_heartbeat_configs()
        config_by_name = {hb.name: hb.id for hb in heartbeat_configs}

        for hb in heartbeats:
            attrs = hb.get("attributes", {})
            name = attrs.get("name")
            if name in config_by_name:
                config_id = config_by_name[name]
                bs_id = hb.get("id")
                url = attrs.get("url")
                heartbeat_data[config_id] = (bs_id, url)

    # Export monitor IDs for status page configuration
    monitor_ids_path = Path(__file__).parent.parent.parent / "shared" / "monitor_ids.json"
    if monitor_ids or heartbeat_data:
        export_monitor_ids(monitor_ids, heartbeat_data, monitor_ids_path)
    else:
        print("\n⚠️  No monitor IDs to export")

    # Export heartbeat URLs for Modal checks
    if heartbeat_data:
        export_heartbeat_urls(heartbeat_data, output_path)
    else:
        print("\n⚠️  No heartbeat URLs to export")

    # Summary
    print("\n" + "=" * 60)
    print("SYNC COMPLETE")
    print("=" * 60)

    if args.dry_run:
        print("\n⚠️  This was a dry run. No changes were applied.")
        print("Run without --dry-run to apply changes.")
    else:
        print(f"\n✓ Synced {len(monitor_ids)} HTTP monitors")
        print(f"✓ Synced {len(heartbeat_data)} heartbeat monitors")
        print(f"✓ Exported monitor IDs to {monitor_ids_path}")
        print(f"✓ Exported heartbeat URLs to {output_path}")


if __name__ == "__main__":
    main()
