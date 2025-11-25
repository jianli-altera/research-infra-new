"""
Unit tests for distributed rate limiter.

Tests cover:
- Basic rate limiting behavior
- Backoff coordination
- Retry-After header parsing
- Distributed state management
- Edge cases and error handling
"""

import time
from unittest.mock import MagicMock, patch

import pytest

from fundamental_ocean.utils.distributed_rate_limiter import (
    DistributedRateLimiter,
    create_langsmith_rate_limiter,
)


class MockDict(dict):
    """Mock Modal Dict that behaves like a regular dict for testing."""

    pass


@pytest.fixture
def mock_dict():
    """Create a mock Modal Dict for testing."""
    return MockDict()


@pytest.fixture
def rate_limiter(mock_dict):
    """Create a rate limiter with mock dict for testing."""
    return DistributedRateLimiter(
        name="test-limiter",
        max_requests=5,
        time_window=10.0,
        dict_ref=mock_dict,
        buffer_factor=1.0,  # No buffer for precise testing
    )


class TestBasicRateLimiting:
    """Test basic rate limiting behavior."""

    def test_allows_requests_under_limit(self, rate_limiter):
        """Should allow requests when under the rate limit."""
        # Make 5 requests (at the limit)
        for i in range(5):
            success = rate_limiter.try_acquire()
            assert success, f"Request {i + 1} should succeed immediately"

    def test_blocks_requests_over_limit(self, rate_limiter):
        """Should block requests when over the rate limit."""
        # Make 5 requests to fill the limit
        for _ in range(5):
            rate_limiter.try_acquire()

        # 6th request should be blocked
        success = rate_limiter.try_acquire()
        assert not success, "Should be blocked when over limit"

    def test_sliding_window_cleanup(self, rate_limiter):
        """Should clean up old timestamps and allow new requests."""
        # Fill the limit
        for _ in range(5):
            rate_limiter.try_acquire()

        # 6th request should be blocked
        success = rate_limiter.try_acquire()
        assert not success, "Should be blocked immediately"

        # Wait for the window to pass (10 seconds + buffer)
        time.sleep(10.2)

        # Should now be able to make a request
        success = rate_limiter.try_acquire()
        assert success, "Should succeed after window expires"

    def test_buffer_factor_reduces_limit(self, mock_dict):
        """Should reduce effective limit based on buffer_factor."""
        # Create limiter with 90% buffer
        limiter = DistributedRateLimiter(
            name="buffered",
            max_requests=10,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=0.9,
        )

        # Should only allow 9 requests (90% of 10)
        for i in range(9):
            success = limiter.try_acquire()
            assert success, f"Request {i + 1} should succeed"

        # 10th request should be blocked
        success = limiter.try_acquire()
        assert not success, "10th request should be blocked with 90% buffer"


