# Ocean SDK API Specification - Query Interface

**Focus**: Two levels of abstraction for querying the Ocean database

---

## Core API Structure

```
Ocean
├── db                    # Layer 1: Raw SQL
├── executions           # Layer 2: Domain queries
├── tasks                # Layer 2: Domain queries
└── verifications        # Layer 2: Domain queries
```

**Note:** A Layer 3 (workflow aliases) could be added in the future for complex, repeated queries with custom business logic.

---

## Layer 1: Raw SQL

**When to use:** Complex queries, JSONB operations, custom aggregations

```python
def ocean.db.execute(query: str, params: Optional[Tuple] = None) -> List[Dict[str, Any]]
```

Execute raw SQL and return results as list of dicts.

**Example:**
```python
from fundamental_ocean import Ocean

ocean = Ocean()

# Raw SQL with full control
results = ocean.db.execute("""
    SELECT 
        t.id,
        t.task_id,
        at.langgraph_trace->'metadata'->>'client_id' as client_id,
        AVG(vr.score) as avg_score
    FROM traces t
    JOIN agent_traces at ON t.agent_trace_id = at.id
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    WHERE t.benchmark_run_id = %s
    GROUP BY t.id, t.task_id, client_id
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
) -> List[Dict[str, Any]]
```

Query executions with common filters.

**Returns:** List of dicts with fields:
- `trace_id`, `task_id`, `benchmark_run_id`
- `agent_trace` (full nested dict)
- `verifications` (list of full verification dicts with verifier traces)
- `avg_verification_score`, `verification_count`
- `duration_ms`, `started_at`, `ended_at`
- `code_execution_environment`, `source`

**Example:**
```python
# Simple query
executions = ocean.executions.query(
    benchmark_run_id="abc123",
    min_score=8.0,
    limit=10
)

# Multiple filters
executions = ocean.executions.query(
    agent_name="shortcut",
    min_score=9.0
)

# Retrieve all spreadsheetbench 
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
def get(trace_id: str) -> Optional[Dict[str, Any]]
```
      
Get single execution by ID.

```python
execution = ocean.executions.get("trace_12345")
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
) -> List[Dict[str, Any]]
```

Query benchmark tasks.

**Example:**
```python
# Get tasks by split
tasks = ocean.tasks.query(
    split="train",
    limit=100
)

# Search by content using filter
tasks = ocean.tasks.query(
    filter="user_query ILIKE '%spreadsheet%'",
    limit=100
)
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
) -> List[Dict[str, Any]]
```

Query verification results.

**Example:**
```python
verifications = ocean.verifications.query(
    trace_id="trace_12345"
)
```

---

## Complete Usage Example

```python
from fundamental_ocean import Ocean

ocean = Ocean()

# Layer 2: Most common - domain queries
executions = ocean.executions.query(
    benchmark_run_id="abc123",
    min_score=8.0,
    code_execution_environment="excel",
    limit=10
)

print(f"Found {len(executions)} executions")
for exec in executions:
    print(f"Task {exec['task_id']}: score {exec['avg_verification_score']}")

# Layer 1: Raw SQL when you need full control
custom_results = ocean.db.execute("""
    SELECT 
        t.task_id,
        COUNT(*) as attempts,
        AVG(vr.score) as avg_score
    FROM traces t
    LEFT JOIN verification_results vr ON t.id = vr.trace_id
    WHERE t.benchmark_run_id = %s
    GROUP BY t.task_id
    ORDER BY avg_score DESC
""", params=("abc123",))
```

---

## Design Principles

1. **Layer 2 is the default** - Use domain queries for 90% of cases
2. **Layer 1 for power users** - Drop to raw SQL when needed
3. **Always return List[Dict]** - SDK returns data, not formatted strings
4. **SQL escape hatch** - Every domain query has `filter` parameter for custom SQL
5. **Common filters only** - Only add parameters for the most frequent, repeated filters

---
