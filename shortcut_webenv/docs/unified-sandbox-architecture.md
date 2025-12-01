# Unified Sandbox Architecture with Proxy Layer

## Overview

The webenv sandbox includes lightweight agent routes directly in the same container, eliminating the need for a separate agent_proxy deployment. The session API serves as both a **bookkeeping layer** for VM lifecycle management and a **proxy layer** for runtime operations, hiding flaky tunnel URLs from clients.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     Session API Layer                        │
│                   (session_api.py)                           │
│                                                              │
│   Responsibilities:                                          │
│   - Create/terminate Modal VMs (infrastructure lifecycle)   │
│   - Track session metadata (Modal Dict)                     │
│   - Proxy agent requests to sandboxes (NEW)                 │
│   - Return proxy URLs to clients (not tunnel URLs)          │
│   - Health checks and session listing                       │
│                                                              │
│   Proxy Endpoints (NEW):                                    │
│   - POST /sessions/{id}/agents/{client_id}/events           │
│   - GET  /sessions/{id}/agents/{tool_call_id}/exec          │
│   - GET  /sessions/{id}/agents/{checkpoint_id}/checkpoint   │
│   - POST /sessions/{id}/download_checkpoint                 │
│                                                              │
└──────────────────────────────────────────────────────────────┘
                  │                              ▲
                  │ Creates VM                   │
                  │                              │ Client connects to
                  ▼                              │ STABLE proxy URLs
┌─────────────────────────────────────────┐     │
│         Modal Sandbox Container         │     │
│       (Accessed via session_api)        │     │
│                                         │     │
│  ┌──────────────────────────────────┐  │     │
│  │   SpreadJS Browser Environment   │  │     │
│  │   (spreadjs_env_app.py)          │  │     │
│  │                                  │  │     │
│  │   Runtime Endpoints:             │  │     │
│  │   - POST /sessions               │  │     │
│  │   - DELETE /sessions/{id}        │  │     │
│  │   - POST /sessions/{id}/user_input│ │     │
│  │   - POST /sessions/{id}/download_checkpoint │
│  └──────────────────────────────────┘  │     │
│                                         │     │
│  ┌──────────────────────────────────┐  │     │
│  │   Agent Routes (In-Memory)       │  │     │
│  │   (sandbox_agent_routes.py)      │  │     │
│  │   - POST /agents/{client_id}/events  │     │
│  │   - GET  /agents/{tool_call_id}/exec │     │
│  │   - GET  /agents/{client_id}/events  │     │
│  └──────────────────────────────────┘  │     │
│                                         │     │
│    All at {tunnel_url}:8000 (internal) │     │
└─────────────────────────────────────────┘     │
                  │                             │
                  └─Proxied via session_api────┘
                    (hiding flaky tunnel URL)

          ┌──────────────────────────┐
          │                          │
    Python Client              Browser Frontend
    (uses proxy URLs)          (uses proxy URLs)
```

## Key Components

### 1. Session API (`session_api.py`) - Bookkeeping & Proxy Layer
**Responsibilities:**
- VM lifecycle: Create, list, get details, terminate Modal VMs
- Session metadata tracking using Modal Dict
- **Proxy agent requests to sandboxes (NEW)**
- Health checks across all sessions
- Returns `agent_url` pointing to proxy (not direct tunnel URL)

**Lifecycle Endpoints:**
- `POST /sessions` - Create VM + initialize browser session
- `GET /sessions` - List all sessions with health status
- `GET /sessions/{session_id}` - Get session details
- `DELETE /sessions/{session_id}` - Terminate VM
- `POST /vms` - Create VM only (no browser session)

**Proxy Endpoints (NEW):**
- `POST /sessions/{session_id}/agents/{client_id}/events` - Proxy execute-code events
- `GET /sessions/{session_id}/agents/{tool_call_id}/exec` - Proxy execution results
- `GET /sessions/{session_id}/agents/{checkpoint_id}/checkpoint` - Proxy checkpoint downloads
- `POST /sessions/{session_id}/download_checkpoint` - Proxy SpreadJS checkpoint downloads

**Key principle:** Session API now proxies all agent operations, hiding flaky tunnel URLs from clients and providing retry logic.

### 2. Sandbox SpreadJS Environment (`spreadjs_env_app.py`) - Runtime Layer
**Responsibilities:**
- Browser session management (Playwright)
- User input processing
- Code execution via `window.shortcutAutomation` API
- File operations (upload/download) via `window.shortcutAutomation` API
- Video recording

**Endpoints (accessed via tunnel_url):**
- `POST /sessions` - Start browser session
- `DELETE /sessions/{session_id}` - Stop session
- `POST /sessions/{session_id}/user_input` - Submit query for execution
- `POST /sessions/{session_id}/execute_code` - Execute code directly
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
Clients interact with **Session API only**:
1. **Session API** for VM lifecycle (create, delete, list)
2. **Session API proxy** for all runtime operations (agents, checkpoints)
3. Tunnel URLs are hidden from clients and only used internally by session_api

## Benefits

1. **Reliable** - Proxy hides flaky tunnel URLs, provides retry logic
2. **Stable endpoints** - Clients connect to session_api, not changing tunnel URLs
3. **Clear separation of concerns** - Bookkeeping + proxy vs runtime operations
4. **Simpler** - Single container for browser + agents
5. **No authentication issues** - In-memory agent storage instead of Modal primitives
6. **Easier debugging** - All runtime logs in one place, proxy can add logging
7. **Scalable** - Session API is stateless, sandboxes are isolated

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
#   "tunnel_url": "https://env-abc123.modal.run",  # Internal use only
#   "agent_url": "https://session-api.modal.run/sessions/env-abc123/agents",  # Proxy URL
#   "status": "active"
# }
```

