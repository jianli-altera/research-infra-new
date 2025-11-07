#!/usr/bin/env python3

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from monitoring.betterstack.config import BetterStackClient
from monitoring.betterstack.endpoints import get_heartbeat_configs, get_http_monitor_configs


def sync_http_monitors(client: BetterStackClient, force: bool = False) -> Dict[str, str]:
    """
    Sync all HTTP monitors from configuration to Better Stack.

    Args:
        client: Better Stack API client
        force: Force updates even if unchanged

    Returns:
        Dictionary mapping monitor IDs to Better Stack IDs
    """
    print("=" * 60)
    print("SYNCING HTTP MONITORS")
    print("=" * 60)

    monitor_configs = get_http_monitor_configs()
    monitor_ids = {}

    for config in monitor_configs:
        print(f"\n[{config.id}] {config.name}")
        print(f"  URL: {config.url}")
        print(f"  Frequency: {config.check_frequency}s")
        print(f"  Critical: {config.critical}")

        try:
            bs_id = client.create_or_update_http_monitor(config)
            monitor_ids[config.id] = bs_id
        except Exception as e:
            print(f"  ✗ Error: {e}")
            continue

    print(f"\n✓ Synced {len(monitor_ids)}/{len(monitor_configs)} HTTP monitors")
    return monitor_ids


def sync_heartbeat_monitors(client: BetterStackClient, force: bool = False) -> Dict[str, tuple]:
    """
    Sync all heartbeat monitors from configuration to Better Stack.

    Args:
        client: Better Stack API client
        force: Force updates even if unchanged

    Returns:
        Dictionary mapping heartbeat IDs to (bs_id, heartbeat_url) tuples
    """
    print("\n" + "=" * 60)
    print("SYNCING HEARTBEAT MONITORS")
    print("=" * 60)

    heartbeat_configs = get_heartbeat_configs()
    heartbeat_data = {}

    for config in heartbeat_configs:
        print(f"\n[{config.id}] {config.name}")
        print(f"  Period: {config.period}s")
        print(f"  Grace: {config.grace}s")
        print(f"  Critical: {config.critical}")

        try:
            bs_id, heartbeat_url = client.create_or_update_heartbeat(config)
            heartbeat_data[config.id] = (bs_id, heartbeat_url)
            print(f"  Heartbeat URL: {heartbeat_url}")
        except Exception as e:
            print(f"  ✗ Error: {e}")
            continue

    print(f"\n✓ Synced {len(heartbeat_data)}/{len(heartbeat_configs)} heartbeat monitors")
    return heartbeat_data


def export_monitor_ids(
    monitor_ids: Dict[str, str], heartbeat_data: Dict[str, tuple], output_path: Path
) -> None:
    """
    Export monitor and heartbeat IDs to JSON file for status page to consume.

    Args:
        monitor_ids: Dictionary mapping config IDs to Better Stack monitor IDs
        heartbeat_data: Dictionary mapping config IDs to (bs_id, url) tuples
        output_path: Path to write monitor_ids.json
    """
    print("\n" + "=" * 60)
    print("EXPORTING MONITOR IDS")
    print("=" * 60)

    # Convert to format for status page
    export_data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "description": "Better Stack monitor and heartbeat IDs for status page configuration",
        "monitors": {},
        "heartbeats": {},
    }

    # Add HTTP monitors
    for config_id, bs_id in monitor_ids.items():
        export_data["monitors"][config_id] = {"betterstack_id": bs_id, "resource_type": "Monitor"}

    # Add heartbeats
    for config_id, (bs_id, url) in heartbeat_data.items():
        export_data["heartbeats"][config_id] = {
            "betterstack_id": bs_id,
            "resource_type": "Heartbeat",
            "heartbeat_url": url,
        }

    # Ensure output directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Write JSON file
    with open(output_path, "w") as f:
        json.dump(export_data, f, indent=2)

    print(f"✓ Exported monitor IDs to: {output_path}")
    print(f"  {len(export_data['monitors'])} HTTP monitors")
    print(f"  {len(export_data['heartbeats'])} heartbeats")


def export_heartbeat_urls(heartbeat_data: Dict[str, tuple], output_path: Path) -> None:
    """
    Export heartbeat URLs to JSON file for Modal checks to consume.

    Args:
        heartbeat_data: Dictionary mapping IDs to (bs_id, url) tuples
        output_path: Path to write heartbeat_urls.json
    """
    print("\n" + "=" * 60)
    print("EXPORTING HEARTBEAT URLS")
    print("=" * 60)

    # Convert to simpler format for Modal checks
    export_data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "description": "Heartbeat URLs for Modal synthetic checks",
        "heartbeats": {},
    }

    for check_id, (bs_id, url) in heartbeat_data.items():
        export_data["heartbeats"][check_id] = {"betterstack_id": bs_id, "heartbeat_url": url}

    # Ensure output directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Write JSON file
    with open(output_path, "w") as f:
        json.dump(export_data, f, indent=2)

    print(f"✓ Exported heartbeat URLs to: {output_path}")
    print(f"  {len(export_data['heartbeats'])} heartbeat URLs exported")

    # Show the URLs
    print("\nHeartbeat URLs:")
    for check_id, data in export_data["heartbeats"].items():
        print(f"  [{check_id}]")
        print(f"    URL: {data['heartbeat_url']}")
