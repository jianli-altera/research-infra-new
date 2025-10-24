# Unified Sandbox Architecture

## Overview

The webenv sandbox includes lightweight agent routes directly in the same container, eliminating the need for a separate agent_proxy deployment. The session API serves as a **bookkeeping layer** for VM lifecycle management, while all runtime operations go **directly to the sandbox**.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     Session API Layer                        │
│                   (session_api.py)                           │
│                                                              │
│   Responsibilities:                                          │
│   - Create/terminate Modal VMs (infrastructure lifecycle)   │
│   - Track session metadata (Modal Dict)                     │
│   - Return sandbox tunnel URLs to clients                   │
│   - Health checks and session listing                       │
│                                                              │
└──────────────────────────────────────────────────────────────┘
                            │
                            │ Creates VM + Returns tunnel_url
                            ▼
┌─────────────────────────────────────────┐
│         Modal Sandbox Container         │
│         (Direct client access)          │
│                                         │
│  ┌──────────────────────────────────┐  │
│  │   SpreadJS Browser Environment   │  │
│  │   (spreadjs_env_app.py)          │  │
│  │                                  │  │
│  │   Runtime Endpoints:             │  │
│  │   - POST /sessions               │  │
│  │   - DELETE /sessions/{id}        │  │
│  │   - POST /sessions/{id}/user_input│ │
│  │   - POST /sessions/{id}/download_checkpoint │
│  └──────────────────────────────────┘  │
│                                         │
│  ┌──────────────────────────────────┐  │
│  │   Agent Routes (In-Memory)       │  │
│  │   (sandbox_agent_routes.py)      │  │
│  │   - POST /agents/{client_id}/events  │
│  │   - GET  /agents/{tool_call_id}/exec │
│  │   - GET  /agents/{client_id}/events  │
│  └──────────────────────────────────┘  │
│                                         │
│         All at {tunnel_url}:8000        │
└─────────────────────────────────────────┘
                     ▲
                     │
                Direct HTTP (no proxy)
                     │
          ┌──────────┴──────────┐
          │                     │
    Python Client          Browser Frontend
    (execute_code)        (SSE connection)
```

## Key Components

### 1. Session API (`session_api.py`) - Bookkeeping Layer
**Responsibilities:**
- VM lifecycle: Create, list, get details, terminate Modal VMs
- Session metadata tracking using Modal Dict
- Health checks across all sessions
- Returns `tunnel_url` and `agent_url` to clients

**Endpoints:**
- `POST /sessions` - Create VM + initialize browser session
- `GET /sessions` - List all sessions with health status
- `GET /sessions/{session_id}` - Get session details
- `DELETE /sessions/{session_id}` - Terminate VM
- `POST /vms` - Create VM only (no browser session)

**Key principle:** Session API does NOT proxy runtime operations. It only manages infrastructure.

### 2. Sandbox SpreadJS Environment (`spreadjs_env_app.py`) - Runtime Layer
**Responsibilities:**
- Browser session management (Playwright)
- User input processing
- File downloads (checkpoints)
- Video recording

**Endpoints (accessed via tunnel_url):**
- `POST /sessions` - Start browser session
- `DELETE /sessions/{session_id}` - Stop session
- `POST /sessions/{session_id}/user_input` - Submit query for execution
- `POST /sessions/{session_id}/download_checkpoint` - Download current Excel file
- `GET /sessions` - List active sessions in this sandbox
- `GET /health` - Health check

### 3. Sandbox Agent Routes (`sandbox_agent_routes.py`) - Code Execution
**Responsibilities:**
- In-memory event queue for execute-code operations
- SSE streaming for frontend
- Polling interface for execution results

**Endpoints (accessed via agent_url = {tunnel_url}/agents):**
- `POST /agents/{client_id}/events` - Post execute-code events
- `GET /agents/{tool_call_id}/exec` - Poll for execution results (90s timeout)
- `GET /agents/{client_id}/events` - SSE stream for events

**Implementation:**
- In-memory using Python dict and asyncio.Queue
- No Modal primitives (avoids authentication issues)

### 4. Client Pattern
Clients interact with both layers:
1. **Session API** for VM lifecycle (create, delete, list)
2. **Sandbox directly** for all runtime operations (user_input, download, agents)

## Benefits

1. **Clear separation of concerns** - Bookkeeping vs runtime operations
2. **Faster** - Direct sandbox access, no proxy hops for runtime operations
3. **Simpler** - Single container for browser + agents
4. **No authentication issues** - In-memory agent storage instead of Modal primitives
5. **Easier debugging** - All runtime logs in one place
6. **Scalable** - Session API is stateless, sandboxes are isolated

## Client Usage Flow

### 1. Create Session (via Session API)
```python
import httpx

