# SDK Runner Details

**File**: `runners/sdk_runner.py`

## Purpose

HTTP-based benchmark execution using `shortcut_sdk.WorkbookClient`. Replaced the previous Playwright browser automation approach.

## SdkRunner Class

### Initialization

```python
SdkRunner(
    executor_url: str,           # SpreadJS executor endpoint
    environment_url: str,        # Default: https://staging.tryshortcut.ai
    agent_url: str,              # Default: https://staging-agent.fundamentalresearch.ai
    timeout_seconds: int = 2700  # 45 minutes
)
```

### Run Method

```python
async def run(
    user_query: str,
    input_file: str,
    supplementary_file_paths: list[str] = [],  # Deprecated
    supplementary_file_urls: list[str] = [],   # Preferred
    output_dir: str = "benchmark_outputs",
    task_name: str = "benchmark",
    client_id: str = None
) -> ShortcutRunnerResult
```

## Execution Flow

1. **Create Session**: `WorkbookClient` context manager creates session
2. **Upload Files**: Main input file + any supplementary files
3. **Run Query**: Submit query with `client.run_query()`
4. **Wait**: Poll for completion with `client.wait_for_query_completion()`
5. **Download**: Save output Excel via `client.download_file()`
6. **Get Metadata**: Fetch share link, conversation via `client.get_query_data()`

## Result Structure

```python
ShortcutRunnerResult(
    success: bool,
    output_file: Optional[str],
    total_time_ms: float,
    error: Optional[str],
    conversation_parts: List[Dict],
    share_link: str,
    session_id: str,
    modal_volume_url: str,
    console_errors: List[str]
)
```

## Error Handling

| Exception | Handling |
|-----------|----------|
| `QueryTimeoutError` | Captured, returns error in result |
| `WorkbookClientError` | Captured, returns error in result |
| Other exceptions | Captured, returns error in result |

All errors set `success=False` and populate `error` field.

## Integration with run_benchmark_task.py

The task runner initializes SdkRunner with:
- `executor_url` from `SESSION_API_URL` env var (computed at deploy) or `SPREADJS_EXECUTOR_ENDPOINT` secret
- `environment_url` from request's `api_url`
- `agent_url` from request's `agent_server_url`
- `timeout_seconds` from request's `timeout_minutes * 60`

## Observability

Tracked data per run:
- `message_history`: Conversation messages from agent
- `share_link`: URL to replay session in Shortcut UI
- `modal_volume_url`: Link to Modal storage for debugging
- `console_errors`: Any errors from execution

## Configuration

**Environment Variables**:
- `SESSION_API_URL`: Primary executor URL (set at deployment)
- `SPREADJS_EXECUTOR_ENDPOINT`: Fallback executor URL (from secret)

**Modal Function** (`app.py:134-161`):
- Timeout: 8000s
- Max containers: 500
- Secrets: anthropic, gcs, executor

## Differences from Previous Playwright Approach

| Aspect | SDK Runner | Playwright (deprecated) |
|--------|-----------|------------------------|
| Method | HTTP API calls | Browser automation |
| Dependencies | shortcut_sdk | Playwright + Chromium |
| Speed | Faster (no browser) | Slower (browser overhead) |
| Debugging | Share links, API logs | Video recordings |
| Reliability | Higher (no UI flakiness) | Lower (DOM changes break) |
