# Unified Sandbox Architecture

## Overview

The webenv sandbox now includes lightweight agent routes directly in the same container, eliminating the need for a separate agent_proxy deployment or proxy layer.

## Architecture

```
┌─────────────────────────────────────────┐
│         Modal Sandbox Container         │
│                                         │
│  ┌──────────────────────────────────┐  │
│  │   SpreadJS Browser Environment   │  │
│  │   (spreadjs_env_app.py)          │  │
│  └──────────────────────────────────┘  │
│                                         │
│  ┌──────────────────────────────────┐  │
│  │   Agent Routes (In-Memory)       │  │
│  │   (sandbox_agent_routes.py)      │  │
│  │   - POST /{client_id}/events     │  │
│  │   - GET  /{tool_call_id}/exec    │  │
│  └──────────────────────────────────┘  │
│                                         │
│         All at http://localhost:8000    │
└─────────────────────────────────────────┘
                     ▲
                     │
                Direct HTTP
                     │
          ┌──────────┴──────────┐
          │                     │
    Python Client          Browser Frontend
    (execute_code)        (SSE connection)
```

## Key Components

### 1. Sandbox Agent Routes (`sandbox_agent_routes.py`)
- **In-memory implementation** using Python dict and asyncio.Queue
- **No Modal primitives** (no Dict/Queue) - avoids authentication issues
- **Endpoints:**
  - `POST /agents/{client_id}/events` - Post execute-code events
  - `GET /agents/{tool_call_id}/exec` - Poll for execution results (90s timeout)
  - `GET /agents/{client_id}/events` - SSE stream for events

### 2. Session API (`session_api.py`)
- Creates Modal sandboxes
- Returns `agent_url` pointing directly to sandbox tunnel URL
- **No proxy layer** - clients connect directly to sandbox

### 3. Client (`sheet_env_client.py`)
- After session creation, updates `agent_client.base_url` to use returned `agent_url`
- All agent operations go directly to sandbox

## Benefits

1. **Simpler** - Single container deployment, no proxy layer
2. **Faster** - Direct connection, lower latency
3. **No authentication issues** - In-memory storage instead of Modal primitives
4. **Easier debugging** - All logs in one place

## Agent URL Flow

1. Client calls `POST /sessions` to create session
2. Session API creates sandbox and returns:
   ```json
   {
     "session_id": "env-abc123",
     "tunnel_url": "https://env-abc123.modal.run",
     "agent_url": "https://env-abc123.modal.run/agents"
   }
   ```
3. Client updates its agent_client to use `agent_url`
4. All agent operations go directly to sandbox tunnel URL
5. Browser frontend is configured with same tunnel URL

## Files

- `multicut/webenv/server/sandbox_agent_routes.py` - In-memory agent routes
- `multicut/webenv/server/spreadjs_env_app.py` - Includes agent router
- `multicut/webenv/server/session_api.py` - Returns direct agent_url
- `rl_env/envs/sheet_env/sheet_env_client.py` - Uses returned agent_url

## Configuration

The sandbox is named using the session_id for easy identification in Modal dashboard.

Example: session `env-abc123` creates sandbox named `env-abc123`.
