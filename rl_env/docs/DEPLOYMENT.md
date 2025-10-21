# RL_ENV Production Deployment Guide

> **Last Updated**: 2025-10-20
> **Version**: 1.0
> **Target Audience**: DevOps, Platform Engineers, CTOs

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Configuration](#environment-configuration)
3. [Modal Deployment](#modal-deployment)
4. [Service Dependencies](#service-dependencies)
5. [Monitoring & Observability](#monitoring--observability)
6. [Performance Tuning](#performance-tuning)
7. [Disaster Recovery](#disaster-recovery)
8. [Security Checklist](#security-checklist)

---

## Prerequisites

### Required Accounts & Access

- ✅ Modal account with production tier
- ✅ GCP project with Cloud Storage bucket
- ✅ Anthropic API key (Claude access)
- ✅ GitHub access (for volume building)
- ✅ Vercel bypass header (if using Vercel-protected services)

### Required Services

| Service | Purpose | URL Pattern |
|---------|---------|-------------|
| Session Manager | VM lifecycle | `multicut-server-multicut-server.modal.run` |
| Agent Proxy | Code execution | `agent-proxy-agent-proxy-api.modal.run` |
| Benchmark Service | Task definitions | `benchmark-service-benchmark-api.modal.run` |
| Verification Service | Result validation | `verification-api-verification-api.modal.run` |

### Infrastructure Requirements

- **Modal Resources**:
  - App quota: 5+ concurrent apps
  - Sandbox quota: 50+ concurrent sandboxes
  - Volume storage: 10GB+ per volume
  - Network: Encrypted tunnels enabled

- **Network**:
  - Outbound HTTPS access to Modal APIs
  - Outbound access to GCS buckets
  - Outbound access to Anthropic API

---

## Environment Configuration

### Step 1: Set Environment Variables

Create `.env` file:

```bash
# Modal Authentication
MODAL_TOKEN_ID=ak-your-token-id
MODAL_TOKEN_SECRET=as-your-token-secret

# Anthropic API
ANTHROPIC_API_KEY=sk-ant-your-api-key

# GCP Credentials
GCP_CREDENTIALS_JSON='{"type":"service_account",...}'
GOOGLE_ACCESS_KEY_ID=your-access-key
GOOGLE_ACCESS_SECRET=your-secret-key

# PostgreSQL (for verification service)
POSTGRES_PASSWORD=your-postgres-password

# Optional: Custom endpoints
SESSION_BASE_URL=https://your-env--multicut-server-multicut-server.modal.run
AGENT_BASE_URL=https://your-env--agent-proxy-agent-proxy-api.modal.run
BENCHMARK_BASE_URL=https://your-env--benchmark-service-benchmark-api.modal.run
VERIFICATION_BASE_URL=https://your-env--verification-api-verification-api.modal.run

# Optional: Authentication
BEARER_TOKEN=your-secure-bearer-token
VERCEL_BYPASS_HEADER=your-vercel-bypass-secret
```

### Step 2: Configure Modal Secrets

```bash
# Authenticate with Modal
modal token set --token-id $MODAL_TOKEN_ID --token-secret $MODAL_TOKEN_SECRET

# Create secrets
modal secret create shortcut-secrets \
  SHORTCUT_URL=https://your-shortcut-url.ai \
  EVENT_SERVER_URL=https://your-event-server.com

modal secret create anthropic-secret \
  ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY

modal secret create gcp-model-garden-secret \
  GCP_CREDENTIALS_JSON="$GCP_CREDENTIALS_JSON" \
  POSTGRES_PASSWORD=$POSTGRES_PASSWORD \
  GOOGLE_ACCESS_KEY_ID=$GOOGLE_ACCESS_KEY_ID \
  GOOGLE_ACCESS_SECRET=$GOOGLE_ACCESS_SECRET

modal secret create github-secret \
  GITHUB_TOKEN=$GITHUB_TOKEN
```

### Step 3: Create Modal Volumes

```bash
# Create sandbox volume
modal volume create spreadsheet_orchestrator_agent_volume

# Create library cache volume
modal volume create longcut_py_volume
```

### Step 4: Configure Service URLs

**For Production**:

Edit `rl_env/envs/sheet_env/sheet_env_client.py:22-35`:

```python
DEFAULT_SESSION_URL = os.environ.get(
    "SESSION_BASE_URL",
    "https://production--multicut-server-multicut-server.modal.run"
)
DEFAULT_AGENT_URL = os.environ.get(
    "AGENT_BASE_URL",
    "https://production--agent-proxy-agent-proxy-api.modal.run/agents"
)
DEFAULT_BENCHMARK_URL = os.environ.get(
    "BENCHMARK_BASE_URL",
    "https://production--benchmark-service-benchmark-api.modal.run"
)
DEFAULT_VERIFICATION_URL = os.environ.get(
    "VERIFICATION_BASE_URL",
    "https://production--verification-api-verification-api.modal.run"
)
```

**Best Practice**: Use environment variables instead of hardcoded URLs.

---

## Modal Deployment

### Deploy Orchestrator Environment

#### Step 1: Build Library Volume

```bash
# Navigate to orchestrator directory
cd research-infra/rl_env/envs/orchestrator_env

# Build and cache libraries
modal run --env production utils/build_longcut_volume.py
```

**What this does**:
1. Clones longcut repository
2. Installs dependencies
3. Caches to Modal volume at `/mnt/latest`
4. Writes changelog

**Expected Output**:
```
Building volume...
Cloning repository...
Installing dependencies...
✅ Volume built successfully
Latest commit: abc123def
```

---

#### Step 2: Deploy Orchestrator App

```bash
# Deploy to production environment
modal deploy --env production incremental_leader_agent_modal.py
```

**What this deploys**:
- `init_sandbox` endpoint
- `execute_cell` endpoint
- `sandbox_status` endpoint
- `get_solution_patch` endpoint

**Expected Output**:
```
✅ App deployed successfully
URL: https://production--sheet-leader-env-init-sandbox.modal.run
```

**Verify Deployment**:
```bash
# Test health (init_sandbox doesn't have health endpoint, test with actual request)
curl -X POST https://production--sheet-leader-env-init-sandbox.modal.run \
  -H "Content-Type: application/json" \
  -d '{"instance_id":"test","run_id":"test","notebook_id":"main","task_id":"Task_1"}'
```

---

### Deploy Sheet Environment (No deployment needed)

Sheet environment is a client library only, no Modal deployment required.

**Installation**:
```bash
pip install -e rl_env
```

**Verify**:
```python
python -c "from rl_env.envs.sheet_env import SpreadsheetEnv; print('✅ OK')"
```

---

## Service Dependencies

### Dependency Map

```
rl_env
├── Sheet Environment
│   ├── Session Manager (required)
│   ├── Agent Proxy (required)
│   ├── Benchmark Service (optional, for from_task())
│   └── Verification Service (optional, for verify_*)
│
└── Orchestrator Environment
    ├── Modal Infrastructure (required)
    ├── Sandbox Volume (required)
    ├── Library Volume (required)
    ├── Anthropic API (required, for agent execution)
    └── GitHub API (optional, for volume building)
```

### Health Checks

#### Check Session Manager

```bash
curl https://production--multicut-server-multicut-server.modal.run/health
# Expected: {"status": "ok"}
```

#### Check Agent Proxy

```bash
curl https://production--agent-proxy-agent-proxy-api.modal.run/health
# Expected: {"status": "ok"}
```

#### Check Benchmark Service

```bash
curl https://production--benchmark-service-benchmark-api.modal.run/health
# Expected: {"status": "ok", "database_pool": {...}}
```

#### Check Verification Service

```bash
curl https://production--verification-api-verification-api.modal.run/health
# Expected: {"status": "ok"}
```

#### Check Orchestrator App

```bash
# Execute simple cell
curl -X POST https://production--sheet-leader-env-execute-cell.modal.run \
  -H "Content-Type: application/json" \
  -d '{
    "instance_id": "health_check",
    "run_id": "health_check",
    "notebook_id": "main",
    "cell_content": "print(\"OK\")"
  }'
# Expected: {"success": false, ...} (sandbox doesn't exist, but endpoint works)
```

---

### Service Availability Requirements

| Service | SLA | Fallback |
|---------|-----|----------|
| Session Manager | 99.9% | Queue requests, retry |
| Agent Proxy | 99.9% | Queue requests, retry |
| Benchmark Service | 99.5% | Cache task definitions |
| Verification Service | 99.5% | Skip verification, log |
| Modal Infrastructure | 99.95% | No fallback (critical dependency) |

---

## Monitoring & Observability

### Key Metrics to Track

#### Sheet Environment

1. **Session Setup Time**
   - Metric: `rl_env_session_setup_duration_seconds`
   - Threshold: P95 < 60s
   - Alert: P95 > 120s

2. **Code Execution Time**
   - Metric: `rl_env_code_execution_duration_seconds`
   - Threshold: P95 < 30s
   - Alert: P95 > 60s

3. **Session Setup Success Rate**
   - Metric: `rl_env_session_setup_success_rate`
   - Threshold: > 95%
   - Alert: < 90%

4. **Code Execution Success Rate**
   - Metric: `rl_env_code_execution_success_rate`
   - Threshold: > 95%
   - Alert: < 90%

5. **Verification Score Distribution**
   - Metric: `rl_env_verification_score_histogram`
   - Track: P50, P90, P99
   - Alert: P50 < 5.0 (indicates systemic issues)

#### Orchestrator Environment

1. **Sandbox Initialization Time**
   - Metric: `rl_env_sandbox_init_duration_seconds`
   - Threshold: P95 < 120s
   - Alert: P95 > 300s

2. **Cell Execution Time**
   - Metric: `rl_env_cell_execution_duration_seconds`
   - Threshold: P95 < 10s
   - Alert: P95 > 60s

3. **Sandbox Creation Success Rate**
   - Metric: `rl_env_sandbox_creation_success_rate`
   - Threshold: > 95%
   - Alert: < 90%

4. **Active Sandbox Count**
   - Metric: `rl_env_active_sandboxes`
   - Monitor: Current count
   - Alert: > 45 (approaching 50 limit)

5. **Volume Storage Usage**
   - Metric: `rl_env_volume_storage_bytes`
   - Monitor: Current usage
   - Alert: > 8GB (approaching 10GB limit)

---

### Logging Configuration

#### Application Logging

**Recommended**: Structured JSON logging

```python
import logging
import json

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_obj = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_obj)

# Configure
handler = logging.StreamHandler()
handler.setFormatter(JSONFormatter())
logging.getLogger("rl_env").addHandler(handler)
logging.getLogger("rl_env").setLevel(logging.INFO)
```

#### Log Aggregation

**Recommended Services**:
- Datadog
- CloudWatch Logs
- Elasticsearch + Kibana

**Key Log Queries**:
```
# Session setup failures
level:ERROR module:sheet_env_client function:setup

# Code execution errors
level:ERROR module:sheet_env_client function:execute_code

# Sandbox creation failures
level:ERROR module:incremental_leader_agent_modal function:init_sandbox

# Verification errors
level:ERROR module:sheet_env_client function:verify_with_bytes
```

---

### Distributed Tracing

**Recommended**: OpenTelemetry

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Configure
trace.set_tracer_provider(TracerProvider())
tracer = trace.get_tracer(__name__)

# Add to key functions
@tracer.start_as_current_span("execute_code")
async def execute_code(self, code: str):
    span = trace.get_current_span()
    span.set_attribute("code_length", len(code))
    # ... execution ...
    span.set_attribute("execution_status", result["content"]["status"])
    return result
```

---

## Performance Tuning

### Sheet Environment Optimization

#### 1. Connection Pooling

**Current**: Single httpx.AsyncClient per instance

**Optimization**:
```python
# Use shared client with connection pooling
import httpx

_shared_client = httpx.AsyncClient(
    limits=httpx.Limits(
        max_connections=100,
        max_keepalive_connections=20
    ),
    timeout=httpx.Timeout(30.0)
)
```

#### 2. Concurrent Execution

**Current**: Sequential await

**Optimization**:
```python
# Execute multiple independent operations in parallel
import asyncio

results = await asyncio.gather(
    env1.execute_code(code1),
    env2.execute_code(code2),
    env3.execute_code(code3),
)
```

#### 3. Checkpoint Caching

**Current**: Download checkpoint every time

**Optimization**:
```python
# Cache checkpoints locally
checkpoint_cache = {}

async def get_checkpoint_cached(env, checkpoint_id):
    if checkpoint_id not in checkpoint_cache:
        checkpoint_cache[checkpoint_id] = await env.get_checkpoint(checkpoint_id)
    return checkpoint_cache[checkpoint_id]
```

---

### Orchestrator Environment Optimization

#### 1. Sandbox Reuse

**Current**: Create new sandbox per task

**Optimization**:
```python
# Reuse sandbox for multiple tasks
sandbox_registry_cache = {}

def get_or_create_sandbox(instance_id):
    if instance_id in sandbox_registry_cache:
        return sandbox_registry_cache[instance_id]
    else:
        sandbox = create_sandbox(instance_id)
        sandbox_registry_cache[instance_id] = sandbox
        return sandbox
```

#### 2. Volume Preloading

**Current**: Load libraries on first import

**Optimization**:
```python
# Preload common libraries in image
# Add to modal_image.py:build_sandbox_image()
.pip_install(
    "pandas",
    "numpy",
    "openpyxl",
    # ... other common libraries
)
```

#### 3. Kernel Manager Optimization

**Current**: Start kernel on first execution

**Optimization**:
```python
# Pre-warm kernel in init_sandbox
# Add to incremental_leader_agent_modal.py:init_sandbox()
await kernel_manager.warm_kernel(notebook_id)
```

---

### Resource Limits

#### Sheet Environment

| Resource | Limit | Recommendation |
|----------|-------|----------------|
| Concurrent Sessions | 50 | Use connection pooling |
| Session Duration | 2 hours | Implement auto-cleanup |
| Code Execution Timeout | 300s | Increase for complex tasks |
| HTTP Timeout | 30s | Increase for slow networks |

#### Orchestrator Environment

| Resource | Limit | Recommendation |
|----------|-------|----------------|
| Concurrent Sandboxes | 50 | Implement queuing |
| Sandbox CPU | 1.0 core | Increase for CPU-heavy tasks |
| Sandbox Memory | 10GB | Increase for large data |
| Sandbox Timeout | 3600s | Increase for long-running experiments |
| Volume Storage | 10GB | Implement cleanup policy |

**Configure in `config.py`**:
```python
SANDBOX_CPU = float(os.environ.get("SANDBOX_CPU", "1.0"))
SANDBOX_MEMORY = int(os.environ.get("SANDBOX_MEMORY", "10240"))
SANDBOX_TIMEOUT = int(os.environ.get("SANDBOX_TIMEOUT", "3600"))
```

---

## Disaster Recovery

### Backup Strategy

#### Modal Volumes

**Backup Schedule**: Daily

```bash
# Backup script
#!/bin/bash
DATE=$(date +%Y%m%d)

# Backup sandbox volume
modal volume get spreadsheet_orchestrator_agent_volume \
  --output /backups/sandbox_volume_${DATE}.tar.gz

# Backup library volume
modal volume get longcut_py_volume \
  --output /backups/library_volume_${DATE}.tar.gz

# Upload to S3/GCS
aws s3 cp /backups/sandbox_volume_${DATE}.tar.gz s3://your-backup-bucket/
```

**Retention**: 30 days

---

#### Configuration Backup

**Backup**:
- Modal secrets (export keys, not values)
- Environment variables (.env file)
- Service URLs
- Deployment scripts

**Storage**: Git repository (encrypted)

---

### Recovery Procedures

#### Scenario 1: Modal Volume Corruption

```bash
# 1. Stop all running sandboxes
modal app stop sheet_leader_env

# 2. Delete corrupted volume
modal volume delete spreadsheet_orchestrator_agent_volume

# 3. Create new volume
modal volume create spreadsheet_orchestrator_agent_volume

# 4. Restore from backup
modal volume put spreadsheet_orchestrator_agent_volume \
  --file /backups/sandbox_volume_20251020.tar.gz

# 5. Restart app
modal deploy --env production incremental_leader_agent_modal.py
```

---

#### Scenario 2: Service Dependency Outage

**Session Manager Down**:
```python
# Implement retry logic with exponential backoff
import asyncio

async def setup_with_retry(env, max_retries=3):
    for attempt in range(max_retries):
        try:
            success = await env.setup(timeout_seconds=180)
            if success:
                return True
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt * 5  # 5s, 10s, 20s
                print(f"Setup failed, retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)
            else:
                raise
    return False
```

**Benchmark Service Down**:
```python
# Cache task definitions locally
import json
from pathlib import Path

TASK_CACHE_DIR = Path("/tmp/task_cache")

async def get_task_definition_cached(task_id):
    cache_file = TASK_CACHE_DIR / f"{task_id}.json"

    if cache_file.exists():
        return json.loads(cache_file.read_text())

    try:
        task_def = await benchmark_client.get_task_definition(task_id)
        TASK_CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps(task_def))
        return task_def
    except Exception:
        # Use cached version if service down
        if cache_file.exists():
            return json.loads(cache_file.read_text())
        raise
```

---

#### Scenario 3: Modal Infrastructure Outage

**No immediate fallback** - Modal is critical dependency

**Mitigation**:
1. Monitor Modal status page: https://modal.com/status
2. Have fallback compute environment (AWS Lambda, GCP Cloud Run)
3. Queue tasks for retry when Modal recovers

---

### Rollback Procedures

#### Orchestrator App Rollback

```bash
# 1. List recent deployments
modal app list-deployments sheet_leader_env

# 2. Rollback to specific deployment
modal app rollback sheet_leader_env --deployment-id abc123

# 3. Verify
curl https://production--sheet-leader-env-init-sandbox.modal.run
```

#### Sheet Environment Rollback

```bash
# 1. Checkout previous version
git checkout v1.0.0

# 2. Reinstall
pip install -e rl_env --force-reinstall

# 3. Verify
python -c "from rl_env.envs.sheet_env import SpreadsheetEnv; print('OK')"
```

---

## Security Checklist

### Pre-Deployment

- [ ] All secrets stored in Modal secrets (not in code)
- [ ] Environment variables use secure values (not defaults)
- [ ] Bearer tokens rotated from default values
- [ ] GCP service account has minimal permissions
- [ ] PostgreSQL password is strong (16+ characters)
- [ ] Network access restricted (no public IPs if possible)
- [ ] HTTPS only (no HTTP endpoints)

### Post-Deployment

- [ ] Health checks passing for all services
- [ ] Logs not exposing secrets
- [ ] Authentication working (bearer token validated)
- [ ] Rate limiting configured
- [ ] Monitoring alerts configured
- [ ] Backup schedule verified
- [ ] Disaster recovery tested

### Ongoing

- [ ] Monthly secret rotation
- [ ] Quarterly security audit
- [ ] Dependency updates (patch vulnerabilities)
- [ ] Access review (remove unused accounts)
- [ ] Log review (check for suspicious activity)

---

## Production Readiness Checklist

### Infrastructure

- [ ] Modal production tier account
- [ ] GCP project with billing enabled
- [ ] Anthropic API key with sufficient quota
- [ ] All volumes created and backed up
- [ ] All secrets configured
- [ ] Service dependencies healthy

### Deployment

- [ ] Orchestrator app deployed to production environment
- [ ] Sheet environment installed on all client machines
- [ ] Service URLs configured correctly
- [ ] Environment variables set
- [ ] Deployment documentation up to date

### Monitoring

- [ ] Logging configured and aggregated
- [ ] Metrics instrumentation added
- [ ] Dashboards created
- [ ] Alerts configured
- [ ] On-call rotation established

### Reliability

- [ ] Retry logic implemented
- [ ] Timeout tuning completed
- [ ] Connection pooling configured
- [ ] Health checks passing
- [ ] Backup schedule configured
- [ ] Disaster recovery tested

### Security

- [ ] Secrets audit completed
- [ ] Authentication enabled
- [ ] Network security configured
- [ ] Log scrubbing verified
- [ ] Security checklist completed

---

## Next Steps

After deployment:

1. **Monitor**: Watch metrics and logs for first 48 hours
2. **Tune**: Adjust timeouts, limits based on production load
3. **Document**: Update runbooks with production-specific details
4. **Test**: Run disaster recovery drills monthly
5. **Iterate**: Continuously improve based on production feedback

---

**Questions?** Contact the Engineering Infrastructure team or DevOps.

**See Also**:
- [Architecture Guide](ARCHITECTURE.md)
- [API Reference](API_REFERENCE.md)
- [Production Gaps](PRODUCTION_GAPS.md) - Critical issues to address
