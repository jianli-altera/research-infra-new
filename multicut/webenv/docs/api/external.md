# External API Contract

This document defines the **external API contract** that must be maintained for users of the spreadsheet environment service. This is the stable interface that clients depend on.

## Version

**API Version**: 1.0
**Last Updated**: 2025-01-24

---

## Overview

The Spreadsheet Environment Service provides HTTP REST APIs for managing spreadsheet sessions and executing code:

1. **Session Management API** - Create, manage, and delete spreadsheet sessions
2. **Agent Proxy API** - Execute code and interact with the spreadsheet via events
3. **Checkpoint API** - Download spreadsheet state as Excel files

All APIs use **Bearer token authentication** via the `Authorization` header.

---

## 1. Session Management API

### Base URL

Configured by client, typically: `https://<deployment>.modal.run`

### Authentication

```
Authorization: Bearer <session_id_or_token>
```

### Endpoints

#### POST /sessions

Create a new spreadsheet session with a browser environment.

**Request**:
```json
{
  "session_id": "env-abc123",
  "spreadsheet_type": "spreadjs",
  "init_file_url": "https://example.com/file.xlsx",
  "api_url": "https://pr-sc-2442.shortcut.ai",
  "agent_url": "https://my-api.example.com/agents",
  "vm_id": null,
  "port": 8000,
  "timeout": 43200,
  "cpu": 3,
  "memory": 2048
}
```

**Request Fields**:
- `session_id` (string, required): Unique identifier for the session
- `spreadsheet_type` (string, optional): Type of spreadsheet (`"spreadjs"` or `"excel"`, default: `"spreadjs"`)
- `init_file_url` (string, optional): URL to initial Excel/spreadsheet file to load
- `api_url` (string, optional): Spreadsheet frontend API URL (default: `"https://pr-sc-2442.shortcut.ai"`)
- `agent_url` (string, required): Agent API base URL for code execution
- `vm_id` (string, optional): Reuse existing VM by ID
- `port` (integer, optional): Port for sandbox service (default: `8000`)
- `timeout` (integer, optional): Session timeout in seconds (default: `43200` = 12 hours)
- `cpu` (integer, optional): CPU cores (default: `3`)
- `memory` (integer, optional): Memory in MB (default: `2048`)

**Response** (200 OK):
```json
{
  "session_id": "env-abc123",
  "vm_id": "sb-xyz789",
  "tunnel_url": "https://env-abc123--sandbox.modal.run",
  "agent_url": "https://my-api.example.com/agents",
  "status": "active",
  "is_alive": true,
  "spreadsheet_type": "spreadjs",
  "api_url": "https://pr-sc-2442.shortcut.ai",
  "created_at": "2025-01-24T10:30:00Z"
}
```

**Response Fields**:
- `session_id`: Session identifier
- `vm_id`: Virtual machine identifier
- `tunnel_url`: Direct tunnel URL to sandbox (for internal use)
- `agent_url`: Agent API URL for code execution (use this for all agent operations!)
- `status`: Session status (`"creating"`, `"active"`, `"terminated"`)
- `is_alive`: Whether session is alive
- `spreadsheet_type`: Type of spreadsheet
- `api_url`: Frontend API URL
- `created_at`: ISO timestamp of creation

**Client Usage**:
```python
# Use the returned agent_url for all agent operations
agent_client.base_url = response["agent_url"]
# => "https://my-api.example.com/agents"
```

---

#### GET /sessions/{session_id}

Get details about a specific session.

**Response** (200 OK):
```json
{
  "session_id": "env-abc123",
  "vm_id": "sb-xyz789",
  "tunnel_url": "https://env-abc123--sandbox.modal.run",
  "agent_url": "https://my-api.example.com/sessions/env-abc123/agents",
  "status": "active",
  "is_alive": true,
  "created_at": "2025-01-24T10:30:00Z"
}
```

---

#### GET /sessions

List all active sessions with health status.

**Response** (200 OK):
```json
{
  "sessions": [
    {
      "session_id": "env-abc123",
      "vm_id": "sb-xyz789",
      "status": "active",
      "is_alive": true,
      "health": "healthy",
      "created_at": "2025-01-24T10:30:00Z"
    }
  ]
}
```

---

#### DELETE /sessions/{session_id}

Delete a session and terminate the VM.

**Response** (200 OK):
```json
{
  "message": "Session deleted successfully",
  "session_id": "env-abc123",
  "vm_id": "sb-xyz789"
}
```

---

#### POST /sessions/{session_id}/download_checkpoint

Download the current state of the SpreadJS spreadsheet as an Excel file.

**Note**: Only works for `spreadsheet_type="spreadjs"`.

**Response** (200 OK):
- Content-Type: `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
- Content-Disposition: `attachment; filename=checkpoint_{session_id}.xlsx`
- Body: Binary Excel file content

---

## 2. Agent Proxy API

### Base URL

The `agent_url` returned from session creation, e.g.:
```
https://my-api.example.com/agents
```

### User-Facing Endpoints

These endpoints are for **client/user applications** to interact with the agent.

#### POST /{client_id}/events

Post a custom event for code execution or other agent operations.

**Request**:
```json
{
  "name": "execute-code",
  "data": {
    "tool_call_id": "call_abc123",
    "code": "const result = 42; return result;"
  }
}
```

**Request Fields**:
- `name` (string): Event name (e.g., `"execute-code"`, `"restore"`)
- `data` (object): Event-specific data

**Response** (200 OK):
```json
{
  "message": "Event posted",
  "event_name": "execute-code",
  "client_id": "env-abc123",
  "session_id": "env-abc123"
}
```

---

#### GET /{tool_call_id}/exec

Wait for and retrieve the result of a tool execution (long-polling).

**Query Parameters**:
- `timeout` (integer, optional): Timeout in seconds (default: `300`)

**Response** (200 OK):
```json
{
  "content": {
    "status": "SUCCESS",
    "result": 42,
    "logs": ["Execution completed"]
  },
  "artifact": {
    "checkpoint_id": "call_abc123"
  }
}
```

**Response** (408 Timeout):
```json
{
  "detail": "Timeout waiting for tool call call_abc123 in session env-abc123"
}
```

---

### Internal Endpoints (Not for Users)

The following endpoints exist but are **only for internal use by the sandbox environment**. Users should not call these directly:

- `POST /sessions/{session_id}/agents/{tool_call_id}/exec` - Sandbox posts execution results here
- `GET /sessions/{session_id}/agents/{client_id}/events` - Sandbox subscribes to events via SSE

These are documented in `internal.md` for developers working on the service.

---

## Breaking Changes Policy

**Guaranteed Stable**:
- Session Management API endpoints and request/response schemas
- Agent Proxy API endpoints for code execution
- Request/response field names and types

**May Change**:
- Internal tunnel URLs (use `agent_url` instead)
- Session metadata fields (non-critical fields may be added/removed)
- Default URLs and configuration values

**Deprecation Process**:
1. New version announced with deprecation warnings
2. 3-month deprecation period
3. Old version removed with major version bump

---

## Support

For questions or issues:
- GitHub Issues: [research-infra/issues](https://github.com/altera/research-infra/issues)
- Email: research-infra@altera.ai
