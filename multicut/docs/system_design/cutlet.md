# Cutlet (VM Agent)

The cutlet is a VM agent that runs on each Windows VM and manages the VM's lifecycle and spawns session monitors. **The cutlet only communicates with the API server** - it does not talk to the scheduler directly.

**Located in**: `cutlet/cutlet.py`

**Inspired by**: Kubernetes kubelet

## Responsibilities

### 1. VM Heartbeat

Sends lease heartbeats to API server every 10 seconds:

- Auto-creates VM entry on first heartbeat (self-reporting)
- Updates `last_lease` timestamp for liveness tracking
- No explicit registration needed

```python
async def _send_vm_lease(self):
    """Send lightweight VM lease (PUT /internal/v1/nodes/{vm_id}/lease)"""
    response = await self.client.put(
        f"{self.api_server_url}/internal/v1/nodes/{self.vm_id}/lease"
    )
    response.raise_for_status()
```

### 2. Watch Sessions

Connects to API server's SSE watch endpoint (`/internal/v1/nodes/{vm_id}/watch`):

- Receives session events (START, STOP) from API server
- Spawns/stops CutletSession instances accordingly
- Reconnects automatically on disconnection

```python
async def _watch_session_stream(self):
    """Connect to SSE watch endpoint and process session events"""
    async with self.client.stream(
        "GET",
        f"{self.api_server_url}/internal/v1/nodes/{self.vm_id}/watch",
        timeout=None,
    ) as response:
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                await self._handle_watch_event(event)
```

### 3. Session Management

Maintains thread pool for CutletSession instances:

- Uses `ThreadPoolExecutor` for concurrent session handling
- Excel COM operations release GIL, making threads effective
- Thread-safe with `asyncio.Lock` for session monitor operations

```python
# Spawn session in separate thread
loop = asyncio.get_event_loop()
await loop.run_in_executor(
    self.thread_pool,
    lambda: asyncio.run(monitor.start())
)
```

## Architecture

```
┌───────────────────────────────────────────────────────┐
│                  Cutlet (Main Thread)                 │
│                                                       │
│  ┌─────────────────┐  ┌──────────────────────────┐  │
│  │  VM Heartbeat   │  │  Session Watch (SSE)     │  │
│  │  Loop (async)   │  │  Loop (async)            │  │
│  └─────────────────┘  └──────────────────────────┘  │
│                                                       │
│  ┌──────────────────────────────────────────────┐   │
│  │   ThreadPoolExecutor                         │   │
│  │   (max_workers = None = unlimited)           │   │
│  └──────────────────────────────────────────────┘   │
└───────────────────────┬───────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        │               │               │
        ▼               ▼               ▼
  ┌──────────┐    ┌──────────┐    ┌──────────┐
  │ Cutlet   │    │ Cutlet   │    │ Cutlet   │
  │ Session  │    │ Session  │    │ Session  │
  │ Thread 1 │    │ Thread 2 │    │ Thread 3 │
  │          │    │          │    │          │
  │ Excel    │    │ Excel    │    │ Excel    │
  │ COM      │    │ COM      │    │ COM      │
  └──────────┘    └──────────┘    └──────────┘
```

## Configuration

```python
Cutlet(
    api_server_url="http://localhost:8000",  # API server URL
    vm_id="vm-{hostname}",                   # VM identifier
    vm_lease_interval=10,                    # VM heartbeat interval (seconds)
    session_lease_interval=10,               # Session heartbeat interval (seconds)
    max_workers=None                         # Thread pool size (None = unlimited)
)
```

### Environment Variables

- `API_SERVER_URL`: API server URL (default: `http://localhost:8000`)
- `VM_ID`: VM identifier (default: `vm-{hostname}`)
- `VM_LEASE_INTERVAL`: VM heartbeat interval in seconds (default: 10)
- `SESSION_LEASE_INTERVAL`: Session heartbeat interval in seconds (default: 10)
- `MAX_WORKERS`: Thread pool size for sessions (default: None = unlimited)

### Hostname Detection

Cross-platform hostname detection:

```python
def get_hostname() -> str:
    """Get hostname that works on both Windows and Unix-like systems."""
    # Try socket.gethostname() (works on all platforms)
    try:
        hostname = socket.gethostname()
        if hostname:
            return hostname
    except Exception:
        pass

    # Fallback to platform.node()
    try:
        hostname = platform.node()
        if hostname:
            return hostname
    except Exception:
        pass

    # Last resort
    return "unknown-hostname"
```

## Event Handling

### START Event

When watch receives START event:

1. Parse session data from event
2. Acquire session monitor lock
3. Check if session already exists
4. Create CutletSession instance
5. Start in separate thread
6. Track in session_monitors dict

