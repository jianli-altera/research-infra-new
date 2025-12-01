# Testing the Proxy Architecture

## Quick Start - Local Testing

### 1. Start the Local Session API Server

```bash
# In terminal 1
python shortcut_webenv/webenv/cli/session_server_main.py
```

This will start the session API on `http://localhost:8000`

### 2. Run the Test Script

```bash
# In terminal 2
python shortcut_webenv/tests/test_proxy_local.py
```

## What the Test Does

The test script (`test_proxy_local.py`) validates:

1. ✅ **Session Creation** - Creates a session with proxy mode enabled
2. ✅ **Get Session** - Retrieves session details
3. ✅ **List Sessions** - Lists all active sessions
4. ✅ **Agent Event Posting** - Posts events to `/agents/{client_id}/events`
5. ✅ **Execution Polling** - Polls for results at `/agents/{tool_call_id}/exec`
6. ✅ **Checkpoint Download** - Downloads SpreadJS checkpoint
7. ✅ **Session Deletion** - Cleans up the session

## Expected Behavior

### With Proxy Mode (Default)
- `agent_url` in request: `http://localhost:8000/agents`
- `agent_url` in response: `http://localhost:8000/agents` (same as input)
- Clients hit `/agents/*` directly
- Session API proxies to sandbox via Modal.Dict/Queue

### Key Validations
- Agent URL is returned unchanged
- `use_proxy` defaults to `True`
- Events are posted to `/agents/{client_id}/events`
- Results are polled from `/agents/{tool_call_id}/exec`

## Integration Tests

Run the unit/integration tests:

```bash
source .venv/bin/activate
python -m pytest shortcut_webenv/tests/test_session_api_integration.py -v
```

These tests mock the Modal sandbox and validate:
- Session creation with metadata writes
- Error handling (non-blocking failures)
- Session deletion lifecycle
- Tunnel health checks

## Testing on Modal (Production-like)

### Deploy to Modal

```bash
modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py
```

This gives you a URL like:
```
https://your-org--spreadsheet-session-api-web.modal.run
```

### Test with cURL

```bash
# Set your Modal URL
SESSION_API_URL="https://your-org--spreadsheet-session-api-web.modal.run"

# Create session
curl -X POST "$SESSION_API_URL/sessions" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "test-'$(date +%s)'",
    "agent_url": "'$SESSION_API_URL'/agents",
    "api_url": "https://pr-sc-2442.shortcut.ai"
  }'

# Get session (replace with actual session_id)
curl "$SESSION_API_URL/sessions/test-12345"

# Delete session
curl -X DELETE "$SESSION_API_URL/sessions/test-12345"
```

## Troubleshooting

### Connection Errors
- Make sure `session_server_main.py` is running on port 8000
- Check that no other service is using port 8000

### Agent Proxy Timeout (408) - EXPECTED for Local Testing
**This is normal!** When running the session API locally:
- ✅ Session creation works (Modal sandbox is created)
- ✅ Event posting works (stored in Modal.Queue)
- ⏱️ Result polling times out after 30s

**Why?** The sandbox runs on Modal and can't reach `localhost:8000`. The sandbox would need to execute code and post results back, but local testing has limitations.

**Solution:** For full end-to-end testing including code execution results, deploy to Modal (see below).

### Local Testing Validates
- ✅ Session CRUD operations
- ✅ Agent proxy routing (`/agents/*` paths work)
- ✅ Event posting to Modal.Queue
- ✅ Checkpoint downloads
- ✅ Proxy mode URL handling

### Agent Proxy Errors (404s)
- The sandbox may still be initializing
- Wait 30-60 seconds after session creation
- Modal.Dict/Queue may need time to sync

### Checkpoint Download Errors (504)
- The sandbox might not have a checkpoint yet
- Some operations (like Excel support) may not be implemented yet

## What Changed in This PR

### Before (Flaky)
```
Client → Session API → Tunnel URL (flaky) → Sandbox
```

### After (Stable)
```
Client → Session API (/agents/*) → Modal.Dict/Queue → Sandbox
         (stable proxy)            (distributed state)
```

### Key Improvements
- No direct tunnel dependency for agent operations
- Uses proven `multicut/agent_proxy` implementation
- Simple routing: `/agents/*` (no session prefix)
- Proxy enabled by default for reliability
