# Internal API Documentation

This document describes the **internal architecture and implementation details** of the spreadsheet environment service. This is for developers working on the service itself.

## Version

**API Version**: 1.0
**Last Updated**: 2025-01-24

---

## Architecture Overview

```
┌────────────────────────────────────────────────────────────────┐
│                    Session API (session_api.py)                │
│  - FastAPI application                                         │
│  - Manages Modal VM lifecycle                                  │
│  - Proxies checkpoint downloads                                │
│  - Mounts agent proxy router                                   │
│                                                                │
│  Storage: Modal.Dict("multicut-webenv-sessions")               │
└────────┬──────────────────────────────────┬────────────────────┘
         │                                  │
         │ Creates/Manages                  │ Imports
         ▼                                  ▼
┌──────────────────────┐     ┌─────────────────────────────────┐
│   Modal Sandbox      │     │  Agent Proxy (agent_proxy)      │
│   (spreadjs_env_app) │     │  - Modal.Dict for tool results  │
│                      │     │  - Modal.Queue for events       │
│  - Playwright browser│     │  - Long-polling                 │
│  - SpreadJS/Excel    │     │  - SSE streaming                │
│  - Agent routes      │     │                                 │
└──────────────────────┘     └─────────────────────────────────┘
```

---

## Component Details

### 1. Session API (`multicut/webenv/server/session_api.py`)

**Purpose**: Main API gateway for session lifecycle management.

**Key Components**:

```python
# Global state
sessions = modal.Dict.from_name("multicut-webenv-sessions", create_if_missing=True)
http_client: httpx.AsyncClient  # Shared HTTP client

# Routers
session_router = APIRouter(prefix="/sessions")
vm_router = APIRouter(prefix="/vms")
agent_router = imported from multicut.agent_proxy.agent_routes
```

**Session Data Schema**:
```python
{
    "session_id": str,
    "vm_id": str,
    "tunnel_url": str,  # Direct tunnel to sandbox (internal use)
    "agent_url": str,   # Client-facing agent URL (proxy or direct)
    "use_proxy": bool,
    "status": Literal["creating", "active", "terminated"],
    "is_alive": bool,
    "created_at": str (ISO timestamp),
    "spreadsheet_type": str,
    "init_file_url": Optional[str],
    "api_url": str,
    "requested_agent_url": str  # Original from request
}
```

**VM Creation Flow**:
1. Receive `POST /sessions` request
2. Create Modal sandbox using `sandbox_app.spawn_sandbox()`
3. Wait for tunnel URL to be ready (max 30s)
4. Compute `agent_url`:
   - If `use_proxy=true`: `{request.agent_url}/sessions/{session_id}/agents`
   - If `use_proxy=false`: `{tunnel_url}/agents`
5. Call sandbox's `POST /sessions` endpoint to initialize browser
6. Store session data in Modal.Dict
7. Return session info to client

**Key Functions**:

```python
async def check_tunnel_health(tunnel_url: str, timeout: float = 5.0) -> bool:
    """Check if tunnel URL is accessible"""

async def create_session(request: SessionCreateRequest):
    """Create session and VM"""

async def get_session(session_id: str):
    """Get session details"""

async def list_sessions():
    """List all sessions with health checks"""

async def delete_session(session_id: str):
    """Delete session and terminate VM"""

async def download_checkpoint(session_id: str):
    """Proxy checkpoint download from sandbox"""
```

**Agent Router Mounting**:
```python
# Import directly from agent_proxy
from multicut.agent_proxy.agent_routes import agent_router

# Mount with session prefix
app.include_router(agent_router, prefix="/sessions/{session_id}", tags=["agent"])
```

This creates routes like:
- `POST /sessions/{session_id}/agents/{client_id}/events`
- `GET /sessions/{session_id}/agents/{tool_call_id}/exec`

---

### 2. Modal Sandbox (`multicut/webenv/server/spreadjs_env_app.py`)

**Purpose**: Browser automation environment for spreadsheet interaction.

**Key Components**:

```python
# Modal app and image
app = modal.App.lookup("spreadsheet-webenv")
sandbox_image = build_sandbox_image()

@app.cls(
    image=sandbox_image,
    cpu=3,
    memory=2048,
    timeout=43200,  # 12 hours
    volumes={VOLUME_MOUNT_PATH: webenv_volume}
)
class SpreadsheetSandbox:
    """Modal sandbox class"""
```

**Session Management**:

