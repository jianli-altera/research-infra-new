# SpreadJS Web Environment Service

**Version:** 0.1.2 | [Changelog](CHANGELOG.md)

A Modal-based service for managing browser-automated SpreadJS sessions. Provides isolated sandboxes with Playwright for programmatic interaction with SpreadJS frontends.

## Installation

### For End Users (Recommended)

Install directly from the Git repository:

```bash
# Install from main branch
pip install git+https://github.com/lyfegame/research-infra.git@main#subdirectory=webenv

# Or install from a specific commit for reproducibility
pip install git+https://github.com/lyfegame/research-infra.git@d3856a13#subdirectory=webenv

# With SSH (if you have SSH keys configured)
pip install git+ssh://git@github.com/lyfegame/research-infra.git@main#subdirectory=webenv
```

After installation, install Playwright browsers:

```bash
playwright install chromium
```

### Run the Server

Once installed, start the server with:

```bash
spreadjs-server
```

The server will start on `http://0.0.0.0:8000` by default.

### Alternative: Install from Wheel File

If you have a pre-built wheel file:

```bash
pip install spreadjs_webenv_sandbox-0.1.0-py3-none-any.whl
playwright install chromium
spreadjs-server
```

## Quick Start

### Using the Service

The service provides two main interfaces:

**1. Direct Sandbox API** - Control a single browser session directly:
- Assuming you know a Sandbox URL
- Start a session with a spreadsheet
- Submit user queries
- Download checkpoints
- Stop the session

See [`examples/example_basic_workflow.py`](./examples/example_basic_workflow.py)

**2. Session Management API** - Create and manage multiple isolated sandboxes:
- Create/list/delete sessions
- Each session runs in its own Modal sandbox
- Health checking and status monitoring

See [`examples/example_session_api_client.py`](./examples/example_session_api_client.py)

### Examples

All examples are in [`examples/`](./examples/):

- **`example_basic_workflow.py`** - Basic workflow with the sandbox API
- **`example_session_api_client.py`** - Managing multiple sessions via the session API
- **`example_health_check.py`** - Service health monitoring
- **`example_list_sessions.py`** - Querying active sessions
- **`example_video_recording.py`** - Recording browser interactions

## Architecture

!! NOTE: this is a stop-gap, the plan is to move this to multi-cut api server.

```
┌─────────────────────────────────────────────────────┐
│  Session Management API (session_api.py)            │
│  - Creates and manages Modal sandboxes              │
│  - Health checking and lifecycle management         │
└──────────────────┬──────────────────────────────────┘
                   │ spawns
                   ↓
┌─────────────────────────────────────────────────────┐
│  Modal Sandbox (spreadjs_env_app.py)                │
│  - Isolated browser environment per session         │
│  - Playwright automation for SpreadJS               │
│  - Checkpoint downloads and video recording         │
└─────────────────────────────────────────────────────┘
```

### Key Components

- **`server/session_api.py`** - High-level session management API that spawns Modal sandboxes
- **`server/spreadjs_env_app.py`** - Low-level sandbox service that runs browser automation
- **`server/browser_utils.py`** - Playwright utilities for SpreadJS interaction
- **`server/modal_utils.py`** - Modal infrastructure configuration (images, volumes)

**Design**: The session API provides orchestration and isolation by creating independent Modal sandboxes. Each sandbox runs `spreadjs_env_app.py` with its own browser instance.

## Development

### Prerequisites

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies in editable mode
cd webenv
uv pip install -e .

# Install Playwright browsers
playwright install chromium
```

### Run Locally

**Start the local Playwright Service:**
```bash
# Option 1: Using the installed command
spreadjs-server

# Option 2: Using Python module directly
python -m webenv.cli.main
```

### Building for Distribution

To build a wheel for distribution:

```bash
# Install build tools
pip install build

# Build the package
cd webenv
python -m build

# The wheel will be created in dist/
# dist/spreadjs_webenv_sandbox-0.1.0-py3-none-any.whl
```

You can then share this wheel file with users or upload it to a private package registry.

**Start a remote Playwright Service:**
```bash
cd webenv
python -m webenv.cli.remote_main create
# or python -m webenv.cli.remote_main to read help
```

### Deploy to Modal

**Deploy the session management API:**
```bash
modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py
```

### Environment Variables

Create a `.env` file or set environment variables:

```bash
# Optional: Configure Modal secrets
MODAL_TOKEN_ID=your-token-id
MODAL_TOKEN_SECRET=your-token-secret

# Optional: Override default URLs in examples
SESSION_API_URL=https://your-deployed-url.modal.run
```

### Testing

Run any example to verify your deployment:

```bash
# Test the basic workflow
python examples/example_basic_workflow.py

# Test session management
python examples/example_session_api_client.py

# Quick health check
python examples/example_health_check.py
```

## Error Handling

The service implements intelligent error handling for file downloads and session initialization:

### HTTP Error Classification

**Non-Retriable Errors (Fail Fast)**:
- `400 Bad Request` - Invalid parameters or configuration
- `404 Not Found` - File does not exist at the specified URL
- `403 Forbidden` - Access denied to the resource
- Other 4xx client errors

These errors will **not be retried** as they indicate client-side issues that won't resolve with retries.

**Retriable Errors (Exponential Backoff)**:
- `500-599` Server Errors - Upstream service issues
- Network timeouts and connection errors
- Transient failures

These errors are retried up to 3 times with exponential backoff (4-15 seconds between attempts).

### HTTP Status Code Responses

The Session API returns appropriate status codes:
- `400 Bad Request` - Invalid file URL or session parameters (e.g., 404 from file download)
- `502 Bad Gateway` - Sandbox service errors or communication failures
- `504 Gateway Timeout` - Timeout waiting for sandbox response
- `500 Internal Server Error` - Unexpected errors

### Example Error Response

```json
{
  "detail": "Invalid file URL: File not accessible at https://example.com/missing.xlsx: HTTP 404 Not Found"
}
```

Error messages include diagnostic information when available (screenshots, videos) for debugging.

## API Endpoints

### Session Management API (Bookkeeping Layer)

**Base URL**: Session API service

- `POST /sessions` - Create VM + initialize browser session (returns `tunnel_url`)
- `GET /sessions` - List all sessions with health status
- `GET /sessions/{session_id}` - Get session details and health status
- `DELETE /sessions/{session_id}` - Terminate VM and clean up
- `POST /vms` - Create VM only (no browser session)
- `GET /health` - Health check

### Direct Sandbox API (Runtime Layer)

**Base URL**: `{tunnel_url}` (obtained from session creation)

- `POST /sessions` - Initialize browser session with spreadsheet
- `DELETE /sessions/{session_id}` - Stop browser session
- `POST /sessions/{session_id}/run_agent_query` - Submit agent query asynchronously (returns query_id)
- `GET /sessions/{session_id}/agent_queries/{query_id}` - Poll for query status
- `GET /sessions/{session_id}/agent_queries/{query_id}/data` - Get share link and conversation data
- `POST /sessions/{session_id}/execute_code` - Execute code directly in workbook context
- `GET /sessions/{session_id}/download` - Download current spreadsheet state
- `POST /sessions/{session_id}/upload` - Upload file (supports multipart and base64)
- `GET /sessions` - List active sessions in this sandbox
- `GET /health` - Health check

## Package Info

- **Package**: `spreadjs-webenv-sandbox`
- **Version**: `0.1.0`
- **Python**: `>=3.10`

See [`pyproject.toml`](./pyproject.toml) for full dependency list.

