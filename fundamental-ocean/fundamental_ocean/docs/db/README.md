# Database Module

Database access layer for the Ocean SDK providing query interfaces for benchmark execution data.

## Quick Reference

**Purpose**: Two-layer architecture for PostgreSQL database access
**Location**: `fundamental_ocean/db/`
**Main Classes**: ExecutionQueries, TaskQueries, BenchmarkRunQueries, VerificationQueries

## Documentation Files

| File | Purpose | Lines |
|------|---------|-------|
| **[architecture.md](./architecture.md)** | Two-layer design pattern | Core concept |
| **[database-schema.md](./database-schema.md)** | Table reference | Schema details |
| **[executions.md](./executions.md)** | ExecutionQueries API | Primary interface |
| **[tasks-and-benchmarks.md](./tasks-and-benchmarks.md)** | Tasks & benchmark runs | Query methods |
| **[verifications-and-analyses.md](./verifications-and-analyses.md)** | Verifications & analyses | Supporting APIs |
| **[helpers.md](./helpers.md)** | Helper modules | Implementation details |
| **[query-aliases.md](./query-aliases.md)** | Query aliases | Template system |
| **[advanced-usage.md](./advanced-usage.md)** | Advanced patterns | Performance tips |

## Two-Layer Architecture

```
Layer 2: Domain Queries (High-level)
  ↓ ocean.executions.query(benchmark_run_id="abc", min_score=9.0)
  ↓ ocean.tasks.query(split="train")
  ↓ ocean.verifications.query(trace_id="xyz")

Layer 1: Raw SQL (Low-level)
  ↓ ocean.db.execute("SELECT * FROM executions WHERE ...")

PostgreSQL Database
```

**When to use**:
- **Layer 2**: Standard queries with common filters (recommended)
- **Layer 1**: Custom SQL, complex queries, performance optimization

## Quick Start

### 1. Query Executions

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # High-scoring executions
    executions = ocean.executions.query(
        benchmark_run_id="benchmark_20250101_120000_abc12345",
        min_score=9.0,
        agent_name="longcut",
        code_execution_environment="excel",
        limit=100
    )

    # Single execution
    execution = ocean.executions.get(execution_id="abc-123-uuid")

    # Count results
    total = ocean.executions.count(benchmark_run_id="abc", min_score=8.0)
```

### 2. Create Execution

```python
from fundamental_ocean.models import BenchmarkExecution, AgentTrace, VerificationResult

# Create execution with agent trace
execution = BenchmarkExecution(
    benchmark_run_id="benchmark_20250101_120000_abc12345",
    task_id="Task_35",
    agent_trace=AgentTrace(
        agent_name="longcut",
        trace_id="trace_123",
        message_history=[{"role": "user", "content": "Create pivot table"}],
        model="gpt-4"
    )
)

# Create with verifications atomically
verifications = [
    VerificationResult(
        verification_id="v0",
        task_id="Task_35",
        type="agent",
        score=9.5,
        reason="Correct implementation"
    )
]

result = ocean.executions.create(execution, verifications)
print(f"Created: {result.id}")
```

### 3. Query Tasks

```python
# Query by split
tasks = ocean.tasks.query(split="train", limit=100)

# Query by tags (AND logic)
tasks = ocean.tasks.query_by_tags(
    tags=["spreadsheet", "difficult"],
    require_all=True,
    limit=50
)

# Download task files
tasks = ocean.tasks.query(
    task_id="Task_35",
    download_files=True,
    output_dir="./task_files/"
)
```

### 4. Raw SQL (Layer 1)

```python
# Custom query
with Ocean() as ocean:
    results = ocean.db.execute(
        "SELECT * FROM executions WHERE benchmark_run_id = %s AND task_id = %s",
        params=("benchmark_123", "Task_35")
    )

    # Transaction support
    with ocean.db.transaction():
        ocean.db.execute("INSERT INTO executions ...")
        ocean.db.execute("INSERT INTO verification_results ...")
        # Both commit or both rollback
```

## Core Components

### Database Class (Layer 1)

**File**: [database.py](../../db/database.py)
**Implementation**: [database.py:11-129](../../db/database.py#L11-L129)

Low-level PostgreSQL interface.

**Methods**:
- `execute(query, params)` - Execute SQL, return list of dicts
- `transaction()` - Context manager for atomic operations
- `connect()` / `disconnect()` - Connection management

### ExecutionQueries (Layer 2)

**File**: [executions.py](../../db/executions.py)
**Implementation**: [executions.py:42-742](../../db/executions.py#L42-L742)
**Docs**: [executions.md](./executions.md)

Primary interface for querying executions.

**Key Methods**:
```python
# Query with 15+ filter parameters
query(benchmark_run_id, task_id, agent_name, model,
      min_score, max_score, min_duration_ms, started_after, ...)

