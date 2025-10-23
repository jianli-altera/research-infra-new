# Helper Modules Reference

Detailed reference for helper modules that support database query operations.

## Overview

Helper modules provide reusable functionality for SQL query construction, filter building, model conversion, and operation management. These modules support both Layer 1 and Layer 2 of the database architecture.

**Location**: [fundamental_ocean/db/helpers/](../../db/helpers/)

## Module List

- **[query_builder.py](#query-builder)** - SQL query construction
- **[filter_builder.py](#filter-builder)** - WHERE/HAVING clause building
- **[model_converter.py](#model-converter)** - Database → Pydantic conversion
- **[verification_operations.py](#verification-operations)** - Verification CRUD
- **[agent_trace_operations.py](#agent-trace-operations)** - Agent trace management

## Query Builder

**File**: [query_builder.py](../../db/helpers/query_builder.py)

Constructs SQL queries dynamically based on filters, joins, and requirements.

### Functions

#### build_select_query()

**Implementation**: [query_builder.py:72-236](../../db/helpers/query_builder.py#L72-L236)

Builds the main SELECT query for executions with optional column selection and join optimization.

**Signature**:
```python
def build_select_query(
    where_clauses: List[str],
    having_clauses: List[str],
    limit: Optional[int] = None,
    include_fields: Optional[List[str]] = None,
) -> str
```

**Parameters**:
- `where_clauses` - List of WHERE conditions
- `having_clauses` - List of HAVING conditions (for aggregates)
- `limit` - Optional result limit
- `include_fields` - Specific fields to include (optimization)

### Query Building with Filters

```python
from fundamental_ocean.db.helpers import filter_builder, query_builder

# 1. Build filters
where_clauses, having_clauses = filter_builder.build_filters(
    benchmark_run_id="benchmark_123",
    min_score=9.0,
    agent_name="longcut"
)

# 2. Build query
query = query_builder.build_select_query(
    where_clauses,
    having_clauses,
    limit=100
)

# 3. Execute and convert
results = db.execute(query)
models = model_converter.to_response_models(results, db, analyses)
```

## Related Documentation

- [Database Module Overview](./README.md)
- [Architecture](./architecture.md)
- [Executions API](./executions.md)
- [Database Schema](./database-schema.md)
