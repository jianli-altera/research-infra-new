# Ocean SDK API Specification - Query Interface

**Focus**: Two levels of abstraction for querying the Ocean database with type-safe Pydantic models

---

## Core API Structure

```
Ocean
├── db                    # Layer 1: Raw SQL (returns List[Dict])
├── executions           # Layer 2: Domain queries (returns Pydantic models)
├── tasks                # Layer 2: Domain queries (returns Pydantic models)
├── verifications        # Layer 2: Domain queries (returns Pydantic models)
└── benchmark_runs       # Layer 2: Domain queries (returns Pydantic models)
```

**Note:** A Layer 3 (workflow aliases) could be added in the future for complex, repeated queries with custom business logic.

---

## Models

The SDK uses Pydantic models for type safety and validation. Import from `fundamental_ocean.models`:

```python
from fundamental_ocean.models import (
    AgentTrace,
    VerificationResultResponse,
    TaskResponse,
    BenchmarkExecutionResponse,
    UserExecutionResponse,
    BenchmarkRun,
    BenchmarkRunStatus,
    ExecutionStatus,
)
```

### Core Models

- **AgentTrace**: Agent execution details (agent_name, message_history, tools, model)
- **VerificationResultResponse**: API response model for verifications (inherits from VerificationResult)
- **TaskResponse**: API response model for tasks (inherits from Task)
- **BenchmarkExecutionResponse**: API response model for benchmark executions (inherits from BenchmarkExecution)
- **UserExecutionResponse**: API response model for user executions (inherits from UserExecution)
- **BenchmarkRun**: Benchmark run metadata and status tracking (run_id, benchmark_type, task_runs, status, status_by_execution_id)
- **BenchmarkRunStatus**: Enum for overall benchmark run status (pending, running, completed, failed, cancelled, timeout, partial)
- **ExecutionStatus**: Enum for individual execution status (running, completed, failed, cancelled, timeout, partial)

---

## Layer 1: Raw SQL

**When to use:** Complex queries, JSONB operations, custom aggregations

```python
def ocean.db.execute(query: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]
```

Execute raw SQL and return results as list of dicts (no model conversion).

**Example:**
```python
from fundamental_ocean import Ocean

# Raw SQL with full control
with Ocean() as ocean:
    results = ocean.db.execute("""
        SELECT
            t.id,
            t.task_id,
            (SELECT at_inner.langgraph_trace->'metadata'->>'client_id' 
             FROM agent_traces at_inner 
             WHERE at_inner.id = ANY(t.agent_trace_ids) LIMIT 1) as client_id,
            AVG(vr.score) as avg_score
        FROM executions t
        LEFT JOIN verification_results vr ON t.id = vr.trace_id
        WHERE t.benchmark_run_id = %s
        GROUP BY t.id, t.task_id
        HAVING AVG(vr.score) > %s
    """, params=("abc123", 8.0))

    for row in results:
        print(f"{row['task_id']}: {row['avg_score']}")
```

---

## Layer 2: Domain Queries

**When to use:** Common queries with standard filters

### `ocean.executions`

```python
def query(
    *,
    benchmark_run_id: Optional[str] = None,
    task_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    code_execution_environment: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    filter: Optional[str] = None,  # SQL escape hatch
    limit: Optional[int] = None,
) -> List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]
```

Query executions with common filters.

**Returns:** List of `BenchmarkExecutionResponse` or `UserExecutionResponse` models with:
- All fields from the base `BaseExecution` class
- `agent_trace` (AgentTrace model)
- For `BenchmarkExecutionResponse`: `verifications` (list of VerificationResultResponse models)
- Type-safe attribute access: `execution.task_id`, `execution.agent_traces[0].model`
- Pydantic features: validation, serialization with `.model_dump()`, `.model_dump_json()`

**Example:**
```python
# Simple query - returns typed models
executions = ocean.executions.query(
    benchmark_run_id="abc123",
    min_score=8.0,
    limit=10
)

# Access model attributes with type safety
for execution in executions:
    print(f"Task: {execution.task_id}")
    print(f"Agent: {execution.agent_traces[0].agent_name}")
    if isinstance(execution, BenchmarkExecutionResponse):
        print(f"Verifications: {len(execution.verifications)}")
        for v in execution.verifications:
            print(f"  Score: {v.score}")

# Multiple filters
executions = ocean.executions.query(
    agent_name="shortcut",
    min_score=9.0
)

# Retrieve all spreadsheetbench agent executions
executions = ocean.executions.query(
    filter="t.task_id LIKE '%spreadsheet_bench%'"
)

# With SQL escape hatch for complex conditions
executions = ocean.executions.query(
    benchmark_run_id="abc123",
    filter="at.model LIKE 'claude%' AND t.duration_ms < 10000"
)

# LIKE patterns and regex
executions = ocean.executions.query(
    filter="t.task_id LIKE 'Task_%' AND at.agent_name ~ 'short.*'"
)

# Case-insensitive LIKE
executions = ocean.executions.query(
    filter="at.model ILIKE '%sonnet%'"
)
```