get(execution_id)                           # Single execution
count(**kwargs)                             # Count matching
create(execution, verifications)            # Create new
update(execution_id, **fields)              # Update existing
delete(execution_id)                        # Delete
add_verifications(execution_id, verifications)  # Append verifications
list_benchmark_runs(hours, limit)          # Aggregated stats
```

**Available Filters**:
- `benchmark_run_id`, `task_id` - IDs
- `agent_name`, `model` - Agent info
- `code_execution_environment` - "excel", "spreadjs"
- `min_score`, `max_score` - Verification scores
- `min_duration_ms`, `max_duration_ms` - Duration
- `started_after`, `started_before` - Timestamps
- `source`, `trace_type` - Execution type
- `filter` - Raw SQL escape hatch
- `limit` - Result limit
- `include_fields` - Performance optimization

### TaskQueries (Layer 2)

**File**: [tasks.py](../../db/tasks.py)
**Docs**: [tasks-and-benchmarks.md](./tasks-and-benchmarks.md)

Query benchmark task definitions.

**Key Methods**:
```python
query(task_id, source, split, filter, limit, download_files, output_dir)
query_by_tags(tags, require_all, ...)
get(task_id)
count(**kwargs)
count_by_tags(tags, require_all, ...)
```

### BenchmarkRunQueries (Layer 2)

**File**: [benchmark_runs.py](../../db/benchmark_runs.py)
**Docs**: [tasks-and-benchmarks.md](./tasks-and-benchmarks.md)

Track benchmark run status.

**Key Methods**:
```python
get_by_id(benchmark_run_id)
get_status(benchmark_run_id)    # Status with progress %
list(benchmark_type, status, limit)
create(benchmark_run)
update_status(benchmark_run_id, overall_status, execution_statuses)
```

### VerificationQueries (Layer 2)

**File**: [verifications.py](../../db/verifications.py)
**Docs**: [verifications-and-analyses.md](./verifications-and-analyses.md)

Query verification results.

**Key Methods**:
```python
query(verification_id, trace_id, task_id, benchmark_run_id,
      min_score, max_score, verification_type, ...)
```

### Helper Modules

**Location**: [helpers/](../../db/helpers/)
**Docs**: [helpers.md](./helpers.md)

Support both layers with reusable functionality.

**Modules**:
- `query_builder.py` - SQL query construction
- `filter_builder.py` - WHERE/HAVING clause building
- `model_converter.py` - Database → Pydantic models
- `verification_operations.py` - Verification CRUD
- `agent_trace_operations.py` - Agent trace management

## Database Schema

**Full Reference**: [database-schema.md](./database-schema.md)

### Main Tables

```
traces (executions)
├── id (UUID) - execution_id
├── benchmark_run_id, task_id
├── agent_trace_id → agent_traces.id
├── code_execution_environment
├── verification_ids (array)
├── started_at, ended_at, duration_ms
└── metadata (JSONB)

agent_traces
├── id (UUID) - database UUID
├── trace_id - Ocean/LangGraph identifier
├── agent_name, model
├── message_history (JSONB)
└── langgraph_trace (JSONB)

verification_results
├── verification_id (PK)
├── trace_id → traces.id
├── type, score, reason
└── verifier_trace_id → agent_traces.id

benchmark_test_cases (tasks)
├── task_id (PK)
├── user_query, source, split
├── tags (JSONB array)
└── initial_files, reference_files

ocean_benchmark_runs
├── run_id (PK)
├── benchmark_type, status
├── task_runs (JSONB)
└── completion stats

execution_analysis
├── benchmark_run_id, task_id
├── trace_ids (array)
└── analysis (text)
```

**ID Naming Clarification**:
- `traces.id` = Database UUID (also called `execution_id`)
- `agent_traces.id` = Database UUID for agent trace
- `agent_traces.trace_id` = Ocean/LangGraph application identifier
- `verification_results.trace_id` = FK to `traces.id`

## Common Patterns

### Query and Filter

```python
# High-scoring longcut executions in Excel
executions = ocean.executions.query(
    benchmark_run_id="benchmark_123",
    agent_name="longcut",
    code_execution_environment="excel",
    min_score=9.5,
    started_after=datetime(2025, 1, 1),
    limit=50
)

