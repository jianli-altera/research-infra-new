# Quick Start Guide

Get up and running with Multicut in 5 minutes!

## Prerequisites

- Python 3.11 or higher
- pip (Python package manager)
- Git (optional, for cloning the repository)

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/your-org/multicut.git
cd multicut
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

Or install the package:

```bash
pip install -e .
```

## Running Locally

### Step 1: Start the API Server

The API server manages all VMs and sessions:

```bash
python -m multicut.servers.api_server.main
```

You should see:

```
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

**Test it**:

```bash
curl http://localhost:8000/health
# {"status": "ok"}
```

### Step 2: Start a Cutlet (VM Agent)

In a **new terminal**, start the cutlet:

```bash
python -m multicut.cutlet.main
```

You should see:

```
INFO - ============================================================
INFO - Cutlet - VM Node Agent
INFO - ============================================================
INFO - VM ID: vm-your-hostname
INFO - API Server: http://localhost:8000
INFO - Starting VM monitor...
INFO - Starting VM heartbeat loop (every 10s)
INFO - Starting session watch (SSE streaming)...
INFO - Connected to watch stream for VM vm-your-hostname
```

The cutlet will:

- Auto-register with the API server on first heartbeat
- Start watching for session assignments
- Be ready to spawn spreadsheet sessions

## Creating Your First Session

### Option 1: Automatic Placement (Recommended)

Let the scheduler assign your session to an available VM:

```bash
curl -X POST http://localhost:8000/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "my-first-session",
    "spreadsheet_type": "excel"
  }'
```

Response:

```json
{
  "session_id": "my-first-session",
  "status": "pending",
  "message": "Session queued for scheduling"
}
```

The scheduler will:

1. Select an available VM (round-robin)
2. Place the session on that VM
3. Notify the cutlet via SSE

### Option 2: Manual Placement

Specify a target VM directly:

```bash
# First, get your VM ID
curl http://localhost:8000/vms

# Then create session with vm_id
curl -X POST http://localhost:8000/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "my-second-session",
    "vm_id": "vm-your-hostname",
    "spreadsheet_type": "excel"
  }'
