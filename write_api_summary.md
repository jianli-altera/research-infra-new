# Write API Summary

## What Changes

### Database Layer
**The existing `execute()` method already handles INSERT/UPDATE/DELETE!** It accepts any SQL query and returns results. We only add transaction support for multi-table operations.

```python
# Existing execute() - ALREADY WORKS FOR WRITES
def execute(self, query: str, params=None) -> List[Dict]:
    # Works for SELECT, INSERT, UPDATE, DELETE
    # Returns empty list or list with RETURNING results
    pass

# Only addition needed:
@contextmanager
def transaction(self):
    """Simple transaction support"""
    try:
        self.conn.autocommit = False
        yield self
        self.conn.commit()
    except:
        self.conn.rollback()
        raise
    finally:
        self.conn.autocommit = True
```

### Domain Layer - Add Methods to EXISTING Classes

**We extend existing Query classes rather than creating new ones.** This maintains backward compatibility and keeps everything in one place.

```python
# fundamental_ocean/db/executions.py
class ExecutionQueries:  # EXISTING class - not a new class!
    # Existing methods (unchanged)
    def query(self, **filters): ...
    def get(self, id): ...
    def count(self, **filters): ...

    # NEW methods (add these to the SAME class)
    def create(self, execution: BenchmarkExecution) -> BenchmarkExecution:
        """Create execution"""
        result = self.db.execute(  # Uses existing execute()!
            "INSERT INTO traces (...) VALUES (...) RETURNING *",
            execution.dict()
        )
        return BenchmarkExecution(**result[0])

    def delete(self, id: str) -> bool:
        """Delete execution"""
        result = self.db.execute("DELETE FROM traces WHERE id = %s", (id,))
        return len(result) > 0

    def create_with_verifications(self, execution: BenchmarkExecution,
                                 verifications: List[VerificationResult]):
        """Create execution + verifications atomically"""
        with self.db.transaction():
            exec_result = self.create(execution)
            for v in verifications:
                v.trace_id = exec_result.id
                self.db.execute("INSERT INTO verification_results ...", v.dict())
            return exec_result

# Same pattern for TaskQueries and VerificationQueries
class TaskQueries:  # EXISTING class
    # Existing: query(), get(), count()
    # Add: create(), delete()

class VerificationQueries:  # EXISTING class
    # Existing: query(), get()
    # Add: create(), delete()
```

### Ocean Class - Why NO Changes?

**Ocean uses lazy properties that return Query class instances.** When we add methods to those classes, Ocean automatically provides access to them!

```python
class Ocean:
    @property
    def executions(self) -> ExecutionQueries:
        """Returns ExecutionQueries instance"""
        if self._executions is None:
            self._executions = ExecutionQueries(self.db)
        return self._executions

    # When ExecutionQueries gains new methods (create, delete),
    # ocean.executions automatically has them!
    # No changes to Ocean class needed!
```

## Usage Examples

### (Read + Write)
```python
ocean = Ocean()
from fundamental_ocean.models import BenchmarkExecution, VerificationResult

# Still can read (unchanged)
executions = ocean.executions.query(benchmark_run_id="abc")

# Now can also write
execution = BenchmarkExecution(
    benchmark_run_id="benchmark_20250905_173344",
    task_id="Task_1"
)
created = ocean.executions.create(execution)

# Can delete
ocean.executions.delete(id="123")

# Complex operation
verifications = [
    VerificationResult(verification_id="v0", score=9.5, ...),
    VerificationResult(verification_id="v1", score=10.0, ...)
]
result = ocean.executions.create_with_verifications(execution, verifications)
```

## Access Control with Google IAM

Since the company uses Google Workspace, Ocean will use Cloud SQL with IAM authentication for access control.

### Implementation Plan

#### Phase 1: Basic Google IAM Support
```python
# Minimal change to Database class
class Database:
    def __init__(self, connection_string=None, use_iam=False):
        if use_iam:
            # Authenticate using logged-in Google account
            from google.cloud.sql.connector import Connector
            connector = Connector()

            # Get current user's email from Google credentials
            credentials, _ = google.auth.default()
            email = self._get_email_from_credentials(credentials)

            # Connect using IAM auth - no password needed!
            self.conn = connector.connect(
                "project:region:instance",
                "pg8000",
                user=email,  # e.g., "felix@company.com"
                db="ocean",
                enable_iam_auth=True
            )
        else:
            # Fallback to traditional connection
            self.conn = psycopg2.connect(connection_string)
```

#### Phase 2: Config Support
```toml
# ~/.ocean/config.toml
[profiles.default]
auth_method = "google_iam"  # Use Google identity
instance = "project:us-central1:ocean-db"
database = "ocean"

[profiles.local]
auth_method = "connection_string"  # For local development
dsn = "postgresql://localhost/ocean"
```

### Database Setup (One-time by Admin)

```sql
-- Create roles matching Google groups
CREATE ROLE "ocean-readers@company.com";
CREATE ROLE "ocean-researchers@company.com";
CREATE ROLE "ocean-admins@company.com";

-- Grant permissions to roles
GRANT SELECT ON ALL TABLES TO "ocean-readers@company.com";
GRANT SELECT, INSERT, DELETE ON traces, verification_results TO "ocean-researchers@company.com";
GRANT ALL PRIVILEGES ON ALL TABLES TO "ocean-admins@company.com";
```

### New Researcher Onboarding

```bash
# Simple script to add new researcher
EMAIL="felix@company.com"

# 1. Add to appropriate Google Group
gcloud identity groups memberships add \
    --group-email="ocean-researchers@company.com" \
    --member-email="$EMAIL"

# 2. Create IAM database user
gcloud sql users create $EMAIL \
    --instance=ocean-db \
    --type=CLOUD_IAM_USER

# Done! No passwords to manage
```

### Researcher Usage

```python
# 1. Login with Google (once per machine)
$ gcloud auth application-default login
# Browser opens → sign in with company Google account

# 2. Use Ocean - automatically uses Google identity
from fundamental_ocean import Ocean

ocean = Ocean()  # No passwords needed!
ocean.executions.query()  # Works
ocean.executions.create(...)  # Works if in researchers group
# If not authorized: "Permission denied for user felix@company.com"
```

### Benefits

- **No passwords**: Researchers never see database passwords
- **Single Sign-On**: Same Google account for everything
- **Automatic offboarding**: Remove from Google Group = lose access
- **Audit trail**: Cloud Audit Logs track all operations
- **MFA included**: If Google account has 2FA, database inherits it

## Summary

**Key decisions:**
- No update operations to start (data is immutable)
- Model instances required (type safety)
- Transactions hidden in methods
- Same namespace for read/write
- **Google IAM for access control** (no password management)