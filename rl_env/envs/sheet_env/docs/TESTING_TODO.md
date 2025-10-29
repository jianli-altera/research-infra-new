# Testing TODO - Future Improvements

> **TL;DR**: You probably don't need most of these. Only add if you have a specific problem.

---

## Maybe Add Later (If You Hit Issues)

### Performance Tests
**Add if**: Users complain about slow operations or you're optimizing

**What to test**:
- Session setup time (is P95 > 60s?)
- How many concurrent sessions can you handle?

**Example**:
```python
@pytest.mark.performance
async def test_session_setup_latency():
    """Is session setup slow?"""
    import time, statistics
    latencies = []
    for _ in range(20):
        start = time.time()
        await env.setup()
        latencies.append(time.time() - start)
    p95 = statistics.quantiles(latencies, n=20)[18]
    assert p95 < 60  # Target: < 60 seconds
```

---

### Chaos/Failure Tests
**Add if**: You've had production incidents and want to prevent them

**What to test**:
- What happens when Modal services are down?
- Do retries work when you get HTTP 500 errors?
- What if the network is flaky?

**Example**:
```python
@pytest.mark.chaos
@respx.mock
async def test_handles_http_500():
    """Do we retry on 500 errors?"""
    respx.post("...").mock(side_effect=[Response(500), Response(500), Response(200)])
    result = await client.create_session(...)  # Should succeed after retries
    assert result is not None
```

---

### Security Checks
**Add if**: Preparing for security audit or production deployment

**What to test**:
- No hardcoded credentials in code
- No credentials leaked in logs

**Example**:
```python
def test_no_hardcoded_tokens():
    """Make sure we didn't commit tokens."""
    import glob
    for file in glob.glob("sheet_env_sdk/**/*.py", recursive=True):
        with open(file) as f:
            assert "Bearer sk_" not in f.read()
```

---

### Regression Tests
**Add when**: You fix a bug

**Pattern**: Write a test for each bug you fix so it doesn't come back.

---

## Probably Never Need

- **Load tests** - Unless supporting 100+ concurrent users
- **Contract tests** - Unless Modal APIs break frequently
- **Property-based tests** - Overkill for most SDKs
- **Mutation tests** - Academic exercise, not practical
- **Snapshot tests** - Not useful for SDK code
- **Documentation tests** - Only if you have runnable examples in docs

---

## Bottom Line

Focus on the main TEST_PLAN.md (integration + E2E + CI/CD). Only add these if you hit specific issues:

1. **Production incident** → Add chaos test to prevent recurrence
2. **Bug in prod** → Add regression test
3. **Performance complaint** → Add performance test
4. **Security audit** → Add security checks

**Most teams never need these extras.**