for exec in executions:
    print(f"{exec.task_id}: {exec.avg_verification_score}")
```

### Create with Relationships

```python
# Create execution with agent trace and verifications
execution = BenchmarkExecution(
    benchmark_run_id="benchmark_123",
    task_id="Task_1",
    agent_trace=AgentTrace(
        agent_name="longcut",
        model="gpt-4",
        message_history=[...]
    )
)

verifications = [VerificationResult(...), ...]

result = ocean.executions.create(execution, verifications)
```

### Track Benchmark Progress

```python
# Get run status
run = ocean.benchmark_runs.get_status("benchmark_123")
print(f"Status: {run.status}, Progress: {run.completion_percentage}%")

# List running benchmarks
running = ocean.benchmark_runs.list(status="running")
for r in running:
    print(f"{r.benchmark_run_id}: {r.completion_percentage:.1f}%")
```

### Complex Custom Query

```python
# Drop to Layer 1 for complex SQL
with Ocean() as ocean:
    results = ocean.db.execute("""
        SELECT
            t.task_id,
            COUNT(DISTINCT t.id) as execution_count,
            AVG(vr.score) as avg_score,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY vr.score) as p95
        FROM executions t
        JOIN verification_results vr ON t.id = vr.trace_id
        WHERE t.benchmark_run_id = %s
        GROUP BY t.task_id
        HAVING COUNT(DISTINCT t.id) > 5
        ORDER BY avg_score DESC
    """, ("benchmark_123",))
```

## File Structure

```
db/
├── __init__.py
├── database.py                 # Layer 1: Database class
├── executions.py               # Layer 2: ExecutionQueries
├── tasks.py                    # Layer 2: TaskQueries
├── benchmark_runs.py           # Layer 2: BenchmarkRunQueries
├── verifications.py            # Layer 2: VerificationQueries
├── analyses.py                 # Layer 2: ExecutionAnalysisQueries
├── repodata.py                 # Layer 2: RepoDataQueries
├── aliases.py                  # Query alias system
├── examples.py                 # Example queries
├── utils.py                    # Utility functions
└── helpers/
    ├── query_builder.py        # SQL construction
    ├── filter_builder.py       # Filter building
    ├── model_converter.py      # DB → Pydantic
    ├── verification_operations.py
    └── agent_trace_operations.py
```

## Key Concepts for AI Agents

### 1. Two-Layer Pattern
- **Layer 2** (recommended): Type-safe, common filters, automatic relationships
- **Layer 1** (fallback): Raw SQL for custom queries

### 2. Naming Convention
- `execution_id` = `traces.id` (database UUID)
- `trace_id` in agent_traces = application identifier
- `trace_id` in verification_results = FK to traces.id

### 3. CRUD Flow
```
Create: ocean.executions.create(execution, verifications)
  → Returns CreatedExecution with generated ID
  → Use transaction for atomicity

Read: ocean.executions.query(...) or get(execution_id)
  → Returns typed Pydantic models
  → Includes related data (agent_trace, verifications)

Update: ocean.executions.update(execution_id, **fields)
  → Can update verifications atomically

Delete: ocean.executions.delete(execution_id)
```

### 4. Performance Strategy
1. Start with Layer 2 `query()` + filters
2. Add `include_fields` for large datasets
3. Use `list_benchmark_runs()` for aggregations
4. Drop to Layer 1 for complex custom queries

### 5. Relationships
```
ocean_benchmark_runs
  ↓ benchmark_run_id
traces (executions)
  ├→ agent_traces (agent_trace_id)
  ↓ id (trace_id in verification_results)
verification_results
  └→ agent_traces (verifier_trace_id, optional)
```

## Related Documentation

- [Architecture Deep Dive](./architecture.md) - Two-layer design details
- [Executions API](./executions.md) - ExecutionQueries reference
- [Database Schema](./database-schema.md) - Complete table reference
- [Helpers](./helpers.md) - Helper module details
- [Advanced Usage](./advanced-usage.md) - Performance and patterns
- [Core Module](../core/README.md) - Ocean SDK overview
- [Database Schema Migrations](../migration/README.md) - Schema management with Alembic
- [Data Migration](../data_migration/README.md) - Data import from GCS and LangSmith
