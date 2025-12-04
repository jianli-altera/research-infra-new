# Database Internals

Low-level architecture of the PostgreSQL database layer.

## Architecture Overview

**Modal RPC architecture** with centralized connection pooling:

```
BenchmarkDatabase (Client) ──[60s timeout]──> DatabaseServiceImpl (Modal)
                                                       │
                                                       ▼
                                              Connection Pool (2-20 conns)
                                                       │
                                                       ▼
                                                  PostgreSQL
```

## Connection Pool Management

**File**: `service/db/database_service.py:56-66`

| Parameter | Value | Purpose |
|-----------|-------|---------|
| `ssl` | `"prefer"` | Try SSL, fallback to non-SSL if unavailable |
| `min_size` | `2` | Keep 2 warm connections for fast queries |
| `max_size` | `20` | Allow up to 20 concurrent operations |
| `command_timeout` | `60` | Kill queries running >60 seconds |
| `max_inactive_connection_lifetime` | `300.0` | Close idle connections after 5 min (prevent firewall drops) |
| `search_path` | `"{schema},public"` | Set schema from `get_schema()` config |

**Lifecycle**: Single global `_pool` created at container startup, closed at shutdown.

## Modal RPC Architecture

### Client: BenchmarkDatabase
**File**: `service/db/database.py:52-96`

```python
# 1. Auto-detect operation name from calling function
operation = inspect.currentframe().f_back.f_code.co_name

# 2. Reference deployed Modal class
DatabaseService = modal.Cls.from_name(get_shortcut_runner_app_name(), "DatabaseService")

# 3. Call with 60s timeout
result = await asyncio.wait_for(
    service.execute_operation.remote.aio(operation, params), timeout=60.0
)
```

**Features**: Auto-detect operation name, convert `datetime` to ISO strings, 60s timeout.

### Server: DatabaseServiceImpl
**File**: `service/db/database_service.py:110-175`

```python
conn = await _pool.acquire()
try:
    result = await self._execute_operation_impl(conn, operation, params)
    return {"success": True, "data": result}
finally:
    await _pool.release(conn)  # Always release
```

**Returns**: `{"success": bool, "data": any, "error": str}`

## Operation Dispatch

### Handler Registry
**File**: `service/db/database_service.py:141-169`

Operations are dispatched to handler methods via a dictionary:

| Category | Operations |
|----------|-----------|
| **Test Cases** | `create_test_case`, `get_test_case`, `get_all_tags`, `get_test_cases_paginated`, `update_test_case`, `delete_test_case`, `delete_test_cases_batch`, `set_test_tags`, `get_test_cases_by_ids`, `get_extracted_ranges` |
| **Scores** | `save_programmatic_score`, `get_programmatic_scores` |
| **Benchmark Runs** | `create_benchmark_run`, `increment_and_check_complete`, `get_benchmark_run_status`, `get_all_benchmark_runs` |
| **Metadata** | `add_cancelled_function_ids`, `update_benchmark_metadata` |
| **Grading** | `get_grading_bulk`, `get_grading_single`, `save_grading` |
| **Raw Queries** | `execute_raw_query` (read-only, for Google Sheets) |

See [API Reference](../api/README.md) for public method documentation.

## Legacy Compatibility

**File**: `service/db/legacy_benchmark_queries.py`

Queries UNION both `ocean_benchmark_runs` (new) and `benchmark_runs` (legacy):

```sql
SELECT * FROM ocean_benchmark_runs WHERE run_id = $1
UNION ALL
SELECT * FROM benchmark_runs WHERE run_id = $1
  AND NOT EXISTS (SELECT 1 FROM ocean_benchmark_runs WHERE run_id = benchmark_runs.run_id)
```

**When used**: `list_with_legacy()`, `get_by_id_with_legacy()`, distinct creator/URL queries.

**Schema mapping**:
- `benchmark_runs.api_url` → `ocean_benchmark_runs.agent_server_url`
- `benchmark_runs.fully_complete` → `ocean_benchmark_runs.status` (`true → 'completed'`, else `'running'`)
- Missing fields (`task_runs`, `status_by_execution_id`) → empty `{}`

## Error Handling

### Timeout Behavior

**60-second timeout** at two levels:
1. **Query timeout** (`command_timeout=60`): PostgreSQL kills queries >60s
2. **RPC timeout** (`asyncio.wait_for(..., timeout=60.0)`): Client aborts after 60s

Returns `{"success": False, "error": "Database operation '...' timed out after 60 seconds"}`

### Connection Failures

- **Pool init failure**: Raises exception → fails container startup
- **Missing pool**: Returns `{"success": False, "error": "Database pool not initialized"}`
- **Operation errors**: Returns `{"success": False, "error": str(e)}`

### JSONB Parsing Fallbacks
**File**: `service/db/database_service.py:84-108`

On `JSONDecodeError`:
- Array fields (`tags`, `extracted_ranges`, `supplementary_files`, `ranges_compared`) → `[]`
- Object fields (others) → `{}`
- UUIDs → strings for JSON serialization
