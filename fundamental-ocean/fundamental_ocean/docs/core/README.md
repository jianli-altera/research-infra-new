# Core Module

The foundational components of the Fundamental Ocean SDK for data lake operations.

## Overview

The Core module provides the main interfaces, configuration management, and filesystem abstractions for interacting with the Ocean data lake. It serves as the entry point for all SDK operations.

**Core Purpose**: Unified interface for querying databases, managing configurations, and accessing cloud storage across multiple environments.

**Key Features**:
- 🎯 Unified Ocean SDK interface
- ⚙️ Multi-profile configuration management
- 📁 Storage backend abstraction (GCS, S3, local)
- 🔗 Ocean URI resolution system
- 📊 Dataset and manifest management
- 🗄️ Two-layer query interface (raw SQL + domain queries)

## Documentation Structure

- **[README.md](./README.md)** (this file) - Quick start and overview
- **[ocean-class.md](./ocean-class.md)** - Main Ocean class and query interfaces
- **[configuration.md](./configuration.md)** - Configuration system and profiles
- **[filesystem.md](./filesystem.md)** - Filesystem operations and URI resolution
- **[uri-resolution.md](./uri-resolution.md)** - Standalone URI utilities
- **[dataset-management.md](./dataset-management.md)** - Dataset and manifest management

## Quick Start

### 1. Initialize Ocean SDK

