# Cutlet Usage Guide

## Installation

### Using uv (recommended)

```bash
# From the cutlet directory
cd multicut/cutlet

# Run directly with uv
uv run cutlet --api-server-url https://api.example.com

# Or install in development mode
uv pip install -e .
```

### Using pip

```bash
cd multicut/cutlet
pip install -e .
```

## Running Cutlet

### Command Line

```bash
# Basic usage
cutlet --api-server-url https://api.example.com

# With custom pool size
cutlet --api-server-url https://api.example.com --max-pool-size 8

# With custom work directory
cutlet --api-server-url https://api.example.com --work-dir /path/to/workdir

# With custom git repo path (for updates)
cutlet --api-server-url https://api.example.com --git-repo-path /path/to/repo
```

### With uv run

```bash
# Run without installing
uv run cutlet --api-server-url https://api.example.com

# Run with extra dependencies
uv run --extra dev cutlet --api-server-url https://api.example.com
```

### Python API

```python
import asyncio
from cutlet import Cutlet, CutletConfig

async def main():
    config = CutletConfig(
        vm_id="my-vm",
        api_server_url="https://api.example.com",
        max_pool_size=4,
    )

    cutlet = Cutlet(config)
    await cutlet.start()

if __name__ == "__main__":
    asyncio.run(main())
```

## Configuration

### Command Line Options

- `--api-server-url` (required): URL of the API server for SSE events and heartbeats
- `--max-pool-size` (default: 4): Maximum number of Excel actors in the pool
- `--work-dir` (default: platform-specific): Working directory for actor files
- `--git-repo-path` (default: current directory): Git repository path for code updates

### Environment

- `APPIUM_URL` (default: `http://127.0.0.1:4723`): WinAppDriver URL for UI automation

### VM ID Detection

The VM ID is automatically detected from:

1. AWS instance metadata (`aws-{instance-id}`)
2. GCP instance metadata (`gcp-{instance-id}`)
3. Azure instance metadata (`azure-{vm-id}`)
4. Hostname fallback (`local-{hostname}`)

## Architecture

```
Cutlet (Orchestrator)
├── SSE Event Stream → API Server
├── Heartbeat Loop (10s) → API Server
├── ExcelPool (Resource Manager)
│   ├── Actor 0 (READY)
│   ├── Actor 1 (BUSY - Session ABC)
│   ├── Actor 2 (READY)
│   └── Actor 3 (BUSY - Session XYZ)
└── Updator (Code Updates)
    └── Git Pull + Restart
```

## Events

### Received Events (SSE)

- `START_SESSION`: Allocate actor and start Excel session
- `STOP_SESSION`: Release actor from session
- `UPDATE`: Pull latest code and restart
- `CONFIGURE_POOL`: Update pool configuration
- `HEALTH_CHECK`: Trigger immediate heartbeat

### Sent Events (Heartbeat)

```json
{
  "vm_id": "aws-i-1234567890",
  "capacity": {
    "total": 4,
    "idle": 2,
    "busy": 2,
    "failed": 0,
    "available": 2
  },
  "pool_config": {
    "max_pool_size": 8,
    "min_pool_size": 4
  },
  "active_sessions": 2,
  "actors": {
    "actor_0": { "state": "ready", "session_id": null },
    "actor_1": {
      "state": "busy",
      "session_id": "abc",
      "session_duration": 120.5
    }
  }
}
```

## Development

### Running Tests

```bash
uv run pytest
```

### Linting

```bash
uv run ruff check .
uv run black --check .
```

### Building

```bash
uv build
```
