# Future Enhancements

This document outlines planned enhancements and roadmap for the Multicut system.

## Table of Contents

- [Persistence](#persistence)
- [Advanced Scheduling](#advanced-scheduling)
- [High Availability](#high-availability)
- [Observability](#observability)
- [Security](#security)
- [Scheduler Improvements](#scheduler-improvements)
- [Performance](#performance)
- [Developer Experience](#developer-experience)

## Persistence

### Problem

Current MVP uses in-memory stores:

- All state lost on API server restart
- Cannot scale horizontally (shared state)
- No transaction support
- No audit trail

### Solution

Replace in-memory stores with PostgreSQL:

**Database Schema**:

```sql
CREATE TABLE vms (
    vm_id VARCHAR(255) PRIMARY KEY,
    status VARCHAR(50) NOT NULL,
    instance_type VARCHAR(100),
    region VARCHAR(100),
    created_at TIMESTAMP NOT NULL,
    last_lease TIMESTAMP,
    last_status_report TIMESTAMP,
    metadata JSONB
);

CREATE INDEX idx_vms_status ON vms(status);
CREATE INDEX idx_vms_last_lease ON vms(last_lease);

CREATE TABLE sessions (
    session_id VARCHAR(255) PRIMARY KEY,
    vm_id VARCHAR(255) NOT NULL REFERENCES vms(vm_id),
    status VARCHAR(50) NOT NULL,
    spreadsheet_type VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    last_lease TIMESTAMP,
    last_status_report TIMESTAMP,
    metadata JSONB
);

CREATE INDEX idx_sessions_vm_id ON sessions(vm_id);
CREATE INDEX idx_sessions_status ON sessions(status);
CREATE INDEX idx_sessions_last_lease ON sessions(last_lease);
```

**Benefits**:

- State survives restarts
- Enable horizontal scaling
- Transaction support for consistency
- Audit trail with timestamps
- Query capabilities for monitoring

**Implementation**:

- Use SQLAlchemy ORM
- Async database driver (asyncpg)
- Connection pooling
- Retry logic for transient failures

**Migration Path**:

1. Add database as optional (env var `DATABASE_URL`)
2. Implement database backend alongside in-memory
3. Feature flag to switch between backends
4. Deprecate in-memory storage

## Advanced Scheduling

### Resource-Aware Scheduling

**Current**: Round-robin (ignores resources)

**Future**: Consider VM resources before placement

**Algorithm**:

```python
def _select_vm_resource_aware(self, required_cpu: int, required_memory: int):
    """Select VM with sufficient resources"""
    # Filter VMs with sufficient resources
    candidates = []
    for vm_id, vm_data in vm_store.items():
        if vm_data["status"] == "running":
            available_cpu = vm_data.get("available_cpu", 0)
            available_memory = vm_data.get("available_memory", 0)
            if available_cpu >= required_cpu and available_memory >= required_memory:
                candidates.append((vm_id, available_cpu, available_memory))

    if not candidates:
        return None

    # Select VM with most available resources (bin packing)
    # Or VM with least load (spreading)
    selected = max(candidates, key=lambda x: (x[1], x[2]))
    return selected[0]
```

**Requirements**:

- VMs report resource usage in status reports
- Sessions specify resource requirements
- Scheduler considers resources when placing

### Anti-Affinity Scheduling

**Goal**: Spread sessions across VMs for high availability

**Use Case**: Don't place sessions from same user on same VM

**Algorithm**:

```python
def _select_vm_anti_affinity(self, session_labels: dict):
    """Avoid placing sessions with same label on same VM"""
    # Get sessions with same labels
    conflicting_sessions = [
        s for s in session_store.values()
        if s.get("labels", {}).get("user_id") == session_labels.get("user_id")
    ]

    # Get VMs with conflicting sessions
    conflicting_vms = {s["vm_id"] for s in conflicting_sessions}

    # Select VM without conflicting sessions
    for vm_id, vm_data in vm_store.items():
        if vm_data["status"] == "running" and vm_id not in conflicting_vms:
            return vm_id

    # If all VMs have conflicts, select VM with fewest conflicts
    vm_conflict_counts = {}
    for vm_id in vm_store.keys():
        vm_conflict_counts[vm_id] = sum(
            1 for s in conflicting_sessions if s["vm_id"] == vm_id
        )
    return min(vm_conflict_counts, key=vm_conflict_counts.get)
```

### Custom Scheduling Policies

**Goal**: User-defined scheduling constraints and preferences

**Example**:

```python
class SchedulingPolicy:
    def filter_vms(self, vms: list) -> list:
        """Filter VMs based on constraints"""
        pass

    def score_vms(self, vms: list) -> dict:
        """Score VMs based on preferences"""
        pass

# Usage
policy = SchedulingPolicy()
policy.add_constraint(RegionConstraint(regions=["us-west-1", "us-west-2"]))
policy.add_preference(LoadPreference(weight=0.7))
policy.add_preference(CostPreference(weight=0.3))

scheduler = Scheduler(algorithm=CustomAlgorithm(policy))
```

### Multiple Scheduling Algorithms

**Goal**: Pluggable scheduling algorithms

**Implementation**:

```python
class SchedulingAlgorithm(ABC):
    @abstractmethod
    def select_vm(self, session_request: dict) -> Optional[str]:
        pass

class RoundRobinAlgorithm(SchedulingAlgorithm):
    def select_vm(self, session_request: dict) -> Optional[str]:
        # Round-robin implementation
        pass

class ResourceAwareAlgorithm(SchedulingAlgorithm):
    def select_vm(self, session_request: dict) -> Optional[str]:
        # Resource-aware implementation
        pass

# Configure via environment variable
algorithm_name = os.getenv("SCHEDULING_ALGORITHM", "round-robin")
algorithm = get_algorithm(algorithm_name)
scheduler = Scheduler(algorithm=algorithm)
```

## High Availability

### Multiple Scheduler Replicas

**Current**: Single scheduler instance (single point of failure)

**Future**: Multiple scheduler replicas with leader election

**Implementation**:

- Use distributed lock (Redis, etcd, PostgreSQL)
- Leader election algorithm (Raft, Paxos)
- Only leader processes scheduler queue
- Followers monitor leader health and take over if needed

**Example (using Redis)**:

```python
import redis
import uuid

class DistributedScheduler:
    def __init__(self):
        self.redis = redis.Redis()
        self.instance_id = str(uuid.uuid4())
        self.lease_key = "scheduler:leader:lease"
        self.lease_ttl = 10  # seconds

    async def run(self):
        while True:
            if await self._acquire_lease():
                # This instance is the leader
                await self._schedule_loop()
            else:
                # This instance is a follower
                await asyncio.sleep(1)

    async def _acquire_lease(self):
        """Acquire leader lease"""
        success = self.redis.set(
            self.lease_key,
            self.instance_id,
            nx=True,  # Only if not exists
            ex=self.lease_ttl  # TTL
        )
        if success:
            logger.info(f"Acquired leader lease: {self.instance_id}")
            return True

        # Check if we are the current leader
        current_leader = self.redis.get(self.lease_key)
        if current_leader == self.instance_id:
            # Renew lease
            self.redis.expire(self.lease_key, self.lease_ttl)
            return True

        return False
```

### API Server Horizontal Scaling

**Current**: Stateful API server (in-memory stores)

**Future**: Stateless API server with shared database

**Requirements**:

- Persistent storage (PostgreSQL)
- Distributed scheduler queue (Redis, RabbitMQ)
- Shared watch subscriber registry
- Load balancer for traffic distribution

**Architecture**:

```
                    Load Balancer
                          │
        ┌─────────────────┼─────────────────┐
        │                 │                 │
        ▼                 ▼                 ▼
  API Server 1      API Server 2      API Server 3
        │                 │                 │
        └─────────────────┼─────────────────┘
                          │
                          ▼
                    PostgreSQL
                  (shared state)
```

### Health Checks and Auto-Recovery

**Goal**: Automatic detection and recovery from failures

**Components**:

1. **Liveness Probes**: Detect if component is running
2. **Readiness Probes**: Detect if component can serve traffic
3. **Auto-restart**: Restart failed components
4. **Circuit Breakers**: Prevent cascading failures

**Kubernetes Health Probes**:

```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 30
  periodSeconds: 10
  failureThreshold: 3

readinessProbe:
  httpGet:
    path: /ready
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 5
  failureThreshold: 2
```

## Observability

### Prometheus Metrics

**Goal**: Export metrics for monitoring and alerting

**API Server Metrics**:

```python
from prometheus_client import Counter, Histogram, Gauge

# Counters
http_requests_total = Counter(
    "multicut_api_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

# Histograms
request_duration = Histogram(
    "multicut_api_request_duration_seconds",
    "Request latency",
    ["method", "endpoint"]
)

# Gauges
active_vms = Gauge("multicut_vms_total", "Number of VMs", ["status"])
active_sessions = Gauge("multicut_sessions_total", "Number of sessions", ["status"])
scheduler_queue_size = Gauge("multicut_scheduler_queue_size", "Scheduler queue depth")
```

**Cutlet Metrics**:

```python
heartbeat_duration = Histogram(
    "multicut_cutlet_heartbeat_duration_seconds",
    "Heartbeat latency"
)

active_sessions = Gauge(
    "multicut_cutlet_active_sessions",
    "Active sessions on this VM"
)

watch_reconnections = Counter(
    "multicut_cutlet_watch_reconnections_total",
    "Watch stream reconnections"
)
```

### Structured Logging

**Goal**: Machine-readable logs with correlation IDs

**Implementation**:

```python
import structlog

logger = structlog.get_logger()

# Add correlation ID to all logs in request
logger = logger.bind(
    request_id=request.headers.get("X-Request-ID"),
    vm_id=vm_id,
    session_id=session_id
)

logger.info(
    "session_scheduled",
    vm_id=vm_id,
    session_id=session_id,
    algorithm="round-robin"
)
```

**Output**:

```json
{
  "timestamp": "2024-01-15T10:30:00Z",
  "level": "info",
  "event": "session_scheduled",
  "request_id": "abc123",
  "vm_id": "vm-hostname",
  "session_id": "session-xyz",
  "algorithm": "round-robin"
}
```

### Distributed Tracing

**Goal**: Trace requests across components

**Implementation** (OpenTelemetry):

```python
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

# Instrument FastAPI
FastAPIInstrumentor.instrument_app(app)

# Create custom spans
tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("schedule_session") as span:
    span.set_attribute("vm_id", vm_id)
    span.set_attribute("session_id", session_id)
    await self._schedule_session(session_request)
```

### Grafana Dashboards

**Dashboards**:

1. System Overview (VMs, sessions, requests)
2. Scheduler Performance (queue depth, placement time)
3. VM Health (heartbeats, liveness)
4. Session Metrics (spawn time, lifetime)
5. Error Rates (by component)

## Security

### TLS/HTTPS

**Goal**: Encrypt all communications

**Implementation**:

- Generate TLS certificates (Let's Encrypt, internal CA)
- Configure uvicorn with TLS
- Update cutlet to use HTTPS

**uvicorn with TLS**:

```python
uvicorn.run(
    app,
    host="0.0.0.0",
    port=8443,
    ssl_keyfile="/path/to/key.pem",
    ssl_certfile="/path/to/cert.pem"
)
```

### Authentication/Authorization

**Goal**: Secure API endpoints

**Implementation** (OAuth2 + JWT):

```python
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401)
        return username
    except JWTError:
        raise HTTPException(status_code=401)

@app.get("/sessions")
async def list_sessions(user: str = Depends(get_current_user)):
    # Only return sessions for this user
    return filter_sessions_by_user(user)
```

### VM Identity with Certificates

**Goal**: Authenticate VMs using mTLS

**Implementation**:

- Issue client certificates to each VM
- Verify client certificate on API server
- Extract VM ID from certificate CN/SAN

### Secret Management

**Goal**: Secure storage for sensitive configuration

**Options**:

1. HashiCorp Vault
2. AWS Secrets Manager
3. Kubernetes Secrets

**Example** (Vault):

```python
import hvac

client = hvac.Client(url='https://vault:8200')
secret = client.secrets.kv.v2.read_secret_version(path='multicut/api-key')
api_key = secret['data']['data']['key']
```

## Scheduler Improvements

### Decouple from API Server

**Goal**: Run scheduler as separate service

**Benefits**:

- Independent scaling
- Fault isolation
- Easier testing
- Can restart without affecting API

**Architecture**:

```
API Server                  Scheduler Service
    │                              │
    │  Enqueue session             │
    ├─────────────────────────────>│
    │                              │
    │                              │ Dequeue from
    │                              │ Redis queue
    │                              │
    │                              │ Select VM
    │                              │
    │  Create session via API      │
    │<─────────────────────────────┤
    │                              │
```

**Implementation**:

- Move scheduler to separate process/container
- Use Redis/RabbitMQ for queue
- Scheduler calls API server REST API to create sessions

## Performance

### Caching

**Goal**: Reduce database load

**Implementation**:

- Redis cache for frequently accessed data
- Cache VM status (TTL based on lease interval)
- Cache session status
- Invalidate on updates

**Example**:

```python
import redis

cache = redis.Redis()

async def get_vm(vm_id: str):
    # Check cache first
    cached = cache.get(f"vm:{vm_id}")
    if cached:
        return json.loads(cached)

    # Fetch from database
    vm = await db.fetch_vm(vm_id)

    # Cache for 10 seconds
    cache.setex(f"vm:{vm_id}", 10, json.dumps(vm))

    return vm
```

### Connection Pooling

**Goal**: Reuse HTTP connections

**Implementation**:

- Configure httpx with connection limits
- Reuse SSL sessions
- Keep-alive connections

**Example**:

```python
limits = httpx.Limits(
    max_connections=100,
    max_keepalive_connections=20
)
client = httpx.AsyncClient(limits=limits)
```

### Batch Operations

**Goal**: Reduce API calls

**Implementation**:

- Batch session creation
- Bulk status updates
- Aggregate heartbeats

**Example**:

```python
@app.post("/sessions/batch")
async def create_sessions_batch(requests: list[SessionCreateRequest]):
    results = []
    for req in requests:
        result = await create_session(req)
        results.append(result)
    return results
```

## Developer Experience

### CLI Tool

**Goal**: Command-line interface for management

**Example**:

```bash
# List VMs
multicut vm list

# Create session
multicut session create --vm vm-hostname

# Watch logs
multicut logs --follow --component cutlet

# Health check
multicut health
```

### Web Dashboard

**Goal**: Web UI for monitoring and management

**Features**:

- VM list with status
- Session list with filtering
- Real-time metrics
- Log viewer
- Manual session creation
- Configuration management

### Testing Framework

**Goal**: Comprehensive test suite

**Components**:

1. Unit tests (pytest)
2. Integration tests (API server + mock cutlet)
3. End-to-end tests (full system)
4. Load tests (locust)
5. Chaos tests (simulate failures)

**Example**:

```python
@pytest.mark.asyncio
async def test_schedule_session():
    # Create VM
    vm = await create_vm("test-vm")

    # Request session
    response = await create_session(session_id="test", vm_id=None)
    assert response.status_code == 202

    # Wait for scheduling
    await asyncio.sleep(1)

    # Verify session created
    session = await get_session("test")
    assert session["vm_id"] == "test-vm"
```
