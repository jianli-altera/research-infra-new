# Alembic Database Migrations

This directory contains database migrations for the fundamental-ocean project using Alembic.

## Setup

Alembic is already configured to use the `DATABASE_URL` environment variable from your `.env` file.

## Common Commands

### Check Current Migration Status
```bash
alembic current
```

### Create a New Migration
```bash
# Auto-generate migration from model changes (if using SQLAlchemy models)
alembic revision --autogenerate -m "Description of changes"

# Create empty migration for manual SQL
alembic revision -m "Description of changes"
```

### Run Migrations
```bash
# Upgrade to latest
alembic upgrade head

# Upgrade to specific revision
alembic upgrade <revision>

# Upgrade one revision
alembic upgrade +1
```

### Downgrade Migrations
```bash
# Downgrade one revision
alembic downgrade -1

# Downgrade to specific revision
alembic downgrade <revision>

# Downgrade to base (remove all migrations)
alembic downgrade base
```

### View Migration History
```bash
alembic history --verbose
```

## Migration Files

Migration files are stored in `alembic/versions/`. Each migration has:
- An upgrade() function for applying changes
- A downgrade() function for reverting changes

## Writing SQL Migrations

For raw SQL migrations, use the `op.execute()` method:

```python
from alembic import op

def upgrade():
    op.execute("""
        ALTER TABLE users 
        ADD COLUMN email VARCHAR(255);
    """)

def downgrade():
    op.execute("""
        ALTER TABLE users 
        DROP COLUMN email;
    """)
```

## Best Practices

1. **Always write both upgrade and downgrade functions**
2. **Test migrations on a development database first**
3. **Keep migrations atomic and focused**
4. **Use descriptive names for migrations**
5. **Never modify existing migrations that have been applied**

## Troubleshooting

### Connection Issues
- Ensure `DATABASE_URL` is set in your `.env` file
- Check database connectivity with `psql $DATABASE_URL`

### Migration Conflicts
- Use `alembic merge` to resolve branching migrations
- Check current state with `alembic current`

### Manual Fixes
If you need to manually mark a migration as applied:
```bash
alembic stamp <revision>
```

## Legacy Migrations

The previous SQL migrations from `fundamental_ocean/sql_migrations/` have been:
- Consolidated into the initial Alembic migration
- Applied to the database
- Archived for reference

Going forward, all migrations should be created using Alembic.
