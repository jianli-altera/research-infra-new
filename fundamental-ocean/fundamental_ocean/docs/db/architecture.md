### Query Flow
```
User: ocean.executions.query(benchmark_run_id="abc", min_score=9.0)
  → filter_builder: Params → (WHERE, HAVING clauses)
  → query_builder: Clauses → SQL string
  → db.execute: SQL → List[Dict]
  → verification_operations: Enrich with verifications
  → model_converter: Dict → Pydantic models
  → Returns: List[BenchmarkExecutionResponse]
```

### Create Flow
```
User: ocean.executions.create(execution, verifications)
  → db.transaction(): Start
  → agent_trace_operations: Insert agent trace
  → db.execute: INSERT INTO executions
  → verification_operations: Create verifications
  → db.execute: UPDATE executions SET verification_ids
  → transaction.commit(): All or nothing
  → Returns: CreatedExecution(id, trace_id)
```

## Design Rationale

### Why Two Layers?

**Flexibility vs Convenience Trade-off**:
- Layer 1: Maximum flexibility for any query
- Layer 2: Maximum convenience for common patterns
- Users choose based on needs

### Why Helpers?

**Avoid Code Duplication**:
- SQL building logic used by all query classes
- Model conversion consistent everywhere
- Operations (verification, agent trace) reusable

### Why Pydantic?

**Type Safety + Developer Experience**:
- Validation at runtime
- IDE autocomplete
- Clear API contracts
- Easy serialization

## Performance

### Known Issue
The `query()` method struggles with 20k+ rows due to:
- GROUP BY on 20+ columns
- ORDER BY on aggregates
- Heavy JSON data

### Solutions

1. **include_fields**: Select only needed columns
2. **list_benchmark_runs()**: Use optimized aggregation
3. **More filters**: Add task_id, agent_name, etc.
4. **Layer 1**: Drop to custom SQL for complex analytics

See [Advanced Usage](./advanced-usage.md) for details.

## Integration Pattern

**Ocean SDK**: [core/ocean.py](../../core/ocean.py)

```python
class Ocean:
    @property
    def db(self) -> Database:           # Layer 1 access
    @property
    def executions(self) -> ExecutionQueries:  # Layer 2 access
    # ... other Layer 2 properties
```

**Lazy Loading**: Components created only when accessed.

### Use Layer 2 for Standard Queries
```python
# Common filtering patterns
executions = ocean.executions.query(
    benchmark_run_id="abc",
    min_score=9.0,
    agent_name="longcut"
)
```

### Drop to Layer 1 for Complex Analytics
```python
# PERCENTILE_CONT, complex JOINs, etc.
results = ocean.db.execute("""
    SELECT task_id, PERCENTILE_CONT(0.95) ...
    FROM executions t JOIN ...
""", params)
```

### Combine Both as Needed
```python
# Layer 2 for data retrieval
executions = ocean.executions.query(benchmark_run_id="abc")

# Layer 1 for custom aggregation
stats = ocean.db.execute("SELECT agent_name, COUNT(*) ...", params)
```

## Key Concepts for AI Agents

### 1. Architecture Pattern
- **Layer 2 → Layer 1 → PostgreSQL**
- Choose layer based on query complexity

### 2. Data Flow
- **Query**: Filters → SQL → Dict → Pydantic
- **Create**: Model → Transaction → DB inserts → Return ID

### 3. Helper Roles
- **Builders**: Generate SQL
- **Converters**: Transform data
- **Operations**: CRUD helpers

### 4. Performance Strategy
1. Start with Layer 2
2. Add `include_fields` if slow
3. Use specialized methods (list_benchmark_runs)
4. Drop to Layer 1 for complex queries

### 5. Common Patterns
- **Filtering**: Use Layer 2 query parameters
- **Transactions**: Use db.transaction() context
- **Custom SQL**: Use Layer 1 execute()
- **CRUD**: Use Layer 2 create/update/delete

## Related Documentation

- [README](./README.md) - Module overview
- [Executions API](./executions.md) - Primary interface
- [Database Schema](./database-schema.md) - Tables and relationships
- [Helpers](./helpers.md) - Helper module details
- [Advanced Usage](./advanced-usage.md) - Performance patterns
