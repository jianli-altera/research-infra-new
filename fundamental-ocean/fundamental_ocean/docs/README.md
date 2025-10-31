# Fundamental Ocean SDK Documentation

📍 **[Root](../../../README.md)** > **[Ocean](../../README.md)** > Docs

> **📖 Scope**: This document covers **Ocean SDK architecture and API reference** (database queries, storage, processing).
>
> For other architecture documentation:
> - **Training infrastructure**: See [Architecture Diagram](../../../ARCHITECTURE_DIAGRAM.md)
> - **Overall system integration**: See [AGENT_GUIDE.md](../../../AGENT_GUIDE.md)
> - **Benchmarking system**: See [Benchmarking Docs](../../../benchmarking/docs/README.md)

Comprehensive documentation for the Fundamental Ocean SDK - a Python toolkit for querying ML benchmark data, managing datasets, and processing AI agent execution traces.

## Overview

The Fundamental Ocean SDK provides a unified interface for working with AI agent benchmark data stored in PostgreSQL and Google Cloud Storage. It enables data scientists and ML engineers to query execution traces, create training datasets, run distributed processing jobs, and analyze benchmark results.

**Key Capabilities**:
- 🗄️ **Database Operations** - Query benchmark executions, tasks, and verification results
- 📁 **Storage Management** - Work with Ocean URIs across GCS, S3, and local storage
- ⚙️ **Data Processing** - Transform traces into training data on Modal cloud
- 🔬 **Analysis** - AI-powered benchmark analysis with Kraken Agent
- 🔄 **Data Migration** - Import data from GCS and LangSmith into CloudSQL
- ✅ **Validation** - Automated data quality checks and cleanup

## Documentation Structure

### Getting Started Guides
- **[Installation Guide](installation.md)** - Installation instructions for Google Cloud and source
- **[API Reference](api-reference.md)** - SDK API specification with examples
- **[Deployment Guide](deployment.md)** - Publishing to PyPI and GitHub

### Core Modules

#### [Core](./core/README.md) - Foundation & SDK Interface
The foundational components providing the main Ocean SDK interface, configuration management, and filesystem operations.

**Quick Start**:
```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    executions = ocean.executions.query(min_score=9.0, limit=100)
    tasks = ocean.tasks.query(split="train")
```

**Documentation**:
- [Ocean Class API](./core/ocean-class.md) - Main SDK interface and query methods
- [Configuration](./core/configuration.md) - Profile setup and configuration
- [Filesystem Operations](./core/filesystem.md) - File operations across storage backends
- [URI Resolution](./core/uri-resolution.md) - Ocean URI system and utilities
- [Dataset Management](./core/dataset-management.md) - Dataset and manifest operations

---

#### [Database](./db/README.md) - Query Interfaces
Database access layer providing query interfaces for benchmark execution data with a two-layer architecture.

**Quick Start**:
```python
with Ocean() as ocean:
    # Domain queries (recommended)
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        agent_name="longcut",
        min_score=9.5
    )

    # Raw SQL (for complex queries)
    results = ocean.db.execute(
        "SELECT * FROM executions WHERE task_id = %s",
        params=("Task_35",)
    )
```

**Documentation**:
- [Architecture](./db/architecture.md) - Two-layer design pattern
- [Executions API](./db/executions.md) - Primary execution query interface
- [Tasks & Benchmarks](./db/tasks-and-benchmarks.md) - Task and benchmark run queries
- [Verifications & Analyses](./db/verifications-and-analyses.md) - Verification results and analysis queries
- [Database Schema](./db/database-schema.md) - Complete table reference
- [Helpers](./db/helpers.md) - Query building and model conversion
- [Query Aliases](./db/query-aliases.md) - SQL template system
- [Advanced Usage](./db/advanced-usage.md) - Performance tips and patterns

---

#### [CLI](./cli/README.md) - Command Line Interface
Rich command-line interface for interacting with the Ocean SDK.

**Command Groups**:
```bash
ocean db executions --min-score 9.0 --limit 10
ocean select executions --dataset training --min-score 9.5
ocean list datasets
ocean process submit --manifest ocean://... --script processor.py
ocean migrate longcut --hours 24
ocean analyze summary benchmark_abc123
ocean benchmark status benchmark_abc123
```

**Documentation**:
- [Database Commands](./cli/commands-db.md) - Query and display data
- [Select Commands](./cli/commands-select.md) - Create manifests from queries
- [List Commands](./cli/commands-list.md) - List datasets and manifests
- [Process Commands](./cli/commands-process.md) - Submit and manage processing jobs
- [Migrate Commands](./cli/commands-migrate.md) - Run data migrations
- [Analyze Commands](./cli/commands-analyze.md) - Kraken analysis workflows
- [Benchmark Commands](./cli/commands-benchmark.md) - Monitor benchmark runs

---

#### [Processing](./processing/README.md) - Data Processing
Distributed data processing system for transforming AI agent execution traces into training data on Modal cloud.

**Quick Start**:
```python
with Ocean() as ocean:
    # Create manifest
    manifest_uri = ocean.manifests.from_executions(
        dataset="training-data",
        min_score=9.5,
        sample=1000
    )

    # Submit processing job
    job = ocean.process.submit(
        manifest=manifest_uri,
        script="processors/my_processor.py"
    )
```

**Documentation**:
- [Architecture](./processing/architecture.md) - Component design and data flow
- [Training Data Generation](./processing/training-data-generation.md) - Trace transformation pipeline
- [API Reference](./processing/api-reference.md) - Complete API documentation

