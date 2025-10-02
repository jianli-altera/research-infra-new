# Ocean SDK Status and Roadmap

## Current Architecture Issue

The Ocean project currently has an **inverted architecture** where the CLI directly calls internal utilities and functions instead of using a proper SDK layer. This leads to:

- Code duplication between CLI and potential SDK users
- Difficulty in maintaining consistent behavior
- No programmatic API for users who want to integrate Ocean into their Python code
- CLI having more functionality than the SDK

## Current SDK Status

### ✅ Implemented

1. **Database Queries** (Partial)
   ```python
   from fundamental_ocean.ocean.core.ocean import Ocean
   
   ocean = Ocean()
   # Access QueryCLI instance
   ocean.db.execute_query("executions", filter="avg_verification_score > 9")
   ```

2. **Query/Select Operations** (Partial)
   ```python
   # Create manifests from queries
   manifest = ocean.query.execute(
       mode="manifest",
       query_type="executions",
       filter="AVG(vr.score) > 8",
       dataset="myproject"
   )
   ```

### ❌ Not Implemented (Raises NotImplementedError)

1. **Processing**
   ```python
   ocean.process(manifest, script="process.py")  # NotImplementedError
   ```

2. **Validation**
   ```python
   ocean.validate(src="ocean://data", schema="schema.json")  # NotImplementedError
   ```

3. **Publishing**
   ```python
   ocean.publish(src="staging/", dest="curated/", run_id="123")  # NotImplementedError
   ```

4. **Access Specs**
   ```python
   ocean.access(dataset="mydata", alias="prod")  # NotImplementedError
   ```

5. **Registry Operations**
   ```python
   ocean.registry()  # NotImplementedError
   ```

### 🚫 Missing from SDK (Available in CLI only)

1. **Migration Operations**
   - LangSmith to CloudSQL migration
   - Longcut GCS to CloudSQL migration
   - Shortcut GCS to CloudSQL migration
   - Programmatic verification migration

2. **List Operations**
   - List datasets
   - List manifests
   - Show manifest details

3. **Import Operations**
   - Import benchmark data from GCS and LangSmith

4. **Utility Functions**
   - Show examples
   - Show schema
   - Execute aliases

## Proposed Architecture

### 1. Complete SDK Layer

```python
class Ocean:
    def __init__(self, profile=None, config_path=None):
        # Initialize with config
        
    # Database operations
    def query_executions(self, filter=None, limit=None, format='dict'):
        """Query execution traces."""
        
    def query_tasks(self, filter=None, limit=None):
        """Query benchmark tasks."""
        
    def query_verifications(self, filter=None, limit=None):
        """Query verification results."""
        
    def execute_sql(self, query: str):
        """Execute raw SQL query."""
        
    # Data selection and manifests
    def create_manifest(self, query_type, filter=None, dataset=None, split='train'):
        """Create a manifest from query results."""
        
    # Processing
    def submit_job(self, manifest, script, output_uri=None, **kwargs):
        """Submit processing job to Modal."""
        
    def get_job_status(self, job_id):
        """Get status of a processing job."""
        
    # Dataset management
    def list_datasets(self):
        """List all datasets in staging."""
        
    def list_manifests(self, dataset=None, run_id=None):
        """List manifests with optional filters."""
        
    # Migration operations
    def migrate_langsmith(self, project, days=10, **kwargs):
        """Run LangSmith to CloudSQL migration."""
        
    def migrate_longcut(self, benchmark_id, **kwargs):
        """Run Longcut GCS to CloudSQL migration."""
        
    # Import operations
    def import_benchmark(self, benchmark_id, project='longcut-benchmark'):
        """Import benchmark data from GCS and LangSmith."""
```

### 2. CLI Built on SDK

```python
# fundamental_ocean/ocean/cli/commands/db.py
def handle_db_command(ocean: Ocean, args):
    """Handle 'ocean db' commands using SDK."""
    
    if args.db_command == "executions":
        # Use SDK instead of direct utility calls
        results = ocean.query_executions(
            filter=args.filter,
            limit=args.limit,
            format=args.format
        )
        ocean.display_results(results, format=args.format)
        
    elif args.db_command == "import":
        if args.import_type == "benchmark":
            # Use SDK method
            ocean.import_benchmark(
                benchmark_id=args.benchmark_id,
                project=args.project,
                dry_run=args.dry_run
            )
```

## Benefits of Proper SDK-First Architecture

1. **Consistency**: Single source of truth for business logic
2. **Testability**: Easier to unit test SDK methods
3. **Reusability**: Other tools can use Ocean programmatically
4. **Documentation**: SDK methods can have proper docstrings and type hints
5. **Versioning**: SDK can be versioned independently
6. **Error Handling**: Centralized error handling and validation

## Migration Path

### Phase 1: Complete Core SDK (Priority)
- [ ] Implement all database query methods
- [ ] Implement manifest creation and management
- [ ] Add proper error handling and validation
- [ ] Add comprehensive docstrings and type hints

### Phase 2: Refactor CLI
- [ ] Update CLI commands to use SDK methods
- [ ] Remove direct utility function calls from CLI
- [ ] Ensure CLI is a thin wrapper around SDK

### Phase 3: Implement Advanced Features
- [ ] Complete processing job submission
- [ ] Add validation functionality
- [ ] Implement publishing pipeline
- [ ] Add registry operations

### Phase 4: Migration and Import Tools
- [ ] Wrap migration scripts in SDK methods
- [ ] Provide programmatic access to all import functionality
- [ ] Add progress callbacks and error handling

## Example: Current vs Proposed

### Current (CLI bypasses SDK)
```python
# CLI directly calls utilities
from fundamental_ocean.migration.retrieve_benchmark_run import retrieve_traces_for_benchmark

# In CLI handler
success = retrieve_traces_for_benchmark(
    benchmark_id=args.benchmark_id,
    project=args.project
)
```

### Proposed (CLI uses SDK)
```python
# CLI uses Ocean SDK
ocean = Ocean()
result = ocean.import_benchmark(
    benchmark_id=args.benchmark_id,
    project=args.project
)

# SDK internally handles the complexity
class Ocean:
    def import_benchmark(self, benchmark_id, project='longcut-benchmark', **kwargs):
        """Import benchmark data with proper error handling and logging."""
        from fundamental_ocean.migration.retrieve_benchmark_run import retrieve_traces_for_benchmark
        
        # Add validation, logging, error handling
        self.logger.info(f"Importing benchmark {benchmark_id}")
        
        try:
            result = retrieve_traces_for_benchmark(
                benchmark_id=benchmark_id,
                project=project,
                **kwargs
            )
            return result
        except Exception as e:
            self.logger.error(f"Failed to import benchmark: {e}")
            raise OceanError(f"Import failed: {e}")
```

## Next Steps

1. **Audit**: Complete audit of all CLI functionality
2. **Design**: Create detailed SDK API design document
3. **Implement**: Build SDK methods incrementally
4. **Refactor**: Update CLI to use SDK
5. **Document**: Create comprehensive SDK documentation
6. **Test**: Add unit and integration tests

This refactoring will make Ocean more maintainable, testable, and usable as both a CLI tool and a Python library.