class TestReactiveBackoff:
    """Test reactive backoff on rate limit errors."""

    def test_sets_backoff_on_rate_limit_error(self, rate_limiter, mock_dict):
        """Should set backoff in dict when reporting rate limit error."""
        rate_limiter.report_rate_limit_error()

        # Should have set backoff
        backoff_key = "test-limiter_backoff"
        assert backoff_key in mock_dict, "Should store backoff in dict"
        assert mock_dict[backoff_key] > time.time(), "Backoff should be in future"

    def test_exponential_backoff_doubling(self, rate_limiter, mock_dict):
        """Should double backoff time on consecutive rate limits."""
        backoff_key = "test-limiter_backoff"

        # First rate limit: 10s
        rate_limiter.report_rate_limit_error()
        first_backoff = mock_dict[backoff_key] - time.time()
        assert 9.5 < first_backoff < 10.5, "First backoff should be ~10s"

        # Second rate limit (before first expires): should double
        rate_limiter.report_rate_limit_error()
        second_backoff = mock_dict[backoff_key] - time.time()
        assert 19 < second_backoff < 21, "Second backoff should be ~20s (doubled)"

        # Third rate limit: should double again
        rate_limiter.report_rate_limit_error()
        third_backoff = mock_dict[backoff_key] - time.time()
        assert 38 < third_backoff < 42, "Third backoff should be ~40s (doubled)"

    def test_respects_retry_after_header(self, rate_limiter, mock_dict):
        """Should use Retry-After duration when provided."""
        backoff_key = "test-limiter_backoff"

        # Report rate limit with server-provided retry-after
        rate_limiter.report_rate_limit_error(retry_after=30.0)

        backoff_until = mock_dict[backoff_key] - time.time()
        assert 29 < backoff_until < 31, "Should use server-provided retry-after"

    def test_blocks_requests_during_backoff(self, rate_limiter, mock_dict):
        """Should block all requests during backoff period."""
        backoff_key = "test-limiter_backoff"

        # Set backoff for 5 seconds in the future
        mock_dict[backoff_key] = time.time() + 5.0

        # Should be blocked even if we have available slots
        success = rate_limiter.try_acquire()
        assert not success, "Should be blocked during backoff"

    def test_backoff_resets_after_expiry(self, rate_limiter, mock_dict):
        """Should allow requests after backoff expires."""
        backoff_key = "test-limiter_backoff"

        # Set backoff in the past
        mock_dict[backoff_key] = time.time() - 1.0

        # Should be able to make requests (backoff expired)
        success = rate_limiter.try_acquire()
        assert success, "Should succeed after backoff expires"

    def test_backoff_caps_at_maximum(self, mock_dict):
        """Should cap exponential backoff at max_backoff value."""
        limiter = DistributedRateLimiter(
            "capped",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
            max_backoff=60.0,  # 1 minute max
        )
        backoff_key = "capped_backoff"

        # Simulate multiple consecutive 429s to trigger exponential growth
        # 10s -> 20s -> 40s -> 80s (should cap at 60s)
        limiter.report_rate_limit_error()  # 10s
        limiter.report_rate_limit_error()  # 20s
        limiter.report_rate_limit_error()  # 40s
        limiter.report_rate_limit_error()  # Should be capped at 60s, not 80s

        backoff_duration = mock_dict[backoff_key] - time.time()
        assert 59 < backoff_duration <= 61, (
            f"Backoff should be capped at 60s, got {backoff_duration}s"
        )

        # Continue reporting errors - should stay at cap
        limiter.report_rate_limit_error()
        backoff_duration = mock_dict[backoff_key] - time.time()
        assert 59 < backoff_duration <= 61, "Backoff should remain at cap"

    def test_server_retry_after_caps_at_maximum(self, mock_dict):
        """Should cap server-provided Retry-After at max_backoff."""
        limiter = DistributedRateLimiter(
            "capped",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
            max_backoff=60.0,
        )
        backoff_key = "capped_backoff"

        # Server says wait 1000 seconds, but we cap at 60
        limiter.report_rate_limit_error(retry_after=1000.0)

        backoff_duration = mock_dict[backoff_key] - time.time()
        assert 59 < backoff_duration <= 61, (
            "Server retry-after should be capped at max_backoff"
        )


class TestDistributedCoordination:
    """Test distributed coordination across multiple containers."""

    def test_shared_state_across_instances(self, mock_dict):
        """Should coordinate rate limiting across multiple instances."""
        limiter1 = DistributedRateLimiter(
            "shared",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )
        limiter2 = DistributedRateLimiter(
            "shared",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )

        # First limiter makes 3 requests
        for _ in range(3):
            limiter1.try_acquire()

        # Second limiter should only be able to make 2 more
        for i in range(2):
            success = limiter2.try_acquire()
            assert success, f"Request {i + 1} should succeed"

        # 6th request should be blocked
        success = limiter2.try_acquire()
        assert not success, "Should be blocked after limit reached"

    def test_backoff_shared_across_instances(self, mock_dict):
        """Should share backoff state across instances."""
        limiter1 = DistributedRateLimiter(
            "shared",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )
        limiter2 = DistributedRateLimiter(
            "shared",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )

        # First limiter reports rate limit
        limiter1.report_rate_limit_error()

        # Second limiter should also be blocked by backoff
        success = limiter2.try_acquire()
        assert not success, "Second instance should see backoff"


