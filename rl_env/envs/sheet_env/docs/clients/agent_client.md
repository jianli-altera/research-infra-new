# AgentClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [JavaScript API](#javascript-api)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`AgentClient`](../../sheet_env_sdk/clients/agent.py) handles agent service operations for executing JavaScript code in spreadsheet environments, managing checkpoints, and posting custom events.

**Key capabilities:**
- Execute JavaScript code in spreadsheet context
- Manage execution checkpoints (save/restore states)
- Download checkpoint files
- Post custom events to agent service

## Quick Start

**[basic_execution.py](../../examples/clients/agent/basic_execution.py)** - This example demonstrates how to:
- Create a spreadsheet session
- Execute JavaScript code that writes "Hello World" to cell A1
- Check the execution status
- Clean up resources

The example includes all configuration constants at the top for easy customization of service URLs, bearer token, and session settings.

## Core Methods

### execute_code()

Execute JavaScript code and wait for result (blocking). This is a convenience wrapper around `submit_code()` + `get_result()`.

**Parameters:**
- `code` - JavaScript string containing an `async execute()` function
- `tool_call_id` - Unique identifier (also used as checkpoint ID)
- `session_id` - Session identifier
- `description` - Optional description (default: "Execute code")
- `timeout` - Timeout in seconds (default: 300)

**Returns:** [`ClientToolResult`](../../sheet_env_sdk/models.py) with `content.status`, `content.detail`, `content.logs`

**Implementation:** Calls `submit_code()` then `get_result()` internally.

### submit_code()

Submit JavaScript code for execution without waiting (non-blocking).

**Parameters:**
- `code` - JavaScript string containing an `async execute()` function
- `tool_call_id` - Unique identifier
- `session_id` - Session identifier
- `description` - Optional description (default: "Execute code")

**Returns:** `str` - The `tool_call_id` for later use with `get_result()`

**Usage:** Call `get_result(tool_call_id)` later to retrieve execution results.

### get_result()

Poll for and retrieve execution results.

**Parameters:**
- `tool_call_id` - The tool call identifier to get results for
- `timeout` - Timeout in seconds (default: 300)

**Returns:** [`ClientToolResult`](../../sheet_env_sdk/models.py)

**Note:** Used after `submit_code()` for non-blocking execution patterns.

### restore_checkpoint()

Restore spreadsheet to a previous checkpoint state and wait for result.

**Parameters:**
- `tool_call_id` - New unique ID for this restore operation
- `checkpoint_id` - Previous tool_call_id to restore from
- `session_id` - Session identifier
- `timeout` - Timeout in seconds (default: 300)

**Returns:** [`ClientToolResult`](../../sheet_env_sdk/models.py)

### get_checkpoint()

Download a checkpoint file as bytes. See [implementation](../../sheet_env_sdk/clients/agent.py:256).

**Parameters:**
- `checkpoint_id` - The tool_call_id of the checkpoint to download

**Returns:** `Optional[bytes]` - The spreadsheet file bytes, or `None` if not found

### post_custom_event()

Post custom event to agent service (low-level API). See [implementation](../../sheet_env_sdk/clients/agent.py:223).

**Parameters:**
- `client_id` - Client identifier
- `event_name` - Name of the event
- `event_data` - Dictionary of event data

**Returns:** `Dict[str, Any]` - Response from server

**Note:** Typically used internally by `execute_code()` and `restore_checkpoint()`.

## JavaScript API

Your code has access to spreadsheet operations:

**Workbook:**
```javascript
const summary = await workbook.getSummary();
const sheet = await workbook.getActiveSheet();
const dataSheet = await workbook.getSheet('Data');
```

**Cell operations:**
```javascript
// Read/write
const value = await sheet.getCell('A1').getValue();
await sheet.getCell('B1').setValue('Hello');
await sheet.getCell('C1').setValue(42);

// Formulas
await sheet.getCell('D1').setFormula('=SUM(A1:C1)');

// Format
await sheet.getCell('E1').setFormat({
    bold: true,
    fontSize: 14,
    backgroundColor: '#FFFF00'
});
```

