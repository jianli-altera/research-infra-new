# Ocean Class

The main entry point for all Fundamental Ocean SDK operations.

## Overview

The `Ocean` class provides a unified interface for interacting with the Ocean data lake, coordinating access to databases, storage backends, and processing systems. It implements a two-layer query architecture that balances flexibility with ease of use.

**Implementation**: [ocean.py](../../core/ocean.py)

## Why Use the Ocean SDK

**Traditional Approach (Problems)**:
```python
# Multiple imports and connections
import psycopg2
import gcsfs
from google.cloud import storage

# Manual connection management
db_conn = psycopg2.connect(dsn="postgresql://...")
gcs_client = storage.Client()
fs = gcsfs.GCSFileSystem()

# Repetitive boilerplate
try:
    cursor = db_conn.cursor()
    cursor.execute("SELECT * FROM executions WHERE ...")
    results = cursor.fetchall()
finally:
    cursor.close()
    db_conn.close()
```

**Ocean SDK Approach (Solution)**:
```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # Everything in one place
    executions = ocean.executions.query(min_score=9.0)
    tasks = ocean.tasks.query(split="train")

    # Automatic resource management
    # Automatic URI resolution
    # Type-safe results
```

## Ocean Class API

### Initialization

**Implementation**: [ocean.py:27-49](../../core/ocean.py#L27-L49)

```python
def __init__(
    self,
    profile: Optional[str] = None,
    config_path: Optional[Path] = None
)
```

**Parameters**:
- `profile` - Profile name to use (default: from config file's `default_profile`)
- `config_path` - Path to config file (default: `~/.ocean/config.toml`)

**Warning**: The destructor ([ocean.py:273-282](../../core/ocean.py#L273-L282)) will warn if connections aren't properly closed:
```
ResourceWarning: Ocean connection not properly closed.
Use 'with Ocean() as ocean:' or explicitly call ocean.close()
```

## Two-Layer Query Interface

### Layer 1: Raw SQL (ocean.db)

**Purpose**: Direct database access for complex queries or custom operations
**Implementation**: [ocean.py:52-68](../../core/ocean.py#L52-L68)

```python
with Ocean() as ocean:
    # Execute raw SQL
    results = ocean.db.execute("""
        SELECT
            task_id,
            AVG(verification_score) as avg_score,
            COUNT(*) as count
        FROM executions e
        JOIN verifications v ON e.trace_id = v.trace_id
        WHERE benchmark_run_id = %s
        GROUP BY task_id
        HAVING AVG(verification_score) >= 9.0
    """, ["abc123"])

    for row in results:
        print(f"{row['task_id']}: {row['avg_score']:.2f} ({row['count']} runs)")
```

**When to Use Layer 1**:
- Complex joins across multiple tables
- Aggregations and GROUP BY queries
- Custom SQL logic not covered by Layer 2
- Performance-critical queries requiring optimization

**See Also**: [Database Module Documentation](../../../db/README.md)

### Layer 2: Domain Queries

**Purpose**: High-level, type-safe queries for common operations
**Implementation**: [ocean.py:71-166](../../core/ocean.py#L71-L166)

## Layer 2 Properties

### ocean.executions

**Implementation**: [ocean.py:71-85](../../core/ocean.py#L71-L85)
**Query Class**: [ExecutionQueries](../../../db/executions.py)

```python
with Ocean() as ocean:
    # Query executions
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=8.0,
        agent_name="longcut",
        code_execution_environment="spreadjs",
        limit=100
    )

    for exec in executions:
        print(f"Task: {exec.task_id}")
        print(f"Model: {exec.agent_traces[0].model}")
        print(f"Score: {exec.avg_verification_score:.2f}")
```

**Key Methods**:
- `query()` - Filter and retrieve executions
- Parameters: `benchmark_run_id`, `min_score`, `max_score`, `agent_name`, `code_execution_environment`, `limit`, `offset`

### ocean.tasks

**Implementation**: [ocean.py:88-99](../../core/ocean.py#L88-L99)
**Query Class**: [TaskQueries](../../../db/tasks.py)

```python
with Ocean() as ocean:
    # Query tasks
    tasks = ocean.tasks.query(
        split="train",
        filter="user_query LIKE '%pivot%'",
        limit=100
    )

    for task in tasks:
        print(f"Task ID: {task.task_id}")
        print(f"Query: {task.user_query}")
        print(f"Split: {task.split}")
```

**Key Methods**:
- `query()` - Filter and retrieve tasks
- Parameters: `task_id`, `split`, `filter`, `limit`, `offset`

### ocean.verifications

**Implementation**: [ocean.py:102-115](../../core/ocean.py#L102-L115)
**Query Class**: [VerificationQueries](../../../db/verifications.py)

```python
with Ocean() as ocean:
    # Query verifications for a trace
    verifications = ocean.verifications.query(
        trace_id="trace_12345"
    )

    for verification in verifications:
        print(f"Verifier: {verification.verifier_name}")
        print(f"Score: {verification.score}")
        print(f"Passed: {verification.passed}")
```

**Key Methods**:
- `query()` - Filter and retrieve verifications
- Parameters: `trace_id`, `verifier_name`, `min_score`, `passed_only`

### ocean.analyses

**Implementation**: [ocean.py:118-132](../../core/ocean.py#L118-L132)
**Query Class**: [ExecutionAnalysisQueries](../../../db/analyses.py)

```python
with Ocean() as ocean:
    # Query execution analyses
    analyses = ocean.analyses.query(
        benchmark_run_id="abc123",
        task_id="Task_35"
    )

    for analysis in analyses:
        print(f"Analysis: {analysis.analysis_type}")
        print(f"Result: {analysis.result}")
```

**Key Methods**:
- `query()` - Filter and retrieve analyses
- Parameters: `benchmark_run_id`, `task_id`, `analysis_type`

### ocean.repodata

**Implementation**: [ocean.py:135-149](../../core/ocean.py#L135-L149)
**Query Class**: [RepoDataQueries](../../../db/repodata.py)

```python
with Ocean() as ocean:
    # Query repository data
    repodata = ocean.repodata.query(
        repo_name="fundamental-ocean",
        limit=10
    )

    for repo in repodata:
        print(f"Repo: {repo.repo_name}")
        print(f"Commit: {repo.commit_sha}")
```

**Key Methods**:
- `query()` - Filter and retrieve repository data
- Parameters: `repo_name`, `commit_sha`, `limit`

### ocean.benchmark_runs

**Implementation**: [ocean.py:152-166](../../core/ocean.py#L152-L166)
**Query Class**: [BenchmarkRunQueries](../../../db/benchmark_runs.py)

```python
with Ocean() as ocean:
    # List benchmark runs
    runs = ocean.benchmark_runs.list(
        benchmark_type="shortcut",
        status="running",
        limit=20
    )

    for run in runs:
        print(f"Run ID: {run.benchmark_run_id}")
        print(f"Status: {run.status}")
        print(f"Agent: {run.agent_name}")
```

**Key Methods**:
- `list()` - List benchmark runs
- Parameters: `benchmark_type`, `status`, `agent_name`, `limit`, `offset`

## Processing Interfaces

### ocean.manifests

**Implementation**: [ocean.py:169-186](../../core/ocean.py#L169-L186)
**Interface Class**: [ManifestInterface](../processing/README.md#manifests)

```python
with Ocean() as ocean:
    # Create manifest from executions
    manifest_uri = ocean.manifests.from_executions(
        dataset="training-data",
        benchmark_run_id="abc123",
        min_score=9.5,
        sample=1000,
        seed=42
    )
    print(f"Created: {manifest_uri}")

    # Create manifest from tasks
    manifest_uri = ocean.manifests.from_tasks(
        dataset="task-data",
        split="train",
        filter="user_query LIKE '%excel%'"
    )
```

**Key Methods**:
- `from_executions()` - Create manifest from execution queries
- `from_tasks()` - Create manifest from task queries

**See Also**: [Processing Documentation](../processing/README.md)

### ocean.process

**Implementation**: [ocean.py:189-203](../../core/ocean.py#L189-L203)
**Interface Class**: [ProcessInterface](../processing/README.md#processinterface)

```python
with Ocean() as ocean:
    # Submit processing job
    job = ocean.process.submit(
        manifest="ocean://staging/data/train/manifests/run.jsonl",
        script="processors/my_processor.py",
        packages=["pandas", "numpy"]
    )

    print(f"Job ID: {job['run_id']}")
    print(f"Modal App: {job['modal_app_id']}")

    # List jobs
    jobs = ocean.process.list(limit=10)

    # Retrieve results
    ocean.process.retrieve(
        run_id=job['run_id'],
        dataset="data",
        output_dir="./outputs"
    )
```

**Key Methods**:
- `submit()` - Submit processing job to Modal
- `list()` - List processing jobs
- `retrieve()` - Download processing results

**See Also**: [Processing Documentation](../processing/README.md)

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     Ocean Class                          │
│  ┌────────────────────────────────────────────────────┐ │
│  │               __init__()                            │ │
│  │  • Load configuration                               │ │
│  │  • Select profile                                   │ │
│  │  • Initialize component placeholders                │ │
│  └────────────────────────────────────────────────────┘ │
│                                                          │
│  ┌─────────────────────┐  ┌─────────────────────────┐  │
│  │    Layer 1 (SQL)    │  │   Layer 2 (Domain)      │  │
│  │                     │  │                         │  │
│  │  • ocean.db         │  │  • ocean.executions     │  │
│  │    - execute()      │  │  • ocean.tasks          │  │
│  │    - fetchall()     │  │  • ocean.verifications  │  │
│  │    - connect()      │  │  • ocean.analyses       │  │
│  │                     │  │  • ocean.benchmark_runs │  │
│  │                     │  │  • ocean.repodata       │  │
│  └─────────────────────┘  └─────────────────────────┘  │
│                                                          │
│  ┌─────────────────────────────────────────────────────┤
│  │            Processing Interfaces                     │
│  │  • ocean.manifests  (ManifestInterface)             │
│  │  • ocean.process    (ProcessInterface)              │
│  └─────────────────────────────────────────────────────┘
│                                                          │
│  ┌─────────────────────────────────────────────────────┤
│  │            Internal Components                       │
│  │  • OceanConfig      (Configuration)                 │
│  │  • ProfileConfig    (Profile settings)              │
│  │  • Database         (PostgreSQL connection)         │
│  └─────────────────────────────────────────────────────┘
└─────────────────────────────────────────────────────────┘
```

**Lazy Loading**: Components are only initialized when first accessed, improving performance when only certain features are needed.

**Component Dependencies**:
```
Ocean
 ├─→ OceanConfig (always loaded)
 ├─→ Database (loaded on first db access)
 ├─→ ExecutionQueries (loaded on first executions access)
 ├─→ TaskQueries (loaded on first tasks access)
 ├─→ VerificationQueries (loaded on first verifications access)
 ├─→ ExecutionAnalysisQueries (loaded on first analyses access)
 ├─→ BenchmarkRunQueries (loaded on first benchmark_runs access)
 ├─→ RepoDataQueries (loaded on first repodata access)
 ├─→ ManifestInterface (loaded on first manifests access)
 └─→ ProcessInterface (loaded on first process access)
```

### Basic Query Workflow

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # Query executions
    executions = ocean.executions.query(
        benchmark_run_id="run_20241021",
        min_score=9.0,
        limit=100
    )

    print(f"Found {len(executions)} high-quality executions")

    # Get task details for each execution
    for exec in executions:
        task = ocean.tasks.query(task_id=exec.task_id)
        print(f"Task: {task[0].user_query}")
        print(f"Score: {exec.avg_verification_score:.2f}")
```

### Multi-Profile Workflow

```python
# Production queries
with Ocean(profile="prod") as ocean:
    prod_executions = ocean.executions.query(min_score=9.5)
    print(f"Production high-quality: {len(prod_executions)}")

# Development testing
with Ocean(profile="dev") as ocean:
    dev_tasks = ocean.tasks.query(split="test", limit=10)
    print(f"Dev test tasks: {len(dev_tasks)}")
```

### Complete Pipeline

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # 1. Query high-quality executions
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=9.5,
        agent_name="longcut"
    )

    # 2. Create manifest from results
    manifest_uri = ocean.manifests.from_executions(
        dataset="training-data",
        benchmark_run_id="abc123",
        min_score=9.5,
        agent_name="longcut",
        sample=1000
    )

    # 3. Submit processing job
    job = ocean.process.submit(
        manifest=manifest_uri,
        script="processors/create_training_data.py"
    )

    print(f"Pipeline started: {job['run_id']}")
```

### Database Connection Errors

```python
from fundamental_ocean import Ocean
from psycopg2 import OperationalError

try:
    with Ocean(profile="prod") as ocean:
        results = ocean.db.execute("SELECT * FROM tasks")
except OperationalError as e:
    print(f"Database connection failed: {e}")
    print("Check your profile configuration in ~/.ocean/config.toml")
```

### Profile Configuration Errors

**Implementation**: [ocean.py:62-65](../../core/ocean.py#L62-L65)

```python
from fundamental_ocean import Ocean

try:
    with Ocean(profile="nonexistent") as ocean:
        # ...
except KeyError as e:
    print(f"Profile not found: {e}")

try:
    with Ocean(profile="no-registry") as ocean:
        ocean.db.execute("SELECT 1")
except ValueError as e:
    print(f"Configuration error: {e}")
    # Error: Profile 'no-registry' has no registry configuration
```

### Resource Cleanup Warnings

**Implementation**: [ocean.py:273-282](../../core/ocean.py#L273-L282)

```python
# ❌ BAD: No context manager or explicit close()
ocean = Ocean()
results = ocean.db.execute("SELECT * FROM tasks")
# ResourceWarning: Ocean connection not properly closed

# ✅ GOOD: Use context manager
with Ocean() as ocean:
    results = ocean.db.execute("SELECT * FROM tasks")

# ✅ ACCEPTABLE: Manual cleanup
ocean = Ocean()
try:
    results = ocean.db.execute("SELECT * FROM tasks")
finally:
    ocean.close()
```

### 1. Always Use Context Manager

```python
# ✅ GOOD
with Ocean() as ocean:
    results = ocean.executions.query(min_score=9.0)

# ❌ BAD
ocean = Ocean()
results = ocean.executions.query(min_score=9.0)
# Forgot to call ocean.close()
```

### 2. Choose the Right Layer

```python
with Ocean() as ocean:
    # ✅ GOOD: Use Layer 2 for simple queries
    executions = ocean.executions.query(min_score=9.0)

    # ❌ BAD: Layer 1 for simple queries (unnecessary complexity)
    results = ocean.db.execute("""
        SELECT * FROM executions WHERE avg_verification_score >= 9.0
    """)

    # ✅ GOOD: Use Layer 1 for complex queries
    aggregated = ocean.db.execute("""
        SELECT task_id, AVG(score), COUNT(*)
        FROM executions e
        JOIN verifications v ON e.trace_id = v.trace_id
        GROUP BY task_id
        HAVING AVG(score) >= 9.0
    """)
```

### 3. Profile Management

```python
# ✅ GOOD: Use profiles for different environments
with Ocean(profile="prod") as prod_ocean:
    prod_data = prod_ocean.executions.query(min_score=9.0)

with Ocean(profile="dev") as dev_ocean:
    test_data = dev_ocean.tasks.query(split="test", limit=10)

# ❌ BAD: Hardcoding connection strings
import psycopg2
conn = psycopg2.connect("postgresql://prod-host/db")
```

### 4. Lazy Loading Awareness

```python
with Ocean() as ocean:
    # Only Database is initialized
    results = ocean.db.execute("SELECT 1")

    # Now ExecutionQueries is initialized
    executions = ocean.executions.query(min_score=9.0)

    # Efficient: Only initialize what you need
```

## Related Documentation

- [Configuration Guide](./configuration.md) - Profile setup and management
- [Database Module](../../../db/README.md) - Query interfaces details
- [Processing Module](../processing/README.md) - Manifest and processing operations
- [Core Module Overview](./README.md) - Full core module documentation
