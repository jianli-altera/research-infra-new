# Data Migration System Documentation

Documentation for migrating benchmark execution data from various sources (GCS, LangSmith) into CloudSQL.

## Overview

The data migration system transfers historical benchmark and trace data into a unified CloudSQL schema. This is distinct from [schema migrations](../migration/README.md) which manage database structure changes.

**Purpose**: Consolidate agent execution data from multiple sources into CloudSQL for unified analysis and querying.

**Data Sources**:
- Google Cloud Storage (GCS) - Shortcut benchmarks, Longcut benchmarks
- LangSmith API - User traces and LangGraph execution data
- PostgreSQL - Programmatic verification scores

## Agent Execution Environments

The system handles two agent types:

| Agent | Environment | Execution | Data Source |
|-------|-------------|-----------|-------------|
| **Shortcut** | SpreadJS | Browser-based spreadsheet | GCS `shortcut_bg_task` bucket |
| **Longcut** | Excel | Desktop application | LangSmith + GCS `benchmark_runs` |

## Documentation Structure

### Core Documentation
- **[README.md](./README.md)** (this file) - Overview and navigation
- **[data_models.md](./data_models.md)** - CloudSQL schema and relationships
- **[migration_workflow.md](./migration_workflow.md)** - End-to-end migration process

### Migration Processes
- **[shortcut_migration.md](./shortcut_migration.md)** - SpreadJS benchmark migration
- **[longcut_migration.md](./longcut_migration.md)** - Excel trace and benchmark migration
- **[programmatic_verification.md](./programmatic_verification.md)** - Automated verification scores

### Reference
- **[scripts_reference.md](./scripts_reference.md)** - All migration scripts and utilities
- **[common_patterns.md](./common_patterns.md)** - Conventions and best practices

## Quick Start

### Prerequisites

```bash
# Set database connection
export DATABASE_URL="postgresql://user:password@host:5432/database"

# Set GCS credentials
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account.json"

# Set LangSmith API key (for Longcut migrations)
export LANGSMITH_API_KEY="your-api-key"
```

### Migration Order

Execute migrations in this sequence to maintain referential integrity:

