"""
Service endpoint definitions loaded from shared configuration.

This module provides a clean interface to the endpoint definitions
in shared/endpoints.json, converting them to the format expected by
the Better Stack API client.
"""

import json
from pathlib import Path
from typing import List

from monitoring.betterstack.config import HeartbeatConfig, MonitorConfig


def load_endpoints_config() -> dict:
    """
    Load endpoint configuration from shared/endpoints.json.

    Returns:
        Parsed JSON configuration

    Raises:
        FileNotFoundError: If endpoints.json doesn't exist
        json.JSONDecodeError: If endpoints.json is invalid
    """
    # Navigate from betterstack/ to shared/
    config_path = Path(__file__).parent.parent / "shared" / "endpoints.json"

    if not config_path.exists():
        raise FileNotFoundError(
            f"Endpoint configuration not found: {config_path}\n"
            "Expected: monitoring/shared/endpoints.json"
        )

    with open(config_path, "r") as f:
        return json.load(f)


def get_http_monitor_configs() -> List[MonitorConfig]:
    """
    Get HTTP monitor configurations from endpoints.json.

    Returns:
        List of MonitorConfig objects for HTTP monitors
    """
    config = load_endpoints_config()
    monitors = []

    for endpoint in config.get("http_monitors", []):
        monitor = MonitorConfig(
            id=endpoint["id"],
            name=endpoint["name"],
            url=endpoint["url"],
            monitor_type="http",  # Will be converted to proper type in config.py
            check_frequency=endpoint["check_frequency_seconds"],
            timeout=endpoint["timeout_seconds"],
            expected_status=endpoint["expected_status"],
            expected_response_contains=endpoint.get("expected_response_contains"),
            critical=endpoint["critical"],
            description=endpoint["description"],
        )
        monitors.append(monitor)

    return monitors


def get_heartbeat_configs() -> List[HeartbeatConfig]:
    """
    Get heartbeat monitor configurations from endpoints.json.

    Returns:
        List of HeartbeatConfig objects for synthetic checks
    """
    config = load_endpoints_config()
    heartbeats = []
    # TODO: add support for heartbeat later
    return heartbeats

    for check in config.get("synthetic_checks", []):
        if check["type"] != "heartbeat":
            continue

        heartbeat = HeartbeatConfig(
            id=check["id"],
            name=check["name"],
            period=check["check_frequency_seconds"],
            grace=check["grace_period_seconds"],
            critical=check["critical"],
            description=check["description"],
        )
        heartbeats.append(heartbeat)

    return heartbeats


def get_alert_config() -> dict:
    """
    Get alert routing configuration.

    Returns:
        Alert routing dictionary
    """
    config = load_endpoints_config()
    return config.get("alert_routing", {})


def get_status_page_config() -> dict:
    """
    Get status page configuration.

    Returns:
        Status page configuration dictionary
    """
    config = load_endpoints_config()
    return config.get("status_page", {})


if __name__ == "__main__":
    # Test loading configurations
    print("Loading endpoint configurations...\n")

    try:
        http_monitors = get_http_monitor_configs()
        print(f"Found {len(http_monitors)} HTTP monitors:")
        for monitor in http_monitors:
            print(f"  - {monitor.name} ({monitor.url})")

        print()

        heartbeats = get_heartbeat_configs()
        print(f"Found {len(heartbeats)} heartbeat monitors:")
        for heartbeat in heartbeats:
            print(f"  - {heartbeat.name} (period: {heartbeat.period}s, grace: {heartbeat.grace}s)")

        print()

        alert_config = get_alert_config()
        print("Alert routing:")
        print(f"  - Email: {alert_config.get('email', {}).get('enabled', False)}")
        print(f"  - Slack: {alert_config.get('slack', {}).get('enabled', False)}")

        print()

        status_page_config = get_status_page_config()
        print("Status page:")
        print(f"  - Enabled: {status_page_config.get('enabled', False)}")
        print(f"  - Public: {status_page_config.get('public', False)}")
        print(f"  - Password protected: {status_page_config.get('password_protected', False)}")

        print("\n✓ Configuration loaded successfully")

    except Exception as e:
        print(f"✗ Error loading configuration: {e}")
