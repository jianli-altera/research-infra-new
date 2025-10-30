# Rate Limiting Implementation - SIMPLIFIED APPROACH

> **Status**: CLIENT-FIRST STRATEGY
> **Timeline**: 3 days to ship client SDK, 1 week to validate
> **Decision**: Add server-side ONLY if client-side isn't enough

---

## What's The Problem?

Users send **1K-3K burst requests** → Server autoscaling can only handle **~5 req/s** → **Most requests fail** with 503/timeout.

## The Solution (SIMPLIFIED)

**Start with client-side rate limiting only:**

```
User Code (3K requests)
    ↓
Client SDK Rate Limiter (queues locally, smooth to 10 req/s)
    ↓
Server (Modal handles autoscaling)
```

**Result**: Users can send 3K requests in **~5 minutes**, all succeed, no server changes needed!

**Week 2 Decision Point:**
- If 503 errors < 1% → **STOP, client-side solved it**
- If 503 errors still high → Add server-side rate limiting

---

## Why Client-First?

1. ✅ **Ships in 3 days** (not 6-8 days)
2. ✅ **Immediate value** - Users get protection right away
3. ✅ **Low risk** - No server deployment needed
4. ✅ **Easy rollback** - Just downgrade SDK version
5. ✅ **Validates need** - Maybe server-side isn't even needed!
6. ✅ **No over-engineering** - Build only what's proven necessary

---

## Documentation Structure

### 📱 **Client SDK Implementation Guide** (START HERE)
📁 **Location**: `rl_env/envs/sheet_env/docs/rate-limiting-client.md`

**For**: Engineer 2 (Client SDK)

**Contains**:
- Token bucket rate limiter implementation (simple, ~100 lines)
- BaseHTTPClient integration
- Configuration management
- Testing strategy
- User documentation

**Timeline**: 2-3 days

**Start here**: This is Phase 1, implement this first

---

### 🎯 **Server-Side Implementation Guide** (MAYBE LATER)
📁 **Location**: `multicut/webenv/docs/rate-limiting-implementation.md`

**For**: Engineer 1 (Server-side) - **ONLY IF NEEDED**

**When**: After Week 2 monitoring shows client-side isn't enough

**Contains**:
- SlowAPI middleware setup
- In-memory rate limiting (no Redis)
- Testing strategy
- Deployment plan

**Timeline**: 1-2 days

**Wait before implementing**: Don't build this unless monitoring shows it's necessary

---

## Quick Start

### Week 1: Implement Client-Side (Engineer 2)

**Day 1-2:**
1. Create `sheet_env_sdk/clients/rate_limiter.py`
   - Token bucket algorithm
   - ~100 lines of code
2. Update `sheet_env_sdk/clients/base.py`
   - Add rate limiting before requests
3. Unit tests

**Day 3:**
1. Integration tests
2. Update documentation
3. **Release SDK v2.1.0**

**Files to create:**
- `sheet_env_sdk/clients/rate_limiter.py`

**Files to modify:**
- `sheet_env_sdk/clients/base.py`
- `sheet_env_sdk/config.py`
- `sheet_env_sdk/constants.py`
- `sheet_env_sdk/clients/session.py` (and other clients)

### Week 2: Monitor & Decide (Both Engineers)

**Day 4-10: Monitor production**
- Track 503 error rate
- Track average request rate per IP
- Track server CPU/memory
- Collect user feedback

**Day 11: Decision point**
```
IF 503_errors < 1%:
    STOP HERE ✅
    Client-side solved the problem
    Close the ticket
ELSE:
    Implement server-side rate limiting
    Timeline: +2 days
```

---

## Working in Parallel (If Server-Side Needed)

**Only if monitoring shows client-side isn't enough:**

### Day 12-13: Server-Side Implementation (Engineer 1)

1. Add SlowAPI middleware to FastAPI
2. Configure in-memory rate limiting (120/min per IP)
3. Deploy to staging
4. Deploy to production

**Files to create:**
- `multicut/servers/api_server/middleware/rate_limiter.py`

**Files to modify:**
- `multicut/servers/api_server/app.py`
- `multicut/servers/api_server/config.py`

---

## Key Metrics

### After Client SDK (Week 1)

| Metric | Before | Expected After Client SDK | Target |
|--------|--------|---------------------------|--------|
| **Success Rate** | 5% | **>95%** | >95% |
| **Time for 1K burst** | Timeout | **~100s** | <120s |
| **Time for 3K burst** | Timeout | **~300s (5 min)** | <360s |
| **Server 503 errors** | 95% | **<1%** | <1% |
| **Client rate** | None | **10 req/s** | Stable |

