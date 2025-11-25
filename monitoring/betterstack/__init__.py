"""
Better Stack API integration for research-infra monitoring.

This package provides Python-based configuration management for Better Stack
monitors, heartbeats, and status pages.
"""

from .config import BetterStackClient, MonitorConfig, HeartbeatConfig
from .endpoints import (
    get_http_monitor_configs,
    get_heartbeat_configs,
    get_alert_config,
    get_status_page_config,
)

__all__ = [
    "BetterStackClient",
    "MonitorConfig",
    "HeartbeatConfig",
    "get_http_monitor_configs",
    "get_heartbeat_configs",
    "get_alert_config",
    "get_status_page_config",
]
