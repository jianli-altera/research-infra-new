# API Reference

> 📍 **Part of:** Reference Documentation
> **See also:** [User Guide](user_guide.md) | [Client APIs](clients/) | [Examples](../examples/clients/) | [INDEX](INDEX.md)

---

## SpreadsheetEnv

High-level environment combining all backend services.

### Constructor

```python
SpreadsheetEnv(
    initial_file_path: Optional[str] = None,
    *,
    config: Optional[Config] = None,
    spreadsheet_type: str = "spreadjs",
    session_id: Optional[str] = None,
    use_proxy: bool = True
)
```

**Parameters:**
- `initial_file_path` - Path or URL to initial file
- `config` - Config object (uses defaults if not provided)
- `spreadsheet_type` - "spreadjs" or "excel"
- `session_id` - Session identifier (auto-generated if not provided)
- `use_proxy` - Use session API proxy (recommended)

### Session Management

#### `setup(timeout_seconds=120, poll_seconds=5.0, *, vm_id=None, api_url=None, agent_url=None) -> bool`

Create session and wait for readiness.

**Returns:** True if ready, False otherwise

**Raises:** SessionError if creation fails

#### `teardown() -> ClientToolResult`

Stop session and cleanup.

**Returns:** ClientToolResult with status

#### `get_session() -> Optional[Dict[str, Any]]`

Get current session details.

**Returns:** Session dict or None

### Code Execution

#### `execute_code(code: str, description: str = "Execute code", timeout: int = 300) -> ClientToolResult`

Execute JavaScript code and wait for result (blocking). Convenience wrapper around `submit_code()` + `get_result()`.

**Parameters:**
- `code` - JavaScript (must define `async function execute()`)
- `description` - Operation description
- `timeout` - Max wait time in seconds

**Returns:** ClientToolResult with execution results

#### `submit_code(code: str, description: str = "Execute code") -> str`

Submit JavaScript code for execution without waiting (non-blocking).

**Parameters:**
- `code` - JavaScript (must define `async function execute()`)
- `description` - Operation description

**Returns:** `tool_call_id` (str) for later use with `get_result()`

#### `get_result(tool_call_id: str, timeout: int = 300) -> ClientToolResult`

Poll for and retrieve execution results.

**Parameters:**
- `tool_call_id` - The tool call identifier from `submit_code()`
- `timeout` - Max wait time in seconds

**Returns:** ClientToolResult with execution results

#### `get_workbook_summary() -> str`

Get workbook state summary.

**Returns:** Summary string

#### `restore_checkpoint(checkpoint_id: str) -> ClientToolResult`

Restore to previous checkpoint.

**Parameters:**
- `checkpoint_id` - Previous tool_call_id

**Returns:** ClientToolResult with status

#### `get_checkpoint(checkpoint_id: Optional[str] = None) -> Optional[bytes]`

Get checkpoint file bytes.

**Parameters:**
- `checkpoint_id` - Tool call ID (None for SpreadJS current state)

**Returns:** File bytes or None

### Verification

#### `verify_with_bytes(task_id: str, file_bytes: bytes, benchmark_id: Optional[str] = None, summarize: bool = False, annotate_file_path: Optional[Union[str, Path]] = None) -> VerificationResponse`

Verify file bytes against golden file.

**Parameters:**
- `task_id` - Task identifier
- `file_bytes` - File bytes to verify
- `benchmark_id` - Optional tracking ID
- `summarize` - Generate AI summary (expensive)
- `annotate_file_path` - Save annotated file path

**Returns:** VerificationResponse with `score`, `success`, `verification_type`, `error`

#### `verify_with_file(task_id: str, file_path: Union[str, Path], benchmark_id: Optional[str] = None, summarize: bool = False, annotate_file_path: Optional[Union[str, Path]] = None) -> VerificationResponse`

Verify file against golden file.

**Parameters:**
- `task_id` - Task identifier
- `file_path` - Path to output file
- `benchmark_id` - Optional tracking ID
- `summarize` - Generate AI summary
- `annotate_file_path` - Save annotated file path

**Returns:** VerificationResponse with verification results

### Class Methods

#### `from_task(task_id: str, *, config: Optional[Config] = None, session_id: Optional[str] = None, spreadsheet_type: str = "spreadjs", use_proxy: bool = True) -> Tuple[SpreadsheetEnv, TaskDefinition]`

