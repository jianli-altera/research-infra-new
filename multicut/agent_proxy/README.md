# Agent Proxy

Independent server for agent routes mimicking longcut server endpoints using Modal infrastructure.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
  - [Components](#components)
  - [State Management](#state-management)
  - [Authentication](#authentication)
- [API Endpoints](#api-endpoints)
  - [Server Info](#server-info)
  - [Tool Execution](#tool-execution)
  - [Checkpoint Management](#checkpoint-management)
  - [File Management](#file-management)
  - [Event Streaming](#event-streaming)
- [User Guide](#user-guide)
  - [Installation](#installation)
  - [Basic Usage](#basic-usage)
  - [Python Client Examples](#python-client-examples)
- [Deployment](#deployment)
- [Historical Notes](#historical-notes)

## Overview

Agent Proxy is a standalone FastAPI server deployed on Modal that provides endpoints for AI agent communication. It mimics the longcut server architecture but uses Modal.Dict and Modal.Queue instead of Redis for distributed state management.

**Key Features:**

- Direct client-to-agent communication
- Distributed state management with Modal infrastructure
- File and checkpoint management
- Real-time event streaming via SSE
- User-scoped data isolation

## Architecture

### Components

```
agent_proxy/
├── agent_routes.py          # Main API endpoints
├── main.py                  # FastAPI app setup
├── modal_deployment.py      # Modal deployment configuration
├── modal_data.py            # Modal image and dependencies
└── pyproject.toml           # Project dependencies
```

### State Management

The service uses Modal's distributed infrastructure:

**Modal Dicts (Key-Value Storage):**

- `agent-tool-results` - Stores tool execution results
- `agent-custom-events` - Event metadata storage
- `agent-checkpoints` - Excel file checkpoints
- `agent-user-files` - User-uploaded files

**Modal Queues (Message Passing):**

- `agent-custom-events-queue` - Real-time event distribution with client partitioning

### Authentication

The service uses bearer token authentication. The bearer token serves as the session ID and user identity.

**Authentication Header:**

```
Authorization: Bearer <session_id>
```

**Example:**

```bash
curl --location 'https://your-modal-app.modal.run/agents/whoami' \
--header 'Authorization: Bearer my-session-123'
```

**Behavior:**

- If no `Authorization` header is provided, the user is treated as "anonymous" with `is_authenticated=False`
- If the header format is invalid, a 401 error is returned
- The bearer token is used directly as the user identity for all operations
- All file storage is scoped to the token/identity for data isolation

## API Endpoints

Base URL: `https://your-modal-app.modal.run/agents`

### Server Info

#### `GET /agents/`

Get server version information.

**Response:**

```json
{
  "version": "1.0.1"
}
```

#### `GET /agents/whoami`

Get current user information from bearer token.

**Headers:**

- `Authorization: Bearer <session_id>` - Session ID used as identity

**Example Request:**

```bash
curl --location 'https://your-modal-app.modal.run/agents/whoami' \
--header 'Authorization: Bearer my-session-123'
```

**Response:**

```json
{
  "identity": "my-session-123",
  "is_authenticated": true,
  "email": "my-session-123@multicut.ai",
  "name": "Session my-session-123"
}
```

### Tool Execution

#### `POST /agents/{tool_call_id}/exec`

Agent posts the result of a tool execution.

**Request Body:**

```json
{
  "content": {
    "result": "Tool execution completed",
    "data": {...}
  },
  "artifact": {
    "additional_info": "..."
  }
}
```

**Response:**

```json
{
  "message": "Result sent"
}
```

#### `GET /agents/{tool_call_id}/exec?timeout=300`

Wait for tool execution result (blocking with timeout).

**Query Parameters:**

- `timeout` - Timeout in seconds (default: 300)

**Response:**

```json
{
  "content": {...},
  "artifact": {...}
}
```

### Checkpoint Management

#### `GET /agents/{checkpoint_id}/checkpoint`

Download a checkpoint file.

**Response:**

- Binary Excel file (.xlsx)
- Content-Type: `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`

#### `POST /agents/{checkpoint_id}/checkpoint`

Upload a checkpoint file.

**Request:**

- Multipart form data with file upload

**Response:**

```json
{
  "message": "Checkpoint saved"
}
```

### File Management

#### `POST /agents/upload`

Upload a file for the authenticated user.

**Request:**

- Multipart form data
  - `file`: File to upload
  - `file_id`: Unique file identifier

**Response:**

```json
{
  "file_id": "file-123",
  "mime_type": "application/pdf",
  "filename": "document.pdf"
}
```

### Event Streaming

#### `GET /agents/{client_id}/events`

Stream custom events via Server-Sent Events (SSE).

**Response:**

- SSE stream with events and heartbeats
- Event format:
  ```
  event: custom_event_name
  data: {"key": "value"}
  ```

#### `POST /agents/{client_id}/events`

Post a custom event to a specific client.

**Request Body:**

```json
{
  "name": "agent_update",
  "data": {
    "status": "processing",
    "progress": 0.5
  }
}
```

**Response:**

```json
{
  "message": "Event posted",
  "event_name": "agent_update",
  "client_id": "client-123"
}
```

## User Guide

### Installation

```bash
# Install dependencies
pip install httpx aiofiles sseclient-py

# Or add to your requirements.txt
echo "httpx>=0.25.0" >> requirements.txt
echo "aiofiles>=23.0.0" >> requirements.txt
echo "sseclient-py>=1.7.2" >> requirements.txt
```

### Basic Usage

Set the base URL for your deployed Modal app:

```python
BASE_URL = "https://your-modal-app.modal.run/agents"
```

### Python Client Examples

#### 1. Check Server Status

```python
import httpx

async def check_server():
    async with httpx.AsyncClient() as client:
        # Check version
        response = await client.get(f"{BASE_URL}/")
        print(f"Server version: {response.json()}")

        # Check user info with bearer token
        headers = {
            "Authorization": "Bearer my-session-123"
        }
        response = await client.get(f"{BASE_URL}/whoami", headers=headers)
        print(f"User info: {response.json()}")

# Run
import asyncio
asyncio.run(check_server())
```

#### 2. Tool Execution Pattern

```python
import httpx
import uuid

async def execute_tool_with_agent():
    """Execute a tool and wait for agent response"""
    tool_call_id = str(uuid.uuid4())
    headers = {"Authorization": "Bearer my-session-123"}

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Agent posts result
        result = {
            "content": {
                "status": "success",
                "output": "Tool execution completed",
                "data": {"value": 42}
            },
            "artifact": {
                "metadata": "Additional context"
            }
        }

        response = await client.post(
            f"{BASE_URL}/{tool_call_id}/exec",
            json=result,
            headers=headers
        )
        print(f"Result posted: {response.json()}")

        # Client waits for result
        response = await client.get(
            f"{BASE_URL}/{tool_call_id}/exec?timeout=30",
            headers=headers
        )
        print(f"Result retrieved: {response.json()}")

asyncio.run(execute_tool_with_agent())
```

#### 3. Checkpoint Management

```python
import httpx

async def manage_checkpoints():
    """Upload and download checkpoint files"""
    checkpoint_id = "checkpoint-123"
    headers = {"Authorization": "Bearer my-session-123"}

    async with httpx.AsyncClient() as client:
        # Upload checkpoint
        with open("spreadsheet.xlsx", "rb") as f:
            files = {"file": ("spreadsheet.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
            response = await client.post(
                f"{BASE_URL}/{checkpoint_id}/checkpoint",
                files=files,
                headers=headers
            )
            print(f"Upload: {response.json()}")

        # Download checkpoint
        response = await client.get(
            f"{BASE_URL}/{checkpoint_id}/checkpoint",
            headers=headers
        )

        # Save downloaded file
        with open("downloaded_checkpoint.xlsx", "wb") as f:
            f.write(response.content)
        print("Checkpoint downloaded successfully")

asyncio.run(manage_checkpoints())
```

#### 4. File Upload

```python
import httpx

async def upload_file():
    """Upload a file with metadata"""
    headers = {"Authorization": "Bearer my-session-123"}

    async with httpx.AsyncClient() as client:
        with open("document.pdf", "rb") as f:
            files = {"file": ("document.pdf", f, "application/pdf")}
            data = {"file_id": "doc-456"}

            response = await client.post(
                f"{BASE_URL}/upload",
                files=files,
                data=data,
                headers=headers
            )
            print(f"File uploaded: {response.json()}")

asyncio.run(upload_file())
```

#### 5. Event Streaming (SSE)

```python
import httpx
import json

async def stream_events():
    """Listen to server-sent events"""
    client_id = "client-123"
    headers = {"Authorization": "Bearer my-session-123"}

    async with httpx.AsyncClient() as client:
        async with client.stream(
            "GET",
            f"{BASE_URL}/{client_id}/events",
            headers=headers,
            timeout=None
        ) as response:
            async for line in response.aiter_lines():
                if line.startswith("data:"):
                    data = json.loads(line[5:].strip())
                    print(f"Received event: {data}")
                elif line.startswith("event:"):
                    event_type = line[6:].strip()
                    print(f"Event type: {event_type}")

# Run in background
import asyncio
asyncio.create_task(stream_events())
```

#### 6. Post Custom Event

```python
import httpx

async def post_event():
    """Post a custom event to a client"""
    client_id = "client-123"
    headers = {"Authorization": "Bearer my-session-123"}

    async with httpx.AsyncClient() as client:
        event = {
            "name": "agent_update",
            "data": {
                "status": "processing",
                "progress": 0.75,
                "message": "Almost done"
            }
        }

        response = await client.post(
            f"{BASE_URL}/{client_id}/events",
            json=event,
            headers=headers
        )
        print(f"Event posted: {response.json()}")

asyncio.run(post_event())
```

#### 7. Complete Workflow Example

```python
import httpx
import uuid
import asyncio

async def complete_workflow():
    """Complete workflow: upload file, execute tool, manage checkpoint, stream events"""
    headers = {
        "Authorization": "Bearer workflow-session-456"
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. Check authentication
        response = await client.get(f"{BASE_URL}/whoami", headers=headers)
        user = response.json()
        print(f"Authenticated as: {user['identity']}")

        # 2. Upload input file
        with open("input.xlsx", "rb") as f:
            files = {"file": ("input.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
            data = {"file_id": "input-file-123"}
            response = await client.post(
                f"{BASE_URL}/upload",
                files=files,
                data=data,
                headers=headers
            )
            print(f"Input uploaded: {response.json()}")

        # 3. Execute tool
        tool_call_id = str(uuid.uuid4())
        result = {
            "content": {
                "status": "completed",
                "output_file": "output-file-123"
            }
        }
        await client.post(
            f"{BASE_URL}/{tool_call_id}/exec",
            json=result,
            headers=headers
        )
        print(f"Tool execution posted")

        # 4. Save checkpoint
        checkpoint_id = str(uuid.uuid4())
        with open("output.xlsx", "rb") as f:
            files = {"file": ("output.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
            response = await client.post(
                f"{BASE_URL}/{checkpoint_id}/checkpoint",
                files=files,
                headers=headers
            )
            print(f"Checkpoint saved: {response.json()}")

        # 5. Post completion event
        event = {
            "name": "workflow_complete",
            "data": {
                "checkpoint_id": checkpoint_id,
                "status": "success"
            }
        }
        response = await client.post(
            f"{BASE_URL}/workflow-session-456/events",
            json=event,
            headers=headers
        )
        print(f"Completion event posted: {response.json()}")

asyncio.run(complete_workflow())
```

## Deployment

Deploy to Modal:

```bash
# From the research-infra directory
modal deploy multicut/agent_proxy/modal_deployment.py
```

The service will be available at your Modal app URL.

## Historical Notes

These endpoints are designed to mimic the original `longcut` server patterns, which provided agent communication endpoints for the Longcut AI-powered Excel automation platform. This implementation replaces Redis-based state management with Modal's distributed infrastructure while maintaining API compatibility.

**Key Differences from Longcut Server:**

- Uses Modal.Dict instead of Redis for key-value storage
- Uses Modal.Queue instead of Redis queues for event streaming
- Direct client-agent communication (no session management)
- Simplified architecture without session lifecycle management
