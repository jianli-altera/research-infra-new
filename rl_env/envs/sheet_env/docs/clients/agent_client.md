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

```python
from sheet_env_sdk.clients.agent import AgentClient

agent = AgentClient(
    base_url="https://fairies-training2--agent-proxy-agent-proxy-api.modal.run",
    bearer_token="iloveshortcutai"
)

result = await agent.execute_code(
    code="""
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        await sheet.getCell('A1').setValue('Hello World');
        return 'success';
    }
    """,
    tool_call_id="task-1",
    session_id="my-session"
)

print(f"Status: {result.content.status}")
await agent.close()
```

## Core Methods

### execute_code()

Execute JavaScript code. See [implementation](../../sheet_env_sdk/clients/agent.py:27).

```python
result = await agent.execute_code(
    code: str,              # JavaScript with async execute() function
    tool_call_id: str,      # Unique identifier (used for checkpoints)
    session_id: str,        # Session identifier
    description: str = "Execute code",  # Optional description
    timeout: int = 300      # Timeout in seconds
) -> ClientToolResult
```

Returns [`ClientToolResult`](../../sheet_env_sdk/models.py) with `content.status`, `content.detail`, `content.logs`.

**Example:**
```python
code = """
async function execute() {
    const sheet = await workbook.getActiveSheet();
    const value = await sheet.getCell('A1').getValue();
    console.log('Value:', value);
    await sheet.getCell('B1').setValue(value * 2);
    return 'Calculation complete';
}
"""
result = await agent.execute_code(code, "calc-1", "session-123", timeout=60)
```

### restore_checkpoint()

Restore to previous checkpoint. See [implementation](../../sheet_env_sdk/clients/agent.py:83).

```python
result = await agent.restore_checkpoint(
    tool_call_id: str,      # New unique ID for restore operation
    checkpoint_id: str,     # Previous tool_call_id to restore
    session_id: str,
    timeout: int = 300
) -> ClientToolResult
```

**Example:**
```python
await agent.execute_code(code1, "step-1", "session-123")
await agent.execute_code(code2, "step-2", "session-123")
# Restore to step-1
await agent.restore_checkpoint("restore-1", "step-1", "session-123")
```

### get_checkpoint()

Download checkpoint file. See [implementation](../../sheet_env_sdk/clients/agent.py:256).

```python
checkpoint_bytes = await agent.get_checkpoint(checkpoint_id: str) -> Optional[bytes]
```

**Example:**
```python
result = await agent.execute_code(code, "important-step", "session-123")
checkpoint_bytes = await agent.get_checkpoint("important-step")
if checkpoint_bytes:
    with open("checkpoint.xlsx", "wb") as f:
        f.write(checkpoint_bytes)
```

### post_custom_event()

Post custom event (low-level). See [implementation](../../sheet_env_sdk/clients/agent.py:223).

```python
response = await agent.post_custom_event(
    client_id: str,
    event_name: str,
    event_data: Dict[str, Any]
) -> Dict[str, Any]
```

Typically used internally by `execute_code()` and `restore_checkpoint()`.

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

## Common Patterns

### 1. Execute with Validation
```python
code = """
async function execute() {
    const sheet = await workbook.getActiveSheet();
    const value = await sheet.getCell('A1').getValue();
    if (typeof value !== 'number') {
        throw new Error('Cell A1 must contain a number');
    }
    await sheet.getCell('B1').setValue(value * 2);
    return `Calculated: ${value} * 2 = ${value * 2}`;
}
"""
result = await agent.execute_code(code, "calc-1", "session-123")
```

### 2. Checkpoint Management
```python
checkpoints = []
result1 = await agent.execute_code(code1, "step-1", session_id)
checkpoints.append("step-1")

result2 = await agent.execute_code(code2, "step-2", session_id)
checkpoints.append("step-2")

# Restore if needed
if result2.content.status == "ERROR":
    await agent.restore_checkpoint("restore-1", checkpoints[-2], session_id)
```

### 3. Iterative Processing
```python
for i in range(10):
    code = f"""
    async function execute() {{
        const sheet = await workbook.getActiveSheet();
        await sheet.getCell('A{i+1}').setValue({i});
        return 'Row {i+1} completed';
    }}
    """
    result = await agent.execute_code(code, f"row-{i}", session_id)
    if result.content.status == "ERROR":
        break
```

## Error Handling

```python
from sheet_env_sdk.exceptions import ExecutionError, NetworkError

try:
    result = await agent.execute_code(code, "task-1", "session-123", timeout=60)

    if result.content.status == "ERROR":
        print(f"Execution error: {result.content.detail}")
        print(f"Logs: {result.content.logs}")
    else:
        print(f"Success: {result.content.detail}")

except ExecutionError as e:
    print(f"Execution timeout: {e}")
except NetworkError as e:
    print(f"Network error: {e}")
finally:
    await agent.close()
```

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
