# Multicut

Simple MVP control plane for managing Windows VMs and spreadsheet sessions.

## Architecture

- **API Server** (`servers/api_server/`): FastAPI server with three main route groups

  - VM routes: AWS Windows VM lifecycle management
  - Session routes: Spreadsheet environment management (one VM can host multiple sessions)
  - Agent routes: Communication with node agents deployed on VMs

- **Cutlet** (`cutlet/`): Node.js agent deployed on each Windows VM
  - Sends heartbeats to the API server
  - Receives and executes commands
  - Reports system status

## Quick Start

### 1. Install Python dependencies

```bash
cd multicut
pip install -e .
```

### 2. Start the API server

```bash
python -m multicut.servers.api_server.main
```

The server will start on `http://localhost:8000`. Check the API docs at `http://localhost:8000/docs`.

### 3. Install and run the Node agent

```bash
cd cutlet
npm install
npm start
```

Configure the agent with environment variables:

- `API_SERVER_URL`: URL of the API server (default: `http://localhost:8000/api`)
- `AGENT_ID`: Unique identifier for this agent (default: `agent-<hostname>`)
- `VM_ID`: VM identifier this agent is running on (default: `vm-<hostname>`)
- `HEARTBEAT_INTERVAL`: Heartbeat interval in milliseconds (default: 30000)

## API Examples

### VM Management

```bash
# Create a VM
curl -X POST http://localhost:8000/api/vms/create \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-1", "instance_type": "t3.medium"}'

# Get VM status
curl http://localhost:8000/api/vms/vms-1

# List all VMs
curl http://localhost:8000/api/vms/all/list

# Start/Stop VM
curl -X POST http://localhost:8000/api/vms/vms-1/start
curl -X POST http://localhost:8000/api/vms/vms-1/stop
```

### Session Management

```bash
# Create a session on a VM
curl -X POST http://localhost:8000/api/sessions/create \
  -H "Content-Type: application/json" \
  -d '{"session_id": "session-1", "vm_id": "vm-1", "spreadsheet_type": "excel"}'

# Get session status
curl http://localhost:8000/api/sessions/sessions-1

# List all sessions (optionally filter by VM)
curl http://localhost:8000/api/sessions/all/list?vm_id=vm-1

# Activate/Stop session
curl -X POST http://localhost:8000/api/sessions/sessions-1/activate
curl -X POST http://localhost:8000/api/sessions/sessions-1/stop
```

### Agent Management

```bash
# Agents register automatically on startup

# Get agent status
curl http://localhost:8000/api/agent/agent-hostname

# List all agents
curl http://localhost:8000/api/agent/all/list

# Send a command to an agent
curl -X POST "http://localhost:8000/api/agent/agent-hostname/command?command=ping"
```

## Scheduler Integration

The scheduler should interact with the API server to:

1. Query available VMs via `GET /api/vms/all/list`
2. Check VM capacity by looking at the `sessions` list for each VM
3. Create new sessions via `POST /api/sessions/create` on VMs with available capacity
4. Monitor agent health via `GET /api/agent/all/list` to ensure agents are responding

## Next Steps

This is a simple MVP. Future enhancements could include:

- Real AWS integration (currently uses in-memory storage)
- Persistent storage (database)
- Authentication and authorization
- More sophisticated scheduling logic
- Session health monitoring
- Automatic VM scaling
- Metrics and logging
