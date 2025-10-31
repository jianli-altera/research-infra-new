### Add Column

```python
def upgrade() -> None:
    op.execute("""
        ALTER TABLE executions
        ADD COLUMN IF NOT EXISTS priority INTEGER DEFAULT 0
    """)

def downgrade() -> None:
    op.execute("ALTER TABLE executions DROP COLUMN IF EXISTS priority")
```

### Create Table

```python
def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS metrics (
            id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
            metric_name TEXT NOT NULL,
            metric_value FLOAT NOT NULL,
            recorded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_metrics_name
        ON metrics(metric_name)
    """)

def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_metrics_name")
    op.execute("DROP TABLE IF EXISTS metrics")
```

### Add Index

```python
def upgrade() -> None:
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_executions_duration
        ON executions(duration_ms)
    """)

def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_executions_duration")
```

### Add Foreign Key

```python
def upgrade() -> None:
    op.execute("""
        ALTER TABLE metrics
        ADD CONSTRAINT fk_metrics_trace_id
        FOREIGN KEY (trace_id) REFERENCES executions(id)
        ON DELETE CASCADE
    """)

def downgrade() -> None:
    op.execute("""
        ALTER TABLE metrics
        DROP CONSTRAINT IF EXISTS fk_metrics_trace_id
    """)
```

### Data Migration

### Load External Data

## Command Reference

```bash
cd fundamental-ocean/fundamental_ocean

# Check current version
alembic current

# View history
alembic history --verbose

# Create new migration
alembic revision -m "description"

# Apply all pending
alembic upgrade head

# Apply specific version
alembic upgrade 003

# Rollback one
alembic downgrade -1

# Rollback to specific
alembic downgrade 002

# Show SQL without applying
alembic upgrade head --sql

# Manual version sync (careful!)
alembic stamp 005
```

## Testing Migrations

### Local Testing Workflow

```bash
# Create test database
createdb fundamental_ocean_test
export DATABASE_URL="postgresql://localhost/fundamental_ocean_test"

# Test migration
cd fundamental-ocean/fundamental_ocean
alembic upgrade head          # Apply
psql $DATABASE_URL -c "\d traces"  # Verify schema
alembic downgrade -1          # Test rollback
alembic upgrade head          # Test re-upgrade

# Cleanup
dropdb fundamental_ocean_test
```

### Testing Checklist

- [ ] Migration applies successfully
- [ ] Migration is idempotent
- [ ] Rollback works
- [ ] Re-upgrade works after rollback
- [ ] Schema matches expectations
- [ ] Data preserved/transformed correctly
- [ ] No syntax errors

## Production Deployment

### Pre-Deployment Checklist

- [ ] Tested locally and in staging
- [ ] Backup plan ready
- [ ] Team notified
- [ ] Rollback procedure documented

### Deployment Steps

```bash
# 1. Backup
pg_dump $DATABASE_URL > backup_$(date +%Y%m%d_%H%M%S).sql

# 2. Check status
cd fundamental-ocean/fundamental_ocean
alembic current
alembic history --verbose | grep -A 5 "current"

# 3. Apply migrations
alembic upgrade head

# 4. Verify
alembic current  # Should show latest version
psql $DATABASE_URL -c "\d executions"  # Verify schema

# 5. If issues, rollback
alembic downgrade -1
```

### Rollback Procedure

```bash
# Option 1: Single-step rollback
alembic downgrade -1

# Option 2: Rollback to specific version
alembic downgrade 003

# Option 3: Database restore (if data corruption)
dropdb fundamental_ocean
createdb fundamental_ocean
psql fundamental_ocean < backup_20241021_120000.sql
alembic stamp 005  # Sync Alembic version
```

## Related Documentation

- [Migration History](./migration-history.md) - All migration details
- [Database Schema](./database-schema.md) - Current schema
- [Programmatic Usage](./programmatic-usage.md) - Python API
- [Migration Overview](./README.md) - Main documentation
