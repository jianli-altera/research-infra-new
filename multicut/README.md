# Multicut

Simple MVP control plane for managing Windows VMs and spreadsheet sessions.

## Architecture

- **API Server** (`servers/api_server/`): FastAPI server with three main route groups

  - VM routes: AWS Windows VM lifecycle management
  - Session routes: Spreadsheet environment management (one VM can host multiple sessions)

- **Cutlet** (`cutlet/`): Python agent deployed on each Windows VM

  - Sends heartbeats to the API server
  - Receives and executes commands
  - Reports system status

- **Agent Proxy** (`agent_proxy/`): FastAPI server that acts as a proxy of the langgraph agent server.

## Quick Start

### 1. Install Python dependencies

```bash
cd multicut
pip install -e .
```

### 2. Start the API server

```bash
uv run -m multicut.servers.cli.main
```

The server will start on `http://localhost:8000`. Check the API docs at `http://localhost:8000/docs`.

### 3. Install and run the Node agent

```bash
cd cutlet
uv run -m multicut.cutlet.main
```

Configure the agent with environment variables:

- `API_SERVER_URL`: URL of the API server (default: `http://localhost:8000/api`)
- `VM_ID`: VM identifier this agent is running on (default: `vm-<hostname>`)
- `HEARTBEAT_INTERVAL`: Heartbeat interval in milliseconds (default: 30000)

## System Design Overview

For the design of the multicut system, please start with [Architecture Overview](./docs/system_design/architecture.md)
