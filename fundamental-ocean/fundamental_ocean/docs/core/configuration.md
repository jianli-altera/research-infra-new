# Development: Local filesystem
[profile.dev]
[profile.dev.store]
scheme = "file"
root = "/home/user/ocean-dev-data"

[profile.dev.registry]
dsn = "postgresql://localhost:5432/ocean_dev"
```

### Profile-Specific Workflows

```python
from fundamental_ocean import Ocean

# Development: Test with small dataset
with Ocean(profile="dev") as ocean:
    test_tasks = ocean.tasks.query(split="test", limit=10)
    print(f"Dev test: {len(test_tasks)} tasks")

# Staging: Validate with larger dataset
with Ocean(profile="staging") as ocean:
    validation = ocean.executions.query(
        benchmark_run_id="staging_run",
        min_score=8.0
    )
    print(f"Staging validation: {len(validation)} executions")

# Production: Run on full dataset
with Ocean(profile="prod") as ocean:
    prod_data = ocean.executions.query(
        benchmark_run_id="prod_run",
        min_score=9.5
    )
    print(f"Production: {len(prod_data)} high-quality executions")
```

### Dynamic Configuration

```python
import os
from pathlib import Path
from fundamental_ocean import Ocean

# Load config from environment
config_path = os.environ.get("OCEAN_CONFIG")
profile = os.environ.get("OCEAN_PROFILE", "prod")

if config_path:
    ocean = Ocean(
        config_path=Path(config_path),
        profile=profile
    )
else:
    ocean = Ocean(profile=profile)

with ocean:
    data = ocean.executions.query(min_score=9.0)
```

### HuggingFace Integration

```toml
[hf]
org = "fundamental-ai"
token = "hf_..."
```

```python
from fundamental_ocean.core.config import OceanConfig

config = OceanConfig.load()

if config.hf:
    print(f"HuggingFace Org: {config.hf.org}")
    # Use token for HF operations
    hf_token = config.hf.token
```

### 1. Use Profiles for Environments

```toml
# ✅ GOOD: Separate profiles for each environment
[profile.prod]
[profile.prod.store]
scheme = "gcs"
bucket = "prod-bucket"

[profile.dev]
[profile.dev.store]
scheme = "file"
root = "/tmp/dev-data"
```

### 2. Keep Secrets Secure

```bash
# ❌ BAD: Commit config with secrets to git
git add ~/.ocean/config.toml

# ✅ GOOD: Use environment-specific configs
# .gitignore
.ocean/
*.toml

# Load from environment
export OCEAN_CONFIG=/secure/path/config.toml
```

### 3. Use Descriptive Profile Names

```toml
# ✅ GOOD
[profile.prod-gcs]
[profile.dev-local]
[profile.staging-s3]

# ❌ BAD
[profile.p1]
[profile.d1]
[profile.s1]
```

### 4. Document Custom Templates

```toml
# ✅ GOOD: Add comments
[profile.prod.templates]
# Training data manifests
manifests = "{root}/staging/{project}/{split}/manifests/"

# Processed training data
staging = "{root}/staging/{project}/{split}/{format}/"

# Published datasets
curated = "{root}/curated/{version}/{project}/{split}/{format}/"
```

### Missing Profile

```python
from fundamental_ocean import Ocean

try:
    with Ocean(profile="nonexistent") as ocean:
        pass
except KeyError as e:
    print(f"Profile not found: {e}")
    # Profile 'nonexistent' not found in configuration
```

### Missing Registry Configuration

**Implementation**: [ocean.py:62-65](../../core/ocean.py#L62-L65)

```python
from fundamental_ocean import Ocean

try:
    with Ocean(profile="no-registry") as ocean:
        ocean.db.execute("SELECT 1")
except ValueError as e:
    print(f"Configuration error: {e}")
    # Profile 'no-registry' has no registry configuration
```

### Invalid Storage Scheme

**Implementation**: [config.py:29-37](../../core/config.py#L29-L37)

```python
from fundamental_ocean.core.config import StoreConfig

store = StoreConfig(scheme="invalid", bucket="my-bucket")

try:
    uri = store.resolve_uri("{root}/data/file.json")
except ValueError as e:
    print(f"Invalid scheme: {e}")
    # Unknown storage scheme: invalid
```

## Related Documentation

- [Ocean Class](./ocean-class.md) - Using profiles with Ocean SDK
- [Filesystem Operations](./filesystem.md) - URI resolution and file operations
- [URI Resolution](./uri-resolution.md) - Standalone URI utilities
- [Core Module Overview](./README.md) - Full core module documentation
