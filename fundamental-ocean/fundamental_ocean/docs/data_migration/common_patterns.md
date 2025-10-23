### Local Paths
- Stored as-is from source: `/data/task/benchmark_xxx/task_yyy_run_1/output.xlsx`

## Timestamp Conventions

### Format
- **Standard**: ISO 8601 with timezone (`2024-10-15T10:30:45+00:00`)
- **Database Type**: `TIMESTAMP WITH TIME ZONE`

### Standard Fields
- `created_at`: Record creation (set once)
- `updated_at`: Last modification
- `started_at`: Execution start
- `ended_at`: Execution end

## Array Conventions

### Empty vs NULL
- **Rule**: Always use empty arrays instead of NULL
- **Good**: `ARRAY[]::TEXT[]`
- **Bad**: `NULL`
- **Reason**: Consistent querying, no NULL checks needed

### Common Operations
- Append: `array_append(arr, element)`
- Remove: `array_remove(arr, element)`
- Check membership: `'value' = ANY(arr)`
- Count: `array_length(arr, 1)`

## JSONB Conventions

### Structure Preferences
- Prefer flat structure when possible
- Use nested objects only for logical grouping
- Use snake_case for field names

### Common Query Patterns
- Extract field: `metadata->>'field_name'`
- Extract nested: `langgraph_trace->'metadata'->>'client_id'`
- Array length: `jsonb_array_length(field->'array')`

### 1. Idempotency
- Always check for existing records before inserting
- Use `ON CONFLICT` clauses or check-then-insert patterns
- Support re-running migrations safely

**Implementation**: See [shortcut_gcs_to_cloudsql.py](../../migration/shortcut_gcs_to_cloudsql.py), [longcut_gcs_to_cloudsql.py](../../migration/longcut_gcs_to_cloudsql.py)

### 2. Error Handling
- Use structured logging with appropriate levels
- Catch specific exceptions, not bare `except:`
- Provide context in error messages

### 3. Transaction Management
- Per-record commits for idempotency
- Batch commits for performance
- Always include rollback in error handling

### 4. Input Validation
- Validate data before insertion
- Check enum values, required fields, data types
- Fail fast with clear error messages

### 5. Progress Tracking
- Log progress for long-running operations
- Collect statistics (processed, inserted, skipped, failed)
- Provide summary at completion

### 6. Dry Run Support
- Support `--dry-run` flag in migration scripts
- Preview changes without committing

### 7. Connection Resilience
- Handle connection failures gracefully
- Implement retry logic for transient errors
- Set appropriate timeouts

## Code Organization

### Module Structure
```
migration/
├── *_to_cloudsql.py          # Main scripts
├── utils/                     # Shared utilities
├── langsmith_export/          # LangSmith-specific
└── programmatic_migration_utils/
```

### Import Organization
- Group: standard library, third-party, local
- Use absolute imports from `fundamental_ocean`

## Key Principles

1. **Consistency**: Follow naming conventions
2. **Clarity**: Use descriptive names and formats
3. **Safety**: Support idempotency and dry-run
4. **Traceability**: Link back to source via IDs
5. **Simplicity**: Avoid unnecessary complexity

**Implementation Reference**: See source code in [migration/](../../migration/) for detailed examples.