```

Response:

```json
{
  "session_id": "my-second-session",
  "vm_id": "vm-your-hostname",
  "status": "creating",
  "spreadsheet_type": "excel",
  "created_at": "2024-01-15T10:30:00Z"
}
```

## Checking Status

### List All VMs

```bash
curl http://localhost:8000/vms
```

Response:

```json
{
  "total": 1,
  "vms": [
    {
      "vm_id": "vm-your-hostname",
      "status": "running",
      "is_alive": true,
      "sessions": ["my-first-session"],
      "created_at": "2024-01-15T10:25:00Z",
      "last_lease": "2024-01-15T10:30:15Z"
    }
  ]
}
```

### List All Sessions

```bash
curl http://localhost:8000/sessions
```

Response:

```json
{
  "total": 1,
  "sessions": [
    {
      "session_id": "my-first-session",
      "vm_id": "vm-your-hostname",
      "status": "active",
      "is_alive": true,
      "spreadsheet_type": "excel",
      "created_at": "2024-01-15T10:30:00Z",
      "last_lease": "2024-01-15T10:30:20Z"
    }
  ]
}
```

### Get Specific Session

```bash
curl http://localhost:8000/sessions/my-first-session
```

## Interactive API Documentation

Open your browser and navigate to:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

You can explore and test all API endpoints interactively!

## What's Happening Behind the Scenes?

### VM Heartbeat

The cutlet sends a heartbeat every 10 seconds using internal routes:

```
Cutlet → API Server: PUT /internal/v1/nodes/{vm_id}/lease
```

This keeps the VM marked as "alive". If heartbeats stop for 40 seconds, the VM is marked as dead.

### Session Watch

The cutlet maintains an SSE connection to watch for sessions using internal routes:

```
Cutlet → API Server: GET /internal/v1/nodes/{vm_id}/watch (long-lived SSE stream)
```

When you create a session, the API server sends a "START" event through this stream:

```
data: {"type": "START", "object": {session_data}}
```

The cutlet receives this and spawns a CutletSession thread to manage the session.

### Session Heartbeat

Each CutletSession sends its own heartbeat every 10 seconds using internal routes:

```
CutletSession → API Server: PUT /internal/v1/sessionss/{session_id}/lease
```

## Stopping Sessions

To stop and delete a session:

```bash
curl -X DELETE http://localhost:8000/sessions/my-first-session
```

The API server will:

1. Delete the session from storage
2. Send a "STOP" event to the cutlet
3. The cutlet stops the CutletSession thread

## Stopping the System

### Stop Cutlet

In the cutlet terminal, press `Ctrl+C`:

```
INFO - Received shutdown signal
INFO - Shutting down VM monitor...
INFO - Stopping session monitor for my-first-session
INFO - Shutting down thread pool...
```

### Stop API Server

In the API server terminal, press `Ctrl+C`:

```
INFO - Shutting down
INFO - Stopping scheduler...
INFO - Finished server process
```

## Configuration

### Environment Variables

**API Server**:

```bash
export PORT=8000
export LOG_LEVEL=INFO
```

**Cutlet**:

```bash
export API_SERVER_URL=http://localhost:8000
export VM_ID=my-custom-vm-id  # Optional, defaults to vm-{hostname}
export LOG_LEVEL=DEBUG  # For verbose logging
```

### Custom Configuration Example

Start API server on different port:

```bash
PORT=9000 python -m multicut.servers.api_server.main
```

Start cutlet with custom config:

```bash
API_SERVER_URL=http://localhost:9000 \
VM_ID=vm-dev-machine \
LOG_LEVEL=DEBUG \
python -m multicut.cutlet.main
```

## Next Steps

### Learn More

- **[Architecture](../system_design/architecture.md)** - System design and components
- **[Operations Guide](./operations.md)** - Production deployment and troubleshooting
- **[API Reference](http://localhost:8000/docs)** - Complete API documentation

### Try Advanced Features

1. **Multiple VMs**: Start multiple cutlets on different machines
2. **Load Balancing**: Create sessions without vm_id and watch round-robin distribution
3. **Session Monitoring**: Watch session liveness with heartbeats
4. **Error Recovery**: Stop a cutlet and watch auto-reconnection

### Common Use Cases

#### Bulk Session Creation

Create multiple sessions for testing:

```bash
for i in {1..10}; do
  curl -X POST http://localhost:8000/sessions \
    -H "Content-Type: application/json" \
    -d "{
      \"session_id\": \"session-$i\",
      \"spreadsheet_type\": \"excel\"
    }"
done
```

#### Monitor Session Health

Watch for sessions that stop sending heartbeats:

```bash
# Get all sessions
curl http://localhost:8000/sessions | jq '.sessions[] | select(.is_alive == false)'
```

#### Clean Up All Sessions

Delete all sessions on a VM:

```bash
# Get sessions for VM
VM_ID="vm-your-hostname"
SESSION_IDS=$(curl -s "http://localhost:8000/sessions?vm_id=$VM_ID" | jq -r '.sessions[].session_id')

# Delete each session
for SESSION_ID in $SESSION_IDS; do
  curl -X DELETE "http://localhost:8000/sessions/$SESSION_ID"
  echo "Deleted $SESSION_ID"
done
```

## Troubleshooting

### API Server Won't Start

**Error**: `Address already in use`

**Solution**: Change the port

```bash
PORT=8001 python -m multicut.servers.api_server.main
```

### Cutlet Can't Connect

**Error**: `Connection refused`

**Solution**: Check API_SERVER_URL is correct

```bash
# Verify API server is running
curl http://localhost:8000/health

# Update cutlet config
export API_SERVER_URL=http://localhost:8000
python -m multicut.cutlet.main
```

### Session Not Starting

**Check**:

1. VM is alive: `curl http://localhost:8000/vms`
2. Cutlet is connected: Check cutlet logs for "Connected to watch stream"
3. Session exists: `curl http://localhost:8000/sessions/{session_id}`

### Need Help?

- Check the [Operations Guide](./operations.md) for detailed troubleshooting
- Review cutlet logs for errors
- Check API server logs for scheduling issues

## Summary

You've learned how to:

- ✅ Start the API server
- ✅ Start a cutlet (VM agent)
- ✅ Create sessions (automatic and manual placement)
- ✅ Check VM and session status
- ✅ Use the interactive API docs
- ✅ Configure via environment variables
- ✅ Stop the system gracefully

**Happy spreading! 📊**
