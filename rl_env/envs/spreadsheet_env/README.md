# Spreadsheet Environment

A Python environment for interacting with Excel spreadsheets through a remote proxy service. This environment allows you to execute JavaScript code against Excel workbooks and retrieve results asynchronously.

## Quick Start

**Install dependencies**

```bash
# assuming you are at the root of longcut/ repo
uv venv
source ./.venv/bin/activate
uv sync
export PYTHONPATH=$(pwd)
```

**Example Script**

```python
import asyncio
from rl_env.envs.spreadsheet_env import SpreadsheetEnv

async def main():
    # Initialize the environment with task parameters
    env = SpreadsheetEnv(
        user_query="Analyze the sales data and create a summary report",
        file_uploads=["sales_data.xlsx"],
        initial_file_path="sales_data.xlsx"
    )

    # Alternative: Use task_id for backward compatibility
    # env = SpreadsheetEnv(task_id="your-task-id")

    # Set up the connection
    success = await env.setup(timeout_seconds=120)
    if not success:
        print("Failed to connect to Excel")
        return

    # Get workbook summary
    summary = await env.get_workbook_summary()
    print(f"Workbook Summary: {summary}")

    # Execute custom JavaScript code
    code = """async function execute() {
        const summary = await workbook.getSummary();
        console.log(summary);
        return summary;
    }
    """
    result = await env.execute_command(code)
    print(f"Result: {result}")

    # Clean up
    await env.teardown()

if __name__ == "__main__":
    asyncio.run(main())
```

For a complete working example, see `spreadsheet_env_test.py`.

## Overview

The `SpreadsheetEnv` class provides an interface to interact with Excel workbooks through a remote proxy service. It manages session lifecycle, executes JavaScript code in the Excel context, and handles communication with the backend service.

## Installation

No additional dependencies are required beyond what's already in the project. The environment uses:

- `httpx` for HTTP communication
- `asyncio` for asynchronous operations
- Standard library modules (`os`, `time`, `uuid`)

## Configuration

### Environment Variables

- `LONGCUT_PROXY_BASE_URL`: Base URL for the proxy service (optional)
- `LONGCUT_PROXY_TASK_ID`: Default task ID to use (optional)

### Default Values

- Base URL: `https://fairies-training2--longcut-proxy-longcut-proxy-api.modal.run`
- Data URL: `https://shortcut-longdev--shortcut-runner-benchmark-api.modal.run` (for task definitions)
- Timeout: 30 seconds
- Task ID: None (must be provided or use direct parameters)

## Usage Patterns

### Direct Parameter Usage (Recommended)

For new implementations, provide the task parameters directly:

```python
env = SpreadsheetEnv(
    user_query="Create a pivot table from the sales data",
    file_uploads=["sales_data.xlsx", "regions.xlsx"],
    initial_file_path="sales_data.xlsx"
)
```

### Task ID Usage (Backward Compatibility)

For existing code or when using predefined tasks, you can still use the `task_id` parameter. The environment will automatically fetch the task definition from the remote service:

```python
env = SpreadsheetEnv(task_id="your-existing-task-id")
```

When using `task_id`, the environment will:

1. Fetch the task definition from the data service
2. Populate `user_query`, `file_uploads`, and `initial_file_path` automatically
3. Print the retrieved task definition for debugging

## API Reference

### Constructor

```python
SpreadsheetEnv(
    user_query: str | None = None,
    file_uploads: list[str] | None = None,
    initial_file_path: str | None = None,
    *,
    task_id: str | None = None,
    timeout_seconds: int = 30,
    base_url: str | None = None,
    session_id: str | None = None,
)
```

**Parameters:**

- `user_query`: The user query/task description for the spreadsheet operation
- `file_uploads`: List of file upload paths (optional)
- `initial_file_path`: Path to the initial file to work with (optional)
- `task_id`: Task identifier for backward compatibility - will fetch task definition from remote service
- `timeout_seconds`: Request timeout in seconds (default: 30)
- `base_url`: Proxy service URL (defaults to default URL)
- `session_id`: Unique session identifier (auto-generated if not provided)