# Call session API to create VM + initialize browser
response = httpx.post(
    "https://session-api.modal.run/sessions",
    json={
        "session_id": "env-abc123",
        "init_file_url": "https://example.com/file.xlsx",
        "api_url": "https://pr-sc-2442.shortcut.ai",
        "agent_url": "http://localhost:8000/agents",  # Will be overridden
        "port": 8000,
        "timeout": 600,
        "cpu": 3,
        "memory": 2048,
    }
)

session_data = response.json()
# Returns:
# {
#   "session_id": "env-abc123",
#   "vm_id": "sb-abc123",
#   "tunnel_url": "https://env-abc123.modal.run",
#   "agent_url": "https://env-abc123.modal.run/agents",
#   "status": "active"
# }
```

### 2. Runtime Operations (directly to sandbox via tunnel_url)

```python
tunnel_url = session_data["tunnel_url"]
agent_url = session_data["agent_url"]

# Submit user input
httpx.post(
    f"{tunnel_url}/sessions/{session_id}/user_input",
    json={"user_query": "Sum column A", "timeout_ms": 60000}
)

# Download checkpoint
response = httpx.post(f"{tunnel_url}/sessions/{session_id}/download_checkpoint")
with open("output.xlsx", "wb") as f:
    f.write(response.content)

# Execute code via agent
httpx.post(
    f"{agent_url}/{session_id}/events",
    json={
        "name": "execute-code",
        "data": {"tool_call_id": "call_123", "code": "..."}
    }
)

# Poll for result
result = httpx.get(f"{agent_url}/call_123/exec", params={"timeout": 90})
```

### 3. Cleanup (via Session API)
```python
# Delete session and terminate VM
httpx.delete(f"https://session-api.modal.run/sessions/{session_id}")
```

## Endpoint Responsibility Table

| Endpoint | Layer | Purpose | Access Pattern |
|----------|-------|---------|----------------|
| `POST /sessions` | Session API | Create VM + browser session | Client → Session API |
| `GET /sessions` | Session API | List all sessions | Client → Session API |
| `GET /sessions/{id}` | Session API | Get session details | Client → Session API |
| `DELETE /sessions/{id}` | Session API | Terminate VM | Client → Session API |
| `POST /vms` | Session API | Create VM only | Client → Session API |
| | | | |
| `POST /sessions` | Sandbox | Initialize browser | Session API → Sandbox |
| `DELETE /sessions/{id}` | Sandbox | Stop browser session | Client → Sandbox (direct) |
| `POST /sessions/{id}/user_input` | Sandbox | Submit user query | Client → Sandbox (direct) |
| `POST /sessions/{id}/download_checkpoint` | Sandbox | Download Excel file | Client → Sandbox (direct) |
| `GET /health` | Sandbox | Health check | Any → Sandbox |
| | | | |
| `POST /agents/{client_id}/events` | Sandbox | Execute code | Client → Sandbox (direct) |
| `GET /agents/{tool_call_id}/exec` | Sandbox | Poll for result | Client → Sandbox (direct) |
| `GET /agents/{client_id}/events` | Sandbox | SSE stream | Browser → Sandbox (direct) |

## Request Schema Alignment

Both `session_api.py` and `spreadjs_env_app.py` now use consistent field names:

- ✅ `init_file_url` (not `input_file_uri`)
- ✅ `session_id` in URL path for RESTful operations
- ✅ `agent_url` points to `{tunnel_url}/agents`

## Files

- `multicut/webenv/server/session_api.py` - Bookkeeping layer (VM lifecycle)
- `multicut/webenv/server/spreadjs_env_app.py` - Runtime layer (browser + agent routes)
- `multicut/webenv/server/sandbox_agent_routes.py` - In-memory agent routes
- `rl_env/envs/sheet_env/sheet_env_client.py` - Client implementation

## Configuration

The sandbox is named using the session_id for easy identification in Modal dashboard.

Example: session `env-abc123` creates sandbox named `env-abc123`.