---

#### [Analyze](./analyze/README.md) - Kraken Agent
AI-powered multi-agent system for benchmark analysis and automated report generation.

**Quick Start**:
```bash
ocean analyze summary benchmark_abc123
ocean analyze benchmark-task benchmark_abc123 Task_35
```

**Documentation**:
- [Architecture](./analyze/architecture.md) - System design and workflows
- [Agent Tools](./analyze/agent-tools.md) - Core tools available to agents
- [Research Workflow](./analyze/research-workflow.md) - Data collection phase
- [Report Generation](./analyze/report-generation.md) - Report generation phase
- [Modal Deployment](./analyze/modal-deployment.md) - Cloud setup and configuration
- [API Reference](./analyze/api-reference.md) - Complete API documentation

---

### Data Management

#### [Migration](./migration/README.md) - Database Schema Migrations
Version-controlled PostgreSQL schema management using Alembic.

**Quick Start**:
```bash
alembic current
alembic upgrade head
alembic downgrade -1
```

**Documentation**:
- [Database Schema](./migration/database-schema.md) - Complete schema reference
- [Migration History](./migration/migration-history.md) - All migrations chronologically
- [Migration Guide](./migration/migration-guide.md) - Creating new migrations
- [Programmatic Usage](./migration/programmatic-usage.md) - Python API reference

---

#### [Data Migration](./data_migration/README.md) - Data Import
System for migrating benchmark execution data from various sources (GCS, LangSmith) into CloudSQL.

**Documentation**:
- [Data Models](./data_migration/data_models.md) - CloudSQL schema and relationships
- [Migration Workflow](./data_migration/migration_workflow.md) - End-to-end process
- [Shortcut Migration](./data_migration/shortcut_migration.md) - SpreadJS benchmarks
- [Longcut Migration](./data_migration/longcut_migration.md) - Excel traces and benchmarks
- [Programmatic Verification](./data_migration/programmatic_verification.md) - Automated scores
- [Common Patterns](./data_migration/common_patterns.md) - Best practices

---

#### [Validation](./validation/README.md) - Data Quality
Automated validation and cleanup system for maintaining database integrity.

**Quick Start**:
```bash
uv run python fundamental_ocean/validation/excel_trace_validators.py
uv run python fundamental_ocean/validation/langgraph_validators.py
modal deploy fundamental_ocean/validation/modal_app.py
```

**Documentation**:
- [Architecture](./validation/architecture.md) - Component design and validation logic

---

### Utilities

#### [Utils](./utils/README.md) - Shared Utilities
Utility modules providing shared infrastructure and helper functions.

---

#### [Tests](./tests/test_suite_overview.md) - Test Suite
Comprehensive integration testing for the Ocean SDK using pytest.

**Quick Start**:
```bash
pytest fundamental_ocean/tests/
pytest fundamental_ocean/tests/ --cov=fundamental_ocean
```

---

## Getting Started

### Installation

```bash
pip install fundamental-ocean
```

See [Installation Guide](./installation.md) for detailed instructions.

### Configuration

Create configuration file at `~/.ocean/config.toml`:

```toml
default_profile = "prod"

[profile.prod]
[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"

[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/postgres"
```

**Details**: [Configuration Guide](./core/configuration.md)

### Quick Start Examples

#### Query Benchmark Data
```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    executions = ocean.executions.query(
        benchmark_run_id="benchmark_20250101_120000",
        min_score=9.5,
        agent_name="longcut"
    )

    for exec in executions:
        print(f"{exec.task_id}: {exec.avg_verification_score}")
```

#### Create Training Dataset
```python
with Ocean() as ocean:
    manifest_uri = ocean.manifests.from_executions(
        dataset="training-data",
        min_score=9.5,
        sample=5000,
        seed=42
    )

    job = ocean.process.submit(
        manifest=manifest_uri,
        script="processing/scripts/orchestrator_processor/process_graph_io_data_v2.py"
    )
```

## Ocean URI System

Ocean uses logical URIs that resolve to physical storage paths based on your configuration profile.

**Format**: `ocean://{area}/{dataset}/{split}/{type}/{identifier}`

**Example**:
```
ocean://staging/training/train/manifests/2024-10-21.jsonl
  → gs://fundamental-ocean/staging/training/train/manifests/2024-10-21.jsonl
```

**Details**: [URI Resolution Guide](./core/uri-resolution.md)

## Best Practices

### Configuration
- Use profiles for different environments (dev, staging, prod)
- Store credentials securely, never commit to version control
- Use Ocean URIs for all file paths

### Querying
- Start with Layer 2 domain queries for common operations
- Use `include_fields` parameter for large datasets
- Use parameterized queries to prevent SQL injection

### Data Processing
- Create manifests for reproducible data selection
- Use `sample` and `seed` parameters for consistent sampling
- Test processors locally before submitting large jobs

### Validation
- Run validators before creating training datasets
- Monitor validator logs for data quality issues

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md) for development guidelines.

## Related Resources

- **GitHub Repository**: [fundamental-ai/fundamental-ocean](https://github.com/fundamental-ai/fundamental-ocean)
- **PyPI Package**: [fundamental-ocean](https://pypi.org/project/fundamental-ocean/)
- **Modal Docs**: [modal.com/docs](https://modal.com/docs)

---

**Last Updated**: 2025-10-22
**Documentation Version**: Aligned with Ocean SDK v1.0