```python
async def _handle_watch_event(self, event: dict):
    event_type = event.get("type")
    session_data = event.get("object", {})
    session_id = session_data.get("session_id")

    if event_type == "START":
        if session_data.get("status") in ["creating", "active", "idle"]:
            async with self.session_monitor_lock:
                if session_id not in self.session_monitors:
                    await self._spawn_session_monitor(session_id, session_data)
```

### STOP Event

When watch receives STOP event:

1. Parse session data from event
2. Acquire session monitor lock
3. Stop CutletSession instance
4. Remove from session_monitors dict

```python
if event_type == "STOP":
    async with self.session_monitor_lock:
        if session_id in self.session_monitors:
            await self._stop_session_monitor(session_id)
```

## Threading Model

### Why Threads?

- **Excel COM releases GIL**: COM operations don't hold Python's Global Interpreter Lock
- **True parallelism**: Multiple Excel sessions can run concurrently
- **Simpler than processes**: No IPC overhead, shared memory space

### Thread Safety

Uses `asyncio.Lock` to protect session monitor dict:

```python
self.session_monitor_lock = asyncio.Lock()

# When spawning/stopping sessions:
async with self.session_monitor_lock:
    # Modify session_monitors dict
    self.session_monitors[session_id] = monitor
```

### Thread Pool

Uses `ThreadPoolExecutor` for thread management:

```python
self.thread_pool = ThreadPoolExecutor(max_workers=self.max_workers)

# Spawn session in thread
await loop.run_in_executor(
    self.thread_pool,
    lambda: asyncio.run(monitor.start())
)
```

Benefits:

- Automatic thread management
- Bounded thread count (if max_workers set)
- Graceful shutdown on cleanup

## Communication Patterns

### VM Liveness Heartbeat

```
Cutlet                           API Server
  │                                  │
  │  PUT /internal/v1/nodes/{vm_id}/lease
  ├─────────────────────────────────>│
  │                                  │ Update last_lease
  │         200 OK                   │ Auto-create VM if not exists
  │<─────────────────────────────────┤
  │                                  │
  │  (repeat every 10s)              │
```

### Session Watch Stream

```
Cutlet                           API Server
  │                                  │
  │  GET /internal/v1/nodes/{vm_id}/watch
  ├─────────────────────────────────>│
  │                                  │
  │  200 OK (SSE stream)             │
  │<─────────────────────────────────┤
  │                                  │
  │  data: {"type": "START",         │
  │         "object": {...}}         │
  │<─────────────────────────────────┤
  │                                  │
  │  Spawn CutletSession             │
  │                                  │
  │  data: {"type": "STOP",          │
  │         "object": {...}}         │
  │<─────────────────────────────────┤
  │                                  │
  │  Stop CutletSession              │
  │                                  │
```

## Lifecycle

### Startup

```python
async def start(self):
    """Start the VM monitor"""
    self.running = True

    # Initialize thread pool
    self.thread_pool = ThreadPoolExecutor(max_workers=self.max_workers)

    # Start background tasks
    tasks = [
        asyncio.create_task(self._vm_heartbeat_loop(), name="vm_heartbeat"),
        asyncio.create_task(self._watch_sessions(), name="watch_sessions"),
    ]

    await asyncio.gather(*tasks)
```

### Shutdown

```python
async def cleanup(self):
    """Cleanup on shutdown"""
    # Stop all session monitors
    async with self.session_monitor_lock:
        for session_id, monitor in list(self.session_monitors.items()):
            await monitor.stop()

    # Shutdown thread pool
    if self.thread_pool:
        self.thread_pool.shutdown(wait=True, cancel_futures=True)

    await self.client.aclose()
```

## Error Handling

### VM Lease Failure

```python
except Exception as e:
    logger.error(f"Error sending VM lease: {e}")
    # Continue - next heartbeat will retry
```

- Logs error but continues running
- No explicit retry logic (next heartbeat will retry)
- API server will mark VM as dead after TTL expires

### Watch Stream Disconnection

```python
except Exception as e:
    logger.error(f"Error in session watch stream: {e}", exc_info=True)
    # Reconnect after error with jitter
    jitter = random.uniform(1, 4)
    await asyncio.sleep(2 + jitter)
```

- Logs error with full traceback
- Waits 2-6 seconds (exponential backoff + jitter)
- Reconnects automatically
- Existing sessions continue running

### Session Spawn Failure

```python
except Exception as e:
    logger.error(f"Failed to spawn CutletSession for {session_id}: {e}", exc_info=True)
    # Don't add to session_monitors
    # Session will timeout on API server
```

## CutletSession

Each CutletSession manages a single spreadsheet session's lifecycle.

**Located in**: `cutlet/cutlet_session.py`

### Responsibilities

1. **Session Lifecycle**: Start/stop Excel process and load spreadsheet
2. **Session Heartbeat**: Send lease heartbeats every 10 seconds
3. **Resource Cleanup**: Gracefully close Excel and cleanup resources