---

```python
def get(trace_id: str) -> Optional[Union[BenchmarkExecutionResponse, UserExecutionResponse]]
```

Get single execution by ID.

```python
execution = ocean.executions.get("trace_12345")
if execution:
    print(f"Task: {execution.task_id}")
    # Convert to dict/JSON if needed
    data = execution.model_dump()
    json_str = execution.model_dump_json()
```

---

```python
def count(**kwargs) -> int
```

Count executions matching filters (same params as `query()`).

```python
total = ocean.executions.count(benchmark_run_id="abc123", min_score=8.0)
```

---

### `ocean.tasks`

```python
def query(
    *,
    task_id: Optional[str] = None,
    source: Optional[str] = None,
    split: Optional[str] = None,
    filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[TaskResponse]
```

Query benchmark tasks. Returns `TaskResponse` models.

**Example:**
```python
# Get tasks by split - returns TaskResponse models
tasks = ocean.tasks.query(
    split="train",
    limit=100
)

for task in tasks:
    print(f"Task {task.task_id}: {task.description}")
    print(f"Tags: {task.tags}")

# Search by content using filter
tasks = ocean.tasks.query(
    filter="user_query ILIKE '%spreadsheet%'",
    limit=100
)

# Get single task
task = ocean.tasks.get("Task_35")
```

---

### `ocean.verifications`

```python
def query(
    *,
    trace_id: Optional[str] = None,
    task_id: Optional[str] = None,
    benchmark_run_id: Optional[str] = None,
    min_score: Optional[float] = None,
    filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[VerificationResultResponse]
```

Query verification results. Returns `VerificationResultResponse` models.

**Example:**
```python
# Get verifications for a trace
verifications = ocean.verifications.query(
    trace_id="trace_12345"
)

for v in verifications:
    print(f"Score: {v.score}, Type: {v.type}")
    print(f"Reason: {v.reason}")

# Get single verification
verification = ocean.verifications.get("verification_0")
```

---

### `ocean.benchmark_runs`

**Scope**: Query, monitor, and update benchmark run statuses. The Ocean SDK does not start or cancel benchmark runs - use the external benchmarking service API for orchestration.

#### Query Methods

```python
def get_by_id(benchmark_run_id: str) -> Optional[BenchmarkRun]
```

Get a benchmark run by ID. Returns `BenchmarkRun` model with status information.

**Example:**
```python
# Get benchmark run with status
benchmark_run = ocean.benchmark_runs.get_by_id("run_abc123")

if benchmark_run:
    print(f"Run ID: {benchmark_run.benchmark_run_id}")
    print(f"Type: {benchmark_run.benchmark_type}")
    print(f"Status: {benchmark_run.status}")
    print(f"Task runs: {len(benchmark_run.task_runs)}")
    
    # Check per-execution statuses
    if benchmark_run.status_by_execution_id:
        for exec_id, status in benchmark_run.status_by_execution_id.items():
            print(f"  Execution {exec_id}: {status}")
    
    # Access metadata
    print(f"Agent commit: {benchmark_run.agent_commit_id}")
    print(f"Created: {benchmark_run.created_at}")
```

---

```python
def get_status(benchmark_run_id: str) -> Optional[BenchmarkRun]
```

Get benchmark run status information. Returns `BenchmarkRun` model with derived status from executions.

**Example:**
```python
# Get status information
status_info = ocean.benchmark_runs.get_status("run_abc123")

if status_info:
    print(f"Overall status: {status_info.status}")
    
    # Check individual execution statuses
    if status_info.status_by_execution_id:
        completed = sum(1 for s in status_info.status_by_execution_id.values() 
                       if s == "completed")
        total = len(status_info.status_by_execution_id)
        print(f"Progress: {completed}/{total} executions completed")
```

#### Create and Update Methods

```python
def create(benchmark_run: BenchmarkRun) -> Optional[BenchmarkRun]
```

Create a new benchmark run record and return the created object.

