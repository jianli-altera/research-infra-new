# API Server

The API server is the control plane that manages the state of all VMs and sessions. It provides RESTful HTTP endpoints and SSE streaming for real-time updates.

**Located in**: `servers/api_server/`

## Components

### API Route Structure

The API is organized into two main categories following Kubernetes patterns:

1. **User-Facing Routes**: For managing VMs and sessions (CRUD operations)
2. **Internal Routes**: For cutlet/agent communication (heartbeats, watch streams)

**Why separate routes?**

- **Security**: Internal routes can have different authentication/authorization in the future
- **Rate Limiting**: Different limits for user operations vs agent heartbeats
- **Documentation**: Clearer separation in API docs (users don't see internal endpoints)
- **Evolution**: Internal APIs can change without affecting user-facing APIs
- **Kubernetes Pattern**: Similar to how kubelet uses different APIs than kubectl

### User-Facing Routes

#### VM Routes (`/vms/*`)

Located in `vm_routes.py`

**User Operations** (for operators/users):

- `POST /vms` - Create VM entry (manual registration)
- `GET /vms/{vm_id}` - Get VM status
- `GET /vms` - List all VMs with liveness info
- `POST /vms/{vm_id}/start` - Start VM
- `POST /vms/{vm_id}/stop` - Stop VM
- `DELETE /vms/{vm_id}` - Delete VM

#### Session Routes (`/sessions/*`)

Located in `session_routes.py`

**User Operations** (for operators/users):

- `POST /sessions` - Create session (manual or automatic placement)
  - With `vm_id`: Direct placement (returns 201 Created)
  - Without `vm_id`: Enqueue for scheduler (returns 202 Accepted)
- `GET /sessions/{session_id}` - Get session status
- `GET /sessions` - List all sessions (optional `vm_id` filter)
- `POST /sessions/{session_id}/activate` - Activate session
- `POST /sessions/{session_id}/stop` - Stop session
- `DELETE /sessions/{session_id}` - Delete session

### Internal Routes (`/internal/v1/*`)

Located in `internal_routes.py`

These routes are used exclusively by cutlets (VM agents) for:

- Heartbeats (node and session liveness)
- Status reports (detailed metadata)
- Watch streams (session assignments)

#### Node Internal Routes (`/internal/v1/nodes/*`)

**Cutlet → API Server** (internal only):

- `PUT /internal/v1/nodes/{vm_id}/lease` - VM heartbeat (auto-creates VM if not exists)
- `POST /internal/v1/nodes/{vm_id}/status` - Periodic status report with metadata
- `GET /internal/v1/nodes/{vm_id}/watch` - SSE watch endpoint for session events

**Self-Reporting**: The VM lease endpoint auto-creates VM entries on first heartbeat, enabling VMs to self-register without explicit registration calls.

#### Session Internal Routes (`/internal/v1/sessionss/*`)

**CutletSession → API Server** (internal only):

- `PUT /internal/v1/sessionss/{session_id}/lease` - Session heartbeat
- `POST /internal/v1/sessionss/{session_id}/status` - Periodic status report with metadata

**Liveness Detection**: If CutletSession receives 404 on lease endpoint, it stops itself (session was deleted).

#### Agent Routes (`/agent/*`)

Located in `agent_routes.py`

Future: Agent-specific endpoints for Excel/Sheets operations

### Data Stores

Located in `data_stores.py`

#### vm_store

In-memory dict of VM state:

```python
{
  "vm_id": {
    "vm_id": str,
    "status": "creating" | "running" | "stopped" | "terminated",
    "instance_type": str,
    "region": str,
    "created_at": str,  # ISO timestamp
    "last_lease": str,  # Heartbeat timestamp
    "last_status_report": str,  # Full status report timestamp
    "sessions": [session_id, ...]
  }
}
```

**Liveness**: VM is "alive" if `(now - last_lease) <= vm_lease_ttl` (40 seconds)

#### session_store

In-memory dict of session state:

```python
{
  "session_id": {
    "session_id": str,
    "vm_id": str,
    "status": "creating" | "active" | "idle" | "stopped",
    "spreadsheet_type": "excel" | "sheets",
    "created_at": str,  # ISO timestamp
    "last_lease": str,  # Heartbeat timestamp
    "last_status_report": str  # Status report timestamp
  }
}
```

**Liveness**: Session is "alive" if `(now - last_lease) <= session_lease_ttl` (30 seconds)

### Event Queue

Located in `event_queue.py`

#### Watch Subscribers

SSE streaming infrastructure for real-time session events:

```python
watch_subscribers = {}  # vm_id -> list[asyncio.Queue]
```

- **Purpose**: Broadcasts session lifecycle events to cutlets
- **Function**: `notify_watch_subscribers(vm_id, event)` - sends events to all subscribers
- **Events**: START, STOP, MODIFIED, DELETED

#### Scheduler Queue

Session placement request queue:

```python
scheduler_queue = asyncio.Queue()
```

- **Purpose**: Queues session creation requests for scheduler
- **Function**: `enqueue_session_request(session_request)` - adds to queue
- **Consumer**: Scheduler dequeues and processes requests

## Configuration

### Timeouts

```python
# VM liveness
vm_lease_ttl = 40  # seconds
vm_status_report_interval = 60  # seconds

# Session liveness
session_lease_ttl = 30  # seconds
session_status_report_interval = 60  # seconds
```

### Environment Variables

- `PORT`: Server port (default: 8000)
- `LOG_LEVEL`: Logging level (default: INFO)

## Startup

The API server uses FastAPI lifespan context manager to:

1. Start scheduler in background asyncio task
2. Accept HTTP requests on all routes
3. Gracefully shutdown scheduler on server stop

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting scheduler...")
    scheduler_task = asyncio.create_task(scheduler.start())

    yield

    # Shutdown
    logger.info("Stopping scheduler...")
    await scheduler.stop()
    scheduler_task.cancel()
```

## API Endpoints

### Health Check

- `GET /` - Returns service info and timestamp
- `GET /health` - Returns `{"status": "ok"}`

### OpenAPI Documentation

Interactive API docs available at:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Two-Tier Heartbeat System

### Lease (Frequent)

Lightweight heartbeat for liveness detection:

- **VM lease**: `PUT /internal/v1/nodes/{vm_id}/lease` every 10s, TTL 40s
- **Session lease**: `PUT /internal/v1/sessionss/{session_id}/lease` every 10s, TTL 30s
- **Payload**: Just timestamps, minimal data
- **Purpose**: Quick liveness detection
- **Sent by**: Cutlet (VM lease) and CutletSession (session lease)

### Status Report (Periodic)

Detailed metadata for monitoring:

- **VM status**: `POST /internal/v1/nodes/{vm_id}/status` every 60s
- **Session status**: `POST /internal/v1/sessionss/{session_id}/status` every 60s
- **Payload**: System metrics, resource usage, custom metadata
- **Purpose**: Monitoring and debugging
- **Not used for**: Liveness decisions

## Concurrency

- **FastAPI**: Async/await with uvicorn ASGI server
- **Scheduler**: Background asyncio task
- **Watch subscribers**: Multiple concurrent SSE streams
- **Thread-safe**: All operations use asyncio primitives

## Error Handling

### VM Not Found (404)

- VM lease endpoint auto-creates VM entry
- Other endpoints return 404 error

### Session Not Found (404)

- Returns 404 error
- CutletSession stops itself when receiving 404 on lease

### No VMs Available

- Session creation with scheduler returns 202 Accepted
- Scheduler requeues request until VM available

## Future Enhancements

### Persistence

- Replace in-memory stores with PostgreSQL
- State survives restarts
- Enable horizontal scaling

### High Availability

- Multiple API server replicas
- Shared database for state
- Load balancer for traffic distribution

### Observability

- Prometheus metrics endpoint
- Structured logging
- Request tracing (OpenTelemetry)

### Security

- TLS/HTTPS
- Authentication (OAuth2, JWT)
- Rate limiting
- CORS configuration
