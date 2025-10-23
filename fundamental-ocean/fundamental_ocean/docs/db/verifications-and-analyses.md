# Verifications and Analyses API Reference

Reference for `VerificationQueries` and `ExecutionAnalysisQueries` classes.

## VerificationQueries

**File**: [verifications.py](../../db/verifications.py)

### Methods

#### query()
```python
# High-scoring verifications
verifications = ocean.verifications.query(
    benchmark_run_id="benchmark_123",
    min_score=9.0,
    verification_type="agent"
)

# For specific execution
verifications = ocean.verifications.query(
    trace_id="abc-123-uuid"
)
```

## ExecutionAnalysisQueries

**File**: [analyses.py](../../db/analyses.py)

### Methods

#### upsert()
```python
analysis = ocean.analyses.upsert(
    analysis="This execution demonstrates...",
    benchmark_run_id="benchmark_123",
    task_id="Task_35"
)
```

#### query()
```python
analyses = ocean.analyses.query(
    benchmark_run_id="benchmark_123",
    task_id="Task_35"
)
```

## Related Documentation

- [Database Module Overview](./README.md)
- [Executions API](./executions.md)
- [Database Schema](./database-schema.md)
