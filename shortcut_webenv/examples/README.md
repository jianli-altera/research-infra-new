# SpreadJS WebEnv Examples

This directory contains example scripts demonstrating how to use the SpreadJS session API.

## Examples

### 1. File Upload (`file_upload_example.py`)

Demonstrates how to upload local files to a session and use them in queries.

**Features:**
- Upload single and multiple files
- Get `file://` URLs for uploaded files
- Use uploaded files in user queries
- Async and sync examples

**Usage:**
```bash
python examples/file_upload_example.py
```

**Key Concepts:**
```python
# Upload file
result = httpx.post(
    "https://api/sessions/{session_id}/upload_file",
    files={"file": open("data.xlsx", "rb")}
)
file_url = result.json()["file_url"]  # file:///data/{session_id}/uuid.xlsx

# Use in query
httpx.post("https://api/sessions/{session_id}/user_input", json={
    "user_query": "Analyze data",
    "file_uploads": [file_url]
})
```

### 2. Benchmark Task Runner Examples

**Note:** The benchmark task runner examples have been moved to the integration tests directory for better organization:

- **SDK-based test**: `rl_env/envs/sheet_env/tests/integration/test_benchmark_file_upload.py`
- **Standalone example**: `rl_env/envs/sheet_env/tests/integration/benchmark_runner_example.py`

See the [integration tests README](../../../rl_env/envs/sheet_env/tests/integration/README.md) for usage instructions.

**Features:**
- Complete benchmark task workflow
- File download from benchmark service
- File upload using new `/upload_file` endpoint
- Query execution with uploaded files
- Checkpoint download

**Quick Start:**
```bash
# Set environment variables
export SESSION_API_URL="https://api.example.com"
export BENCHMARK_URL="https://benchmark.example.com"
export SPREADJS_URL="https://pr-sc-2442.shortcut.ai"
export TASK_ID="shortcut_challenge_1"

# Run standalone example (no SDK required)
python rl_env/envs/sheet_env/tests/integration/benchmark_runner_example.py

# Or run as pytest integration test
pytest rl_env/envs/sheet_env/tests/integration/test_benchmark_file_upload.py -v -s
```

## API Endpoints Used

### Session Management

**Create Session**
```http
POST /sessions
Content-Type: application/json

{
  "session_id": "my-session",
  "spreadsheet_type": "spreadjs",
  "api_url": "https://pr-sc-2442.shortcut.ai",
  "agent_url": "https://api/agents",
  "use_proxy": true
}
```

**Get Session Status**
```http
GET /sessions/{session_id}
```

**Delete Session**
```http
DELETE /sessions/{session_id}
```

### File Operations

**Upload File**
```http
POST /sessions/{session_id}/upload_file
Content-Type: multipart/form-data

file: <binary data>
```

**Download Checkpoint**
```http
POST /sessions/{session_id}/download_checkpoint
```

### Query Execution

**Submit User Input**
```http
POST /sessions/{session_id}/user_input
Content-Type: application/json

{
  "user_query": "Calculate the sum of column A",
  "file_uploads": ["file:///data/session/uuid.xlsx"],
  "timeout_ms": 600000
}
```

## Environment Variables

All examples support environment variables for configuration:

| Variable | Description | Default |
|----------|-------------|---------|
| `SESSION_API_URL` | Session API base URL | `https://api.example.com` |
| `BENCHMARK_URL` | Benchmark service URL | `https://benchmark.example.com` |
| `SPREADJS_URL` | SpreadJS frontend URL | `https://pr-sc-2442.shortcut.ai` |
| `BEARER_TOKEN` | Authentication token | `dummy-token` |
| `TASK_ID` | Benchmark task ID | `shortcut_challenge_1` |

## Common Patterns

### Create Session and Upload File
```python
import httpx

# 1. Create session
response = httpx.post("https://api/sessions", json={
    "session_id": "my-session",
    "api_url": "https://pr-sc-2442.shortcut.ai"
})

# 2. Wait for ready
while True:
    status = httpx.get("https://api/sessions/my-session").json()
    if status["status"] == "active" and status["is_alive"]:
        break
    time.sleep(2)

# 3. Upload file
with open("data.xlsx", "rb") as f:
    result = httpx.post(
        "https://api/sessions/my-session/upload_file",
        files={"file": f}
    )
    file_url = result.json()["file_url"]

# 4. Execute query
httpx.post("https://api/sessions/my-session/user_input", json={
    "user_query": "Analyze this data",
    "file_uploads": [file_url]
})
```

### Error Handling
```python
try:
    # Upload file
    response = httpx.post(
        "https://api/sessions/my-session/upload_file",
        files={"file": open("data.xlsx", "rb")},
        timeout=120.0
    )
    response.raise_for_status()

except httpx.TimeoutException:
    print("Upload timed out")
except httpx.HTTPStatusError as e:
    if e.response.status_code == 404:
        print("Session not found")
    elif e.response.status_code == 503:
        print("Tunnel not available")
```

## Troubleshooting

### Session not ready
```python
# Wait longer or check session status
session = httpx.get("https://api/sessions/{id}").json()
print(f"Status: {session['status']}, Alive: {session['is_alive']}")
```

### File upload timeout
```python
# Increase timeout for large files
httpx.post(
    "https://api/sessions/{id}/upload_file",
    files={"file": large_file},
    timeout=300.0  # 5 minutes
)
```

### Query timeout
```python
# Increase query timeout
httpx.post("https://api/sessions/{id}/user_input", json={
    "user_query": "...",
    "timeout_ms": 1200000  # 20 minutes
})
```

## Best Practices

1. **Always cleanup sessions**: Delete sessions when done to free resources
2. **Use appropriate timeouts**: Set timeouts based on file sizes and query complexity
3. **Handle errors gracefully**: Implement retry logic for transient failures
4. **Store file URLs**: Save `file_url` from upload for reuse
5. **Monitor session status**: Check `is_alive` before operations
6. **Download checkpoints**: Save final state for verification

## See Also

- [File Upload API Documentation](../docs/FILE_UPLOAD.md)
- [Session API Documentation](../docs/SESSION_API.md)
- [sheet_env_sdk Documentation](../../../rl_env/envs/sheet_env/sheet_env_sdk/README.md)
