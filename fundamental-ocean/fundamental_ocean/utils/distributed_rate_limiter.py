#!/usr/bin/env python3
"""
Distributed rate limiter using Modal Dict for coordination.

This rate limiter coordinates across multiple Modal containers by storing
request timestamps in a shared Modal Dict.
"""

import random
import time
from typing import Optional

import modal


class DistributedRateLimiter:
    """
    Rate limiter that coordinates across multiple Modal containers using Modal Dict.

    Example:
        # In Modal app setup:
        langsmith_rate_limit_dict = modal.Dict.from_name(
            "langsmith-rate-limits",
            create_if_missing=True
        )

        # In Modal function:
        @app.function()
        def fetch_data():
            limiter = DistributedRateLimiter(
                name="langsmith-list-runs",
                max_requests=10,
                time_window=10,
                dict_ref=langsmith_rate_limit_dict
            )

            limiter.acquire()
            # Make API call...
    """

    def __init__(
        self,
        name: str,
        max_requests: int,
        time_window: float,
        dict_ref: modal.Dict,
        buffer_factor: float = 0.9,
        max_backoff: float = 300.0,
    ):
        """
        Initialize distributed rate limiter.

        Args:
            name: Unique name for this rate limiter (e.g., "langsmith-list-runs")
            max_requests: Maximum number of requests allowed in time window
            time_window: Time window in seconds
            dict_ref: Modal Dict reference for coordination
            buffer_factor: Safety buffer (0.9 = use 90% of limit)
            max_backoff: Maximum backoff duration in seconds (default: 300s = 5 min)
        """
        self.name = name
        self.max_requests = max(
            1, int(max_requests * buffer_factor)
        )  # Ensure at least 1
        self.time_window = time_window
        self.dict_ref = dict_ref
        self.backoff_key = f"{name}_backoff"  # Key for storing backoff state
        self.max_backoff = max_backoff  # Cap for exponential backoff

    def acquire(self, timeout: Optional[float] = None) -> bool:
        """
        Acquire permission to make a request, blocking if necessary.

        Args:
            timeout: Maximum time to wait in seconds (None = wait forever)

        Returns:
            True if acquired, False if timeout reached
        """
        start_time = time.time()

        while True:
            wait_time = self._check_and_record_distributed()

            if wait_time == 0:
                return True

            # Check timeout
            if timeout is not None:
                elapsed = time.time() - start_time
                remaining = timeout - elapsed

                if remaining <= 0:
                    return False

                if wait_time > remaining:
                    return False

            # Sleep and retry
            time.sleep(
                min(wait_time, 0.1)
            )  # Check frequently for distributed coordination

    def try_acquire(self) -> bool:
        """
        Try to acquire permission without blocking.

        Returns:
            True if acquired, False if rate limit would be exceeded
        """
        return self._check_and_record_distributed() == 0

    def _check_and_record_distributed(self) -> float:
        """
        Check if request is allowed using distributed state.

        Checks both:
        1. Proactive rate limit (based on request count)
        2. Reactive backoff (from 429 responses)

        Note: This has a potential race condition where multiple containers
        could simultaneously read, modify, and write back the list. In practice,
        with the 90% buffer factor and the short time windows, this should be
        acceptable. For stricter guarantees, consider using Modal's transaction
        mechanisms if available.

        Returns:
            0 if request was recorded, otherwise seconds to wait
        """
        now = time.time()

        # Check if we're in a backoff period (from 429 responses)
        backoff_until = self.dict_ref.get(self.backoff_key, 0)
        if backoff_until > now:
            wait_time = backoff_until - now
            # Add jitter (±10% of remaining time, capped at ±30s) to prevent thundering herd
            # when multiple containers exit backoff simultaneously
            jitter_amount = min(wait_time * 0.1, 30.0)
            jitter = random.uniform(-jitter_amount, jitter_amount)
            return max(0, wait_time + jitter)

        cutoff = now - self.time_window

        # Get current requests from shared dict
        requests = self.dict_ref.get(self.name, [])

        # Filter out expired requests
        active_requests = [req_time for req_time in requests if req_time >= cutoff]

        # Check if we can make a request
        if len(active_requests) < self.max_requests:
            # Record this request
            # NOTE: Race condition possible here - multiple containers could
            # acquire simultaneously. The buffer_factor (0.9) provides headroom.
            active_requests.append(now)
            self.dict_ref[self.name] = active_requests
            return 0

        # Calculate wait time until oldest request expires
        if active_requests:
            oldest = min(active_requests)
            wait_time = oldest + self.time_window - now
            return max(0, wait_time)

        # Edge case: max_requests is 0
        return float("inf")

    def report_rate_limit_error(self, retry_after: Optional[float] = None):
        """
        Report that a 429 rate limit error occurred.

        This sets a distributed backoff period that all containers will respect.

        Args:
            retry_after: Optional Retry-After value from the 429 response (in seconds).
                        If None, uses exponential backoff starting at 10 seconds.
        """
        now = time.time()

        if retry_after is not None:
            # Use server-provided retry-after, but cap it
            backoff_duration = min(retry_after, self.max_backoff)
            backoff_until = now + backoff_duration
            print(
                f"⚠️  429 Rate Limit: Backing off for {backoff_duration}s (server-provided)"
            )
        else:
            # Use exponential backoff, starting at 10 seconds
            current_backoff = self.dict_ref.get(self.backoff_key, 0)

            # Check if we're currently in a valid backoff period
            if current_backoff > now:
                # Already in backoff, double it
                remaining = current_backoff - now
                new_backoff = min(remaining * 2, self.max_backoff)  # Cap the backoff
            else:
                # Start new backoff or restart if previous backoff expired
                new_backoff = 10.0

            backoff_until = now + new_backoff
            print(
                f"⚠️  429 Rate Limit: Backing off for {new_backoff:.1f}s (exponential, max {self.max_backoff}s)"
            )

        # Store in shared dict so all containers respect this
        self.dict_ref[self.backoff_key] = backoff_until

    def reset(self) -> None:
        """Clear all tracked requests and backoff state."""
        self.dict_ref[self.name] = []
        if self.backoff_key in self.dict_ref:
            del self.dict_ref[self.backoff_key]

    def clear_expired_backoff(self) -> None:
        """Clear backoff state if it has expired or is unreasonably large."""
        now = time.time()
        current_backoff = self.dict_ref.get(self.backoff_key, 0)

        if current_backoff > 0:
            # Clear if expired
            if current_backoff <= now:
                print(f"Clearing expired backoff (was set to {current_backoff})")
                del self.dict_ref[self.backoff_key]
            # Clear if unreasonably large (more than 2x max_backoff in the future)
            elif (current_backoff - now) > (self.max_backoff * 2):
                remaining = current_backoff - now
                print(
                    f"⚠️  Clearing stale/corrupt backoff: {remaining:.0f}s remaining (max: {self.max_backoff}s)"
                )
                del self.dict_ref[self.backoff_key]

    def get_stats(self) -> dict:
        """Get current rate limiter statistics."""
        now = time.time()
        cutoff = now - self.time_window

        requests = self.dict_ref.get(self.name, [])
        active_requests = sum(1 for req_time in requests if req_time >= cutoff)

        return {
            "active_requests": active_requests,
            "max_requests": self.max_requests,
            "time_window": self.time_window,
            "utilization": active_requests / self.max_requests
            if self.max_requests > 0
            else 0,
            "distributed": True,
        }


