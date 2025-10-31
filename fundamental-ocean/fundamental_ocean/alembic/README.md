# Database Migrations

Database schema for fundamental-ocean is managed with **Alembic**. All migrations are in `versions/` - this is the source of truth.

## Quick Commands

```bash
cd fundamental_ocean

# Check current version
alembic current

# View migration history
alembic history --verbose

# Apply all pending migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

## Creating a Migration

```bash
# 1. Generate migration file
alembic revision -m "description of changes"

# 2. Edit the generated file in alembic/versions/
#    Implement upgrade() and downgrade()

# 3. Test it
alembic upgrade head        # Apply
alembic downgrade -1        # Test rollback
alembic upgrade head        # Re-apply
```

## Migration Template

```python
from alembic import op

def upgrade() -> None:
    """Apply changes."""
    op.execute("""
        ALTER TABLE my_table 
        ADD COLUMN IF NOT EXISTS new_field TEXT
    """)

def downgrade() -> None:
    """Revert changes."""
    op.execute("""
        ALTER TABLE my_table 
        DROP COLUMN IF EXISTS new_field
    """)
```

## Programmatic Usage

```python
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated

# Ensure database is at latest version
if ensure_schema_migrated():
    print("Ready!")
```

## Production Deployment

```bash
# 1. Backup
pg_dump $DATABASE_URL > backup_$(date +%Y%m%d).sql

# 2. Apply
cd fundamental_ocean
alembic upgrade head

# 3. Verify
alembic current

# 4. If issues, rollback
alembic downgrade -1
```

## Best Practices

1. **Always write both upgrade() and downgrade()**
2. **Use idempotent operations**: `IF NOT EXISTS`, `IF EXISTS`
3. **Test on dev/staging first**
4. **One migration = one logical change**
5. **Never modify applied migrations** - create a new one to fix issues

## Troubleshooting

**Migration out of sync?**
```bash
alembic current                              # Check Alembic version
psql $DATABASE_URL -c "SELECT * FROM alembic_version;"  # Check DB
alembic stamp <revision>                     # Fix (use carefully!)
```

**Connection issues?**
```bash
echo $DATABASE_URL                           # Verify it's set
psql $DATABASE_URL -c "SELECT 1;"           # Test connection
```

**Migration failed partway?**
```bash
alembic downgrade -1                         # Rollback
# Fix the migration file
alembic upgrade head                         # Try again
```

## Common Tasks

**Add column:**
```python
op.execute("ALTER TABLE executions ADD COLUMN IF NOT EXISTS field TEXT")
```

**Create index:**
```python
op.execute("CREATE INDEX IF NOT EXISTS idx_name ON table(column)")
```

**Add foreign key:**
```python
op.execute("""
    ALTER TABLE table1 
    ADD CONSTRAINT fk_name 
    FOREIGN KEY (col) REFERENCES table2(id)
""")
```
