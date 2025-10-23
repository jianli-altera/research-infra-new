### Application Startup

```python
# app.py
import sys
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated

def main():
    print("Starting application...")

    if not ensure_schema_migrated():
        print("❌ Failed to migrate database")
        sys.exit(1)

    print("✅ Database ready")

    # Start application
    from fundamental_ocean import Ocean
    with Ocean() as ocean:
        # Application logic...
        pass

if __name__ == "__main__":
    main()
```

### Docker Container Startup

```python
# entrypoint.py
import sys
from fundamental_ocean.migration.utils.alembic_utils import upgrade_to_head

def migrate_database():
    print("Running database migrations...")
    if not upgrade_to_head():
        sys.exit(1)
    print("✅ Migrations complete")

if __name__ == "__main__":
    migrate_database()
```

**Dockerfile**:
```dockerfile
FROM python:3.11
WORKDIR /app
COPY . .
RUN pip install -e .

ENTRYPOINT ["python", "entrypoint.py"]
CMD ["python", "app.py"]
```

### CI/CD Pipeline

```python
# deploy.py
import sys
from fundamental_ocean.migration.utils.alembic_utils import (
    get_current_revision,
    upgrade_to_head
)

def deploy():
    current = get_current_revision()
    print(f"Current version: {current}")

    print("Applying migrations...")
    if not upgrade_to_head():
        print("❌ Migration failed - aborting deployment")
        sys.exit(1)

    new_version = get_current_revision()
    print(f"✅ Upgraded to: {new_version}")

if __name__ == "__main__":
    deploy()
```

### Health Check Endpoint

```python
# api.py
from fastapi import FastAPI
from fundamental_ocean.migration.utils.alembic_utils import get_current_revision

app = FastAPI()

@app.get("/health/database")
async def database_health():
    current = get_current_revision()

    if current is None:
        return {
            "status": "unhealthy",
            "message": "Could not determine database version"
        }

    return {
        "status": "healthy",
        "version": current
    }
```

## Configuration

### Environment Variables

```bash
# Required: PostgreSQL connection
export DATABASE_URL="postgresql://user:password@host:port/database"

# alembic/env.py
database_url = os.getenv("DATABASE_URL")
if database_url:
    config.set_main_option("sqlalchemy.url", database_url)
```

### Configuration Files

#### alembic.ini

**Location**: [alembic.ini](../../alembic.ini)

Main Alembic configuration:

```ini
[alembic]
script_location = alembic
prepend_sys_path = .

[loggers]
keys = root,sqlalchemy,alembic
```

**Note**: Database URL loaded from `DATABASE_URL` environment variable, not from alembic.ini

#### env.py

**Location**: [alembic/env.py](../../alembic/env.py)

Environment setup:

1. **Load environment variables**: [env.py:10-20](../../alembic/env.py#L10-L20)
2. **Offline mode**: [env.py:39-60](../../alembic/env.py#L39-L60) - Generate SQL without database
3. **Online mode**: [env.py:63-91](../../alembic/env.py#L63-L91) - Connect and apply migrations

### Handling Migration Failures

```python
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated
import sys

try:
    if not ensure_schema_migrated():
        print("❌ Migration failed")
        sys.exit(1)
except Exception as e:
    print(f"❌ Unexpected error: {e}")
    sys.exit(1)
```

### Graceful Degradation

```python
from fundamental_ocean.migration.utils.alembic_utils import get_current_revision

def check_database_version():
    current = get_current_revision()

    if current is None:
        print("⚠️ Could not determine database version")
        print("  - Is Alembic installed?")
        print("  - Is DATABASE_URL set?")
        print("  - Is database accessible?")
        return False

    print(f"✅ Database version: {current}")
    return True
```

### Retry Logic

```python
import time
from fundamental_ocean.migration.utils.alembic_utils import upgrade_to_head

def migrate_with_retry(max_retries=3, delay=5):
    for attempt in range(max_retries):
        print(f"Attempt {attempt + 1}/{max_retries}...")

        if upgrade_to_head():
            print("✅ Migration successful")
            return True

        if attempt < max_retries - 1:
            print(f"⚠️ Failed, retrying in {delay}s...")
            time.sleep(delay)

    print("❌ Migration failed after all retries")
    return False
```

## Testing

### Unit Testing

```python
# tests/test_migrations.py
import pytest
from fundamental_ocean.migration.utils.alembic_utils import (
    upgrade_to_head,
    downgrade_by_one,
    get_current_revision
)

def test_migration_cycle():
    # Apply migrations
    assert upgrade_to_head()
    assert get_current_revision() == "005"

    # Rollback
    assert downgrade_by_one()
    assert get_current_revision() == "004"

    # Re-upgrade
    assert upgrade_to_head()
    assert get_current_revision() == "005"
```

### Integration Testing

```python
# tests/test_integration.py
import pytest
from fundamental_ocean import Ocean
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated

@pytest.fixture(scope="session")
def migrated_database():
    assert ensure_schema_migrated()
    yield

def test_ocean_query(migrated_database):
    with Ocean() as ocean:
        executions = ocean.executions.query(limit=1)
        assert isinstance(executions, list)
```

### 1. Always Check Migration Status at Startup

```python
# Good
from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated

if not ensure_schema_migrated():
    raise RuntimeError("Database migration failed")

# Bad - assumes database is ready
# (may cause runtime errors)
```

### 2. Use ensure_schema_migrated() for Most Cases

```python
# Good - handles initialization and updates
ensure_schema_migrated()

# Less good - need to check if initialized first
upgrade_to_head()
```

### 3. Log Migration Activity

```python
import logging
from fundamental_ocean.migration.utils.alembic_utils import (
    get_current_revision,
    upgrade_to_head
)

logger = logging.getLogger(__name__)

def migrate_database():
    current = get_current_revision()
    logger.info(f"Current version: {current}")

    if upgrade_to_head():
        new_version = get_current_revision()
        logger.info(f"Migrated to: {new_version}")
        return True
    else:
        logger.error("Migration failed")
        return False
```

### 4. Handle Missing DATABASE_URL

```python
import os
import sys

if not os.getenv("DATABASE_URL"):
    print("❌ DATABASE_URL not set")
    print("   Set with: export DATABASE_URL='postgresql://...'")
    sys.exit(1)

from fundamental_ocean.migration.utils.alembic_utils import ensure_schema_migrated
ensure_schema_migrated()
```

## Command-Line Usage

The module can also be used from command line:

```bash
cd fundamental-ocean/fundamental_ocean

# Upgrade database
python -m fundamental_ocean.migration.utils.alembic_utils upgrade

# Downgrade by one
python -m fundamental_ocean.migration.utils.alembic_utils downgrade

# Show current version
python -m fundamental_ocean.migration.utils.alembic_utils current
```

**Implementation**: [alembic_utils.py:129-151](../../migration/utils/alembic_utils.py#L129-L151)

## Related Documentation

- [Migration Guide](./migration-guide.md) - Creating migrations
- [Migration History](./migration-history.md) - All migration details
- [Database Schema](./database-schema.md) - Current schema
- [Migration Overview](./README.md) - Main documentation