def create_langsmith_rate_limiter(
    dict_ref: modal.Dict,
    start_time: Optional["datetime"] = None,
    end_time: Optional["datetime"] = None,
) -> DistributedRateLimiter:
    """
    Create a rate limiter configured for LangSmith API based on time window.

    LangSmith rate limits for list_runs:
    - Short time windows (≤7 days): 10 requests per 10 seconds
    - Large time windows (>7 days): 3 requests per 10 seconds

    Args:
        dict_ref: Modal Dict for distributed coordination
        start_time: Start time of the query window
        end_time: End time of the query window

    Returns:
        DistributedRateLimiter instance
    """
    from datetime import datetime, timezone

    # Determine if this is a short or large time window query
    if start_time is None or end_time is None:
        # Default to short window for recent queries (most common case)
        max_requests = 10
    else:
        # Ensure timezone awareness
        if hasattr(start_time, "tzinfo") and start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if hasattr(end_time, "tzinfo") and end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)

        # Use total_seconds() to handle fractional days correctly
        time_window_seconds = (end_time - start_time).total_seconds()
        time_window_days = time_window_seconds / 86400  # 86400 seconds in a day

        if time_window_days <= 7:
            max_requests = 10
        else:
            max_requests = 3

    return DistributedRateLimiter(
        name="langsmith-list-runs",
        max_requests=max_requests,
        time_window=10.0,  # 10 second window
        dict_ref=dict_ref,
        buffer_factor=0.9,  # Use 90% of limit for safety
        max_backoff=300.0,  # Cap backoff at 5 minutes
    )