```python
# In-memory session storage
sessions: Dict[str, BrowserSession] = {}

class BrowserSession:
    browser: Browser
    context: BrowserContext
    page: Page
    session_id: str
    api_url: str
    video_path: Optional[Path]
```

**Endpoints**:

```python
@app.post("/sessions")
async def create_session(request: CreateSessionRequest):
    """Initialize Playwright browser and load spreadsheet"""

@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Close browser and cleanup"""

@app.post("/sessions/{session_id}/user_input")
async def submit_user_input(session_id: str, request: UserInputRequest):
    """Submit user query for execution"""

@app.post("/sessions/{session_id}/download_checkpoint")
async def download_checkpoint(session_id: str):
    """Download current spreadsheet as Excel file"""
```

**Browser Automation**:
- Uses Playwright with Chromium
- Loads SpreadJS or Excel Online
- Executes JavaScript in page context
- Captures screenshots and videos

---

### 3. Agent Proxy (`multicut/agent_proxy/agent_routes.py`)

**Purpose**: Distributed state management for agent operations using Modal primitives.

**Key Components**:

```python
# Modal storage
tool_results_dict = Dict.from_name("agent-tool-results", create_if_missing=True)
custom_events_dict = Dict.from_name("agent-custom-events", create_if_missing=True)
checkpoint_dict = Dict.from_name("agent-checkpoints", create_if_missing=True)
user_files_dict = Dict.from_name("agent-user-files", create_if_missing=True)

# Modal queue for real-time events
custom_events_queue = Queue.from_name("agent-custom-events-queue", create_if_missing=True)
```

**Agent Router**:
```python
agent_router = APIRouter(prefix="/agents")
```

**Key Endpoints**:

```python
@agent_router.post("/{client_id}/events")
async def post_custom_event(client_id: str, event: CustomEvent):
    """Post event to queue with client_id partition"""
    await custom_events_queue.put.aio(event_data, partition=client_id)

@agent_router.get("/{tool_call_id}/exec")
async def get_result(tool_call_id: str, timeout: int = 300):
    """Long-poll for execution result"""
    while (datetime.now() - start_time).total_seconds() < timeout:
        result = await tool_results_dict.get.aio(tool_call_id)
        if result:
            await tool_results_dict.pop.aio(tool_call_id)
            return result
        await asyncio.sleep(0.1)

@agent_router.post("/{tool_call_id}/exec")
async def post_result(tool_call_id: str, result: ClientToolResult):
    """Store execution result"""
    await tool_results_dict.put.aio(tool_call_id, result_data)

@agent_router.get("/{client_id}/events")
async def stream_events(client_id: str):
    """SSE stream from queue"""
    async def event_generator():
        while True:
            event = await custom_events_queue.get.aio(partition=client_id)
            yield f"event: {event['name']}\ndata: {json.dumps(event['data'])}\n\n"
```

**Why Modal Primitives?**
- **No tunnel dependency**: Doesn't rely on flaky tunnel URLs
- **Distributed**: Works across multiple sandbox instances
- **Persistent**: Data survives sandbox restarts
- **Partitioned**: Queue partitioning by client_id for isolation

---

### 4. Client SDK (`rl_env/envs/sheet_env/sheet_env_client.py`)

**Purpose**: Python client library for external users.

**Key Classes**:

```python
class BaseHTTPClient:
    """Base HTTP client with bearer auth"""

class BenchmarkClient(BaseHTTPClient):
    """Fetch task definitions"""

class VerificationClient(BaseHTTPClient):
    """Verify outputs"""

class AgentClient(BaseHTTPClient):
    """Execute code via agent proxy"""

class SheetSessionClient(BaseHTTPClient):
    """Manage spreadsheet sessions"""

class SpreadsheetEnv:
    """High-level environment combining all clients"""
```

**Session Creation Flow**:

```python
# 1. Client creates session
response = await session_client.create_session(
    session_id="env-abc123",
    agent_url="https://my-api.com/agents",  # Client provides this!
    use_proxy=True
)

# 2. Session API computes agent_url
# From request.agent_url: "https://my-api.com/agents"
# Removes /agents suffix: "https://my-api.com"
# Adds session path: "https://my-api.com/sessions/env-abc123/agents"

# 3. Client uses returned agent_url
agent_client.base_url = response["agent_url"]
# => "https://my-api.com/sessions/env-abc123/agents"

# 4. Client makes agent requests
await agent_client.post_custom_event(
    "env-abc123",
    "execute-code",
    {"tool_call_id": "call_123", "code": "..."}
)
# => POST https://my-api.com/sessions/env-abc123/agents/env-abc123/events
```