### After Server-Side (Week 2, if needed)

| Metric | Expected | Notes |
|--------|----------|-------|
| **Success Rate** | >99% | With server enforcement |
| **Server 429 errors** | <5% | Expected from rate limiting |
| **User experience** | Excellent | Transparent queuing + rate limiting |

---

## What We're NOT Building (Removed Over-Engineering)

❌ **Admission Controller** - Modal already does autoscaling, don't reinvent it

❌ **50 req/s client rate** - Too aggressive, will cause server overload

❌ **Client-side retry logic** - Not needed if rate limits are correct

❌ **Redis backend** - Only needed when scaling to multiple server instances

❌ **Complex monitoring** - Start with basic logs, add metrics later if needed

❌ **Extensive documentation** - Keep it simple, document as you go

---

## Decision Log

### Why Client-Side Only First?

**Risk management**:
- Client changes don't affect server stability
- Easy to rollback (users just downgrade SDK)
- Validates the problem (maybe server-side isn't needed)
- Faster to ship (3 days vs 6-8 days)

### Why 10 req/s (Client Default)?

- Conservative and safe
- Matches server provisioning capacity (~5 req/s)
- Allows multiple users per IP
- Can increase later if needed

### Why Token Bucket?

- Industry standard algorithm
- Simple to implement (~100 lines)
- Allows controlled bursts
- Well understood and debugged

### Why NOT Admission Controller?

- Modal already handles autoscaling
- Adds significant complexity
- Requires integration with scheduler
- Not proven necessary yet
- Can add later if monitoring shows it's needed

### Why NOT 50 req/s Client Rate?

Math shows it's too high:
- 10 concurrent users × 50 req/s = 500 req/s
- Server can provision at ~5 req/s
- Result: 100x overload even with admission controller
- 10 req/s is safer: 10 users × 10 req/s = 100 req/s → manageable

---

## Testing Together (If Server-Side Needed)

### Integration Test (Both Engineers)

**File**: `tests/integration/test_end_to_end_rate_limiting.py`

```python
"""
End-to-end test: Client SDK → Server API → Modal VMs
"""
import pytest
import asyncio
import time
from sheet_env_sdk import SpreadsheetEnv, Config

@pytest.mark.integration
async def test_1000_request_burst():
    """
    Send 1000 requests from client SDK to live server.

    Expected:
    - Client queues locally (smooth to 10 req/s)
    - Server enforces 120/min per IP (if server-side implemented)
    - All requests succeed
    - Total time: ~100 seconds
    """
    config = Config(
        rate_limit_enabled=True,
        rate_limit_rps=10.0,
        rate_limit_burst=20,
    )

    tasks = []
    for i in range(1000):
        env = SpreadsheetEnv(initial_file_path=f"test_{i}.xlsx", config=config)
        tasks.append(env.setup())

    start = time.time()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    duration = time.time() - start

    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, Exception)]

    assert len(successes) == 1000, "All requests should succeed"
    assert 90 < duration < 120, f"Expected ~100s, got {duration}s"
```

---

## Architecture Diagram

### Phase 1: Client-Side Only (Week 1)

```
┌─────────────────────────────────────────────────────────┐
│  User Code (Python)                                     │
│  tasks = [create_session() for _ in range(3000)]       │
│  results = await asyncio.gather(*tasks)                │
└───────────────────┬─────────────────────────────────────┘
                    │ 3000 requests
                    ▼
┌─────────────────────────────────────────────────────────┐
│  Client SDK Rate Limiter (Token Bucket)                 │
│  - Queue: 3000 requests                                 │
│  - Rate: 10 req/s                                       │
│  - Duration: ~300s (5 min)                              │
│  File: sheet_env_sdk/clients/rate_limiter.py            │
└───────────────────┬─────────────────────────────────────┘
                    │ Smoothed to 10 req/s
                    ▼
┌─────────────────────────────────────────────────────────┐
│  Session API (No rate limiting yet)                     │
│  - Accepts requests                                     │
│  - Queues to Modal                                      │
└───────────────────┬─────────────────────────────────────┘
                    │ Forward to Modal
                    ▼
┌─────────────────────────────────────────────────────────┐
│  Modal Autoscaling                                      │
│  - Provisions VMs at ~5 req/s                           │
│  - 1 session = 1 VM                                     │
└─────────────────────────────────────────────────────────┘
```

### Phase 2: Client + Server (Week 2+, ONLY IF NEEDED)

```
┌─────────────────────────────────────────────────────────┐
│  Client SDK Rate Limiter                                │
│  - Rate: 10 req/s                                       │
└───────────────────┬─────────────────────────────────────┘
                    │ Smoothed to 10 req/s
                    ▼
┌─────────────────────────────────────────────────────────┐
│  Session API Rate Limiter (SlowAPI)                     │
│  - Limit: 120/min per IP (2 req/s)                      │
│  - Backend: In-memory                                   │
│  - Response: 429 if exceeded                            │
└───────────────────┬─────────────────────────────────────┘
                    │ Enforced to 120/min
                    ▼
┌─────────────────────────────────────────────────────────┐
│  Modal Autoscaling                                      │
└─────────────────────────────────────────────────────────┘
```

---

## Communication Plan

### Daily Standups (Week 1)

**Engineer 2:**
- Day 1: "Implementing token bucket rate limiter"
- Day 2: "Integrating with BaseHTTPClient, writing tests"
- Day 3: "Integration tests passing, releasing v2.1.0"

**Engineer 1:**
- Standby, prepare monitoring dashboard

### Week 2 Check-in

**Both Engineers:**
- Review metrics from production
- Decide: Do we need server-side?
- If yes, Engineer 1 implements server-side (2 days)
- If no, close ticket and celebrate 🎉

---

## Troubleshooting

### Issue: "This is taking too long for 1000 requests"

**Expected**: ~100 seconds (10 req/s rate limit)

**If slower**:
- Check: Is rate limiting enabled? `config.rate_limit_enabled`
- Check: Network latency to server?
- Consider: Increase rate limit for power users (`rate_limit_rps=20.0`)

### Issue: Still getting 503 errors after client SDK

**Diagnosis**: Client-side rate limiting isn't enough

**Solution**: Implement server-side rate limiting (Week 2, Phase 2)

### Issue: Users complaining about slow requests

**Response**: "This is expected behavior with rate limiting. Default is 10 req/s. Power users can configure higher limits in Config(rate_limit_rps=20.0)"

---

## Success Checklist

### Before Releasing Client SDK (Week 1)

- [ ] All unit tests pass (>90% coverage)
- [ ] Integration tests pass (100 sessions in ~10s)
- [ ] Code reviewed
- [ ] Documentation updated
- [ ] CHANGELOG updated
- [ ] SDK released (v2.1.0)

### Before Implementing Server-Side (Week 2)

- [ ] Monitored production for 1 week
- [ ] 503 error rate still >1%
- [ ] Server logs show overload
- [ ] Decision approved by CTO

---

## Timeline Summary

| Phase | Duration | When | Owner | Deliverable |
|-------|----------|------|-------|-------------|
| **Phase 1** | 3 days | Week 1 | Engineer 2 | Client SDK v2.1.0 |
| **Monitoring** | 1 week | Week 2 | Both | Metrics + decision |
| **Phase 2** | 2 days | Week 2+ (if needed) | Engineer 1 | Server-side rate limiting |

**Best case**: 3 days (client-side solves it)
**Worst case**: 10 days (client + server + monitoring)
**Original plan**: 6-8 days (building both upfront)

**Savings**: Validate first, build only what's needed

---

## Next Steps

1. **Engineer 2**: Read [rate-limiting-client.md](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md)
2. **Engineer 1**: Prepare monitoring dashboard (basic logs + metrics)
3. **Both**: Schedule check-in for end of Week 1
4. **CTO**: Review after Week 2 monitoring

---

## References

- **Client Doc** (IMPLEMENT FIRST): [rate-limiting-client.md](../../../rl_env/envs/sheet_env/docs/rate-limiting-client.md)
- **Server Doc** (MAYBE LATER): [rate-limiting-implementation.md](./rate-limiting-implementation.md)
- **Original CTO Review** (INFORMATIONAL): [CTO_REVIEW.md](./CTO_REVIEW.md)
- **Implementation Changes** (INFORMATIONAL): [IMPLEMENTATION_CHANGES.md](./IMPLEMENTATION_CHANGES.md)

---

**Key Principle**: Ship fast, validate, iterate. Don't over-engineer. Build only what's proven necessary.

**Questions?** Ask CTO or post in #engineering-support.

Good luck! 🚀
