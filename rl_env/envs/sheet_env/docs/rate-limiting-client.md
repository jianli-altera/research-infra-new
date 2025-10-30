# Client SDK Rate Limiting Implementation - SIMPLIFIED

> **Status**: Implementation Ready (CLIENT-FIRST APPROACH)
> **Owner**: Engineer 2 (Client SDK)
> **Estimated Duration**: 2-3 days
> **Priority**: PHASE 1 - Ship this first, validate before adding server-side

---

## 🎯 Strategy: Client-First Approach

**We're starting with client-side rate limiting ONLY.** This is simpler, faster, and lower risk.

### Why Client-First?
1. ✅ **Ships in 3 days** (not 6-8 days)
2. ✅ **Immediate value** - Users get protection right away
3. ✅ **Low risk** - No server deployment needed
4. ✅ **Easy rollback** - Just downgrade SDK version
5. ✅ **Validates need** - Maybe server-side isn't even needed!

### The Plan
- **Week 1**: Ship client SDK with 10 req/s rate limiting
- **Week 2**: Monitor production metrics
- **Decision**: Only add server-side if client-side isn't enough

---

## 📋 Simplified Design (No CTO Over-Engineering)

**What we're building:**
- Token bucket rate limiter
- Default: **10 req/s** (NOT 50 req/s - that's too aggressive)
- Burst capacity: 20
- Simple, battle-tested algorithm

**What we're NOT building:**
- ❌ Admission controller (over-engineered)
- ❌ 50 req/s client rate (will cause server overload)
- ❌ Retry logic (not needed if rate limits are correct)
- ❌ Complex monitoring (add later if needed)

---

## Table of Contents

1. [Overview](#overview)
2. [Why Client-Side Rate Limiting?](#why-client-side-rate-limiting)
3. [Implementation](#implementation)
4. [Configuration](#configuration)
5. [Testing](#testing)
6. [Deployment](#deployment)

---

## Overview

This document describes a **simplified** client-side rate limiting implementation for the Sheet Environment SDK.

**Goals:**
1. **Protect the server** from burst traffic (1K-3K simultaneous requests)
2. **Improve user experience** by queuing locally (better than server errors)
3. **Ship fast** with minimal complexity
4. **Maintain backward compatibility** (existing code works without changes)

**Implementation Details:**
- Algorithm: Token bucket (industry standard)
- Default rate: **10 req/s** (conservative, safe)
- Burst capacity: 20 requests
- Timeline: 2-3 days
- No retry logic (keep it simple)
- No complex admission control

---

## Why Client-Side Rate Limiting?

### Problem Without Client-Side Limiting

```python
# User sends 1000 requests simultaneously
tasks = [SpreadsheetEnv.from_task(f"task_{i}") for i in range(1000)]
results = await asyncio.gather(*tasks)

# Result:
# - Instant burst of 1000 requests hits server
# - Server gets overloaded
# - Many requests fail with 503 errors
# - Poor experience!
```

### Solution With Client-Side Limiting

```python
# Same user code
tasks = [SpreadsheetEnv.from_task(f"task_{i}") for i in range(1000)]
results = await asyncio.gather(*tasks)

# Result:
# - All 1000 requests queue locally
# - Smoothed to 10 req/s automatically
# - Takes ~100 seconds total
# - All requests succeed
# - Much better experience!
```

### Benefits

1. **Server Protection**: Smooth bursts before they hit server
2. **Better UX**: Transparent queuing vs. immediate errors
3. **Low Risk**: Client-side changes don't affect server
4. **Fast Deployment**: Ship SDK update, users upgrade gradually
5. **Validates Need**: See if server-side rate limiting is even necessary

---

## Implementation

### Step 1: Create Rate Limiter Module (Simplified)

**File**: `sheet_env_sdk/clients/rate_limiter.py` (NEW)

```python
"""
Simple token bucket rate limiter for client-side request throttling.
"""

import asyncio
import time
import logging

logger = logging.getLogger(__name__)


class TokenBucketRateLimiter:
    """
    Token bucket rate limiter with async support.

    Tokens refill at a constant rate. Each request consumes tokens.
    If no tokens available, requests wait until tokens refill.

    Attributes:
        rate: Tokens refilled per second (e.g., 10.0 = 10 req/s)
        capacity: Maximum burst size (max tokens stored)

    Example:
        >>> limiter = TokenBucketRateLimiter(rate=10.0, capacity=20)
        >>> await limiter.acquire()  # Consumes 1 token
    """

    def __init__(self, rate: float, capacity: int):
        """
        Initialize token bucket rate limiter.

        Args:
            rate: Token refill rate (tokens per second)
            capacity: Maximum burst capacity (max tokens)

        Raises:
            ValueError: If rate <= 0 or capacity <= 0
        """
        if rate <= 0:
            raise ValueError(f"Rate must be positive, got {rate}")
        if capacity <= 0:
            raise ValueError(f"Capacity must be positive, got {capacity}")

        self.rate = rate
        self.capacity = capacity
        self.tokens = float(capacity)  # Start with full bucket
        self.last_refill = time.monotonic()
        self._lock = asyncio.Lock()

        # Metrics
        self._total_acquires = 0
        self._total_wait_time = 0.0

        logger.info(f"Rate limiter initialized: {rate} req/s, burst {capacity}")

    async def acquire(self, tokens: int = 1):
        """
        Acquire tokens before making a request.

        Blocks until tokens are available.

        Args:
            tokens: Number of tokens to acquire (default: 1)

        Example:
            >>> await limiter.acquire()
            >>> # Request is now allowed
        """
        if tokens <= 0:
            raise ValueError(f"Tokens must be positive, got {tokens}")
        if tokens > self.capacity:
            raise ValueError(f"Cannot acquire {tokens} tokens (capacity: {self.capacity})")

        start_time = time.monotonic()

        async with self._lock:
            # Refill tokens based on elapsed time
            now = time.monotonic()
            elapsed = now - self.last_refill
            refill_amount = elapsed * self.rate

            self.tokens = min(self.capacity, self.tokens + refill_amount)
            self.last_refill = now

            # If not enough tokens, wait
            if self.tokens < tokens:
                wait_time = (tokens - self.tokens) / self.rate
                await asyncio.sleep(wait_time)
                # After waiting, we should have enough tokens
                self.tokens = 0  # Consumed during wait
            else:
                self.tokens -= tokens

            # Update metrics
            total_wait = time.monotonic() - start_time
            self._total_acquires += 1
            self._total_wait_time += total_wait

            if total_wait > 1.0:
                logger.debug(f"Rate limiter: waited {total_wait:.2f}s")

    def get_stats(self) -> dict:
        """
        Get rate limiter statistics.

        Returns:
            Dict with keys:
                - current_tokens: Current token count
                - rate: Token refill rate (req/s)
                - capacity: Maximum burst capacity
                - total_acquires: Total acquire() calls
                - avg_wait_time: Average wait time (seconds)
        """
        avg_wait = (
            self._total_wait_time / self._total_acquires
            if self._total_acquires > 0
            else 0.0
        )

        return {
            "current_tokens": self.tokens,
            "rate": self.rate,
            "capacity": self.capacity,
            "total_acquires": self._total_acquires,
            "avg_wait_time_seconds": avg_wait,
        }
```

---

### Step 2: Update BaseHTTPClient

**File**: `sheet_env_sdk/clients/base.py` (MODIFY)

```python
# ADD import at top
from sheet_env_sdk.clients.rate_limiter import TokenBucketRateLimiter

class BaseHTTPClient:
    """
    Base HTTP client with connection pooling and rate limiting.
    """

    def __init__(
        self,
        base_url: str,
        bearer_token: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_connections: int = DEFAULT_MAX_CONNECTIONS,
        # NEW: Rate limiting parameters
        rate_limit_enabled: bool = True,
        rate_limit_rps: float = 10.0,
        rate_limit_burst: int = 20,
    ):
        """
        Initialize HTTP client.

        Args:
            base_url: Base URL for API
            bearer_token: Bearer token for authentication
            timeout: Request timeout (seconds)
            max_connections: Max connection pool size
            rate_limit_enabled: Enable client-side rate limiting
            rate_limit_rps: Rate limit (requests per second)
            rate_limit_burst: Burst capacity (max tokens)
        """
        self.base_url = base_url.rstrip("/")
        self.bearer_token = bearer_token
        self.timeout = timeout

        # Rate limiting
        self.rate_limit_enabled = rate_limit_enabled
        self.rate_limiter: Optional[TokenBucketRateLimiter] = None

        if rate_limit_enabled:
            self.rate_limiter = TokenBucketRateLimiter(
                rate=rate_limit_rps,
                capacity=rate_limit_burst,
            )
            logger.info(f"Rate limiting enabled: {rate_limit_rps} req/s, burst {rate_limit_burst}")

        # HTTP client setup (existing code)
        headers = {}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        limits = httpx.Limits(
            max_keepalive_connections=max_connections,
            max_connections=max_connections,
        )

        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            headers=headers,
            limits=limits,
            follow_redirects=True,
        )

    async def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> httpx.Response:
        """
        Make HTTP request with rate limiting.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (relative to base_url)
            **kwargs: Additional arguments for httpx.request()

        Returns:
            httpx.Response object
        """
        # Rate limit BEFORE request
        if self.rate_limiter:
            await self.rate_limiter.acquire()

        # Make request
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        logger.debug(f"{method} {url}")

        response = await self.client.request(method, url, **kwargs)
        response.raise_for_status()

        return response

    async def close(self):
        """Close HTTP client and log rate limiter stats."""
        if self.rate_limiter:
            stats = self.rate_limiter.get_stats()
            logger.info(f"Rate limiter stats: {stats}")

        await self.client.aclose()

    def get_rate_limiter_stats(self) -> Optional[dict]:
        """Get rate limiter statistics."""
        if self.rate_limiter:
            return self.rate_limiter.get_stats()
        return None
```

---

### Step 3: Update Configuration

**File**: `sheet_env_sdk/config.py` (MODIFY)

```python
from pydantic import Field
from pydantic_settings import BaseSettings

class Config(BaseSettings):
    """Configuration for Sheet Environment SDK."""

    # ... existing fields ...

    # Client-side rate limiting configuration
    rate_limit_enabled: bool = Field(
        default=True,
        description="Enable client-side rate limiting"
    )

    rate_limit_rps: float = Field(
        default=10.0,
        ge=0.1,
        le=100.0,
        description="Rate limit (requests per second). Default: 10 req/s"
    )

    rate_limit_burst: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Burst capacity (max tokens). Default: 20"
    )

    class Config:
        env_prefix = "SHEET_ENV_"
        env_file = ".env"
```

**File**: `sheet_env_sdk/constants.py` (ADD)

```python
# Rate limiting defaults
DEFAULT_RATE_LIMIT_ENABLED = True
DEFAULT_RATE_LIMIT_RPS = 10.0  # 10 requests per second
DEFAULT_RATE_LIMIT_BURST = 20   # Burst capacity
```

---

### Step 4: Update Client Initialization

**File**: `sheet_env_sdk/clients/session.py` (MODIFY)

```python
class SessionClient(BaseHTTPClient):
    """Client for Session API with rate limiting."""

    def __init__(
        self,
        base_url: str,
        bearer_token: Optional[str] = None,
        timeout: float = DEFAULT_SESSION_TIMEOUT,
        max_connections: int = DEFAULT_MAX_CONNECTIONS,
        # Pass through rate limit config
        rate_limit_enabled: bool = DEFAULT_RATE_LIMIT_ENABLED,
        rate_limit_rps: float = DEFAULT_RATE_LIMIT_RPS,
        rate_limit_burst: int = DEFAULT_RATE_LIMIT_BURST,
    ):
        super().__init__(
            base_url=base_url,
            bearer_token=bearer_token,
            timeout=timeout,
            max_connections=max_connections,
            rate_limit_enabled=rate_limit_enabled,
            rate_limit_rps=rate_limit_rps,
            rate_limit_burst=rate_limit_burst,
        )
```

Apply same pattern to `AgentClient`, `BenchmarkClient`, `VerificationClient`.

---

### Step 5: Update SpreadsheetEnv

**File**: `sheet_env_sdk/v0/core.py` (MODIFY)

```python
class SpreadsheetEnv:
    """High-level API for spreadsheet environment."""

    def __init__(
        self,
        initial_file_path: Optional[str] = None,
        config: Optional[Config] = None,
        spreadsheet_type: str = "spreadjs",
        session_id: Optional[str] = None,
    ):
        """Initialize SpreadsheetEnv with rate limiting."""
        self.config = config or Config()

        # Initialize clients with rate limiting config
        self.session_client = SessionClient(
            base_url=str(self.config.session_url),
            bearer_token=self.config.bearer_token,
            timeout=self.config.session_timeout,
            max_connections=self.config.max_connections,
            rate_limit_enabled=self.config.rate_limit_enabled,
            rate_limit_rps=self.config.rate_limit_rps,
            rate_limit_burst=self.config.rate_limit_burst,
        )

        # ... rest of initialization ...

    def get_rate_limiter_stats(self) -> dict:
        """Get rate limiter statistics for all clients."""
        return {
            "session": self.session_client.get_rate_limiter_stats(),
            "agent": self.agent_client.get_rate_limiter_stats(),
            "benchmark": self.benchmark_client.get_rate_limiter_stats(),
            "verification": self.verification_client.get_rate_limiter_stats(),
        }
```

---

## Configuration

### Environment Variables

```bash
# .env file
SHEET_ENV_RATE_LIMIT_ENABLED=true
SHEET_ENV_RATE_LIMIT_RPS=10.0
SHEET_ENV_RATE_LIMIT_BURST=20
```

### Programmatic Configuration

```python
from sheet_env_sdk import Config, SpreadsheetEnv

# Default rate limiting (recommended)
config = Config()
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)

# Custom limits for power users
config = Config(
    rate_limit_rps=20.0,    # Higher rate
    rate_limit_burst=50,     # Larger burst
)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)

# Disable rate limiting (not recommended)
config = Config(rate_limit_enabled=False)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)
```

---

## Testing

### Unit Tests

**File**: `tests/clients/test_rate_limiter.py` (NEW)

```python
"""Unit tests for TokenBucketRateLimiter."""
import pytest
import asyncio
import time
from sheet_env_sdk.clients.rate_limiter import TokenBucketRateLimiter


@pytest.mark.asyncio
async def test_rate_limiter_basic():
    """Test basic token acquisition."""
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=10)

    # Should acquire immediately (bucket full)
    start = time.time()
    await limiter.acquire()
    duration = time.time() - start

    assert duration < 0.1, "First acquire should be instant"


@pytest.mark.asyncio
async def test_rate_limiter_burst():
    """Test burst capacity."""
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=20)

    # Should handle burst of 20 instantly
    start = time.time()
    tasks = [limiter.acquire() for _ in range(20)]
    await asyncio.gather(*tasks)
    duration = time.time() - start

    assert duration < 1.0, "Burst of 20 should complete quickly"


@pytest.mark.asyncio
async def test_rate_limiter_throttling():
    """Test that rate limiting actually throttles."""
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=10)

    # Acquire 30 tokens (should take ~2 seconds: 30 tokens / 10 tokens/s)
    start = time.time()
    tasks = [limiter.acquire() for _ in range(30)]
    await asyncio.gather(*tasks)
    duration = time.time() - start

    # Should take ~2 seconds (some tolerance for scheduling)
    assert 1.5 < duration < 3.0, f"Expected ~2s, got {duration}s"


@pytest.mark.asyncio
async def test_rate_limiter_stats():
    """Test statistics collection."""
    limiter = TokenBucketRateLimiter(rate=10.0, capacity=10)

    await limiter.acquire()
    await limiter.acquire()

    stats = limiter.get_stats()

    assert stats["total_acquires"] == 2
    assert stats["rate"] == 10.0
    assert stats["capacity"] == 10
```

### Integration Tests

**File**: `tests/integration/test_burst_requests.py` (NEW)

```python
"""Integration tests for burst request handling."""
import pytest
import asyncio
import time
from sheet_env_sdk import SpreadsheetEnv, Config


@pytest.mark.integration
@pytest.mark.asyncio
async def test_100_session_burst():
    """
    Test creating 100 sessions simultaneously.

    Expected behavior:
    - All 100 requests queue locally
    - Smoothed to 10 req/s
    - Takes ~10 seconds total
    - All requests succeed
    """
    config = Config(
        rate_limit_enabled=True,
        rate_limit_rps=10.0,
        rate_limit_burst=20,
    )

    # Create 100 sessions concurrently
    tasks = []
    for i in range(100):
        env = SpreadsheetEnv(
            initial_file_path=f"test_{i}.xlsx",
            config=config,
        )
        tasks.append(env.setup())

    start = time.time()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    duration = time.time() - start

    # Analyze results
    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, Exception)]

    print(f"Duration: {duration:.2f}s")
    print(f"Successes: {len(successes)}")
    print(f"Failures: {len(failures)}")

    assert len(successes) == 100, "All requests should succeed"
    assert 8 < duration < 12, f"Expected ~10s, got {duration}s"
```

### Running Tests

```bash
# Unit tests
pytest tests/clients/test_rate_limiter.py -v

# Integration tests
pytest tests/integration/test_burst_requests.py -v

# All tests with coverage
pytest --cov=sheet_env_sdk --cov-report=html
```

---

## Deployment

### Phase 1: Ship Client SDK (Week 1)

**Day 1-2: Implementation**
- Create `rate_limiter.py`
- Update `base.py`, `config.py`
- Unit tests

**Day 3: Testing & Release**
- Integration tests
- Update CHANGELOG
- Release SDK v2.1.0

```bash
# Release process
git checkout -b feature/client-rate-limiting
# ... implement ...
pytest --cov=sheet_env_sdk
git commit -m "Add client-side rate limiting (10 req/s)"
git push
# Create PR, get review, merge
# Tag release: v2.1.0
```

### Phase 2: Monitor Production (Week 2)

**Metrics to watch:**
- Server 503 error rate (should drop to <1%)
- Average requests per second per IP (should be ~10 req/s)
- Server CPU/memory usage (should stabilize)
- User complaints (should decrease)

**Tools:**
```bash
# Monitor server logs
kubectl logs -f session-api | grep "503"

# Check request rate
# (Add basic logging in production)
```

### Phase 3: Decision Point (End of Week 2)

**If 503 errors < 1%:**
- ✅ **Client-side solved it! Stop here.**
- No need for server-side rate limiting
- Close the ticket

**If 503 errors still high:**
- Continue to Phase 4 (server-side rate limiting)
- But now you have data to inform the design

---

## Timeline

| Day | Task | Owner | Output |
|-----|------|-------|--------|
| **1** | Implement rate_limiter.py + unit tests | Engineer 2 | Passing tests |
| **2** | Update base.py, config.py, clients | Engineer 2 | Integration complete |
| **3** | Integration tests + documentation | Engineer 2 | SDK v2.1.0 released |
| **4-10** | Monitor production | Both | Metrics dashboard |
| **11** | Decision: Need server-side? | CTO | Go/No-go decision |

**Total: 3 days to ship, 1 week to validate**

---

## Success Criteria

**Week 1 (Implementation):**
- [ ] All unit tests pass (>90% coverage)
- [ ] Integration test: 100 sessions in 8-12 seconds
- [ ] SDK released and published
- [ ] Documentation updated

**Week 2 (Validation):**
- [ ] 503 error rate < 1% (target)
- [ ] No user complaints about rate limiting
- [ ] Average request rate ~10 req/s per IP
- [ ] Server metrics stable

---

## User Documentation

Add this section to the user guide:

```markdown
## Rate Limiting

The SDK includes client-side rate limiting to protect servers and improve reliability.

### Default Behavior

By default, requests are limited to **10 requests/second** with burst capacity of 20.

```python
from sheet_env_sdk import SpreadsheetEnv

# Create 1000 sessions (queues locally, smooths to 10 req/s)
tasks = [SpreadsheetEnv.from_task(f"task_{i}") for i in range(1000)]
results = await asyncio.gather(*tasks)
# Takes ~100 seconds, but all succeed!
```

### Custom Configuration

```python
from sheet_env_sdk import Config, SpreadsheetEnv

# Faster rate for power users
config = Config(rate_limit_rps=20.0, rate_limit_burst=50)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)
```

### Disable Rate Limiting

```python
config = Config(rate_limit_enabled=False)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)
```

**Note:** This is a client-side implementation. It runs in your code and queues requests locally.
```

---

## Migration Guide

**Good news:** Your existing code works without changes!

```python
# This code continues to work exactly as before
env = SpreadsheetEnv(initial_file_path="data.xlsx")
await env.setup()
```

**What changed:**
- Requests may take slightly longer during bursts
- No more 503 errors
- Better reliability

**To opt-out:**
```python
config = Config(rate_limit_enabled=False)
env = SpreadsheetEnv(config=config, ...)
```

---

## Next Steps

1. **Implement** (Days 1-3): Follow this guide, keep it simple
2. **Ship** (Day 3): Release SDK v2.1.0
3. **Monitor** (Days 4-10): Watch production metrics
4. **Decide** (Day 11): Do we need server-side rate limiting?

**Remember:** Start simple, validate with real data, add complexity only if needed.

---

## Questions?

Contact engineering team lead or post in #engineering-support.

**Key principle:** Ship fast, validate, iterate. Don't over-engineer!
