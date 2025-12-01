# Server-Side Rate Limiting Implementation (Phase 2 - OPTIONAL)

> **Status**: ⏸️ ON HOLD - Implement ONLY if client-side isn't enough
> **Priority**: Phase 2 (Week 2+, conditional)
> **Owner**: Engineer 1 (Server)
> **Estimated Duration**: 1-2 days
> **Prerequisites**: Client SDK deployed, 1 week monitoring complete
> **Decision Criteria**: Implement only if 503 error rate > 1% after client-side deployment
>
> ⚠️ **DO NOT IMPLEMENT THIS YET**
>
> **Strategy**: Client-first approach
> 1. Week 1: Ship client SDK with rate limiting
> 2. Week 2: Monitor production metrics
> 3. Decision: Only implement server-side if client-side isn't sufficient
>
> **Related**:
> - [Client SDK Implementation](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md) - **IMPLEMENT THIS FIRST**
> - [Main Overview](./RATE_LIMITING_README.md)
> - [CTO Decision](./CTO_FINAL_DECISION.md)

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Architecture Overview](#architecture-overview)
3. [Server-Side Implementation (This Doc)](#server-side-implementation)
4. [Client-Side Implementation](#client-side-implementation)
5. [Testing Strategy](#testing-strategy)
6. [Deployment Plan](#deployment-plan)
7. [Monitoring & Alerts](#monitoring--alerts)

---

## Problem Statement

### Current State
- Users send **burst requests** (1K-3K simultaneous session creation requests)
- Autoscaling provisions Modal VMs at **~5 requests/second** (infrastructure limit)
- Architecture: **1 session = 1 Modal VM** (3 CPU, 2GB RAM, slow cold start)
- Result: **503 Service Unavailable** or **timeout errors** for 95% of burst requests

### Why It Happens
1. **No rate limiting** on Session API (`session_api.py`)
2. **No request queue** or admission control
3. **Cold start bottleneck**: Each VM takes ~10-30s to provision
4. **Burst math**: 1000 requests ÷ 5 req/s = **200 seconds minimum** to handle

### Business Impact
- Poor user experience (silent failures, timeouts)
- Wasted compute (failed VM provisioning attempts)
- Support burden (debugging timeout issues)

---

## Architecture Overview

### Multi-Layer Defense Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                       Client Application                         │
│  (User sends 3K requests via sheet_env_sdk)                     │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                            │ Layer 1: Client-Side Token Bucket
                            │ (10 req/s default, queues 1000)
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Session API (FastAPI)                          │
│                   session_api.py                                 │
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  Layer 2: Server-Side Rate Limiter (SlowAPI)          │    │
│  │  - Per-IP limits (60/min for POST /sessions)          │    │
│  │  - Redis backend (multi-container scaling)            │    │
│  │  - Returns 429 with Retry-After header                │    │
│  └────────────────────────────────────────────────────────┘    │
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  Layer 3: Admission Controller (Optional)             │    │
│  │  - Max 50 concurrent session creations                │    │
│  │  - Queues excess, returns 503 if full                 │    │
│  │  - Matches autoscaling capacity                       │    │
│  └────────────────────────────────────────────────────────┘    │
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  Layer 4: Observability (Prometheus)                  │    │
│  │  - Track queue size, rejections, latency              │    │
│  │  - Expose /metrics endpoint                           │    │
│  └────────────────────────────────────────────────────────┘    │
└───────────────────────────┬─────────────────────────────────────┘
                            │
                            │ Controlled rate (~5 req/s sustained)
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│             Modal Infrastructure (Autoscaling)                   │
│  - Provisions VMs at ~5 req/s                                   │
│  - Each session gets 1 VM (3 CPU, 2GB RAM)                      │
└─────────────────────────────────────────────────────────────────┘
```

---

## Server-Side Implementation

### Phase 1: SlowAPI Rate Limiting (Priority 1)

**Estimated Time**: 1-2 days
**Complexity**: Low
**Dependencies**: `slowapi`, `redis` (optional for Phase 1)

#### Step 1.1: Install Dependencies

```bash
cd webenv
uv add slowapi redis
```

**Add to `pyproject.toml`:**
```toml
[project]
dependencies = [
    # ... existing deps ...
    "slowapi>=0.1.9",
    "redis>=5.0.0",
]
```

#### Step 1.2: Create Rate Limiter Middleware

**File**: `shortcut_webenv/webenv/server/middleware/__init__.py` (NEW)
```python
"""
Middleware for rate limiting and request control.
"""
```

**File**: `shortcut_webenv/webenv/server/middleware/rate_limiter.py` (NEW)

```python
"""
Rate limiting middleware using SlowAPI.

This module provides FastAPI middleware for rate limiting requests
to prevent server overload during burst traffic.

Usage:
    from server.middleware.rate_limiter import limiter, rate_limit_error_handler

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_error_handler)
"""

from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from fastapi.responses import JSONResponse
import logging
import os

logger = logging.getLogger(__name__)

# Storage backend
# Phase 1: Use in-memory (single container)
# Phase 2: Switch to Redis for multi-container scaling
STORAGE_URI = os.getenv("RATE_LIMIT_STORAGE_URI", "memory://")

# Initialize limiter
limiter = Limiter(
    key_func=get_remote_address,  # Rate limit per IP address
    default_limits=["1000/hour"],  # Global fallback limit
    storage_uri=STORAGE_URI,
    headers_enabled=True,  # Add X-RateLimit-* headers to responses
)

# Custom error handler for rate limit exceeded
async def rate_limit_error_handler(request: Request, exc: RateLimitExceeded):
    """
    Returns 429 Too Many Requests with Retry-After header.

    The Retry-After header tells clients when to retry (in seconds).
    """
    retry_after = exc.headers.get("Retry-After", "60")

    logger.warning(
        f"Rate limit exceeded for {get_remote_address(request)} "
        f"on {request.url.path} - retry after {retry_after}s"
    )

    return JSONResponse(
        status_code=429,
        content={
            "error": "rate_limit_exceeded",
            "message": f"Rate limit exceeded. Retry after {retry_after} seconds.",
            "retry_after_seconds": int(retry_after),
            "detail": exc.detail,
        },
        headers={"Retry-After": retry_after},
    )
```

#### Step 1.3: Update Session API

**File**: `shortcut_webenv/webenv/server/session_api.py` (MODIFY)

```python
# ADD at top of file (after existing imports)
from slowapi.errors import RateLimitExceeded
from server.middleware.rate_limiter import limiter, rate_limit_error_handler

# MODIFY app initialization
app = FastAPI(title="Session Management API")

# ADD rate limiter to app state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_error_handler)

# MODIFY existing endpoints - add rate limits and Request parameter

@app.post("/sessions")
@limiter.limit("60/minute")  # Max 1 request/second per IP (burst allowed)
async def create_session(
    request: Request,  # REQUIRED for SlowAPI
    session_request: SessionCreateRequest,
):
    """
    Create a new spreadsheet session with browser.

    Rate limit: 60 requests per minute per IP address.
    This matches our autoscaling capacity (~1 req/s sustained).
    """
    logger.info(
        f"Creating session for client_id={session_request.client_id} "
        f"from IP={request.client.host}"
    )

    # Existing implementation...
    session_id = str(uuid.uuid4())
    # ... rest of existing code ...


@app.post("/vms")
@limiter.limit("120/minute")  # VMs are lighter (no browser), allow 2x
async def create_vm(
    request: Request,  # REQUIRED for SlowAPI
    vm_request: VMCreateRequest,
):
    """
    Create a VM without browser (lighter operation).

    Rate limit: 120 requests per minute per IP address.
    VMs are faster to provision than full browser sessions.
    """
    logger.info(f"Creating VM from IP={request.client.host}")

    # Existing implementation...


@app.get("/sessions/{session_id}")
@limiter.limit("300/minute")  # Read operations can be more frequent
async def get_session(
    request: Request,  # REQUIRED for SlowAPI
    session_id: str,
):
    """
    Get session details (read-only, less expensive).

    Rate limit: 300 requests per minute per IP address.
    """
    # Existing implementation...


@app.delete("/sessions/{session_id}")
@limiter.limit("120/minute")  # Deletions are quick
async def delete_session(
    request: Request,  # REQUIRED for SlowAPI
    session_id: str,
):
    """
    Delete session and terminate VM.

    Rate limit: 120 requests per minute per IP address.
    """
    # Existing implementation...


@app.get("/health")
@limiter.exempt  # Health checks should never be rate limited
async def health_check():
    """Health check endpoint (no rate limit)."""
    return {"status": "healthy"}
```

#### Step 1.4: Add Configuration

**File**: `shortcut_webenv/webenv/server/config.py` (NEW or modify existing)

```python
"""
Configuration for Session API.
"""
import os
from pydantic import Field
from pydantic_settings import BaseSettings


class SessionAPIConfig(BaseSettings):
    """Session API configuration."""

    # Rate limiting
    rate_limit_storage_uri: str = Field(
        default="memory://",
        description="Storage backend for rate limiter (memory:// or redis://host:port)"
    )
    rate_limit_enabled: bool = Field(
        default=True,
        description="Enable rate limiting middleware"
    )

    # Rate limit values (requests per minute)
    rate_limit_sessions: str = Field(
        default="60/minute",
        description="Rate limit for POST /sessions (session creation)"
    )
    rate_limit_vms: str = Field(
        default="120/minute",
        description="Rate limit for POST /vms (VM creation)"
    )
    rate_limit_reads: str = Field(
        default="300/minute",
        description="Rate limit for read operations (GET endpoints)"
    )

    class Config:
        env_prefix = "SESSION_API_"
        env_file = ".env"


# Global config instance
config = SessionAPIConfig()
```

#### Step 1.5: Testing

**File**: `shortcut_webenv/tests/test_rate_limiting.py` (NEW)

```python
"""
Tests for rate limiting middleware.
"""
import pytest
import asyncio
from httpx import AsyncClient
from server.session_api import app


@pytest.mark.asyncio
async def test_rate_limit_sessions_endpoint():
    """Test that POST /sessions is rate limited to 60/min."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Send 65 requests rapidly (should hit limit at 61)
        tasks = []
        for i in range(65):
            task = client.post(
                "/sessions",
                json={
                    "client_id": f"test-{i}",
                    "spreadsheet_type": "spreadjs",
                    "timeout": 3600,
                }
            )
            tasks.append(task)

        responses = await asyncio.gather(*tasks, return_exceptions=True)

        # Count status codes
        status_codes = [r.status_code for r in responses if hasattr(r, "status_code")]
        success_count = status_codes.count(200) + status_codes.count(201)
        rate_limited_count = status_codes.count(429)

        # Should have some successes and some 429s
        assert success_count <= 60, f"Expected ≤60 successes, got {success_count}"
        assert rate_limited_count >= 5, f"Expected ≥5 rate limits, got {rate_limited_count}"

        # Check that 429 responses have Retry-After header
        rate_limited_responses = [r for r in responses if hasattr(r, "status_code") and r.status_code == 429]
        for response in rate_limited_responses:
            assert "Retry-After" in response.headers
            assert "retry_after_seconds" in response.json()


@pytest.mark.asyncio
async def test_rate_limit_different_ips():
    """Test that rate limits are per-IP (different IPs don't share limits)."""
    # This would require mocking request.client.host
    # Implementation left as exercise (requires FastAPI test client setup)
    pass


@pytest.mark.asyncio
async def test_health_endpoint_not_rate_limited():
    """Test that /health endpoint is exempt from rate limiting."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Send 1000 health checks (should never hit limit)
        tasks = [client.get("/health") for _ in range(1000)]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        # All should succeed
        status_codes = [r.status_code for r in responses if hasattr(r, "status_code")]
        assert all(code == 200 for code in status_codes)
```

---

### Phase 2: Redis Backend (Priority 2)

**Estimated Time**: 1 day
**Complexity**: Medium
**When**: After Phase 1 working, before production deployment

#### Step 2.1: Setup Redis

**Option A: Local Development (Docker)**
```bash
docker run -d --name redis-rate-limiter \
  -p 6379:6379 \
  redis:7-alpine
```

**Option B: Modal.com Secret**
```bash
# Create Modal secret for Redis connection
modal secret create redis-rate-limiter \
  REDIS_URL=redis://your-redis-host:6379
```

#### Step 2.2: Update Configuration

**File**: `shortcut_webenv/webenv/server/middleware/rate_limiter.py` (MODIFY)

```python
import os

# Phase 2: Redis backend for production
STORAGE_URI = os.getenv(
    "RATE_LIMIT_STORAGE_URI",
    os.getenv("REDIS_URL", "memory://")  # Fallback chain
)

# Add connection retry logic
if STORAGE_URI.startswith("redis://"):
    logger.info(f"Using Redis backend for rate limiting: {STORAGE_URI}")
    # Test connection
    try:
        import redis
        r = redis.from_url(STORAGE_URI)
        r.ping()
        logger.info("Redis connection successful")
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        logger.warning("Falling back to in-memory rate limiting")
        STORAGE_URI = "memory://"
```

#### Step 2.3: Update Modal Deployment

**File**: `shortcut_webenv/webenv/cli/modal_session_deployment.py` (MODIFY)

```python
import modal

# ADD to session_api function decorator
@app.function(
    # ... existing config ...
    secrets=[
        modal.Secret.from_name("vercel-secrets", environment_name="main"),
        # ADD redis secret when needed
    ],
)
def session_api():
    # ... existing code ...
```

---

### Phase 3: Admission Controller (Priority 3 - Optional)

**Estimated Time**: 2 days
**Complexity**: High
**When**: Only if Phase 1-2 insufficient

#### Implementation

**File**: `shortcut_webenv/webenv/server/middleware/admission_controller.py` (NEW)

```python
"""
Admission controller for request queue management.

This prevents server overload by limiting concurrent expensive operations
(e.g., session creation) and queuing excess requests.
"""

import asyncio
import logging
from typing import Optional
from fastapi import HTTPException

logger = logging.getLogger(__name__)


class AdmissionController:
    """
    Queue-based admission controller for expensive operations.

    Limits concurrent operations and queues excess requests up to a maximum.
    Returns 503 Service Unavailable if queue is full.
    """

    def __init__(
        self,
        max_concurrent: int = 50,  # Match autoscaling capacity
        max_queue_size: int = 1000,  # Max queued requests
        operation_name: str = "operation",
    ):
        self.max_concurrent = max_concurrent
        self.max_queue_size = max_queue_size
        self.operation_name = operation_name

        # Semaphore limits concurrent operations
        self._semaphore = asyncio.Semaphore(max_concurrent)

        # Track current queue size
        self._queue_size = 0
        self._queue_lock = asyncio.Lock()

        logger.info(
            f"Admission controller initialized: "
            f"max_concurrent={max_concurrent}, max_queue={max_queue_size}"
        )

    async def admit(self, timeout: float = 300.0, client_info: str = "unknown"):
        """
        Admit request for processing.

        Blocks until capacity available. Raises HTTPException if:
        - Queue is full (503)
        - Timeout exceeded (503)

        Args:
            timeout: Maximum time to wait for admission (seconds)
            client_info: Client identifier for logging

        Raises:
            HTTPException: 503 if queue full or timeout
        """
        # Check if queue is full
        async with self._queue_lock:
            if self._queue_size >= self.max_queue_size:
                logger.warning(
                    f"Admission denied for {client_info}: queue full "
                    f"({self._queue_size}/{self.max_queue_size})"
                )
                raise HTTPException(
                    status_code=503,
                    detail=f"Server overloaded. Queue full ({self.max_queue_size} requests).",
                    headers={"Retry-After": "60"}
                )

            self._queue_size += 1
            current_queue_size = self._queue_size

        logger.debug(
            f"Request queued for {client_info}: "
            f"queue_size={current_queue_size}/{self.max_queue_size}"
        )

        # Wait for capacity
        try:
            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=timeout
            )

            async with self._queue_lock:
                self._queue_size -= 1

            logger.debug(f"Request admitted for {client_info}")

        except asyncio.TimeoutError:
            async with self._queue_lock:
                self._queue_size -= 1

            logger.warning(
                f"Admission timeout for {client_info} after {timeout}s"
            )
            raise HTTPException(
                status_code=503,
                detail=f"Server overloaded. Queue timeout after {timeout}s.",
                headers={"Retry-After": "60"}
            )

    def release(self):
        """Release capacity after operation completes."""
        self._semaphore.release()

    def get_queue_size(self) -> int:
        """Get current queue size."""
        return self._queue_size


# Global admission controllers
session_admission_controller = AdmissionController(
    max_concurrent=50,
    max_queue_size=1000,
    operation_name="session_creation"
)
```

**Usage in `session_api.py`:**

```python
from server.middleware.admission_controller import session_admission_controller

@app.post("/sessions")
@limiter.limit("60/minute")
async def create_session(
    request: Request,
    session_request: SessionCreateRequest,
):
    """Create session with admission control."""

    # Admission control (queues if at capacity)
    await session_admission_controller.admit(
        timeout=300.0,
        client_info=f"{request.client.host}:{session_request.client_id}"
    )

    try:
        # Create session (existing logic)
        session_id = str(uuid.uuid4())
        # ... rest of implementation ...
        return {"session_id": session_id, ...}

    finally:
        # Always release capacity
        session_admission_controller.release()
```

---

### Phase 4: Observability (Priority 2)

**Estimated Time**: 1-2 days
**Complexity**: Medium
**When**: Parallel with Phase 2

#### Step 4.1: Install Prometheus Client

```bash
uv add prometheus-client
```

#### Step 4.2: Create Metrics Module

**File**: `shortcut_webenv/webenv/server/middleware/metrics.py` (NEW)

```python
"""
Prometheus metrics for Session API.
"""

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Request, Response
from fastapi.responses import Response as FastAPIResponse
import time
import logging

logger = logging.getLogger(__name__)

# Metrics
http_requests_total = Counter(
    "session_api_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"]
)

http_request_duration_seconds = Histogram(
    "session_api_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"]
)

rate_limit_rejections_total = Counter(
    "session_api_rate_limit_rejections_total",
    "Total rate limit rejections (429 responses)",
    ["endpoint"]
)

admission_queue_size = Gauge(
    "session_api_admission_queue_size",
    "Current admission controller queue size",
    ["operation"]
)

admission_rejections_total = Counter(
    "session_api_admission_rejections_total",
    "Total admission controller rejections (503 responses)",
    ["operation"]
)

session_creation_duration_seconds = Histogram(
    "session_api_session_creation_duration_seconds",
    "Time to create a session (including VM provisioning)",
    buckets=[1, 5, 10, 30, 60, 120, 300]  # 1s to 5min
)

active_sessions = Gauge(
    "session_api_active_sessions_total",
    "Number of currently active sessions"
)


# Middleware
async def metrics_middleware(request: Request, call_next):
    """Record metrics for each request."""
    start_time = time.time()

    # Process request
    response = await call_next(request)

    # Record metrics
    duration = time.time() - start_time

    http_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status_code=response.status_code
    ).inc()

    http_request_duration_seconds.labels(
        method=request.method,
        endpoint=request.url.path
    ).observe(duration)

    # Track rate limit rejections
    if response.status_code == 429:
        rate_limit_rejections_total.labels(
            endpoint=request.url.path
        ).inc()

    # Track admission rejections
    if response.status_code == 503:
        admission_rejections_total.labels(
            operation="session_creation"  # Could parse from request
        ).inc()

    return response


def metrics_endpoint():
    """Expose Prometheus metrics."""
    return FastAPIResponse(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )
```

#### Step 4.3: Update Session API

**File**: `shortcut_webenv/webenv/server/session_api.py` (MODIFY)

```python
from server.middleware.metrics import (
    metrics_middleware,
    metrics_endpoint,
    session_creation_duration_seconds,
    active_sessions,
    admission_queue_size,
)

# ADD middleware
app.middleware("http")(metrics_middleware)

# ADD metrics endpoint
@app.get("/metrics")
@limiter.exempt  # Don't rate limit metrics scraping
async def metrics():
    """Prometheus metrics endpoint."""
    return metrics_endpoint()


# MODIFY create_session to track duration
@app.post("/sessions")
@limiter.limit("60/minute")
async def create_session(
    request: Request,
    session_request: SessionCreateRequest,
):
    """Create session with metrics."""

    # Start timer
    start_time = time.time()

    try:
        # Admission control
        await session_admission_controller.admit(timeout=300.0)

        # Update queue size metric
        admission_queue_size.labels(operation="session_creation").set(
            session_admission_controller.get_queue_size()
        )

        # Create session (existing logic)
        session_id = str(uuid.uuid4())
        # ... rest of implementation ...

        # Track success
        active_sessions.inc()
        return {"session_id": session_id, ...}

    finally:
        # Release capacity
        session_admission_controller.release()

        # Record duration
        duration = time.time() - start_time
        session_creation_duration_seconds.observe(duration)


@app.delete("/sessions/{session_id}")
async def delete_session(request: Request, session_id: str):
    """Delete session and update metrics."""
    # ... existing logic ...
    active_sessions.dec()
    return {"status": "deleted"}
```

#### Step 4.4: Grafana Dashboard (JSON)

**File**: `shortcut_webenv/docs/grafana-dashboard.json` (NEW)

```json
{
  "dashboard": {
    "title": "Session API - Rate Limiting",
    "panels": [
      {
        "title": "Request Rate (req/s)",
        "targets": [
          {
            "expr": "rate(session_api_http_requests_total[1m])"
          }
        ]
      },
      {
        "title": "Rate Limit Rejections (429)",
        "targets": [
          {
            "expr": "rate(session_api_rate_limit_rejections_total[1m])"
          }
        ]
      },
      {
        "title": "Admission Queue Size",
        "targets": [
          {
            "expr": "session_api_admission_queue_size"
          }
        ]
      },
      {
        "title": "Session Creation Duration (p50, p95, p99)",
        "targets": [
          {
            "expr": "histogram_quantile(0.50, rate(session_api_session_creation_duration_seconds_bucket[5m]))"
          },
          {
            "expr": "histogram_quantile(0.95, rate(session_api_session_creation_duration_seconds_bucket[5m]))"
          },
          {
            "expr": "histogram_quantile(0.99, rate(session_api_session_creation_duration_seconds_bucket[5m]))"
          }
        ]
      }
    ]
  }
}
```

---

## Client-Side Implementation

See: [Client SDK Rate Limiting Implementation](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md)

The client SDK must also implement rate limiting to:
1. Smooth burst traffic before it reaches the server
2. Queue requests locally (better UX than server-side queue)
3. Provide configurable limits for power users

**Key Points:**
- Token bucket algorithm with asyncio
- Default: 10 req/s, burst of 20, queue 1000
- Configurable via `Config` class
- Transparent to user code (just slower awaits)

---

## Testing Strategy

### Unit Tests

**File**: `shortcut_webenv/tests/test_rate_limiting.py`

- Test rate limits are enforced (429 after limit)
- Test different endpoints have different limits
- Test health endpoint is exempt
- Test Retry-After header is present
- Test Redis backend (if configured)

### Integration Tests

**File**: `shortcut_webenv/tests/integration/test_burst_handling.py` (NEW)

```python
"""
Integration tests for burst request handling.
"""
import pytest
import asyncio
from httpx import AsyncClient


@pytest.mark.integration
@pytest.mark.asyncio
async def test_1000_session_burst():
    """
    Test that 1000 simultaneous session requests are handled gracefully.

    Expected behavior:
    - Some requests succeed (within rate limit)
    - Some requests get 429 (rate limited)
    - No requests timeout or 503 (if admission controller working)
    - Total time ~17 minutes (1000 req ÷ 60 req/min)
    """
    base_url = "https://your-session-api.modal.run"

    async with AsyncClient(base_url=base_url, timeout=600.0) as client:
        tasks = []
        for i in range(1000):
            task = client.post(
                "/sessions",
                json={
                    "client_id": f"burst-test-{i}",
                    "spreadsheet_type": "spreadjs",
                    "timeout": 3600,
                },
                headers={"Authorization": f"Bearer test-token"}
            )
            tasks.append(task)

        # Send all requests concurrently
        responses = await asyncio.gather(*tasks, return_exceptions=True)

        # Analyze results
        successes = [r for r in responses if hasattr(r, "status_code") and r.status_code in [200, 201]]
        rate_limited = [r for r in responses if hasattr(r, "status_code") and r.status_code == 429]
        server_errors = [r for r in responses if hasattr(r, "status_code") and r.status_code >= 500]
        exceptions = [r for r in responses if isinstance(r, Exception)]

        print(f"Successes: {len(successes)}")
        print(f"Rate limited (429): {len(rate_limited)}")
        print(f"Server errors (5xx): {len(server_errors)}")
        print(f"Exceptions: {len(exceptions)}")

        # Assertions
        assert len(successes) > 0, "Some requests should succeed"
        assert len(rate_limited) > 0, "Rate limiting should trigger"
        assert len(server_errors) < 10, "Server errors should be rare (<1%)"
        assert len(exceptions) < 10, "Network exceptions should be rare (<1%)"
```

### Load Tests (Locust)

**File**: `shortcut_webenv/tests/load/locustfile.py` (NEW)

```python
"""
Load tests for Session API using Locust.

Run with:
    locust -f locustfile.py --host=https://your-api.modal.run
"""

from locust import HttpUser, task, between


class SessionAPIUser(HttpUser):
    """Simulates a user of the Session API."""

    wait_time = between(1, 5)  # Wait 1-5s between requests

    def on_start(self):
        """Setup - runs once per user."""
        self.session_ids = []

    @task(3)  # Weight: 3x more likely than other tasks
    def create_session(self):
        """Create a new session."""
        response = self.client.post(
            "/sessions",
            json={
                "client_id": f"locust-{self.user_id}",
                "spreadsheet_type": "spreadjs",
                "timeout": 3600,
            },
            headers={"Authorization": "Bearer test-token"}
        )
        if response.status_code in [200, 201]:
            session_id = response.json().get("session_id")
            self.session_ids.append(session_id)

    @task(1)
    def get_session(self):
        """Get session details."""
        if self.session_ids:
            session_id = self.session_ids[-1]
            self.client.get(f"/sessions/{session_id}")

    @task(1)
    def delete_session(self):
        """Delete a session."""
        if self.session_ids:
            session_id = self.session_ids.pop()
            self.client.delete(f"/sessions/{session_id}")
```

**Run load test:**
```bash
# Install locust
pip install locust

# Run load test (simulate 100 users, spawn 10/sec)
locust -f tests/load/locustfile.py \
  --host=https://your-api.modal.run \
  --users=100 \
  --spawn-rate=10 \
  --run-time=5m
```

---

## Deployment Plan

### Development Environment

```bash
# 1. Install dependencies
cd webenv
uv sync

# 2. Set environment variables
export RATE_LIMIT_STORAGE_URI="memory://"
export SESSION_API_RATE_LIMIT_ENABLED=true

# 3. Run tests
pytest tests/test_rate_limiting.py -v

# 4. Run local server
python -m cli.main
```

### Staging Environment

```bash
# 1. Deploy to Modal staging
modal deploy cli/modal_session_deployment.py --env=staging

# 2. Run integration tests against staging
pytest tests/integration/test_burst_handling.py \
  --base-url=https://staging-session-api.modal.run

# 3. Run load test
locust -f tests/load/locustfile.py \
  --host=https://staging-session-api.modal.run \
  --users=50 \
  --spawn-rate=5 \
  --run-time=5m
```

### Production Deployment

**Checklist:**
- [ ] Phase 1 complete (SlowAPI rate limiting)
- [ ] Phase 2 complete (Redis backend)
- [ ] Unit tests passing (>95% coverage)
- [ ] Integration tests passing
- [ ] Load tests show <1% error rate
- [ ] Grafana dashboard configured
- [ ] Alerts configured (see below)
- [ ] Client SDK updated (see client doc)
- [ ] Documentation updated

**Deploy:**
```bash
# 1. Deploy server
modal deploy cli/modal_session_deployment.py --env=production

# 2. Monitor metrics
# Open Grafana dashboard: https://grafana.yourcompany.com

# 3. Gradual rollout (canary deployment)
# - Route 10% traffic to new version
# - Monitor for 1 hour
# - Route 50% traffic
# - Monitor for 1 hour
# - Route 100% traffic
```

---

## Monitoring & Alerts

### Key Metrics to Monitor

1. **Request Rate** (`session_api_http_requests_total`)
   - Alert if >100 req/s sustained (exceeds capacity)

2. **Rate Limit Rejections** (`session_api_rate_limit_rejections_total`)
   - Alert if >10% of requests rejected (too strict)

3. **Admission Queue Size** (`session_api_admission_queue_size`)
   - Alert if queue >500 (nearing capacity)

4. **Session Creation Duration** (`session_api_session_creation_duration_seconds`)
   - Alert if p95 >60s (slow provisioning)

5. **Active Sessions** (`session_api_active_sessions_total`)
   - Alert if >1000 (may need more capacity)

### Prometheus Alert Rules

**File**: `shortcut_webenv/docs/prometheus-alerts.yml` (NEW)

```yaml
groups:
  - name: session_api_rate_limiting
    interval: 30s
    rules:
      - alert: HighRequestRate
        expr: rate(session_api_http_requests_total[1m]) > 100
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Session API request rate is high"
          description: "Request rate is {{ $value }} req/s (threshold: 100 req/s)"

      - alert: HighRateLimitRejectionRate
        expr: |
          rate(session_api_rate_limit_rejections_total[5m]) /
          rate(session_api_http_requests_total[5m]) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High rate limit rejection rate"
          description: "{{ $value | humanizePercentage }} of requests are rate limited"

      - alert: AdmissionQueueNearCapacity
        expr: session_api_admission_queue_size > 500
        for: 2m
        labels:
          severity: warning
        annotations:
          summary: "Admission queue is filling up"
          description: "Queue size is {{ $value }} (capacity: 1000)"

      - alert: SlowSessionCreation
        expr: |
          histogram_quantile(0.95,
            rate(session_api_session_creation_duration_seconds_bucket[5m])
          ) > 60
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Session creation is slow"
          description: "P95 creation time is {{ $value }}s (threshold: 60s)"
```

---

## Rollback Plan

If issues occur in production:

### Immediate Rollback (Disable Rate Limiting)

```bash
# Option 1: Environment variable (fastest)
modal secret update session-api-config \
  SESSION_API_RATE_LIMIT_ENABLED=false

# Option 2: Redeploy previous version
modal deploy cli/modal_session_deployment.py --tag=v1.0.0
```

### Adjust Rate Limits (Without Rollback)

```bash
# Increase limits if too restrictive
modal secret update session-api-config \
  SESSION_API_RATE_LIMIT_SESSIONS="120/minute"  # Doubled from 60/min
```

---

## Success Criteria

### Phase 1 Success Metrics
- [ ] Rate limiting enforced (429 responses present)
- [ ] Unit tests passing (>90% coverage)
- [ ] <1% error rate in local testing
- [ ] Retry-After headers present in 429 responses

### Phase 2 Success Metrics
- [ ] Redis backend operational
- [ ] Multi-container deployment working
- [ ] <1% error rate in staging tests
- [ ] Metrics visible in Prometheus

### Production Success Metrics (After 1 Week)
- [ ] <5% rate limit rejection rate (95% of requests succeed)
- [ ] <1% server error rate (503s rare)
- [ ] P95 session creation time <90s (was >200s)
- [ ] Zero burst-related outages
- [ ] Support tickets related to timeouts reduced by >80%

---

## Team Responsibilities

### Engineer 1: Server Implementation (Phase 1-2)
- Implement SlowAPI rate limiting (Phase 1)
- Setup Redis backend (Phase 2)
- Write server-side tests
- Deploy to staging

### Engineer 2: Client Implementation
- Implement token bucket in SDK
- Write client-side tests
- Update user documentation
- See: [Client SDK Implementation Doc](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md)

### Both Engineers: Integration & Monitoring
- Integration tests (burst testing)
- Load testing with Locust
- Grafana dashboard setup
- Production deployment

---

## FAQs

**Q: Why rate limit per-IP instead of per-user?**
A: Simpler implementation (no auth required in rate limiter). Can add per-user limits later if needed.

**Q: What if users bypass rate limits?**
A: Multiple layers of defense (client SDK + server). Server limits are hard enforcements.

**Q: Why 60 req/min for sessions?**
A: Matches autoscaling capacity (~1 req/s sustained). Allows bursts within minute window.

**Q: What if Redis goes down?**
A: Automatic fallback to in-memory (per-container limits). Graceful degradation.

**Q: How to test before deploying?**
A: Run integration tests against staging: `pytest tests/integration/ --base-url=<staging>`

---

## Related Documentation

- [Client SDK Rate Limiting Implementation](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md)
- [Unified Sandbox Architecture](./unified-sandbox-architecture.md)
- [Session API Internal Documentation](./api/internal.md)

---

## Changelog

- 2024-10-29: Initial implementation plan created
- TBD: Phase 1 implementation started
- TBD: Phase 1 deployed to staging
- TBD: Phase 2 deployed to production
