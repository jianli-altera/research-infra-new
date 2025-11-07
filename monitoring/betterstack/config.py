"""
Better Stack API client wrapper for research-infra monitoring.

This module provides an idempotent client for managing Better Stack monitors
and heartbeats via their REST API.
"""

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import requests


@dataclass
class MonitorConfig:
    """Configuration for a Better Stack monitor."""

    id: str
    name: str
    url: str
    monitor_type: str
    check_frequency: int
    timeout: int
    expected_status: int
    expected_response_contains: Optional[str]
    critical: bool
    description: str


@dataclass
class HeartbeatConfig:
    """Configuration for a Better Stack heartbeat monitor."""

    id: str
    name: str
    period: int  # seconds
    grace: int  # seconds
    critical: bool
    description: str


class BetterStackClient:
    """
    Idempotent client for Better Stack Uptime API.

    Features:
    - Automatic create/update detection
    - Rate limiting protection
    - Detailed logging
    - Error handling

    Environment Variables:
    - BETTERSTACK_API_KEY: Required API token

    Usage:
        client = BetterStackClient()
        monitor_id = client.create_or_update_http_monitor(config)
    """

    BASE_URL = "https://uptime.betterstack.com/api/v2"

    def __init__(self, api_key: Optional[str] = None, dry_run: bool = False):
        """
        Initialize Better Stack API client.

        Args:
            api_key: Better Stack API token (defaults to BETTERSTACK_API_KEY env var)
            dry_run: If True, only log actions without making API calls
        """
        self.api_key = api_key or os.getenv("BETTERSTACK_API_KEY")
        if not self.api_key and not dry_run:
            raise ValueError(
                "BETTERSTACK_API_KEY environment variable is required. "
                "Get your API key from https://betterstack.com/team/[team_id]/tokens"
            )

        self.dry_run = dry_run
        self.session = requests.Session()
        self.session.headers.update(
            {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        )

        # Cache for existing monitors (populated on first list)
        self._monitors_cache: Optional[List[Dict[str, Any]]] = None
        self._heartbeats_cache: Optional[List[Dict[str, Any]]] = None

    def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Make an API request with error handling and rate limiting.

        Args:
            method: HTTP method (GET, POST, PATCH, DELETE)
            endpoint: API endpoint (e.g., "/monitors")
            data: Request body (for POST/PATCH)
            params: Query parameters (for GET)

        Returns:
            Response JSON

        Raises:
            requests.exceptions.HTTPError: On HTTP errors
        """
        url = f"{self.BASE_URL}{endpoint}"

        if self.dry_run:
            print(f"[DRY RUN] {method} {url}")
            if data:
                print(f"[DRY RUN] Data: {json.dumps(data, indent=2)}")
            return {"dry_run": True}

        try:
            response = self.session.request(
                method=method, url=url, json=data, params=params, timeout=30
            )
            response.raise_for_status()

            # Rate limiting: Be respectful
            time.sleep(0.5)

            return response.json()

        except requests.exceptions.HTTPError as e:
            print(f"API Error: {e}")
            print(f"Response: {e.response.text}")
            raise
        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}")
            raise

    def list_monitors(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        List all existing HTTP monitors.

        Args:
            force_refresh: If True, bypass cache and fetch fresh data

        Returns:
            List of monitor dictionaries
        """
        if self._monitors_cache is not None and not force_refresh:
            return self._monitors_cache

        response = self._make_request("GET", "/monitors")

        if self.dry_run:
            self._monitors_cache = []
            return []

        monitors = response.get("data", [])
        self._monitors_cache = monitors

        print(f"Found {len(monitors)} existing monitors")
        return monitors

    def list_heartbeats(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        List all existing heartbeat monitors.

        Args:
            force_refresh: If True, bypass cache and fetch fresh data

        Returns:
            List of heartbeat dictionaries
        """
        if self._heartbeats_cache is not None and not force_refresh:
            return self._heartbeats_cache

        response = self._make_request("GET", "/heartbeats")

        if self.dry_run:
            self._heartbeats_cache = []
            return []

        heartbeats = response.get("data", [])
        self._heartbeats_cache = heartbeats

        print(f"Found {len(heartbeats)} existing heartbeats")
        return heartbeats

    def find_monitor_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Find an existing HTTP monitor by name.

        Args:
            name: Monitor pronounceable_name to search for

        Returns:
            Monitor dict if found, None otherwise
        """
        monitors = self.list_monitors()

        for monitor in monitors:
            attrs = monitor.get("attributes", {})
            if attrs.get("pronounceable_name") == name:
                return monitor

        return None

    def find_heartbeat_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Find an existing heartbeat monitor by name.

        Args:
            name: Heartbeat name to search for

        Returns:
            Heartbeat dict if found, None otherwise
        """
        heartbeats = self.list_heartbeats()

        for heartbeat in heartbeats:
            attrs = heartbeat.get("attributes", {})
            if attrs.get("name") == name:
                return heartbeat

        return None

    def create_http_monitor(self, config: MonitorConfig) -> Dict[str, Any]:
        """
        Create a new HTTP monitor.

        Args:
            config: Monitor configuration

        Returns:
            Created monitor data
        """
        # Determine monitor type based on expected response
        if config.expected_response_contains:
            monitor_type = "keyword"
            required_keyword = config.expected_response_contains
        else:
            monitor_type = "expected_status_code"
            required_keyword = None

        data = {
            "monitor_type": monitor_type,
            "url": config.url,
            "pronounceable_name": config.name,
            "check_frequency": config.check_frequency,
            "request_timeout": config.timeout,
            "expected_status_codes": [config.expected_status],
            "email": False,  # Always disableenable email alerts for now
            "call": config.critical,  # Phone calls for critical monitors
        }

        if required_keyword:
            data["required_keyword"] = required_keyword

        print(f"Creating monitor: {config.name}")
        response = self._make_request("POST", "/monitors", data=data)

        if not self.dry_run:
            # Invalidate cache
            self._monitors_cache = None

            monitor = response.get("data", {})
            monitor_id = monitor.get("id")
            print(f"✓ Created monitor: {config.name} (ID: {monitor_id})")
            return monitor

        return response

    def update_http_monitor(self, monitor_id: str, config: MonitorConfig) -> Dict[str, Any]:
        """
        Update an existing HTTP monitor.

        Args:
            monitor_id: Better Stack monitor ID
            config: Updated monitor configuration

        Returns:
            Updated monitor data
        """
        # Determine monitor type based on expected response
        if config.expected_response_contains:
            monitor_type = "keyword"
            required_keyword = config.expected_response_contains
        else:
            monitor_type = "expected_status_code"
            required_keyword = None

        data = {
            "monitor_type": monitor_type,
            "url": config.url,
            "pronounceable_name": config.name,
            "check_frequency": config.check_frequency,
            "request_timeout": config.timeout,
            "expected_status_codes": [config.expected_status],
            "email": True,
            "call": config.critical,
        }

        if required_keyword:
            data["required_keyword"] = required_keyword

        print(f"Updating monitor: {config.name} (ID: {monitor_id})")
        response = self._make_request("PATCH", f"/monitors/{monitor_id}", data=data)

        if not self.dry_run:
            # Invalidate cache
            self._monitors_cache = None
            print(f"✓ Updated monitor: {config.name}")
            return response.get("data", {})

        return response

    def create_or_update_http_monitor(self, config: MonitorConfig) -> str:
        """
        Idempotent create/update for HTTP monitors.

        Args:
            config: Monitor configuration

        Returns:
            Monitor ID (existing or newly created)
        """
        existing = self.find_monitor_by_name(config.name)

        if existing:
            monitor_id = existing.get("id")

            # Check if update is needed (compare key attributes)
            attrs = existing.get("attributes", {})

            # Determine expected monitor type and keyword from config
            if config.expected_response_contains:
                expected_monitor_type = "keyword"
                expected_keyword = config.expected_response_contains
            else:
                expected_monitor_type = "expected_status_code"
                expected_keyword = None

            # Check all relevant fields for changes
            needs_update = (
                attrs.get("url") != config.url
                or attrs.get("check_frequency") != config.check_frequency
                or attrs.get("request_timeout") != config.timeout
                or attrs.get("monitor_type") != expected_monitor_type
                or attrs.get("expected_status_codes") != [config.expected_status]
                or attrs.get("required_keyword") != expected_keyword
                or attrs.get("call") != config.critical
            )

            if needs_update:
                self.update_http_monitor(monitor_id, config)
            else:
                print(f"✓ Monitor unchanged: {config.name} (ID: {monitor_id})")

            return monitor_id
        else:
            monitor = self.create_http_monitor(config)
            return monitor.get("id") if not self.dry_run else "dry_run_id"

    def create_heartbeat(self, config: HeartbeatConfig) -> Dict[str, Any]:
        """
        Create a new heartbeat monitor.

        Args:
            config: Heartbeat configuration

        Returns:
            Created heartbeat data (includes heartbeat URL)
        """
        data = {
            "name": config.name,
            "period": config.period,
            "grace": config.grace,
            "email": True,
            "call": config.critical,
        }

        print(f"Creating heartbeat: {config.name}")
        response = self._make_request("POST", "/heartbeats", data=data)

        if not self.dry_run:
            # Invalidate cache
            self._heartbeats_cache = None

            heartbeat = response.get("data", {})
            heartbeat_id = heartbeat.get("id")
            heartbeat_url = heartbeat.get("attributes", {}).get("url")

            print(f"✓ Created heartbeat: {config.name} (ID: {heartbeat_id})")
            print(f"  Heartbeat URL: {heartbeat_url}")
            return heartbeat

        return response

    def update_heartbeat(self, heartbeat_id: str, config: HeartbeatConfig) -> Dict[str, Any]:
        """
        Update an existing heartbeat monitor.

        Args:
            heartbeat_id: Better Stack heartbeat ID
            config: Updated heartbeat configuration

        Returns:
            Updated heartbeat data
        """
        data = {
            "name": config.name,
            "period": config.period,
            "grace": config.grace,
            "email": True,
            "call": config.critical,
        }

        print(f"Updating heartbeat: {config.name} (ID: {heartbeat_id})")
        response = self._make_request("PATCH", f"/heartbeats/{heartbeat_id}", data=data)

        if not self.dry_run:
            # Invalidate cache
            self._heartbeats_cache = None
            print(f"✓ Updated heartbeat: {config.name}")
            return response.get("data", {})

        return response

    def create_or_update_heartbeat(self, config: HeartbeatConfig) -> tuple[str, str]:
        """
        Idempotent create/update for heartbeat monitors.

        Args:
            config: Heartbeat configuration

        Returns:
            Tuple of (heartbeat_id, heartbeat_url)
        """
        existing = self.find_heartbeat_by_name(config.name)

        if existing:
            heartbeat_id = existing.get("id")
            attrs = existing.get("attributes", {})
            heartbeat_url = attrs.get("url")

            # Check if update is needed
            needs_update = (
                attrs.get("period") != config.period or attrs.get("grace") != config.grace
            )

            if needs_update:
                self.update_heartbeat(heartbeat_id, config)
            else:
                print(f"✓ Heartbeat unchanged: {config.name} (ID: {heartbeat_id})")

            return heartbeat_id, heartbeat_url
        else:
            heartbeat = self.create_heartbeat(config)

            if self.dry_run:
                return "dry_run_id", "https://heartbeat.betterstack.com/dry_run"

            heartbeat_id = heartbeat.get("id")
            heartbeat_url = heartbeat.get("attributes", {}).get("url")
            return heartbeat_id, heartbeat_url

    def delete_monitor(self, monitor_id: str) -> None:
        """
        Delete an HTTP monitor.

        Args:
            monitor_id: Better Stack monitor ID
        """
        print(f"Deleting monitor ID: {monitor_id}")
        self._make_request("DELETE", f"/monitors/{monitor_id}")

        if not self.dry_run:
            self._monitors_cache = None
            print(f"✓ Deleted monitor: {monitor_id}")

    def delete_heartbeat(self, heartbeat_id: str) -> None:
        """
        Delete a heartbeat monitor.

        Args:
            heartbeat_id: Better Stack heartbeat ID
        """
        print(f"Deleting heartbeat ID: {heartbeat_id}")
        self._make_request("DELETE", f"/heartbeats/{heartbeat_id}")

        if not self.dry_run:
            self._heartbeats_cache = None
            print(f"✓ Deleted heartbeat: {heartbeat_id}")