1. **[Longcut: LangSmith Traces](./longcut_migration.md#langsmith-import)** - Import user traces
2. **[Shortcut: GCS Benchmarks](./shortcut_migration.md)** - Import SpreadJS benchmarks
3. **[Longcut: Link Benchmarks](./longcut_migration.md#benchmark-linking)** - Connect GCS benchmarks to traces
4. **[Programmatic Scores](./programmatic_verification.md)** - Add automated verifications

**See**: [Migration Workflow - Execution Order](./migration_workflow.md#execution-order)

## Key Concepts

### Trace Types

**User Trace**: Real user interaction, originally from LangSmith
```json
{
  "trace_type": "user",
  "source": "user",
  "code_execution_environment": "excel"
}
```

**Benchmark Trace**: Automated test execution with verification
```json
{
  "trace_type": "benchmark",
  "source": "benchmark",
  "benchmark_run_id": "run_20241015_123456",
  "task_id": "task_excel_01"
}
```

### Verification Types

**Agent Verification**: AI-powered verification with reasoning
- Uses verifier agent (Claude model)
- Provides score (0-10) and textual reasoning
- Links to verifier's `agent_trace`

**Programmatic Verification**: Rule-based automated verification
- Uses programmatic comparison logic
- Provides score only (no reasoning)
- No verifier agent trace

**See**: [Data Models - Verification Results](./data_models.md#verification-results)

## Data Flow

### Shortcut (SpreadJS) Flow
```
GCS shortcut_bg_task/
└── task/{request-id}/
    ├── Task definition + result
    └── Verification results
        ↓
    [shortcut_gcs_to_cloudsql.py]
        ↓
    CloudSQL (traces + verification_results)
```

### Longcut (Excel) Flow
```
LangSmith API
    ↓
[langsmith_to_cloudsql.py]
    ↓
CloudSQL (traces type='user')
    ↓
GCS benchmark_runs/
    ↓
[longcut_gcs_to_cloudsql.py]
    ↓
CloudSQL (traces type='benchmark')
    ↓
PostgreSQL benchmark_programmatic_scores
    ↓
[programmatic_verification_migration.py]
    ↓
CloudSQL (verification_results type='programmatic')
```

**See**: [Migration Workflow - Data Flow Diagrams](./migration_workflow.md#data-flow)

## Source Code Location

Implementation: [`fundamental_ocean/migration/`](../../migration/)

## Architecture

### Core Tables

**traces**: Central execution records
- Links to `agent_traces` (1:1)
- Links to `verification_results` (1:many)
- Contains benchmark metadata and execution context

**agent_traces**: Agent conversation history
- Message history (user/assistant exchanges)
- LangGraph traces (for Longcut)
- Model and tools configuration

**verification_results**: Task verification outcomes
- Links to `traces` (many:1)
- Optionally links to verifier `agent_traces`
- Score, reason, and output files

**See**: [Data Models - Schema Overview](./data_models.md#schema-overview)

## Common Tasks

### Migrate a Shortcut Benchmark Run

```bash
cd fundamental-ocean/fundamental_ocean/migration

python shortcut_gcs_to_cloudsql.py \
  --bucket shortcut_bg_task \
  --request-id req_20241015_abc123
```

**See**: [Shortcut Migration - Running Migrations](./shortcut_migration.md#running-migrations)

### Import LangSmith Traces

```bash
cd fundamental-ocean/fundamental_ocean/migration

python langsmith_to_cloudsql.py \
  --project-name "longcut-production" \
  --export-dir ./langsmith_export
```

**See**: [Longcut Migration - LangSmith Import](./longcut_migration.md#langsmith-import)

### Link Benchmark to Existing Trace

```bash
cd fundamental-ocean/fundamental_ocean/migration

python longcut_gcs_to_cloudsql.py \
  --benchmark-id benchmark_20241015 \
  --bucket benchmark_runs
```

**See**: [Longcut Migration - Benchmark Linking](./longcut_migration.md#benchmark-linking)

### Migrate Programmatic Scores

```bash
cd fundamental-ocean/fundamental_ocean/migration

python programmatic_verification_migration.py \
  --run-id benchmark_20241015
```

**See**: [Programmatic Verification - Migration Process](./programmatic_verification.md#migration-process)

## Utility Scripts

### Download Benchmark Run

Download a specific benchmark run from GCS for local inspection:

```bash
cd fundamental-ocean/fundamental_ocean/migration

python retrieve_benchmark_run.py \
  --benchmark-id benchmark_20241015 \
  --output-dir ./local/downloads
```

**See**: [Scripts Reference - Utility Scripts](./scripts_reference.md#utility-scripts)

## Best Practices

### Idempotency
All migration scripts support re-running safely:
- Check for existing records before inserting
- Use upsert operations where appropriate
- Skip already-migrated data

### Verification
Always verify migrations:
```bash
# Count migrated traces
psql $DATABASE_URL -c "SELECT trace_type, COUNT(*) FROM executions GROUP BY trace_type;"

# Check verification linkage
psql $DATABASE_URL -c "
  SELECT t.trace_type, COUNT(DISTINCT vr.verification_id)
  FROM executions t
  LEFT JOIN verification_results vr ON t.id = vr.trace_id
  GROUP BY t.trace_type;
"
```

### Error Handling
- All scripts log to stderr for errors
- Use `--dry-run` flags where available
- Check script exit codes (0 = success)

**See**: [Common Patterns - Best Practices](./common_patterns.md#best-practices)

## Troubleshooting

### Missing LangSmith Trace

**Symptom**: Cannot link benchmark to existing trace

```bash
# Check if trace exists with correct client_id
psql $DATABASE_URL -c "
  SELECT id, agent_trace_id
  FROM executions t
  JOIN agent_traces at ON t.agent_trace_id = at.id
  WHERE at.langgraph_trace->>'metadata'->>'client_id' = 'your_run_id';
"
```

**Solution**: Ensure LangSmith import completed before linking benchmarks

### Duplicate Verification IDs

**Symptom**: Primary key violation on `verification_results`

**Solution**: Check for existing verification and update instead of insert

**See**: [Migration Workflow - Troubleshooting](./migration_workflow.md#troubleshooting)

## Related Documentation

- [Schema Migrations](../migration/README.md) - Database structure management with Alembic
- [Database Schema](../migration/database-schema.md) - Complete table definitions
- [Database Query Interface](../db/README.md) - Querying migrated data
- [Ocean SDK Core](../core/README.md) - Using migrated data via Ocean SDK

## Next Steps

1. **Understand the data model**: Read [data_models.md](./data_models.md)
2. **Review migration workflow**: Read [migration_workflow.md](./migration_workflow.md)
3. **Choose your migration**:
   - Shortcut: [shortcut_migration.md](./shortcut_migration.md)
   - Longcut: [longcut_migration.md](./longcut_migration.md)
4. **Run migrations**: Follow the execution order above

## Implementation Details

Source location: [`fundamental_ocean/migration/`](../../migration/)

Key modules:
- `langsmith_to_cloudsql.py` - LangSmith extraction
- `shortcut_gcs_to_cloudsql.py` - Shortcut benchmark import
- `longcut_gcs_to_cloudsql.py` - Benchmark linking
- `programmatic_verification_migration.py` - Programmatic scores
- `utils/` - Shared utilities and helpers