Create environment from task ID.

**Parameters:**
- `task_id` - Task identifier
- `config` - Optional Config object
- `session_id` - Optional session ID
- `spreadsheet_type` - "spreadjs" or "excel"
- `use_proxy` - Use proxy

**Returns:** Tuple of (SpreadsheetEnv, TaskDefinition)

### Properties

#### `tool_call_sequence: List[str]`

Read-only list of tool call IDs in execution order.

#### `config: Config`

Configuration object.

#### `session_id: str`

Session identifier.

### Context Manager

```python
async with SpreadsheetEnv(...) as env:
    # Automatic cleanup on exit
    pass
```

## Helper Functions

### `get_task_info(task_id: str, config: Optional[Config] = None) -> TaskDefinition`

Fetch task definition without creating environment.

**Parameters:**
- `task_id` - Task identifier
- `config` - Optional Config object

**Returns:** TaskDefinition

## Config

Configuration with automatic environment variable loading.

### Constructor

```python
Config(
    bearer_token: str = "iloveshortcutai",
    session_url: HttpUrl = "https://...",
    agent_url: HttpUrl = "https://...",
    benchmark_url: HttpUrl = "https://...",
    verification_url: HttpUrl = "https://...",
    api_url: HttpUrl = "https://...",
    default_timeout: float = 60.0,
    session_timeout: float = 120.0,
    max_connections: int = 10,
    max_retries: int = 3,
    retry_min_wait: float = 1.0,
    retry_max_wait: float = 10.0,
    sandbox_timeout: int = 43200,  # 12 hours in seconds
    sandbox_cpu: int = 3,
    sandbox_memory: int = 2048  # MB
)
```

### Environment Variables

Prefix all with `SHEET_ENV_`:

- `SHEET_ENV_BEARER_TOKEN`
- `SHEET_ENV_SESSION_URL`
- `SHEET_ENV_AGENT_URL`
- `SHEET_ENV_BENCHMARK_URL`
- `SHEET_ENV_VERIFICATION_URL`
- `SHEET_ENV_API_URL`
- `SHEET_ENV_DEFAULT_TIMEOUT`
- `SHEET_ENV_SESSION_TIMEOUT`
- `SHEET_ENV_MAX_CONNECTIONS`
- `SHEET_ENV_MAX_RETRIES`
- `SHEET_ENV_RETRY_MIN_WAIT`
- `SHEET_ENV_RETRY_MAX_WAIT`
- `SHEET_ENV_SANDBOX_TIMEOUT` (seconds, 60-86400 range)
- `SHEET_ENV_SANDBOX_CPU` (cores, 1-16 range)
- `SHEET_ENV_SANDBOX_MEMORY` (MB, 512-32768 range)

## Data Models

### TaskDefinition

```python
class TaskDefinition(BaseModel):
    user_query: str          # Task description
    initial_file: str        # Initial file path
    file_uploads: List[str]  # Additional files
```

### ClientToolResult

```python
class ClientToolResult(BaseModel):
    content: ToolCallContent
    artifact: Optional[Dict[str, Any]]

    @property
    def is_success(self) -> bool:
        return self.content.status == "SUCCESS"
```

### ToolCallContent

```python
class ToolCallContent(BaseModel):
    status: str                    # "SUCCESS" or "ERROR"
    detail: str                    # Details or error message
    logs: List[str]                # Console logs
    details: Optional[str] = None  # Additional details
```

### SessionInfo

```python
class SessionInfo(BaseModel):
    session_id: str
    spreadsheet_type: str
    status: str
    created_at: str
    updated_at: str
    vm_id: Optional[str]
    tunnel_url: Optional[str]
```

### VerificationResponse

```python
class VerificationResponse(BaseModel):
    score: float                     # 0.0 to 1.0
    verification_type: str           # Verification method
    success: bool                    # Overall success
    error: Optional[str] = None      # Error message
    summary: Optional[str] = None    # AI summary (if requested)
```

## Clients

Low-level clients for direct service access.

### BenchmarkClient

```python
BenchmarkClient(base_url: str, bearer_token: str, timeout: float = 60.0)
```

#### `get_task_definition(task_id: str) -> TaskDefinition`