### Methods

#### `async setup(timeout_seconds: int = 120) -> bool`

Initializes the session and waits for Excel connection.

**Returns:** `True` if setup successful, `False` otherwise

#### `async teardown() -> ClientToolResult`

Closes the session and cleans up resources.

**Returns:** Result object with session cleanup details

#### `async get_workbook_summary() -> str`

Retrieves a summary of the current workbook.

**Returns:** String summary of the workbook or error message

#### `async execute_command(command: str) -> ClientToolResult`

Executes JavaScript code in the Excel context.

**Parameters:**

- `command`: JavaScript code to execute

**Returns:** `ClientToolResult` object with execution results

#### `async get_task_definition() -> dict | None`

Retrieves the task definition from the proxy service for the current task_id.

**Returns:** Task definition dictionary or `None` if not found

### Module-Level Functions

#### `async get_task_definition(task_id: str) -> tuple[str, list[str], str]`

Standalone function to fetch task definition from the data service.

**Parameters:**

- `task_id`: The task identifier to fetch

**Returns:** Tuple of (user_query, file_uploads, initial_file_path)

## JavaScript Code Execution

The environment executes JavaScript code within the Excel Office.js context. Your code should:

1. Be wrapped in an `async function execute()`
2. Use Excel Office.js APIs
3. Return results that can be JSON serialized

### Example JavaScript Patterns

```javascript
// Get worksheet names
async function execute() {
  return await Excel.run(async (context) => {
    const sheets = context.workbook.worksheets;
    sheets.load('name');
    await context.sync();
    return sheets.items.map((sheet) => sheet.name);
  });
}

// Read cell values
async function execute() {
  return await Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.getItem('Sheet1');
    const range = sheet.getRange('A1:C3');
    range.load('values');
    await context.sync();
    return range.values;
  });
}

// Write to cells
async function execute() {
  return await Excel.run(async (context) => {
    const sheet = context.workbook.worksheets.getItem('Sheet1');
    const range = sheet.getRange('A1');
    range.values = [['Hello World']];
    await context.sync();
    return 'Data written successfully';
  });
}
```

## Error Handling

The environment handles various error conditions:

- **Connection timeouts**: Returns status "TIMEOUT"
- **HTTP errors**: Returns status "ERROR" with details
- **JavaScript execution errors**: Captured in the result logs
- **Session management errors**: Handled gracefully with retry logic

### Result Status Types

- `SUCCESS`: Operation completed successfully
- `ERROR`: Operation failed with error details
- `TIMEOUT`: Operation timed out

## Session Management

Sessions are automatically managed:

1. **Registration**: Sessions are registered with the proxy service
2. **Health Checking**: The environment polls for session readiness
3. **Cleanup**: Sessions are properly terminated on teardown

### Session Lifecycle

```python
# Session is created and registered
await env.setup()

# Session is active and ready for commands
result = await env.execute_command(code)

# Session is terminated and cleaned up
await env.teardown()
```

## Best Practices

1. **Always use setup/teardown**: Ensure proper session lifecycle management
2. **Handle timeouts**: Set appropriate timeout values for your use case
3. **Check result status**: Always verify the status of command execution
4. **Use async/await**: All operations are asynchronous
5. **Error handling**: Implement proper error handling for production use

## Troubleshooting

### Common Issues

1. **Connection failures**: Check base URL and network connectivity
2. **Timeout errors**: Increase timeout values for complex operations
3. **JavaScript errors**: Verify Office.js API usage and syntax
4. **Session not ready**: Ensure Excel add-in is properly loaded

### Debug Information

The environment provides debug output through print statements. Monitor console output for:

- Session registration status
- Session readiness polling
- Command execution results
- Error details

## Example Usage

See `spreadsheet_env_test.py` for a complete working example that demonstrates:

- Environment initialization
- Session setup and teardown
- Task definition retrieval
- Error handling patterns
