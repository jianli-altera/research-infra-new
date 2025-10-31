# Query Aliases System

Configuration-based alias system for commonly used database queries.

## Overview

**File**: [aliases.py](../../db/aliases.py)

The query alias system allows defining reusable query templates with parameters.

## QueryAlias Class

```python
from fundamental_ocean.db.aliases import QueryAlias

alias = QueryAlias(
    name="high-scores",
    query="SELECT * FROM executions WHERE {AND score} {LIMIT limit}",
    description="Get high-scoring executions",
    parameters=[
        Parameter(name="score", description="Minimum score", required=False),
        Parameter(name="limit", description="Result limit", required=False)
    ]
)

# Format query with params
formatted = alias.format_query(score="score > 9.0", limit="100")
```

## Built-in Aliases

See [aliases.py:88-end](../../db/aliases.py#L88) for built-in alias definitions.

## Related Documentation

- [Database Module Overview](./README.md)
- [Advanced Usage](./advanced-usage.md)
