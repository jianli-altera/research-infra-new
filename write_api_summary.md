# Write API Summary

## What Changes

### Database Layer
**The existing `execute()` method already handles INSERT/UPDATE/DELETE!** It accepts any SQL query and returns results. We only add transaction support for multi-table operations.

```python
# Existing execute() - ALREADY WORKS FOR WRITES
def execute(self, query: str, params=None) -> List[Dict]:
    # Works for SELECT, INSERT, UPDATE, DELETE
    # Returns empty list or list with RETURNING results
    pass

# Only addition needed:
@contextmanager
def transaction(self):
    """Simple transaction support"""
    try:
        self.conn.autocommit = False
        yield self
        self.conn.commit()
    except:
        self.conn.rollback()
        raise
    finally:
        self.conn.autocommit = True
```

### Domain Layer - Add Methods to EXISTING Classes

**We extend existing Query classes rather than creating new ones.** This maintains backward compatibility and keeps everything in one place.

```python
# fundamental_ocean/db/executions.py
class ExecutionQueries:  # EXISTING class - not a new class!
    # Existing methods (unchanged)
    def query(self, **filters): ...
    def get(self, id): ...
    def count(self, **filters): ...

    # NEW methods (add these to the SAME class)
    def create(self, execution: BenchmarkExecution) -> BenchmarkExecution:
        """Create execution"""
        result = self.db.execute(  # Uses existing execute()!
            "INSERT INTO traces (...) VALUES (...) RETURNING *",
            execution.dict()
        )
        return BenchmarkExecution(**result[0])

    def delete(self, id: str) -> bool:
        """Delete execution"""
        result = self.db.execute("DELETE FROM traces WHERE id = %s", (id,))
        return len(result) > 0

    def create_with_verifications(self, execution: BenchmarkExecution,
                                 verifications: List[VerificationResult]):
        """Create execution + verifications atomically"""
        with self.db.transaction():
            exec_result = self.create(execution)
            for v in verifications:
                v.trace_id = exec_result.id
                self.db.execute("INSERT INTO verification_results ...", v.dict())
            return exec_result

# Same pattern for TaskQueries and VerificationQueries
class TaskQueries:  # EXISTING class
    # Existing: query(), get(), count()
    # Add: create(), delete()

class VerificationQueries:  # EXISTING class
    # Existing: query(), get()
    # Add: create(), delete()
```

### Ocean Class - Why NO Changes?

**Ocean uses lazy properties that return Query class instances.** When we add methods to those classes, Ocean automatically provides access to them!

```python
class Ocean:
    @property
    def executions(self) -> ExecutionQueries:
        """Returns ExecutionQueries instance"""
        if self._executions is None:
            self._executions = ExecutionQueries(self.db)
        return self._executions

    # When ExecutionQueries gains new methods (create, delete),
    # ocean.executions automatically has them!
    # No changes to Ocean class needed!
```

## Usage Examples

### (Read + Write)
```python
ocean = Ocean()
from fundamental_ocean.models import BenchmarkExecution, VerificationResult

# Still can read (unchanged)
executions = ocean.executions.query(benchmark_run_id="abc")

# Now can also write
execution = BenchmarkExecution(
    benchmark_run_id="benchmark_20250905_173344",
    task_id="Task_1"
)
created = ocean.executions.create(execution)

# Can delete
ocean.executions.delete(id="123")

# Complex operation
verifications = [
    VerificationResult(verification_id="v0", score=9.5, ...),
    VerificationResult(verification_id="v1", score=10.0, ...)
]
result = ocean.executions.create_with_verifications(execution, verifications)
```

## Summary

**Key decisions:**
- No update operations to start (data is immutable)
- Model instances required (type safety)
- Transactions hidden in methods
- Same namespace for read/write