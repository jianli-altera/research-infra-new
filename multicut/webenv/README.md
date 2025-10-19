# SpreadJS Web Environment Service

A Modal-based service for managing browser-automated SpreadJS sessions. Provides isolated sandboxes with Playwright for programmatic interaction with SpreadJS frontends.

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

# Install dependencies
cd multicut/webenv
uv pip install -e .

# Install Playwright browsers
playwright install chromium
```

### Run Locally

**Start the local Playwright Service:**
```bash
cd multicut/webenv
python -m multicut.webenv.cli.main
```

**Start a remote Playwright Service:**
```bash
cd multicut/webenv
python -m multicut.webenv.cli.remote_main create
# or python -m multicut.webenv.cli.remote_main to read help
```

### Deploy to Modal

**Deploy the session management API:**
```bash
modal deploy multicut/webenv/cli/modal_session_deployment.py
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

## API Endpoints

### Direct Sandbox API

- `POST /start_session` - Initialize a browser session with a spreadsheet
- `POST /user_input` - Submit a user query to the agent
- `POST /download_checkpoint` - Get the current spreadsheet state
- `POST /stop_session` - Terminate the session
- `GET /health` - Health check

### Session Management API

- `POST /vms` - Create a new Modal VM (infrastructure only)
- `POST /sessions` - Create a new isolated VM session (all-in-one)
- `GET /sessions` - List all active sessions
- `GET /sessions/{session_id}` - Get session details and health status
- `DELETE /sessions/{session_id}` - Terminate a session and clean up
- `GET /health` - Health check

## Package Info

- **Package**: `spreadjs-webenv-sandbox`
- **Version**: `0.1.0`
- **Python**: `>=3.10`

See [`pyproject.toml`](./pyproject.toml) for full dependency list.

