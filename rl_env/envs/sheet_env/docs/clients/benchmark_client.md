# BenchmarkClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`BenchmarkClient`](../../sheet_env_sdk/clients/benchmark.py) handles benchmark service operations for fetching task definitions and accessing task-related files.

**Key capabilities:**
- Fetch task definitions (query, initial file, uploads)
- Get full URLs for task files
- Access benchmark service files

## Quick Start

**[basic_usage.py](../../examples/clients/benchmark/basic_usage.py)** - This example demonstrates:
- Fetching a task definition by task ID
- Accessing task properties (user_query, initial_file, file_uploads)
- Getting full URLs for task files
- Iterating over uploaded files

The example includes configuration constants for the benchmark service URL and task ID.

## Core Methods

### get_task_definition()

Get task definition from benchmark service. See [implementation](../../sheet_env_sdk/clients/benchmark.py:29).

**Parameters:**
- `task_id` - Task identifier to fetch

**Returns:** [`TaskDefinition`](../../sheet_env_sdk/models.py) with `user_query`, `file_uploads`, `initial_file`

### get_file_url()

Get full URL for a file path (synchronous). See [implementation](../../sheet_env_sdk/clients/benchmark.py:16).

**Parameters:**
- `file_path` - Relative file path (leading slashes are automatically stripped)

**Returns:** `str` - Full URL to the file

## Common Patterns

### 1. Load Task and Initialize Session

**[with_task_file.py](../../examples/clients/session/with_task_file.py)** - This example demonstrates:
- Fetching a task definition
- Getting the initial file URL
- Creating a session with the task file loaded
- Preparing to work on the task

### 2. Download Task Files

**[download_files.py](../../examples/clients/benchmark/download_files.py)** - This example demonstrates:
- Downloading the initial task file to disk
- Downloading all additional uploaded files
- Saving files with appropriate names
- Using `httpx` for HTTP downloads

### 3. Fetch Multiple Tasks Concurrently

**[fetch_multiple.py](../../examples/clients/benchmark/fetch_multiple.py)** - This example demonstrates:
- Fetching multiple tasks in parallel with `asyncio.gather()`
- Handling errors for individual task fetches
- Separating successful and failed results
- Configurable task ID range

## Error Handling

The SDK raises `NetworkError` for HTTP failures or when tasks are not found. Wrap `get_task_definition()` in try/except to handle missing tasks gracefully.

## Best Practices

1. **Cache task definitions** - Fetch once and reuse if needed multiple times
2. **Handle missing tasks** - Wrap `get_task_definition()` in try-except for NetworkError
3. **Use get_file_url()** - Don't hardcode base URLs
4. **Validate task data** - Check user_query and initial_file are present
5. **Close the client** - Call `await benchmark.close()` when done
6. **Batch operations** - Fetch multiple tasks concurrently using `asyncio.gather()`

## Integration with Other Clients

### With SessionClient

### With VerificationClient

## Related Documentation

- [SheetSessionClient](./session_client.md) - Create sessions with task files
- [AgentClient](./agent_client.md) - Execute task solutions
- [VerificationClient](./verification_client.md) - Verify task completion
- [Back to Client Docs](./README.md)
