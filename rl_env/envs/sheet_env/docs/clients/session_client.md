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

**[basic_usage.py](../../examples/clients/session/basic_usage.py)** - This example demonstrates:
- Creating a new spreadsheet session with an initial file
- Waiting for the session to become ready
- Checking session status
- Properly cleaning up and deleting the session

The example includes configuration constants for service URL, session ID, spreadsheet type, and timeout settings.

## Core Methods

### create_session()

Create a new spreadsheet session. See [implementation](../../sheet_env_sdk/clients/session.py:27).

**Parameters:**
- `session_id` - Unique session identifier
- `spreadsheet_type` - "spreadjs" or "excel"
- `init_file_url` - Optional URL to initial file
- `vm_id` - Optional VM ID to pin session to
- `api_url` - Spreadsheet API URL (has defaults)
- `agent_url` - Agent service URL (has defaults)
- `use_proxy` - Use session_api proxy (default: True)
- `timeout` - Sandbox lifetime in seconds (default: 12 hours / 43200s)
- `cpu` - CPU cores for sandbox (default: 3)
- `memory` - Memory in MB for sandbox (default: 2048)

**Returns:** Dict with `session_id`, `status`, `tunnel_url`, `agent_url`, `vm_id`

### wait_for_ready()

Wait for session to become ready. See [implementation](../../sheet_env_sdk/clients/session.py:130).

**Parameters:**
- `session_id` - Session identifier
- `timeout_seconds` - Maximum wait time (default: 120)
- `poll_interval` - Time between status checks (default: 5.0)

**Returns:** `True` if ready, `False` if timeout. Raises `SessionError` if session not found.

### get_session()

Get current session details. See [implementation](../../sheet_env_sdk/clients/session.py:89).

**Parameters:**
- `session_id` - Session identifier

**Returns:** [`SessionInfo`](../../sheet_env_sdk/models.py) or `None` if not found

### delete_session()

Delete session and cleanup resources. See [implementation](../../sheet_env_sdk/clients/session.py:110).

**Parameters:**
- `session_id` - Session identifier

**Returns:** `bool` - True if successfully deleted

### get_checkpoint()

Download current checkpoint file (SpreadJS only). See [implementation](../../sheet_env_sdk/clients/session.py:206).

**Parameters:**
- `session_id` - Session identifier
- `use_proxy` - Use session_api proxy (default: True)

**Returns:** `Optional[bytes]` - The checkpoint file bytes, or `None` if not available

## Session Lifecycle

## Common Patterns

### 1. Load Task and Initialize Session

See [session_with_task_file.py](../../examples/clients/session/with_task_file.py) for a complete runnable example.

### 2. Batch Session Management

**[batch_management.py](../../examples/clients/session/batch_management.py)** - This example demonstrates:
- Creating multiple sessions concurrently
- Using `asyncio.gather()` to wait for all sessions to be ready
- Tracking which sessions succeeded vs failed
- Cleaning up multiple sessions

Useful for running parallel tasks or batch processing workflows.

## Error Handling

The SDK provides `SessionError` for session-related failures. Always wrap session operations in try/except blocks and ensure cleanup in a `finally` block.

## Best Practices

1. **Always wait for ready** - Don't use session until `wait_for_ready()` returns True
2. **Clean up sessions** - Always call `delete_session()` when done
3. **Use unique session IDs** - Choose descriptive, unique identifiers
4. **Set appropriate timeouts** - Complex files may take longer to initialize
5. **Use proxy mode** - Keep `use_proxy=True` (default) for reliability
6. **Reuse VMs** - Pin related sessions to same VM for faster startup
7. **Close the client** - Call `await session_client.close()` when completely done
8. **Configure sandbox resources** - Adjust `timeout`, `cpu`, and `memory` based on workload needs (defaults are suitable for most use cases)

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
