import argparse
import sys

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

    # Load monitor IDs from previous sync
    # In real usage, this would be passed from monitors.py
    # For standalone usage, we need to fetch existing monitors
    print("\nLoading existing monitors and heartbeats...")

    monitor_ids = {}
    for monitor in client.list_monitors():
        attrs = monitor.get("attributes", {})
        # Map back to config ID (this is imperfect, but works for demo)
        config_id = attrs.get("pronounceable_name", "").lower().replace(" ", "_").replace("-", "_")
        monitor_ids[config_id] = monitor.get("id")

    heartbeat_ids = {}
    for heartbeat in client.list_heartbeats():
        attrs = heartbeat.get("attributes", {})
        config_id = attrs.get("name", "").lower().replace(" ", "_").replace("-", "_")
        heartbeat_ids[config_id] = heartbeat.get("id")

    print(f"Found {len(monitor_ids)} monitors and {len(heartbeat_ids)} heartbeats")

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