### Implementation

```python
class CutletSession:
    def __init__(
        self,
        session_id: str,
        session_info: dict,
        api_server_url: str,
        vm_id: str,
        lease_interval: int = 10,
    ):
        self.session_id = session_id
        self.session_info = session_info
        self.api_server_url = api_server_url
        self.vm_id = vm_id
        self.lease_interval = lease_interval
        self.client = httpx.AsyncClient(timeout=30.0)
        self.running = False

    async def start(self):
        """Start monitoring this session"""
        self.running = True

        # TODO: Launch Excel process, load spreadsheet

        # Start heartbeat task
        self.task = asyncio.create_task(self._heartbeat_loop())

    async def stop(self):
        """Stop monitoring this session"""
        self.running = False

        # Cancel heartbeat task
        if self.task:
            self.task.cancel()

        # TODO: Close Excel, save state, cleanup

        await self.client.aclose()

    async def _heartbeat_loop(self):
        """Send session lease heartbeats"""
        while self.running:
            try:
                await self._send_lease()
            except Exception as e:
                logger.error(f"Error sending lease for session {self.session_id}: {e}")
            await asyncio.sleep(self.lease_interval)

    async def _send_lease(self):
        """Send lightweight session lease"""
        response = await self.client.put(
            f"{self.api_server_url}/internal/v1/sessionss/{self.session_id}/lease"
        )
        response.raise_for_status()
```

### Session Heartbeat

```
CutletSession (Thread)                     API Server
  │                                            │
  │ PUT /internal/v1/sessionss/{session_id}/lease
  ├───────────────────────────────────────────>│
  │                                            │ Update last_lease
  │         200 OK                             │
  │<───────────────────────────────────────────┤
  │                                            │
  │  (repeat every 10s)                        │
```

### Session 404 Handling

If session lease returns 404:

```python
except httpx.HTTPStatusError as e:
    if e.response.status_code == 404:
        logger.warning(f"Session {session_id} not found - stopping monitor")
        await self.stop()
```

- Assumes session was deleted by API server
- Stops itself gracefully
- Cutlet will clean up from session_monitors dict

## Deployment

### Development

```bash
# Start cutlet
python -m multicut.cutlet.main
```

### Production

#### Windows Service

Install as Windows service using `nssm` or `WinSW`:

```powershell
# Using nssm
nssm install Multicut-Cutlet "C:\Python\python.exe" "C:\multicut\cutlet\main.py"
nssm set Multicut-Cutlet AppDirectory "C:\multicut"
nssm set Multicut-Cutlet AppEnvironmentExtra "API_SERVER_URL=https://api.multicut.com"
nssm start Multicut-Cutlet
```

#### Systemd (Linux)

```ini
[Unit]
Description=Multicut Cutlet
After=network.target

[Service]
Type=simple
User=multicut
WorkingDirectory=/opt/multicut
Environment="API_SERVER_URL=https://api.multicut.com"
ExecStart=/usr/bin/python3 -m multicut.cutlet.main
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

## Observability

### Logging

Log levels:

- `INFO`: Startup, session spawn/stop, watch connection
- `DEBUG`: Heartbeats, watch events
- `WARNING`: Watch disconnection, retries
- `ERROR`: Failures with full traceback

### Metrics

Future metrics to export:

- `cutlet_vm_heartbeat_duration`: VM heartbeat latency
- `cutlet_active_sessions`: Number of active sessions
- `cutlet_session_spawn_duration`: Time to spawn session
- `cutlet_watch_reconnections`: Watch stream reconnection count

## Future Enhancements

### Health Checks

Local HTTP endpoint for health checks:

```python
# GET http://localhost:8080/health
{
  "status": "ok",
  "vm_id": "vm-hostname",
  "active_sessions": 3,
  "last_heartbeat": "2024-01-15T10:30:00Z"
}
```

### Graceful Shutdown

Signal handling for graceful shutdown:

```python
import signal

def signal_handler(sig, frame):
    logger.info("Received shutdown signal")
    asyncio.create_task(cutlet.cleanup())

signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)
```

### Resource Limits

Enforce resource limits per session:

```python
cutlet = Cutlet(
    max_workers=10,         # Max concurrent sessions
    max_memory_per_session=2048,  # MB
    max_cpu_per_session=50,       # Percentage
)
```

### Status Reports

Periodic detailed status reports:

```python
async def _send_status_report(self):
    """Send detailed status report"""
    report = {
        "metadata": {
            "cpu_usage": psutil.cpu_percent(),
            "memory_usage": psutil.virtual_memory().percent,
            "disk_usage": psutil.disk_usage("/").percent,
            "active_sessions": len(self.session_monitors),
        }
    }
    await self.client.post(
        f"{self.api_server_url}/internal/v1/nodes/{self.vm_id}/status",
        json=report
    )
```
