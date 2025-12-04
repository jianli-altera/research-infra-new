# Task Management and ID Schema

## ID Hierarchy

The benchmark system uses a three-level identifier hierarchy:

```
benchmark_run_id
  └── original_task_id
       └── task_id (execution-specific)
```

### 1. Benchmark Run ID (`request_id`)

**Format**: `benchmark_YYYYMMDD_HHMMSS_<8-char-hash>`

**Example**: `benchmark_20251020_143045_6aa5f90d`

**Purpose**: Groups all tasks in a single benchmark run

**Used for**: Directory structure `/data/task/{request_id}/`, database tracking, progress aggregation

**Scope**: One per benchmark invocation

### 2. Original Task ID

**Format**: Task name from database (e.g., `Task_101_7`)

**Purpose**: References canonical task definition

**Used for**: Task metadata lookup, grouping multiple executions

**Scope**: Persistent across all runs

### 3. Execution Task ID (`task_id`)

**Format**: `{original_task_id}_run_{trial_number}`

**Example**: `Task_101_7_run_1`, `Task_101_7_run_2`

**Purpose**: Unique identifier for specific execution

**Used for**: Execution directory, result files, Ocean database tracking

**Scope**: Unique within a benchmark run

## Directory Structure

```
/data/task/{request_id}/
├── metadata.json
├── task_{task_id}.json                  # Task definition
├── task_{task_id}_result.json           # Execution result
└── task_{task_id}/
    ├── outputs/result.xlsx
    ├── video/recording.webm
    └── verifications/summary.json
```

## Data Flow

### Benchmark Initiation
```python
request_id = f"benchmark_{utc_now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
unique_task_id = f"{test_data['task_id']}_run_{run_index + 1}"
```

### Task Execution
```python
REQUEST_BASE_DIR = f"/data/task/{task_definition.request_id}"
TASK_DIR = f"{REQUEST_BASE_DIR}/task_{task_definition.task_id}"
```

### Ocean Database
```python
execution = BenchmarkExecution(
    benchmark_run_id=task_definition.request_id,
    task_id=task_definition.task_id,
    output_files=[result.output_file]
)
```

## Client ID Problem

### Issue
`clientId` was initially set to `request_id` (batch-level), causing all tasks in a run to share the same ID.

### Solution: Composite Client ID

**Implementation**:
```python
"clientId": f"{task_definition.request_id}:{task_definition.task_id}"
```

**Format**: `benchmark_YYYYMMDD_HHMMSS_<hash>:Task_101_7_run_1`

**Why composite?**
- Globally unique (not just within a run)
- Fully traceable (contains both batch and execution IDs)
- Easy to parse by splitting on `:`
- No schema changes needed

### Frontend Integration

```typescript
const parseClientId = (clientId: string) => {
  const [benchmarkRunId, taskId] = clientId.split(':');
  return { benchmarkRunId, taskId };
};

// Use full clientId for unique trace lookup
const fetchTaskTrace = async (clientId: string) => {
  const response = await fetch(`/api/traces?clientId=${encodeURIComponent(clientId)}`);
  return response.json();
};

// Use benchmarkRunId for batch-level queries
const fetchBenchmarkRun = async (clientId: string) => {
  const { benchmarkRunId } = parseClientId(clientId);
  const response = await fetch(`/api/runs/${benchmarkRunId}`);
  return response.json();
};
```


## Summary

| ID Type | Format | Scope | Purpose |
|---------|--------|-------|---------|
| `request_id` | `benchmark_YYYYMMDD_HHMMSS_<hash>` | Benchmark run | Group all tasks in batch |
| `original_task_id` | `Task_101_7` | Task definition | Reference canonical task |
| `task_id` | `Task_101_7_run_1` | Task execution | Unique execution identifier |
| `clientId` | `{request_id}:{task_id}` | Global | Globally unique trace ID |