**Example:**
```python
from fundamental_ocean.models import BenchmarkRun, TaskRun

# Create a new benchmark run
task_runs = [
    TaskRun(task_id="task_1", task_repeat_count=1),
    TaskRun(task_id="task_2", task_repeat_count=2)
]

benchmark_run = BenchmarkRun(
    benchmark_run_id="run_abc123",
    benchmark_type="shortcut",
    task_runs=task_runs,
    agent_commit_id="abc123def",
    metadata={"environment": "test"}
    # created_at and updated_at are set automatically by the database
)

created_run = ocean.benchmark_runs.create(benchmark_run)
if created_run:
    print(f"Benchmark run created: {created_run.benchmark_run_id}")
    print(f"Status: {created_run.status}")
    print(f"Created at: {created_run.created_at}")
else:
    print("Failed to create benchmark run")
```

---

```python
def update_status(benchmark_run_id: str, overall_status: Optional[BenchmarkRunStatus] = None, execution_statuses: Optional[dict[str, ExecutionRunStatusType]] = None) -> bool
```

Update benchmark run status(es). Can update overall status, execution statuses, or both.

**Examples:**
```python
# Update overall status only
success = ocean.benchmark_runs.update_status("run_abc123", overall_status="running")

# Update execution statuses only
execution_statuses = {
    "exec_1": "completed",
    "exec_2": "running",
    "exec_3": "pending"
}
success = ocean.benchmark_runs.update_status("run_abc123", execution_statuses=execution_statuses)

# Update both overall and execution statuses
success = ocean.benchmark_runs.update_status(
    "run_abc123",
    overall_status="running",
    execution_statuses=execution_statuses
)
```

---

## Complete Usage Example

```python
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkExecutionResponse, BenchmarkRun

with Ocean() as ocean:
    # Layer 2: Most common - domain queries with typed models
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=8.0,
        code_execution_environment="excel",
        limit=10
    )

print(f"Found {len(executions)} executions")
for exec in executions:
    # Type-safe attribute access
    print(f"Task {exec.task_id}")
    print(f"Agent: {exec.agent_traces[0].agent_name} ({exec.agent_traces[0].model})")

    if isinstance(exec, BenchmarkExecutionResponse):
        avg_score = sum(v.score for v in exec.verifications if v.score) / len(exec.verifications)
        print(f"Average score: {avg_score:.2f}")

        # Convert to dict/JSON when needed
        exec_dict = exec.model_dump(exclude_none=True)
        exec_json = exec.model_dump_json()

# Benchmark run monitoring and updates
benchmark_run = ocean.benchmark_runs.get_by_id("abc123")
if benchmark_run:
    print(f"Benchmark run status: {benchmark_run.status}")
    
    # Check execution progress
    if benchmark_run.status_by_execution_id:
        completed = sum(1 for s in benchmark_run.status_by_execution_id.values() 
                       if s == "completed")
        total = len(benchmark_run.status_by_execution_id)
        print(f"Progress: {completed}/{total} executions completed")
        
        # Update statuses
        ocean.benchmark_runs.update_status("abc123", overall_status="running")
        ocean.benchmark_runs.update_status("abc123", execution_statuses={"exec_1": "completed"})

# Layer 1: Raw SQL when you need full control (returns dicts)
custom_results = ocean.db.execute("""
    SELECT
        t.task_id,
        COUNT(*) as attempts,
        AVG(vr.score) as avg_score
    FROM executions t
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    WHERE t.benchmark_run_id = %s
    GROUP BY t.task_id
    ORDER BY avg_score DESC
""", params=("abc123",))

# Raw SQL results are still dictionaries
for row in custom_results:
    print(f"{row['task_id']}: {row['avg_score']}")
```

---

## Design Principles

1. **Layer 2 is the default** - Use domain queries for 90% of cases
2. **Layer 1 for power users** - Drop to raw SQL when needed (returns dicts)
3. **Type safety with Pydantic** - Layer 2 returns validated models with IDE support
4. **SQL escape hatch** - Every domain query has `filter` parameter for custom SQL
5. **Common filters only** - Only add parameters for the most frequent, repeated filters
6. **Easy serialization** - Models provide `.model_dump()` and `.model_dump_json()`

## Model Conversion Reference

```python
# From model to dict/JSON
model_dict = execution.model_dump()                    # Full dict
model_dict = execution.model_dump(exclude_none=True)  # Exclude None values
json_string = execution.model_dump_json()              # JSON string

# From dict to model (if needed)
from fundamental_ocean.models import BenchmarkExecutionResponse
execution = BenchmarkExecutionResponse.model_validate(data_dict)

# From JSON string to model
execution = BenchmarkExecutionResponse.model_validate_json(json_string)
```

---