Fetch task definition.

#### `get_file_url(file_path: str) -> str`

Get full URL for file path.

### VerificationClient

```python
VerificationClient(base_url: str, bearer_token: str, timeout: float = 300.0)
```

#### `verify_with_bytes(task_id: str, file_bytes: bytes, benchmark_id: Optional[str] = None, summarize: bool = False, annotate_file_path: Optional[Union[str, Path]] = None) -> VerificationResponse`

Verify bytes against golden file.

#### `verify_with_file(task_id: str, file_path: Union[str, Path], benchmark_id: Optional[str] = None, summarize: bool = False, annotate_file_path: Optional[Union[str, Path]] = None) -> VerificationResponse`

Verify file against golden file.

### AgentClient

```python
AgentClient(base_url: str, bearer_token: str, timeout: float = 60.0)
```

#### `execute_code(code: str, tool_call_id: str, session_id: str, description: str = "Execute code", timeout: int = 300) -> ClientToolResult`

Execute JavaScript code.

#### `restore_checkpoint(tool_call_id: str, checkpoint_id: str, session_id: str) -> ClientToolResult`

Restore checkpoint.

#### `get_checkpoint(checkpoint_id: str) -> Optional[bytes]`

Download checkpoint file.

### SheetSessionClient

```python
SheetSessionClient(base_url: str, bearer_token: str, timeout: float = 120.0)
```

#### `create_session(session_id: str, spreadsheet_type: str, init_file_url: Optional[str] = None, api_url: Optional[str] = None, agent_url: Optional[str] = None, vm_id: Optional[str] = None, use_proxy: bool = True, timeout: int = 43200, cpu: int = 3, memory: int = 2048) -> Dict[str, Any]`

Create new session.

**Sandbox Parameters:**
- `timeout` - Sandbox lifetime in seconds (default: 12 hours)
- `cpu` - CPU cores for sandbox (default: 3)
- `memory` - Memory in MB for sandbox (default: 2048)

#### `get_session(session_id: str) -> Optional[SessionInfo]`

Get session details.

#### `delete_session(session_id: str) -> bool`

Delete session.

#### `wait_for_ready(session_id: str, timeout_seconds: int = 120, poll_interval: float = 5.0) -> bool`

Wait for session readiness.

#### `get_checkpoint(session_id: str, use_proxy: bool = True) -> Optional[bytes]`

Get current state (SpreadJS only).

## Exceptions

### SheetEnvError

Base exception for all SDK errors.

### TimeoutError

Execution timeout errors (polling timeout).

**Inherits:** SheetEnvError

**Raised when:** Polling for tool results exceeds the timeout parameter

**Resolution:** Increase timeout parameter or optimize code execution

### NetworkError

Network connectivity or HTTP errors.

**Inherits:** SheetEnvError

### SessionError

Session creation or management errors.

**Inherits:** SheetEnvError

### ExecutionError

Code execution errors (runtime errors, parse errors).

**Inherits:** SheetEnvError

### ConfigurationError

Configuration or validation errors.

**Inherits:** SheetEnvError

### VerificationError

Verification service errors.

**Inherits:** SheetEnvError

## Constants

```python
__version__ = "0.1.2"

# Sandbox defaults
DEFAULT_SANDBOX_TIMEOUT = 12 * 60 * 60  # 12 hours
DEFAULT_SANDBOX_CPU = 3  # CPU cores
DEFAULT_SANDBOX_MEMORY = 2048  # MB
```

## JavaScript API (execute_code)

Available inside `async function execute()`:

### Workbook

- `workbook.getSummary()` - Get workbook summary
- `workbook.getActiveSheet()` - Get active sheet

### Sheet

- `sheet.getCell(address)` - Get cell (e.g., 'A1')
- `sheet.getRange(address)` - Get range (e.g., 'A1:B10')

### Cell

- `cell.getValue()` - Get cell value
- `cell.setValue(value)` - Set cell value
- `cell.setFormula(formula)` - Set formula (e.g., '=SUM(A1:A10)')
- `cell.getFormula()` - Get formula

### Console

- `console.log(message)` - Log message (appears in result.content.logs)
- `console.error(message)` - Log error

### Return Value

The value returned by `execute()` is included in `result.content.detail`.
