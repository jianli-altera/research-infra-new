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
4. ✅ **Checkpoint Download** - Downloads SpreadJS checkpoint
5. ✅ **Session Deletion** - Cleans up the session

## Expected Behavior

### Key Validations
- Session CRUD operations work correctly
- Sessions return appropriate URLs
- Checkpoint downloads function properly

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

### Local Testing Validates
- ✅ Session CRUD operations
- ✅ Checkpoint downloads
- ✅ Proxy mode URL handling

### Checkpoint Download Errors (504)
- The sandbox might not have a checkpoint yet
- Some operations (like Excel support) may not be implemented yet
