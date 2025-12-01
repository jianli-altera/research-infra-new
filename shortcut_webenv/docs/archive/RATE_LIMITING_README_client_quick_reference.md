# Rate Limiting - Client SDK Implementation

> **Quick Link to Full Doc**: [rate-limiting-client.md](./rate-limiting-client.md)
> **Quick Link to Server Doc**: [../../../../shortcut_webenv/docs/rate-limiting-implementation.md](../../../../shortcut_webenv/docs/rate-limiting-implementation.md)

---

## Your Task (Engineer 2)

Implement **client-side rate limiting** in the Sheet Environment SDK to:
1. Queue burst requests locally (better UX than server errors)
2. Smooth traffic to server (protect from overload)
3. Provide configurable limits (power users can adjust)

---

## What You'll Build

**Token Bucket Rate Limiter** with async/await support:

```python
# User sends 1000 requests
tasks = [SpreadsheetEnv.from_task(f"task_{i}") for i in range(1000)]
results = await asyncio.gather(*tasks)

# What happens:
# 1. All 1000 requests queue locally (no server hit yet)
# 2. Rate limiter releases at 10 req/s
# 3. Takes ~100 seconds total
# 4. All 1000 succeed (no 429 errors!)
```

---

## Files You'll Create

1. **`sheet_env_sdk/clients/rate_limiter.py`** (NEW)
   - Token bucket implementation
   - ~200 lines of code
   - Core algorithm

2. **`tests/clients/test_rate_limiter.py`** (NEW)
   - Unit tests for rate limiter
   - Test throttling, timeouts, queue full

---

## Files You'll Modify

1. **`sheet_env_sdk/clients/base.py`**
   - Add rate limiter to BaseHTTPClient
   - Call `await rate_limiter.acquire()` before requests

2. **`sheet_env_sdk/config.py`**
   - Add config fields: `rate_limit_rps`, `rate_limit_burst`, etc.

3. **`sheet_env_sdk/clients/session.py`** (and agent.py, benchmark.py, verification.py)
   - Pass rate limit config to BaseHTTPClient

4. **`sheet_env_sdk/v0/core.py`**
   - Update SpreadsheetEnv to use new config
   - Add `get_rate_limiter_stats()` method

5. **`docs/user_guide.md`**
   - Add "Rate Limiting" section
   - Document configuration options

---

## Timeline

| Day | Task | Hours |
|-----|------|-------|
| **Day 1** | Create `rate_limiter.py` + unit tests | 6-8h |
| **Day 2** | Integrate into `base.py`, `config.py`, clients | 6-8h |
| **Day 3** | Integration tests + documentation | 4-6h |
| **Total** | | **2-3 days** |

---

## Getting Started

### Step 1: Read Full Doc

👉 **[rate-limiting-client.md](./rate-limiting-client.md)** - Complete implementation guide

### Step 2: Create Branch

```bash
git checkout -b rate-limit-client
```

### Step 3: Start with Rate Limiter

Create `sheet_env_sdk/clients/rate_limiter.py` (see full doc for complete code)

### Step 4: Write Tests First (TDD)

Create `tests/clients/test_rate_limiter.py` and write tests before implementation

### Step 5: Integrate

Update `base.py` → `config.py` → clients → `SpreadsheetEnv`

---

## Key Algorithms

### Token Bucket (Simple Explanation)

```python
# Bucket starts with 20 tokens (capacity)
tokens = 20

# Tokens refill at 10/second
rate = 10.0

# Each request needs 1 token
async def acquire():
    if tokens >= 1:
        tokens -= 1
        return  # Request allowed
    else:
        await asyncio.sleep(1.0 / rate)  # Wait for refill
```

**Real implementation** handles:
- Concurrent requests (async lock)
- Queue limits (prevent memory explosion)
- Timeouts (fail fast if overloaded)
- Metrics (track wait times)

---

## Testing Strategy

### Unit Tests (Day 1)

```bash
pytest tests/clients/test_rate_limiter.py -v
```

Tests:
- ✅ Basic token acquisition
- ✅ Burst handling (20 requests instant)
- ✅ Throttling (30 requests takes ~2s)
- ✅ Timeout behavior
- ✅ Queue full behavior
- ✅ Stats collection

### Integration Tests (Day 3)

```bash
pytest tests/integration/test_burst_requests.py -v
```

Tests:
- ✅ 100 sessions complete in <12s
- ✅ No 429 errors from server
- ✅ All requests succeed

---

## Configuration

### Default (Recommended)

```python
Config(
    rate_limit_enabled=True,
    rate_limit_rps=10.0,         # 10 requests/second
    rate_limit_burst=20,          # Burst capacity
    rate_limit_queue_size=1000,   # Max queued
    rate_limit_timeout=300.0,     # 5 min timeout
)
```

### Power Users

```python
Config(
    rate_limit_rps=50.0,          # 5x faster
    rate_limit_burst=100,
    rate_limit_queue_size=3000,
    rate_limit_timeout=600.0,
)
```

---

## Success Criteria

- [ ] All unit tests pass (>95% coverage)
- [ ] Integration test: 100 sessions in <12s
- [ ] No breaking changes (backward compatible)
- [ ] Documentation complete
- [ ] Code reviewed by Engineer 1

---

## Working with Engineer 1 (Server)

You work **independently** but test **together**:

- **Day 1-2**: You both code separately
- **Day 3**: Merge and test together
  - Deploy both to staging
  - Run end-to-end tests
  - Monitor metrics

---

## Quick Links

📚 **Full Implementation Guide**: [rate-limiting-client.md](./rate-limiting-client.md)

🖥️ **Server Implementation**: [../../../../shortcut_webenv/docs/rate-limiting-implementation.md](../../../../shortcut_webenv/docs/rate-limiting-implementation.md)

📖 **Master README**: [../../../../shortcut_webenv/docs/RATE_LIMITING_README.md](../../../../shortcut_webenv/docs/RATE_LIMITING_README.md)

---

## Questions?

- Read full doc first: [rate-limiting-client.md](./rate-limiting-client.md)
- Ask Principal Architect
- Post in #engineering-support

---

**Ready?** Let's build it! 🚀