---

## Data Flow

### Execute Code Flow

```
1. Client: POST /sessions/{session_id}/agents/{client_id}/events
   └─> Event stored in Modal.Queue(partition=client_id)

2. Sandbox: GET /agents/{client_id}/events (SSE stream)
   └─> Reads from Modal.Queue
   └─> Executes code in browser
   └─> POST /agents/{tool_call_id}/exec (result)
       └─> Result stored in Modal.Dict(tool_call_id)

3. Client: GET /sessions/{session_id}/agents/{tool_call_id}/exec
   └─> Long-polls Modal.Dict
   └─> Returns result and removes from Dict
```

### Checkpoint Download Flow

```
1. Client: POST /sessions/{session_id}/download_checkpoint
   └─> Session API (proxy endpoint)

2. Session API: Looks up tunnel_url from Modal.Dict
   └─> POST {tunnel_url}/sessions/{session_id}/download_checkpoint

3. Sandbox: Exports spreadsheet to Excel
   └─> Returns binary file

4. Session API: Forwards binary response to client
```

---

## Configuration

### Environment Variables

**Session API**:
- None required (client provides `agent_url` in requests)

**Sandbox**:
- `PLAYWRIGHT_BROWSERS_PATH=/ms-playwright`
- `PYTHONUNBUFFERED=1`

### Modal Resources

**Session API**:
```python
@app.function(
    image=session_api_image,
    timeout=3600,
    secrets=[vercel_secret]
)
```

**Sandbox**:
```python
@app.cls(
    image=sandbox_image,
    cpu=3,
    memory=2048,
    timeout=43200,
    volumes={VOLUME_MOUNT_PATH: webenv_volume}
)
```

---

## Deployment

### Deploy Session API

```bash
modal deploy multicut/webenv/cli/modal_session_deployment.py
```

**Result**:
- URL: `https://<workspace>--spreadsheet-session-api-session-api.modal.run`

### Deploy Sandbox

Sandboxes are created on-demand via `POST /sessions`, no separate deployment needed.

---

## Testing

### Unit Tests

```bash
pytest multicut/webenv/tests/
```

### Integration Tests

```python
# Test session creation
async with SpreadsheetEnv(
    session_base_url="https://test-api.modal.run",
    agent_base_url="https://test-api.modal.run/agents",
    use_proxy=True
) as env:
    await env.setup()
    result = await env.execute_code("return 42;")
    assert result.content["result"] == 42
```

---

## Monitoring

### Session API Metrics

- Active sessions: `GET /sessions` count
- Session creation rate: `POST /sessions` count
- Session errors: HTTP 4xx/5xx responses

### Sandbox Metrics

- Browser crashes: Playwright errors
- Execution timeouts: Long-polling timeouts
- Memory usage: Modal dashboard

### Agent Proxy Metrics

- Queue depth: Modal.Queue length by partition
- Result latency: Time from event post to result retrieval
- Orphaned results: tool_results_dict entries > 1 hour old

---

## Troubleshooting

### Common Issues

**Tunnel URL not ready**:
- Symptom: `503 - Tunnel URL not available`
- Cause: Modal tunnel takes time to initialize
- Solution: Wait up to 30s, retry

**Agent operations fail**:
- Symptom: `408 - Timeout waiting for tool call`
- Cause: Sandbox not reading from event queue
- Debug: Check sandbox logs for errors

**Checkpoint download fails**:
- Symptom: `502 - Failed to download checkpoint`
- Cause: Sandbox tunnel flaky or browser crashed
- Solution: Use `use_proxy=true` mode

---

## Development

### Local Development

```bash
# Run session API locally
modal serve multicut/webenv/cli/modal_session_deployment.py

# Test with local client
python examples/test_session_api.py
```

### Adding New Endpoints

1. Add endpoint to `session_api.py` or `agent_routes.py`
2. Update `external.md` if client-facing
3. Update `internal.md` with implementation details
4. Add tests
5. Deploy

---

## Related Documents

- [External API Contract](./external.md) - Client-facing API
- [Unified Architecture](../unified-sandbox-architecture.md) - System design
- [Proxy Revert Plan](../proxy-architecture-revert-plan.md) - Migration history