**Implementation**: [ocean.py:27-49](../../core/ocean.py#L27-L49)

```python
from fundamental_ocean import Ocean

# Use default configuration
with Ocean() as ocean:
    # Your operations here
    executions = ocean.executions.query(min_score=9.0)

# Or specify a profile
with Ocean(profile="dev") as ocean:
    tasks = ocean.tasks.query(split="train")

# Or provide custom config path
from pathlib import Path
with Ocean(config_path=Path("./my-config.toml")) as ocean:
    results = ocean.db.execute("SELECT * FROM executions LIMIT 10")
```

### 2. Query Data (Two-Layer Interface)

**Layer 1 - Raw SQL**: [ocean.py:52-68](../../core/ocean.py#L52-L68)
**Layer 2 - Domain Queries**: [ocean.py:71-166](../../core/ocean.py#L71-L166)

```python
with Ocean() as ocean:
    # Layer 1: Raw SQL queries
    results = ocean.db.execute("""
        SELECT task_id, avg_verification_score
        FROM executions
        WHERE benchmark_run_id = %s
    """, ["abc123"])

    # Layer 2: Domain-specific queries
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=8.0,
        limit=100
    )

    tasks = ocean.tasks.query(
        split="train",
        filter="user_query LIKE '%pivot%'"
    )

    verifications = ocean.verifications.query(
        trace_id="trace_12345"
    )
```

### 3. Access Filesystem

**Implementation**: [filesystem.py:16-251](../../core/filesystem.py#L16-L251)

```python
from fundamental_ocean.core.filesystem import OceanFilesystem

fs = OceanFilesystem()

# Check if file exists
if fs.exists("ocean://staging/my-data/train/manifest.jsonl"):
    # Read file
    content = fs.read_text("ocean://staging/my-data/train/manifest.jsonl")

# Write file
fs.write_text(
    "ocean://staging/my-data/train/output.json",
    '{"result": "success"}'
)

# List directory
files = fs.ls("ocean://staging/my-data/train/", detail=True)

# Copy file
fs.copy(
    "ocean://staging/source/data.json",
    "ocean://staging/dest/data.json"
)
```

### 4. Manage Configuration

**Implementation**: [config.py:80-181](../../core/config.py#L80-L181)

```python
from fundamental_ocean.core.config import OceanConfig
from pathlib import Path

# Load configuration
config = OceanConfig.load()  # Uses ~/.ocean/config.toml

# Get profile
profile = config.get_profile("prod")
print(f"Storage: {profile.store.scheme}://{profile.store.bucket}")
print(f"Database: {profile.registry.dsn}")

# Resolve URIs
physical_uri = config.resolve_uri(
    "ocean://staging/my-data/train/manifest.jsonl",
    profile_name="prod"
)
# Result: gs://fundamental-ocean/staging/my-data/train/manifest.jsonl
```

## Why Core?

**Problem**: Complex data lake operations require coordinating multiple systems - databases, cloud storage, configuration management, and URI resolution.

**Solution**: The Core module provides a unified interface that:
1. **Abstracts storage backends** - Work with `ocean://` URIs regardless of underlying storage (GCS, S3, local)
2. **Manages configurations** - Support multiple environments (prod, dev, staging) with profile-based configs
3. **Simplifies queries** - Two-layer interface for both raw SQL and domain-specific operations
4. **Standardizes access** - Consistent API across all data lake operations

**Details**: See [Why Use the Ocean SDK](./ocean-class.md#why-use-the-ocean-sdk)

## Core Components

### 1. Ocean Class

**Purpose**: Main SDK entry point and coordinator
**File**: [ocean.py](../../core/ocean.py)
**Docs**: [Ocean Class Documentation](./ocean-class.md)

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # Database interface (Layer 1)
    ocean.db.execute("SELECT * FROM tasks")

    # Domain interfaces (Layer 2)
    ocean.executions.query(min_score=9.0)
    ocean.tasks.query(split="train")
    ocean.verifications.query(trace_id="abc")
    ocean.analyses.query(task_id="Task_35")
    ocean.benchmark_runs.list(status="running")
    ocean.repodata.query(repo_name="fundamental-ocean")

    # Processing interfaces
    ocean.manifests.from_executions(dataset="data")
    ocean.process.submit(manifest="ocean://...", script="processor.py")
```

**Key Features**:
- Lazy loading of components for performance
- Context manager for proper cleanup
- Multi-layer query architecture
- Integration with processing and manifest systems

**Details**: [Ocean Class API](./ocean-class.md#ocean-class-api)

### 2. Configuration System

**Purpose**: Multi-environment configuration management
**File**: [config.py](../../core/config.py)
**Docs**: [Configuration Documentation](./configuration.md)

**Components**:
- `OceanConfig` - Main configuration manager
- `ProfileConfig` - Environment-specific settings
- `StoreConfig` - Storage backend configuration
- `RegistryConfig` - Database connection settings
- `HuggingFaceConfig` - HuggingFace integration

```python
# ~/.ocean/config.toml
default_profile = "prod"

[profile.prod]
[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"
root = "/"

[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/db"

[profile.dev]
[profile.dev.store]
scheme = "file"
root = "/tmp/ocean-data"
```

**Details**: [Configuration Guide](./configuration.md)

### 3. Filesystem Operations

**Purpose**: Unified file operations across storage backends
**File**: [filesystem.py](../../core/filesystem.py)
**Docs**: [Filesystem Documentation](./filesystem.md)

```python
from fundamental_ocean.core.filesystem import OceanFilesystem

fs = OceanFilesystem()

# Basic operations
fs.exists("ocean://staging/data/file.json")
fs.read_text("ocean://staging/data/file.json")
fs.write_text("ocean://staging/data/output.json", content)
fs.ls("ocean://staging/data/", detail=True)
fs.copy("ocean://source/file.json", "ocean://dest/file.json")
fs.makedirs("ocean://staging/new-dataset/train/")

# URI construction
uri = fs.construct_uri(
    template="manifests",
    dataset="my-data",
    split="train",
    format="jsonl"
)
```

**Storage Backends**:
- Google Cloud Storage (GCS) - `gs://`
- Amazon S3 - `s3://`
- Local filesystem - `file://`

**Details**: [Filesystem Operations](./filesystem.md)

### 4. URI Resolution

**Purpose**: Standalone utilities for resolving Ocean URIs
**File**: [uri_resolver.py](../../core/uri_resolver.py)
**Docs**: [URI Resolution Documentation](./uri-resolution.md)

```python
from fundamental_ocean.core.uri_resolver import (
    resolve_ocean_uri,
    resolve_ocean_uri_from_config,
    parse_ocean_uri
)

# Direct resolution
physical = resolve_ocean_uri(
    "ocean://staging/data/train/manifest.jsonl",
    store_scheme="gcs",
    store_bucket="my-bucket"
)
# Result: gs://my-bucket/staging/data/train/manifest.jsonl

# Resolution from config dict (useful for Modal)
config = {"scheme": "gcs", "bucket": "my-bucket", "root": "/"}
physical = resolve_ocean_uri_from_config("ocean://staging/data.json", config)

# Parse URI components
parts = parse_ocean_uri("ocean://staging/mydata/train/manifests/run.jsonl")
# {'area': 'staging', 'dataset': 'mydata', 'split': 'train', ...}
```

**Details**: [URI Resolution Guide](./uri-resolution.md)

### 5. Dataset Management

**Purpose**: List and inspect datasets and manifests
**File**: [dataset_manager.py](../../core/dataset_manager.py)
**Docs**: [Dataset Management Documentation](./dataset-management.md)

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

# List all datasets
datasets = dm.list_datasets()
for ds in datasets:
    print(f"{ds.name}: {ds.splits}, {ds.total_entries} entries")

# List manifests
manifests = dm.list_manifests(dataset="my-data", split="train")
for m in manifests:
    print(f"{m.uri}: {m.entry_count} entries, {m.total_size_mb:.2f} MB")

# Get manifest details
details = dm.get_manifest_details("ocean://staging/my-data/train/manifests/run.jsonl")
print(f"Breakdown by task: {details['breakdown']['by_task']}")
```

**Details**: [Dataset Management API](./dataset-management.md)

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        Ocean SDK                             │
│  ┌────────────────────────────────────────────────────────┐ │
│  │                    Ocean Class                          │ │
│  │  • Context management                                   │ │
│  │  • Component coordination                               │ │
│  │  • Lazy loading                                         │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐
│  Configuration  │  │   Filesystem    │  │  Dataset Mgmt   │
│                 │  │                 │  │                 │
│ • Profiles      │  │ • Ocean URIs    │  │ • List datasets │
│ • Store config  │  │ • File ops      │  │ • Inspect data  │
│ • Registry DSN  │  │ • GCS/S3/local  │  │ • Manifests     │
└─────────────────┘  └─────────────────┘  └─────────────────┘
         │                    │
         └────────┬───────────┘
                  ▼
         ┌─────────────────┐
         │  URI Resolver   │
         │                 │
         │ • Resolve URIs  │
         │ • Parse paths   │
         │ • Serverless    │
         └─────────────────┘
```

**Two-Layer Query Interface**:
```
Ocean.db (Layer 1 - Raw SQL)
  ↓
Database → PostgreSQL registry
  ↑
Ocean.executions/tasks/etc (Layer 2 - Domain queries)
```

**See Also**: [Ocean Class Architecture](./ocean-class.md#architecture)

## Ocean URI System

Ocean uses logical URIs (`ocean://`) that resolve to physical storage paths. This allows environment-agnostic code that works across dev, staging, and production.

**Quick Reference**:
- **Format**: `ocean://{area}/{dataset}/{split}/{type}/{identifier}`
- **Resolution**: `ocean://staging/...` → `gs://bucket/staging/...` (configured via profile)

**Examples**:
```
ocean://staging/training/train/manifests/2024-10-21.jsonl
ocean://curated/v1/high-quality/train/parquet/
```

**Complete Documentation**: [URI Resolution Guide](./uri-resolution.md) - Full API, examples, and best practices

## Common Workflows

### Querying Executions

**See Also**: [Ocean Class Examples](./ocean-class.md#examples)

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # High-score executions
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=9.5,
        limit=100
    )

    # Filter by agent
    longcut_execs = ocean.executions.query(
        agent_name="longcut",
        min_score=8.0
    )

    # With specific environment
    spreadjs_execs = ocean.executions.query(
        code_execution_environment="spreadjs",
        min_score=9.0
    )
```

### Working with Multiple Profiles

**See Also**: [Configuration Examples](./configuration.md#examples)

```python
# Production data
with Ocean(profile="prod") as ocean:
    prod_data = ocean.executions.query(min_score=9.0)

# Development testing
with Ocean(profile="dev") as ocean:
    test_data = ocean.tasks.query(split="test", limit=10)

# Custom configuration
from pathlib import Path
with Ocean(config_path=Path("./custom-config.toml")) as ocean:
    custom_data = ocean.db.execute("SELECT * FROM tasks")
```

### File Operations Across Storage

**See Also**: [Filesystem Examples](./filesystem.md#examples)

```python
from fundamental_ocean.core.filesystem import OceanFilesystem

fs = OceanFilesystem()

# Check and read
if fs.exists("ocean://staging/data/train/manifest.jsonl"):
    content = fs.read_text("ocean://staging/data/train/manifest.jsonl")

    # Process and write output
    result = process(content)
    fs.write_text("ocean://staging/data/train/results.json", result)

# Copy between locations
fs.copy(
    "ocean://staging/source/data.parquet",
    "ocean://staging/archive/data-2024-10-21.parquet"
)

# List and inspect
files = fs.ls("ocean://staging/data/train/", detail=True)
for file_info in files:
    print(f"{file_info['name']}: {file_info['size']} bytes")
```

## Configuration File

**Location**: `~/.ocean/config.toml`

**Example**:
```toml
default_profile = "prod"

[profile.prod]
[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"
root = "/"

[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/postgres"

[profile.dev]
[profile.dev.store]
scheme = "file"
root = "/tmp/ocean-data"

[profile.dev.registry]
dsn = "postgresql://localhost:5432/ocean_dev"

[hf]
org = "fundamental-ai"
token = "hf_..."
```

**Details**: [Configuration Guide](./configuration.md)

## File Structure

```
core/
├── __init__.py                 # Package initialization
├── ocean.py                    # Main Ocean class
├── config.py                   # Configuration management
├── filesystem.py               # Filesystem operations
├── uri_resolver.py             # URI resolution utilities
└── dataset_manager.py          # Dataset management
```

## Next Steps

- 📖 **Ocean Class**: Read [ocean-class.md](./ocean-class.md) for detailed Ocean SDK API
- ⚙️ **Configuration**: Read [configuration.md](./configuration.md) for profile setup
- 📁 **Filesystem**: Read [filesystem.md](./filesystem.md) for file operations
- 🔗 **URI Resolution**: Read [uri-resolution.md](./uri-resolution.md) for URI utilities
- 📊 **Dataset Management**: Read [dataset-management.md](./dataset-management.md) for dataset operations

## Related Documentation

- [Database Module](../db/README.md) - Query interfaces and database operations
- [Processing Module](../processing/README.md) - Data processing and transformation
- [Database Schema Migrations](../migration/README.md) - Database schema management with Alembic
- [Data Migration](../data_migration/README.md) - Data import from GCS and LangSmith
- [Main Ocean SDK](../../../README.md) - Full SDK documentation