**Range operations:**
```javascript
const range = await sheet.getRange('A1:C10');
const values = await range.getValues();
await range.setValues([[1, 2, 3], [4, 5, 6]]);
```

**Logging:**
```javascript
console.log('Starting operation');  // Appears in result.content.logs
```

## Execution Patterns

### Blocking vs Non-Blocking

**Blocking Execution (Simple):**
```python
# Wait for result immediately
result = await agent.execute_code(
    code="async function execute() { /* ... */ }",
    tool_call_id="call-123",
    session_id="session-id"
)
print(result.content.status)
```

**Non-Blocking Execution (Advanced):**
```python
# Submit code without waiting
tool_call_id = await agent.submit_code(
    code="async function execute() { /* ... */ }",
    tool_call_id="call-123",
    session_id="session-id"
)

# Do other work...
await do_something_else()

# Poll for result when ready
result = await agent.get_result(tool_call_id, timeout=300)
print(result.content.status)
```

**Parallel Execution:**
```python
# Submit multiple operations
tid1 = await agent.submit_code(code1, "call-1", session_id)
tid2 = await agent.submit_code(code2, "call-2", session_id)
tid3 = await agent.submit_code(code3, "call-3", session_id)

# Wait for all results
results = await asyncio.gather(
    agent.get_result(tid1),
    agent.get_result(tid2),
    agent.get_result(tid3)
)
```

See [async_execution.py](../../examples/clients/agent/async_execution.py) for complete examples.

## Common Patterns

### 1. Execute with Validation

**[with_validation.py](../../examples/clients/agent/with_validation.py)** - This example demonstrates:
- Validating cell input types before processing
- Using JavaScript error handling with `throw new Error()`
- Performing calculations based on validated inputs
- Properly handling execution status and error messages

### 2. Checkpoint Management

**[checkpoint_management.py](../../examples/clients/agent/checkpoint_management.py)** - This example demonstrates:
- Creating checkpoints after each execution step
- Tracking checkpoint IDs in a list
- Downloading checkpoint files to disk
- Conditionally restoring to previous checkpoints on errors

## Error Handling

The SDK provides custom exceptions for different failure modes:
- `TimeoutError` - Execution timeout (polling timeout, consider increasing timeout or optimizing code)
- `ExecutionError` - Code execution failures (runtime errors, parse errors)
- `NetworkError` - HTTP/network communication failures

**Exception Hierarchy:**
- All exceptions inherit from `SheetEnvError`
- `TimeoutError` is raised when polling for results exceeds the timeout
- `ExecutionError` is raised for code-related failures
- `NetworkError` is raised for HTTP/network issues

Check `result.content.status` for execution outcome ("SUCCESS" or "ERROR"). On error, `result.content.detail` contains the error message and `result.content.logs` contains console output.

**Error Response Behavior:**
- Methods return `ClientToolResult` with status "ERROR" rather than raising exceptions
- Error details are captured in `result.content.detail`
- Console logs are preserved in `result.content.logs` even on errors

## Best Practices

1. **Always define `async execute()`** - JavaScript must define this function
2. **Use unique tool_call_ids** - Each execution needs unique identifier
3. **Check execution status** - Always check `result.content.status`
4. **Use console.log for debugging** - Logs appear in `result.content.logs`
5. **Set appropriate timeouts** - Complex operations may need longer timeouts
6. **Save important checkpoints** - Download critical states with `get_checkpoint()`
7. **Close the client** - Always call `await agent.close()` when done

## Related Documentation

- [SheetSessionClient](./session_client.md) - Session management
- [BenchmarkClient](./benchmark_client.md) - Task definitions
- [VerificationClient](./verification_client.md) - Output verification
- [Back to Client Docs](./README.md)
