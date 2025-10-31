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
    BenchmarkRunStatusType,
    ExecutionStatusType,
)
```

### Core Models

- **AgentTrace**: Agent execution details (agent_name, message_history, tools, model)
- **VerificationResultResponse**: API response model for verifications (inherits from VerificationResult)
- **TaskResponse**: API response model for tasks (inherits from Task)
- **BenchmarkExecutionResponse**: API response model for benchmark executions (inherits from BenchmarkExecution)
- **UserExecutionResponse**: API response model for user executions (inherits from UserExecution)
- **BenchmarkRun**: Benchmark run metadata and status tracking (run_id, benchmark_type, task_runs, status, status_by_execution_id)
- **BenchmarkRunStatusType**: Enum for overall benchmark run status (pending, running, completed, failed, cancelled, timeout, partial)
- **ExecutionStatusType**: Enum for individual execution status (running, completed, failed, cancelled, timeout, partial)

---

## Layer 1: Raw SQL

**When to use:** Complex queries, JSONB operations, custom aggregations

```python
def ocean.db.execute(query: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]
```

Execute raw SQL and return results as list of dicts (no model conversion).

Query executions with common filters.

**Returns:** List of `BenchmarkExecutionResponse` or `UserExecutionResponse` models with:
- All fields from the base `BaseExecution` class
- `agent_trace` (AgentTrace model)
- For `BenchmarkExecutionResponse`: `verifications` (list of VerificationResultResponse models)
- Type-safe attribute access: `execution.task_id`, `execution.agent_traces[0].model`
- Pydantic features: validation, serialization with `.model_dump()`, `.model_dump_json()`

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

Query verification results. Returns `VerificationResultResponse` models.

Get a benchmark run by ID. Returns `BenchmarkRun` model with status information.

Get benchmark run status information. Returns `BenchmarkRun` model with derived status from executions.

Create a new benchmark run record and return the created object.

Update benchmark run status(es). Can update overall status, execution statuses, or both.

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
