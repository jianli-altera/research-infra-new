# Database Migrations

Database schema management for fundamental-ocean using **Alembic**.

## Overview

Version-controlled PostgreSQL schema management through migration scripts. All migrations are in [alembic/versions/](../../alembic/versions/).

**Key Features**:
- Version-controlled schema changes
- Forward migrations and rollback capabilities
- Idempotent operations
- Programmatic API for integration
- PostgreSQL-specific features (JSONB, arrays, UUID)

## Documentation Structure

- **[README.md](./README.md)** - Quick start and overview (this file)
- **[database-schema.md](./database-schema.md)** - Complete schema reference
- **[migration-history.md](./migration-history.md)** - All migrations chronologically
- **[migration-guide.md](./migration-guide.md)** - Creating new migrations
- **[programmatic-usage.md](./programmatic-usage.md)** - Python API reference

## Quick Start

### Common Commands

```bash
cd fundamental-ocean/fundamental_ocean

# Check current version
alembic current

# View history
alembic history --verbose

# Apply all pending migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

### First-Time Setup

```bash
cd fundamental-ocean/fundamental_ocean
alembic upgrade head  # Initialize database
alembic current       # Verify (should show: 005)
```

### Programmatic Usage

```python
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated

# Ensure database is ready
if not ensure_schema_migrated():
    raise RuntimeError("Migration failed")

# Now use Ocean SDK
from fundamental_ocean import Ocean
with Ocean() as ocean:
    executions = ocean.executions.query(min_score=9.0)
```

**Details**: [Programmatic Usage](./programmatic-usage.md)

## Database Schema

Six main tables tracking benchmarks, executions, and verifications:

1. **benchmark_test_cases** - Task definitions
2. **agent_traces** - Agent execution traces
3. **executions** - Execution records (links to agent_traces)
4. **verification_results** - Verification outcomes
5. **repodata** - Repository metadata for reproducibility
6. **ocean_benchmark_runs** - Benchmark run orchestration

**Complete Schema**: [Database Schema Documentation](./database-schema.md)

## Migration History

```
001: Initial schema (5 tables + indexes)
 ↓
002: Remove unique constraint on traces
 ↓
003: Update spreadsheetbench metadata
 ↓
004: Add ocean_benchmark_runs table
 ↓
005: Convert file fields to arrays (current)
```

**Details**: [Migration History](./migration-history.md)

## Creating a Migration

```bash
cd fundamental-ocean/fundamental_ocean

# 1. Generate migration file
alembic revision -m "add email column to repodata"

# 2. Edit the generated file
# Implement upgrade() and downgrade()

# 3. Test locally
alembic upgrade head    # Apply
alembic downgrade -1    # Test rollback
alembic upgrade head    # Re-apply

# 4. Commit
git add alembic/versions/006_*.py
git commit -m "Add email column to repodata"
```

**Details**: [Migration Guide](./migration-guide.md)

## Best Practices

### 1. Always Implement Both upgrade() and downgrade()

```python
def upgrade() -> None:
    op.execute("ALTER TABLE executions ADD COLUMN IF NOT EXISTS email TEXT")

def downgrade() -> None:
    op.execute("ALTER TABLE executions DROP COLUMN IF EXISTS email")
```

### 2. Use Idempotent Operations

```python
# Good (can run multiple times)
ALTER TABLE executions ADD COLUMN IF NOT EXISTS email TEXT
CREATE INDEX IF NOT EXISTS idx_email ON executions(email)

# Bad (fails if run twice)
ALTER TABLE executions ADD COLUMN email TEXT
```

### 3. Test Both Directions

```bash
alembic upgrade head    # Test upgrade
alembic downgrade -1    # Test rollback
alembic upgrade head    # Test re-upgrade
```

### 4. Never Modify Applied Migrations

Create a new migration instead of editing existing ones.

## Configuration

### Environment Variables

```bash
# Required: DATABASE_URL for PostgreSQL connection
export DATABASE_URL="postgresql://user:password@host:5432/database"
```

### Configuration Files

- **[alembic.ini](../../alembic.ini)** - Main Alembic configuration
- **[alembic/env.py](../../alembic/env.py)** - Environment setup, loads DATABASE_URL
- **[alembic/script.py.mako](../../alembic/script.py.mako)** - Migration file template

**Details**: [Programmatic Usage - Configuration](./programmatic-usage.md#configuration)

## Production Deployment

```bash
# 1. Backup
pg_dump $DATABASE_URL > backup_$(date +%Y%m%d_%H%M%S).sql

# 2. Check status
cd fundamental-ocean/fundamental_ocean
alembic current

# 3. Apply migrations
alembic upgrade head

# 4. Verify
alembic current

# 5. If issues, rollback
alembic downgrade -1
```

**Details**: [Migration Guide - Production Deployment](./migration-guide.md#production-deployment)

## Troubleshooting

### Migration Out of Sync

```bash
# Check Alembic version
alembic current

# Check database directly
psql $DATABASE_URL -c "SELECT * FROM alembic_version;"

# Manually sync if needed (use with caution!)
alembic stamp <revision>
```

### Connection Issues

```bash
# Verify DATABASE_URL
echo $DATABASE_URL

# Test connection
psql $DATABASE_URL -c "SELECT 1;"
```

### Migration Failed Partway

```bash
# Rollback
alembic downgrade -1

# Fix migration file
vim alembic/versions/XXX_*.py

# Re-apply
alembic upgrade head
```

## Related Documentation

- [Core Module](../core/README.md) - Ocean SDK and configuration
- [Database Query Interfaces](../db/README.md) - Query the migrated schema
- [Data Migration](../data_migration/README.md) - Import data from GCS and LangSmith
- [Main Ocean SDK](../../../README.md) - Full SDK documentation
