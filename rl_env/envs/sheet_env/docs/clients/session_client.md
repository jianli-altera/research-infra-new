# SheetSessionClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [Session Lifecycle](#session-lifecycle)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`SheetSessionClient`](../../sheet_env_sdk/clients/session.py) manages spreadsheet session lifecycle including creation, monitoring, deletion, and checkpoint downloads.

**Key capabilities:**
- Create SpreadJS or Excel sessions
- Monitor session readiness
- Delete and clean up sessions
- Download current checkpoint files (SpreadJS only)

## Quick Start

```python
from sheet_env_sdk.clients.session import SheetSessionClient

session_client = SheetSessionClient(
    base_url="https://fairies-training2--multicut-server-multicut-server.modal.run",
    bearer_token="iloveshortcutai"
)

# Create session
session_info = await session_client.create_session(
    session_id="my-session",
    spreadsheet_type="spreadjs",
    init_file_url="https://example.com/template.xlsx"
)

# Wait for ready
is_ready = await session_client.wait_for_ready("my-session", timeout_seconds=120)

if is_ready:
    # Work with the session...
    pass

# Clean up
await session_client.delete_session("my-session")
await session_client.close()
```

## Core Methods

### create_session()

Create a new spreadsheet session. See [implementation](../../sheet_env_sdk/clients/session.py:27).

```python
session = await session_client.create_session(
    session_id: str,                # Unique session identifier
    spreadsheet_type: str,          # "spreadjs" or "excel"
    init_file_url: Optional[str] = None,  # Initial file URL
    vm_id: Optional[str] = None,    # VM to pin session to
    api_url: str = "...",           # Spreadsheet API URL
    agent_url: str = "...",         # Agent service URL
    use_proxy: bool = True          # Use session_api proxy
) -> Dict[str, Any]
```

Returns dict with `session_id`, `status`, `tunnel_url`, `agent_url`, `vm_id`.

**Example:**
```python
# SpreadJS with initial file
session = await session_client.create_session(
    session_id="analytics-001",
    spreadsheet_type="spreadjs",
    init_file_url="https://example.com/data.xlsx"
)

# Excel without initial file
session = await session_client.create_session(
    session_id="excel-001",
    spreadsheet_type="excel",
    api_url="https://pr-403.shortcut.ai"
)

# Pin to specific VM (faster startup)
session = await session_client.create_session(
    session_id="pinned-session",
    spreadsheet_type="spreadjs",
    vm_id="vm-12345"
)
```

### wait_for_ready()

Wait for session to become ready. See [implementation](../../sheet_env_sdk/clients/session.py:130).

```python
is_ready = await session_client.wait_for_ready(
    session_id: str,
    timeout_seconds: int = 120,     # Maximum wait time
    poll_interval: float = 5.0      # Time between checks
) -> bool
```

Returns `True` if ready, `False` if timeout. Raises `SessionError` if session not found.

**Example:**
```python
await session_client.create_session("my-session", "spreadjs")

is_ready = await session_client.wait_for_ready(
    session_id="my-session",
    timeout_seconds=180,
    poll_interval=3.0
)

if is_ready:
    print("Session ready")
else:
    print("Timeout - session not ready")
```

### get_session()

Get current session details. See [implementation](../../sheet_env_sdk/clients/session.py:89).

```python
session = await session_client.get_session(session_id: str) -> Optional[SessionInfo]
```

Returns [`SessionInfo`](../../sheet_env_sdk/models.py) or `None` if not found.

**Example:**
```python
session = await session_client.get_session("my-session")
if session:
    print(f"Status: {session.status}")
    print(f"Is Ready: {session.is_ready}")
    print(f"VM ID: {session.vm_id}")
```

### delete_session()

Delete session and cleanup. See [implementation](../../sheet_env_sdk/clients/session.py:110).

```python
success = await session_client.delete_session(session_id: str) -> bool
```

**Example:**
```python
success = await session_client.delete_session("my-session")
if success:
    print("Session deleted")
```

### get_checkpoint()

Download current checkpoint (SpreadJS only). See [implementation](../../sheet_env_sdk/clients/session.py:206).

