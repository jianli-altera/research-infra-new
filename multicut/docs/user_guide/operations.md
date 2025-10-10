# Operations Guide

This document covers deployment, configuration, error handling, and operational aspects of the Multicut system.

## Table of Contents

- [Deployment](#deployment)
- [Configuration](#configuration)
- [Error Handling](#error-handling)
- [Concurrency Model](#concurrency-model)
- [Monitoring](#monitoring)
- [Troubleshooting](#troubleshooting)

## Deployment

### Development

Start the system locally for development:

```bash
# Start API server (includes scheduler)
python -m multicut.servers.api_server.main

# Start cutlet on VM (in separate terminal)
python -m multicut.cutlet.main
```

**Prerequisites**:

- Python 3.11+
- `pip install -r requirements.txt`
- API server accessible from cutlet

### Production

\*\*Going to deploy this to Modal

**Key Points**:

- Multiple replicas for HA (requires shared database)
- Health check endpoints: `/health`
- Load balancer for traffic distribution
- Environment variables for configuration

#### Cutlet Deployment

Install as Windows service on each VM:

**Using NSSM (Non-Sucking Service Manager)**:

```powershell
# Download nssm from https://nssm.cc/

# Install service
nssm install Multicut-Cutlet "C:\Python311\python.exe" "-m" "multicut.cutlet.main"

# Set working directory
nssm set Multicut-Cutlet AppDirectory "C:\multicut"

# Set environment variables
nssm set Multicut-Cutlet AppEnvironmentExtra "API_SERVER_URL=https://api.multicut.com"

# Configure auto-restart
nssm set Multicut-Cutlet AppExit Default Restart
nssm set Multicut-Cutlet AppRestartDelay 5000

# Start service
nssm start Multicut-Cutlet

# Check status
nssm status Multicut-Cutlet
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable multicut-cutlet
sudo systemctl start multicut-cutlet
sudo systemctl status multicut-cutlet
```

## Configuration

### Environment Variables

#### API Server

| Variable    | Description                                 | Default   | Required |
| ----------- | ------------------------------------------- | --------- | -------- |
| `PORT`      | Server port                                 | `8000`    | No       |
| `LOG_LEVEL` | Logging level (DEBUG, INFO, WARNING, ERROR) | `INFO`    | No       |
| `HOST`      | Bind host                                   | `0.0.0.0` | No       |

#### Cutlet

| Variable                 | Description                          | Default                 | Required |
| ------------------------ | ------------------------------------ | ----------------------- | -------- |
| `API_SERVER_URL`         | API server URL                       | `http://localhost:8000` | Yes      |
| `VM_ID`                  | VM identifier                        | `vm-{hostname}`         | No       |
| `VM_LEASE_INTERVAL`      | VM heartbeat interval (seconds)      | `10`                    | No       |
| `SESSION_LEASE_INTERVAL` | Session heartbeat interval (seconds) | `10`                    | No       |
| `MAX_WORKERS`            | Thread pool size (None = unlimited)  | `None`                  | No       |
| `LOG_LEVEL`              | Logging level                        | `INFO`                  | No       |

### Timeouts

#### VM Liveness

```python
vm_lease_ttl = 40  # seconds
vm_status_report_interval = 60  # seconds
```

- VM sends heartbeat every 10 seconds
- VM considered alive if heartbeat within 40 seconds
- Status reports expected every 60 seconds (not used for liveness)

#### Session Liveness

```python
session_lease_ttl = 30  # seconds
session_status_report_interval = 60  # seconds
```

- Session sends heartbeat every 10 seconds
- Session considered alive if heartbeat within 30 seconds
- Status reports expected every 60 seconds

### Logging

Configure log level via environment variable:

```bash
# API Server
export LOG_LEVEL=DEBUG

# Cutlet
export LOG_LEVEL=INFO
```

Log levels:

- `DEBUG`: Verbose logging (heartbeats, watch events)
- `INFO`: Standard operational messages
- `WARNING`: Warnings and retries
- `ERROR`: Errors with tracebacks

## Error Handling

### VM Lease Failures

**Symptom**: Cutlet cannot send VM heartbeat

**Behavior**:

- Cutlet logs error but continues running
- No explicit retry logic (next heartbeat will retry)
- API server marks VM as dead after TTL expires (40s)

**Example**:

```
ERROR - Error sending VM lease: Connection refused
```

**Resolution**:

- Check API server is running and accessible
- Verify network connectivity
- Check API_SERVER_URL configuration

### Session Watch Disconnection

**Symptom**: SSE watch stream disconnects

**Behavior**:

- Cutlet reconnects with exponential backoff + jitter (2-6 seconds)
- Existing sessions continue running during disconnection
- Initial sync on reconnect catches up missed events

**Example**:

```
ERROR - Error in session watch stream: Connection lost
INFO - Reconnecting to watch stream (retry in 3.5s)
```

**Resolution**:

- Usually auto-recovers
- Check for network issues if repeated disconnections
- Monitor cutlet logs for reconnection success

### No VMs Available

**Symptom**: Scheduler cannot find available VM

**Behavior**:

- Scheduler requeues session request
- Waits 2 seconds before retry
- Continues until VM becomes available
- Client receives 202 Accepted (async operation)

**Example**:

```
ERROR - No available VMs to schedule session xyz - requeueing
```

**Resolution**:

- Start more VMs
- Check VM heartbeats are reaching API server
- Verify VMs have status="running"

### Session Lease 404

**Symptom**: CutletSession receives 404 when sending heartbeat

**Behavior**:

- CutletSession stops itself
- Assumes session was deleted by API server
- Cutlet cleans up from session_monitors dict

**Example**:

```
WARNING - Session xyz not found - stopping monitor
```

**Resolution**:

- Normal if session was explicitly deleted
- Check API server logs if unexpected

### API Server Restart

**Symptom**: API server restarts (in-memory stores cleared)

**Behavior**:

- In-memory stores cleared (all state lost)
- Cutlets self-report via heartbeat (VMs recreated)
- Sessions lost (need persistent storage)
- Watch streams reconnect automatically

**Example**:

```
INFO - Auto-creating VM entry for vm-hostname on first heartbeat
```

**Resolution**:

- Expected behavior for MVP
- Implement persistent storage (PostgreSQL) for production
- Sessions need to be rescheduled after restart

## Concurrency Model

### API Server Concurrency

**FastAPI with Async/Await**:

- Uses uvicorn ASGI server
- Asyncio event loop for non-blocking I/O
- Multiple concurrent HTTP requests
- Multiple concurrent SSE streams

**Scheduler**:

- Background asyncio task
- Shares event loop with API server
- Processes sessions sequentially from queue
- Non-blocking operations

**Thread Safety**:

- All operations use asyncio primitives
- No threading in API server (only asyncio)
- Data stores are dict (not thread-safe but asyncio-safe)

### Cutlet Concurrency

**Main Loop (Asyncio)**:

```python
tasks = [
    asyncio.create_task(self._vm_heartbeat_loop()),
    asyncio.create_task(self._watch_sessions()),
]
await asyncio.gather(*tasks)
```

- Two concurrent asyncio tasks
- VM heartbeat: sends heartbeat every 10s
- Session watch: maintains SSE connection

**Session Monitors (Threads)**:

```python
self.thread_pool = ThreadPoolExecutor(max_workers=self.max_workers)

await loop.run_in_executor(
    self.thread_pool,
    lambda: asyncio.run(monitor.start())
)
```

- Each CutletSession runs in separate thread
- Excel COM operations release GIL
- True parallelism for multiple sessions
- Thread-safe with `asyncio.Lock`

**Why Threads for Sessions?**:

- Excel COM releases Python GIL
- Multiple Excel instances can run concurrently
- Simpler than multiprocessing (no IPC overhead)
- ThreadPoolExecutor manages thread lifecycle

**Thread Safety**:

```python
self.session_monitor_lock = asyncio.Lock()

async with self.session_monitor_lock:
    # Modify session_monitors dict
    self.session_monitors[session_id] = monitor
```

## Monitoring

### Health Checks

**API Server**:

```bash
# Basic health check
curl http://localhost:8000/health
# {"status": "ok"}

# Service info
curl http://localhost:8000/
# {"service": "multicut-api-server", "version": "0.1.0", ...}
```

**Cutlet** (future):

```bash
# Local health endpoint
curl http://localhost:8080/health
# {"status": "ok", "vm_id": "vm-hostname", "active_sessions": 3}
```

### Logs

**API Server Logs**:

- Startup messages
- Session scheduling events
- Watch subscriber connections/disconnections
- HTTP request logs (uvicorn)

**Cutlet Logs**:

- Startup and VM ID
- Heartbeat success/failure
- Watch connection status
- Session spawn/stop events
- Errors with full tracebacks

### Metrics (Future)

Prometheus metrics to export:

**API Server**:

- `multicut_api_requests_total` - Total HTTP requests
- `multicut_api_request_duration_seconds` - Request latency
- `multicut_vms_total` - Number of VMs by status
- `multicut_sessions_total` - Number of sessions by status
- `multicut_watch_subscribers_total` - Active SSE connections
- `multicut_scheduler_queue_size` - Scheduler queue depth

**Cutlet**:

- `multicut_cutlet_heartbeat_duration_seconds` - Heartbeat latency
- `multicut_cutlet_active_sessions` - Active sessions
- `multicut_cutlet_session_spawn_duration_seconds` - Session spawn time
- `multicut_cutlet_watch_reconnections_total` - Watch reconnection count

## Troubleshooting

### Sessions Not Starting

**Check**:

1. VMs are running and sending heartbeats
2. Scheduler is running (check API server logs)
3. Session creation returned 202 or 201
4. Watch stream is connected (check cutlet logs)

**Debug**:

```bash
# Check VMs
curl http://localhost:8000/vms

# Check sessions
curl http://localhost:8000/sessions

# Check scheduler logs
# Look for "Scheduling session xyz to VM abc"
```

### VM Marked as Dead

**Check**:

1. Cutlet is running
2. API_SERVER_URL is correct
3. Network connectivity
4. Heartbeat logs in cutlet

**Debug**:

```bash
# Check VM liveness
curl http://localhost:8000/vms/{vm_id}
# Check "is_alive" and "last_lease" fields

# Check cutlet logs for heartbeat errors
```

### High Memory Usage

**Possible Causes**:

1. Too many active sessions
2. Excel instances not closing properly
3. Memory leak in COM operations

**Solutions**:

1. Set MAX_WORKERS to limit concurrent sessions
2. Monitor Excel process count
3. Implement session cleanup timeouts

### API Server Performance

**Optimization**:

1. Use persistent storage (PostgreSQL) instead of in-memory
2. Scale horizontally with multiple replicas
3. Use Redis for scheduler queue (distributed)
4. Add caching for frequently accessed data

### Cutlet Crashes

**Common Causes**:

1. Excel COM errors
2. Network issues (watch disconnection)
3. Out of memory

**Prevention**:

1. Install as service with auto-restart
2. Monitor resource usage
3. Implement resource limits (MAX_WORKERS)
4. Add error handling in COM operations