### 2. Runtime Operations (via session_api proxy)

```python
# All operations use agent_url (proxy), NOT tunnel_url
agent_url = session_data["agent_url"]  # Points to session_api proxy
session_api_base = "https://session-api.modal.run"

# Download checkpoint (via proxy)
response = httpx.post(f"{session_api_base}/sessions/{session_id}/download_checkpoint")
with open("output.xlsx", "wb") as f:
    f.write(response.content)

# Option 1: Direct code execution (simpler API)
response = httpx.post(
    f"{session_api_base}/sessions/{session_id}/execute_code",
    json={
        "code": """
            async function execute(): Promise<void> {
                const sheet = workbook.getActiveSheet();
                sheet.setCell("A1", 42);
            }
        """
    }
)
result = response.json()  # {content: result, artifact: null}

# Option 2: Execute code via agent proxy (event-based, for complex workflows)
httpx.post(
    f"{agent_url}/{session_id}/events",
    json={
        "name": "execute-code",
        "data": {"tool_call_id": "call_123", "code": "..."}
    }
)

# Poll for result (via proxy)
result = httpx.get(f"{agent_url}/call_123/exec", params={"timeout": 90})

# Note: tunnel_url is available in session_data but should NOT be used by clients
# It's only used internally by session_api for proxying requests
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
| `POST /sessions/{id}/agents/{client_id}/events` | Session API | Proxy execute-code | Client → Session API (proxy) |
| `GET /sessions/{id}/agents/{tool_call_id}/exec` | Session API | Proxy poll result | Client → Session API (proxy) |
| `GET /sessions/{id}/agents/{checkpoint_id}/checkpoint` | Session API | Proxy checkpoint | Client → Session API (proxy) |
| `POST /sessions/{id}/download_checkpoint` | Session API | Proxy SpreadJS checkpoint | Client → Session API (proxy) |
| | | | |
| `POST /sessions` | Sandbox | Initialize browser | Session API → Sandbox |
| `DELETE /sessions/{id}` | Sandbox | Stop browser session | Session API → Sandbox |
| `POST /sessions/{id}/user_input` | Sandbox | Submit user query | Session API → Sandbox |
| `POST /sessions/{id}/download_checkpoint` | Sandbox | Download Excel file | Session API → Sandbox |
| `GET /health` | Sandbox | Health check | Session API → Sandbox |
| | | | |
| `POST /agents/{client_id}/events` | Sandbox | Execute code | Session API → Sandbox (proxy) |
| `GET /agents/{tool_call_id}/exec` | Sandbox | Poll for result | Session API → Sandbox (proxy) |
| `GET /agents/{client_id}/events` | Sandbox | SSE stream | Browser → Session API (proxy) |

## Request Schema Alignment

Both `session_api.py` and `spreadjs_env_app.py` now use consistent field names:

- ✅ `init_file_url` (not `input_file_uri`)
- ✅ `session_id` in URL path for RESTful operations
- ✅ `agent_url` points to session_api proxy (e.g., `https://session-api.modal.run/sessions/{session_id}/agents`)
- ✅ `tunnel_url` is stored but only used internally by session_api for proxying

## Files

- `shortcut_webenv/webenv/server/session_api.py` - Bookkeeping + proxy layer (VM lifecycle + agent proxying)
- `shortcut_webenv/webenv/server/spreadjs_env_app.py` - Runtime layer (browser + agent routes)
- `shortcut_webenv/webenv/server/sandbox_agent_routes.py` - In-memory agent routes
- `rl_env/envs/sheet_env/sheet_env_client.py` - Client implementation
- `shortcut_webenv/webenv/cli/modal_session_deployment.py` - Session API deployment config

## Configuration

The sandbox is named using the session_id for easy identification in Modal dashboard.

Example: session `env-abc123` creates sandbox named `env-abc123`.

**Environment Variables:**
- `SESSION_API_BASE_URL` - Base URL of the session API for constructing proxy URLs
  - Default: `https://fairies-dev--spreadsheet-session-api-session-api.modal.run`
  - Used to construct agent_url: `{SESSION_API_BASE_URL}/sessions/{session_id}/agents`

## Proxy Architecture Benefits

### Problem Solved
Previously, clients connected directly to sandbox tunnel URLs, which proved unreliable and flaky in production. This caused frequent timeouts and connection errors.

### Solution
Session API now acts as a proxy layer:
1. Clients connect to stable session_api URLs
2. Session API forwards requests to sandboxes using tunnel URLs internally
3. Retry logic and error handling at proxy layer
4. Tunnel URL flakiness is isolated from clients

### Trade-offs
- **Latency**: Small increase due to proxy hop (~10-50ms)
- **Reliability**: Major improvement due to retry logic and stable endpoints
- **Maintainability**: All client-facing URLs are stable, easier to debug