```python
checkpoint_bytes = await session_client.get_checkpoint(
    session_id: str,
    use_proxy: bool = True
) -> Optional[bytes]
```

**Example:**
```python
checkpoint_bytes = await session_client.get_checkpoint("my-session")
if checkpoint_bytes:
    with open("current_state.xlsx", "wb") as f:
        f.write(checkpoint_bytes)
```

## Session Lifecycle

```python
session_id = "my-workflow"

try:
    # 1. Create
    session = await session_client.create_session(
        session_id=session_id,
        spreadsheet_type="spreadjs",
        init_file_url="https://example.com/template.xlsx"
    )

    # 2. Wait for ready
    if not await session_client.wait_for_ready(session_id, timeout_seconds=120):
        raise Exception("Session not ready")

    # 3. Work with session
    # ... use AgentClient to execute code ...

    # 4. Get final state
    checkpoint = await session_client.get_checkpoint(session_id)
    if checkpoint:
        with open("output.xlsx", "wb") as f:
            f.write(checkpoint)

finally:
    # 5. Clean up
    await session_client.delete_session(session_id)
```

## Common Patterns

### 1. Reusing VMs

```python
# Create first session, note VM ID
session1 = await session_client.create_session(
    session_id="session-1",
    spreadsheet_type="spreadjs"
)
vm_id = session1["vm_id"]

# Reuse same VM (faster startup)
session2 = await session_client.create_session(
    session_id="session-2",
    spreadsheet_type="spreadjs",
    vm_id=vm_id
)
```

### 2. Conditional Session Creation

```python
# Check if session exists
existing = await session_client.get_session(session_id)

if existing and existing.is_ready:
    print("Session already exists")
else:
    session = await session_client.create_session(
        session_id=session_id,
        spreadsheet_type="spreadjs"
    )
    await session_client.wait_for_ready(session_id)
```

### 3. Batch Session Management

```python
import asyncio

# Create multiple sessions
session_ids = [f"batch-session-{i}" for i in range(5)]
for sid in session_ids:
    await session_client.create_session(sid, "spreadjs")

# Wait for all to be ready
ready_tasks = [
    session_client.wait_for_ready(sid, timeout_seconds=120)
    for sid in session_ids
]
results = await asyncio.gather(*ready_tasks)

ready_sessions = [sid for sid, is_ready in zip(session_ids, results) if is_ready]
print(f"{len(ready_sessions)} of {len(session_ids)} sessions ready")

# Clean up all
for sid in session_ids:
    await session_client.delete_session(sid)
```

## Error Handling

```python
from sheet_env_sdk.exceptions import SessionError

try:
    session = await session_client.create_session(
        session_id="test-session",
        spreadsheet_type="spreadjs"
    )

    is_ready = await session_client.wait_for_ready("test-session", timeout_seconds=120)

    if not is_ready:
        print("Session not ready")
        await session_client.delete_session("test-session")
        return

    # Work with session...

except SessionError as e:
    print(f"Session error: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
finally:
    await session_client.delete_session("test-session")
```

## Best Practices

1. **Always wait for ready** - Don't use session until `wait_for_ready()` returns True
2. **Clean up sessions** - Always call `delete_session()` when done
3. **Use unique session IDs** - Choose descriptive, unique identifiers
4. **Set appropriate timeouts** - Complex files may take longer to initialize
5. **Use proxy mode** - Keep `use_proxy=True` (default) for reliability
6. **Reuse VMs** - Pin related sessions to same VM for faster startup
7. **Close the client** - Call `await session_client.close()` when completely done

## Spreadsheet Types

**SpreadJS:**
- Modern web-based spreadsheet
- Use `spreadsheet_type="spreadjs"`
- Default API: `https://pr-sc-2442.shortcut.ai`

**Excel:**
- Traditional Excel environment
- Use `spreadsheet_type="excel"`
- Default API: `https://pr-403.shortcut.ai`

## Related Documentation

- [AgentClient](./agent_client.md) - Execute code in sessions
- [BenchmarkClient](./benchmark_client.md) - Load task files
- [VerificationClient](./verification_client.md) - Verify outputs
- [Back to Client Docs](./README.md)