class TestLangSmithRateLimiterFactory:
    """Test LangSmith-specific rate limiter creation."""

    def test_creates_short_window_limiter(self, mock_dict):
        """Should create limiter with 10 req/10s for ≤7 day windows."""
        from datetime import datetime, timezone

        start_time = datetime(2025, 1, 1, tzinfo=timezone.utc)
        end_time = datetime(2025, 1, 2, tzinfo=timezone.utc)  # 1 day

        limiter = create_langsmith_rate_limiter(
            dict_ref=mock_dict, start_time=start_time, end_time=end_time
        )

        # With 90% buffer: 10 * 0.9 = 9
        assert limiter.max_requests == 9, "Should use 10 req/10s limit"
        assert limiter.time_window == 10.0, "Should use 10s window"

    def test_creates_long_window_limiter(self, mock_dict):
        """Should create limiter with 3 req/10s for >7 day windows."""
        from datetime import datetime, timezone

        start_time = datetime(2025, 1, 1, tzinfo=timezone.utc)
        end_time = datetime(2025, 1, 15, tzinfo=timezone.utc)  # 14 days

        limiter = create_langsmith_rate_limiter(
            dict_ref=mock_dict, start_time=start_time, end_time=end_time
        )

        # With 90% buffer: 3 * 0.9 = 2 (rounded down)
        assert limiter.max_requests == 2, "Should use 3 req/10s limit"
        assert limiter.time_window == 10.0, "Should use 10s window"

    def test_defaults_to_short_window_without_times(self, mock_dict):
        """Should default to short window limit when times not specified."""
        limiter = create_langsmith_rate_limiter(dict_ref=mock_dict)

        # With 90% buffer: 10 * 0.9 = 9
        assert limiter.max_requests == 9, "Should default to 10 req/10s (short window)"
        assert limiter.time_window == 10.0, "Should use 10s window"


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_handles_empty_dict(self, mock_dict):
        """Should handle empty dict (first request)."""
        limiter = DistributedRateLimiter(
            "test",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )

        success = limiter.try_acquire()
        assert success, "First request should succeed"

    def test_handles_missing_backoff_key(self, rate_limiter, mock_dict):
        """Should handle missing backoff key gracefully."""
        # Don't set backoff key
        success = rate_limiter.try_acquire()
        assert success, "Should succeed when no backoff set"

    def test_calculates_wait_time_correctly(self, rate_limiter):
        """Should block requests correctly when limit is reached."""
        # Fill the limit
        for i in range(5):
            rate_limiter.try_acquire()

        # 6th request should be blocked
        success = rate_limiter.try_acquire()
        assert not success, "Should be blocked when limit reached"

    def test_min_one_request_enforced(self, mock_dict):
        """Should enforce minimum of 1 request even when max_requests is 0."""
        limiter = DistributedRateLimiter(
            "min",
            max_requests=0,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )

        # Should allow at least 1 request (minimum enforced)
        success = limiter.try_acquire()
        assert success, "Should allow at least 1 request (minimum enforced)"

        # Second request should be blocked
        success = limiter.try_acquire()
        assert not success, "Should block second request when limit is 1"

    def test_clear_expired_backoff(self, mock_dict):
        """Should clear expired backoff state."""
        limiter = DistributedRateLimiter(
            "test",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )
        backoff_key = "test_backoff"

        # Set expired backoff
        mock_dict[backoff_key] = time.time() - 1.0

        # Clear it
        limiter.clear_expired_backoff()

        # Should be gone
        assert backoff_key not in mock_dict, "Expired backoff should be cleared"

    def test_clear_expired_backoff_preserves_active(self, mock_dict):
        """Should preserve active (non-expired) backoff state."""
        limiter = DistributedRateLimiter(
            "test",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
        )
        backoff_key = "test_backoff"

        # Set active backoff (in the future)
        future_time = time.time() + 100.0
        mock_dict[backoff_key] = future_time

        # Try to clear it
        limiter.clear_expired_backoff()

        # Should still be there
        assert backoff_key in mock_dict, "Active backoff should be preserved"
        assert mock_dict[backoff_key] == future_time, (
            "Active backoff value should be unchanged"
        )

    def test_clear_huge_stale_backoff(self, mock_dict):
        """Should clear extremely large stale backoff values (e.g., 20 million seconds)."""
        limiter = DistributedRateLimiter(
            "test",
            max_requests=5,
            time_window=10.0,
            dict_ref=mock_dict,
            buffer_factor=1.0,
            max_backoff=300.0,
        )
        backoff_key = "test_backoff"

        # Set a huge backoff like 20 million seconds in the future
        huge_backoff = time.time() + 20000000
        mock_dict[backoff_key] = huge_backoff

        # Clear it
        limiter.clear_expired_backoff()

        # Should be cleared because it's way larger than 2x max_backoff (600s)
        assert backoff_key not in mock_dict, "Huge stale backoff should be cleared"
