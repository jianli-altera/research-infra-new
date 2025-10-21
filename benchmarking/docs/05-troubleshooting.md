# Troubleshooting Guide

**Last Updated:** 2025-01-20
**Target Audience:** All Engineers

---

## Table of Contents

1. [Common Issues](#common-issues)
2. [Backend Issues](#backend-issues)
3. [Frontend Issues](#frontend-issues)
4. [Database Issues](#database-issues)
5. [Performance Issues](#performance-issues)
6. [Debugging Techniques](#debugging-techniques)
7. [Getting Help](#getting-help)

---

## Common Issues

### Issue: "Modal Queue not initialized"

**Symptoms:**
- Error when starting benchmark: `QueueNotFoundError`
- Functions hang waiting for queue slot

**Cause:**
Playwright queue not created yet

**Solution:**
```bash
modal run service.app::initialize_playwright_queue
```

**Verification:**
```bash
# Check queue exists in Modal dashboard
# OR run a test benchmark
```

---

### Issue: "Playwright timeout after 300s"

**Symptoms:**
- Benchmark hangs at "Acquiring Playwright slot..."
- Timeout error after 5 minutes

**Cause:**
All 300 queue slots occupied by running benchmarks

**Diagnosis:**
```bash
# Check Modal dashboard for active functions
# Go to modal.com → Apps → benchmark-service → Functions

# Look for:
# - Number of running "run_shortcut" functions
# - Should not exceed 300 concurrent
```

**Solutions:**

**Option 1:** Wait for slots to free up
```bash
# Wait 5-10 minutes for current runs to complete
```

**Option 2:** Increase timeout (temporary)
```python
# In service/main.py
token = acquire_playwright_slot(timeout=600)  # Increase to 10 minutes
```

**Option 3:** Increase queue size (permanent)
```python
# In service/app.py::initialize_playwright_queue()
for i in range(500):  # Increase from 300 to 500
    queue.put(i)
```

**Prevention:**
- Monitor queue depth before large batch runs
- Stagger benchmark starts
- Use `num_runs` parameter judiciously

---

### Issue: "Database connection failed"

**Symptoms:**
- Error: `connection to server failed`
- API returns 500 errors
- Grading saves fail

**Cause:**
- PostgreSQL credentials incorrect
- Cloud SQL instance stopped
- Connection limit exceeded
- IP allowlist doesn't include Modal IPs

**Diagnosis:**
```bash
# 1. Check Cloud SQL instance status
gcloud sql instances describe your-instance-name

# 2. Test connection manually
python -c "
import asyncpg
import asyncio

async def test():
    conn = await asyncpg.connect(
        host='your-db-host',
        user='postgres',
        password='your-password',
        database='postgres'
    )
    print('Connected successfully!')
    await conn.close()

asyncio.run(test())
"
```

**Solutions:**

**If credentials wrong:**
```bash
# Update Modal secret
modal secret create gcs_secret \
  POSTGRES_PASSWORD=correct-password

# Update frontend .env.local
GCP_DB_PASSWORD=correct-password
```

**If connection limit exceeded:**
```sql
-- Check current connections
SELECT count(*) FROM pg_stat_activity;

-- Check max connections
SHOW max_connections;

-- Kill idle connections
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE state = 'idle'
AND state_change < now() - interval '5 minutes';
```

**If IP not allowlisted:**
```bash
# Add Modal IP ranges to Cloud SQL
gcloud sql instances patch your-instance \
  --authorized-networks=0.0.0.0/0  # Temporary - replace with actual IPs
```

---

### Issue: "Frontend: API returns 401 Unauthorized"

**Symptoms:**
- Dashboard shows "Unauthorized" error
- Can't fetch benchmarks or tests
- Re-login doesn't help

**Cause:**
- JWT token expired
- JWT secret mismatch between services
- Token not stored correctly

**Diagnosis:**
```typescript
// In browser console
const token = localStorage.getItem("benchmark_auth_token");
console.log("Token:", token);

// Decode JWT (without verifying)
const payload = JSON.parse(atob(token.split(".")[1]));
console.log("Payload:", payload);
console.log("Expired:", payload.exp < Date.now() / 1000);
```

**Solutions:**

**If token expired:**
```typescript
// Clear and re-authenticate
localStorage.clear();
location.reload();
```

**If secret mismatch:**
```bash
# Ensure JWT_SECRET_BACKEND_AUTH is same in:
# 1. Modal secret (for API verification)
# 2. benchmark_ui/.env.local (for token generation)

# Update if different
modal secret update gcs_secret \
  JWT_SECRET_BACKEND_AUTH=your-secret

# Update frontend
echo "JWT_SECRET_BACKEND_AUTH=your-secret" >> .env.local
```

**If localStorage issue:**
```typescript
// Check storage quota
if (navigator.storage && navigator.storage.estimate) {
  navigator.storage.estimate().then(estimate => {
    console.log("Usage:", estimate.usage);
    console.log("Quota:", estimate.quota);
  });
}
```

---

### Issue: "Benchmark stuck at 'Stage 1' forever"

**Symptoms:**
- Benchmark shows `stage1_complete: 0` after 10+ minutes
- No errors in logs
- Dashboard shows "running" status

**Cause:**
- Playwright crashed
- Shortcut UI unresponsive
- Network connectivity issue
- Task timeout

**Diagnosis:**
```bash
# 1. Check Modal logs
# Go to modal.com → Apps → benchmark-service → Functions → run_shortcut
# Find your request_id in logs

# 2. Check for errors
grep "ERROR" /path/to/modal/logs

# 3. Check if containers running
modal app logs benchmark-service --filter "request_id=your-benchmark-id"
```

**Solutions:**

**If Playwright crashed:**
```python
# Check video file (if enabled)
# Look in /data/task/{request_id}/task_{task_id}/outputs/video.webm
```

**If Shortcut UI unresponsive:**
```bash
# Check Shortcut service status
curl https://dev.tryshortcut.ai/health
```

**If network issue:**
```bash
# Check network trace
# Look in /data/task/{request_id}/task_{task_id}/outputs/network_trace.json
```

**If timeout:**
```python
# In service/app.py
@app.function(
    timeout=12000,  # Increase from 6000 to 12000 seconds
    ...
)
def run_shortcut(...):
    ...
```

---

## Backend Issues

### Issue: "ModuleNotFoundError: No module named 'X'"

**Cause:**
Dependency not installed or Modal image not rebuilt

**Solution:**
```bash
# 1. Add dependency to pyproject.toml
# In benchmarking/pyproject.toml
[project]
dependencies = [
    "new-package>=1.0.0",
]

# 2. Install locally
uv pip install -e .

# 3. Update Modal image
# In deployment/image.py
base_image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("new-package>=1.0.0")
)

# 4. Redeploy
modal deploy service/app.py
```

---

### Issue: "GCS file not found"

**Symptoms:**
- Error: `gs://path/to/file.xlsx not found`
- Verification fails with "missing file"

**Diagnosis:**
```bash
# Check if file exists
gsutil ls gs://your-bucket/path/to/file.xlsx

# Check permissions
gsutil acl get gs://your-bucket/path/to/file.xlsx
```

**Solution:**
```bash
# If file doesn't exist, upload it
gsutil cp local-file.xlsx gs://your-bucket/path/to/file.xlsx

# If permission denied
gsutil acl ch -u your-service-account@project.iam.gserviceaccount.com:R \
  gs://your-bucket/path/to/file.xlsx
```

---

### Issue: "JSON decode error"

**Symptoms:**
- Error: `json.decoder.JSONDecodeError: Expecting value`
- API returns HTML instead of JSON

**Cause:**
- API endpoint returning error page
- Incorrect Content-Type header
- Proxy/CDN intercepting request

**Diagnosis:**
```bash
# Check actual response
curl -v https://your-api.modal.run/endpoint

# Look for:
# - Status code (should be 200)
# - Content-Type header (should be application/json)
# - Response body format
```

**Solution:**
```python
# Add error handling
import json

try:
    response = requests.get(url)
    response.raise_for_status()  # Check status code
    data = response.json()
except json.JSONDecodeError:
    print(f"Invalid JSON response: {response.text[:200]}")
    raise
```

---

## Frontend Issues

### Issue: "Environment variable not defined"

**Symptoms:**
- Error: `NEXT_PUBLIC_MODAL_API_BASE_URL is not defined`
- API calls fail with "undefined URL"

**Solution:**
```bash
# 1. Check .env.local exists
ls -la benchmark_ui/.env.local

# 2. If missing, pull from Vercel
cd benchmark_ui/
vercel env pull .env.local

# 3. If key missing, add it
echo "NEXT_PUBLIC_MODAL_API_BASE_URL=https://your-url.modal.run" >> .env.local

# 4. Restart dev server
pnpm run dev
```

**Important:**
- Variables starting with `NEXT_PUBLIC_` are exposed to browser
- Restart dev server after changing .env.local
- Don't commit .env.local to git

---

### Issue: "Hydration mismatch error"

**Symptoms:**
- Warning: "Hydration failed because the initial UI does not match"
- Page flickers on load
- Console errors about mismatched content

**Cause:**
- Server-rendered HTML differs from client render
- Date/time rendering without normalization
- Conditional rendering based on browser API

**Solution:**
```typescript
// Bad - causes hydration mismatch
export default function Component() {
  return <div>{new Date().toISOString()}</div>;
}

// Good - use useEffect for client-only content
import { useEffect, useState } from "react";

export default function Component() {
  const [currentTime, setCurrentTime] = useState<string | null>(null);

  useEffect(() => {
    setCurrentTime(new Date().toISOString());
  }, []);

  return <div>{currentTime || "Loading..."}</div>;
}
```

---

### Issue: "Page not found (404)"

**Symptoms:**
- Navigate to route → 404 error
- New page doesn't show up

**Cause:**
- File not in `app/` directory
- File name doesn't match route convention
- Dev server not restarted

**Solution:**
```bash
# 1. Check file structure
# Route: /dashboard → File: app/dashboard/page.tsx
# Route: /dashboard/[id] → File: app/dashboard/[id]/page.tsx

# 2. Verify file exists
ls -la benchmark_ui/app/your-route/page.tsx

# 3. Restart dev server
cd benchmark_ui/
pnpm run dev
```

---

## Database Issues

### Issue: "Deadlock detected"

**Symptoms:**
- Error: `DeadlockDetectedError`
- Database operations hang

**Cause:**
- Multiple transactions updating same rows in different order

**Solution:**
```python
# Use consistent ordering
async with conn.transaction():
    # Always update in same order (e.g., by ID)
    await conn.execute(
        "UPDATE benchmark_runs SET status = $1 WHERE id = $2",
        "completed", run_id
    )
    await conn.execute(
        "UPDATE tasks SET status = $1 WHERE id = $2",
        "completed", task_id
    )
```

**Prevention:**
- Keep transactions short
- Update rows in consistent order
- Use row-level locking: `SELECT ... FOR UPDATE`

---

### Issue: "Connection pool exhausted"

**Symptoms:**
- Error: `PoolError: Cannot acquire connection`
- API becomes unresponsive
- Requests timeout

**Diagnosis:**
```sql
-- Check active connections
SELECT
    count(*),
    state,
    wait_event_type
FROM pg_stat_activity
GROUP BY state, wait_event_type;
```

**Solution:**
```python
# Increase pool size
pool = await asyncpg.create_pool(
    min_size=5,
    max_size=20,  # Increase from 10
    command_timeout=60,
    ...
)
```

**Prevention:**
- Always use `async with pool.acquire()`
- Close connections in finally blocks
- Set connection timeouts

---

## Performance Issues

### Issue: "Slow API response times"

**Symptoms:**
- API calls take > 5 seconds
- Dashboard loads slowly
- Timeouts under load

**Diagnosis:**
```bash
# 1. Check API response time
time curl https://your-api.modal.run/benchmarks/123

# 2. Check database query performance
# In PostgreSQL
EXPLAIN ANALYZE SELECT * FROM benchmark_runs WHERE benchmark_id = 'xxx';

# 3. Check Modal function logs for timing
# Look for execution duration in logs
```

**Solutions:**

**Add database indexes:**
```sql
-- Index on commonly queried columns
CREATE INDEX idx_benchmark_runs_id ON benchmark_runs(benchmark_id);
CREATE INDEX idx_tasks_benchmark_id ON tasks(benchmark_id);
CREATE INDEX idx_created_at ON benchmark_runs(created_at DESC);
```

**Use pagination:**
```python
# Bad - fetch all
runs = await conn.fetch("SELECT * FROM benchmark_runs")

# Good - paginate
runs = await conn.fetch(
    "SELECT * FROM benchmark_runs ORDER BY created_at DESC LIMIT 100"
)
```

**Cache responses:**
```python
from functools import lru_cache
import time

@lru_cache(maxsize=1000)
def get_cached_data(key: str, ttl: int = 300):
    # Cache for 5 minutes
    return expensive_operation(key)
```

---

### Issue: "High memory usage"

**Symptoms:**
- Modal containers OOM killed
- Function crashes with memory error
- Slow performance

**Diagnosis:**
```python
# Add memory profiling
import tracemalloc

tracemalloc.start()

# Your code here

current, peak = tracemalloc.get_traced_memory()
print(f"Current memory: {current / 1024 / 1024:.2f} MB")
print(f"Peak memory: {peak / 1024 / 1024:.2f} MB")

tracemalloc.stop()
```

**Solutions:**

**Stream large files:**
```python
# Bad - loads entire file in memory
with open("large.xlsx", "rb") as f:
    content = f.read()
    process(content)

# Good - stream in chunks
with open("large.xlsx", "rb") as f:
    while chunk := f.read(8192):
        process(chunk)
```

**Use generators:**
```python
# Bad - creates full list
def get_all_rows():
    return [row for row in large_dataset]

# Good - yields one at a time
def get_all_rows():
    for row in large_dataset:
        yield row
```

**Increase container memory:**
```python
# In service/app.py
@app.function(
    memory=4096,  # Increase from 2048 to 4096 MB
    ...
)
```

---

## Debugging Techniques

### Backend Debugging

#### 1. Add Logging

```python
import logging

logger = logging.getLogger(__name__)

def my_function():
    logger.info("Starting function")
    logger.debug(f"Debug info: {variable}")
    logger.error(f"Error occurred: {error}")
```

#### 2. Use Modal Logs

```bash
# Stream logs in real-time
modal app logs benchmark-service --follow

# Filter by function
modal app logs benchmark-service --filter "run_shortcut"

# Search for errors
modal app logs benchmark-service | grep ERROR
```

#### 3. Use Python Debugger

```python
# Add breakpoint
import pdb; pdb.set_trace()

# Or use modern breakpoint()
breakpoint()
```

#### 4. Profile Performance

```python
import cProfile
import pstats

profiler = cProfile.Profile()
profiler.enable()

# Your code here

profiler.disable()
stats = pstats.Stats(profiler)
stats.sort_stats("cumulative")
stats.print_stats(20)
```

### Frontend Debugging

#### 1. Use Browser DevTools

```typescript
// Add console logs
console.log("Data:", data);
console.error("Error:", error);
console.table(arrayData);

// Debug network requests
// Open DevTools → Network tab
// Filter by "Fetch/XHR"
```

#### 2. Use React DevTools

```bash
# Install React DevTools extension
# Chrome: https://chrome.google.com/webstore/.../react-developer-tools

# Use to inspect:
# - Component tree
# - Props and state
# - Re-render causes
```

#### 3. Debug API Calls

```typescript
// Add detailed error logging
async function fetchData() {
  try {
    const response = await fetch(url);

    console.log("Response status:", response.status);
    console.log("Response headers:", response.headers);

    const data = await response.json();
    console.log("Response data:", data);

    return data;
  } catch (error) {
    console.error("Fetch error:", error);
    throw error;
  }
}
```

#### 4. Use Performance Profiler

```typescript
// Measure component render time
import { Profiler } from "react";

function onRenderCallback(
  id: string,
  phase: "mount" | "update",
  actualDuration: number
) {
  console.log(`${id} ${phase} took ${actualDuration}ms`);
}

<Profiler id="MyComponent" onRender={onRenderCallback}>
  <MyComponent />
</Profiler>
```

---

## Getting Help

### Before Asking for Help

1. **Check this troubleshooting guide**
2. **Check Modal dashboard** for errors and logs
3. **Search existing issues** in repository
4. **Try to reproduce** the issue
5. **Gather relevant information**:
   - Error message (full stack trace)
   - Steps to reproduce
   - Expected vs actual behavior
   - Environment (dev/staging/prod)
   - Relevant logs

### Where to Ask

| Issue Type | Channel |
|------------|---------|
| Urgent production issue | #incidents Slack |
| Bug or error | File GitHub issue |
| Feature request | #product-ideas Slack |
| Question or discussion | #benchmarking-help Slack |
| Security issue | DM @security-team |

### Creating a Good Bug Report

```markdown
## Bug Description
Brief description of the issue

## Steps to Reproduce
1. Navigate to dashboard
2. Click "Start Benchmark"
3. Select test "test_001"
4. Click "Run"

## Expected Behavior
Benchmark should start and show progress

## Actual Behavior
Error message appears: "Queue not found"

## Environment
- Environment: Production
- Browser: Chrome 120
- Date/Time: 2025-01-20 10:00 PST

## Logs
```
[ERROR] QueueNotFoundError: Queue 'playwright-queue' not found
  at acquire_playwright_slot (main.py:123)
  at run_shortcut_impl (main.py:456)
```

## Screenshots
[Attach screenshot if relevant]

## Additional Context
This started happening after the deployment this morning.
```

---

## Emergency Contacts

| Role | Contact | Availability |
|------|---------|-------------|
| On-call Engineer | #oncall Slack | 24/7 |
| Infrastructure Lead | @infra-lead | Business hours |
| CTO | @cto | Critical issues |

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [02-getting-started.md](./02-getting-started.md) - Setup guide
- [04-development-guide.md](./04-development-guide.md) - Development best practices

---

**Questions?** Ask in #benchmarking-help Slack channel.
