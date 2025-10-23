# URI Resolution

Standalone utilities for resolving and parsing Ocean URIs.

## Overview

The URI resolution module provides lightweight, standalone functions for working with Ocean URIs without requiring the full Ocean SDK or configuration objects. This is particularly useful in serverless environments (like Modal functions) where you want to minimize dependencies.

**Implementation**: [uri_resolver.py](../../core/uri_resolver.py)

## Why Standalone URI Resolution?

**Problem**: In distributed processing environments (Modal, Lambda, etc.), importing the full Ocean SDK can be slow and resource-intensive.

**Solution**: Standalone functions that only require the URI and basic configuration parameters.

**Use Cases**:
- Modal processing functions
- AWS Lambda handlers
- Lightweight scripts
- Notebooks with minimal imports
- Testing and debugging

## Core Functions

### resolve_ocean_uri()

**Purpose**: Resolve Ocean URI to physical storage URI
**Implementation**: [uri_resolver.py:12-66](../../core/uri_resolver.py#L12-L66)

```python
def resolve_ocean_uri(
    ocean_uri: str,
    store_scheme: str = "gcs",
    store_bucket: Optional[str] = None,
    store_root: str = "/"
) -> str
```

**Parameters**:
- `ocean_uri` - Logical URI like `ocean://staging/dataset/train/manifest.jsonl`
- `store_scheme` - Storage backend: `gcs`, `s3`, or `file`
- `store_bucket` - Bucket name for cloud storage (required for `gcs` and `s3`)
- `store_root` - Root path in storage backend (default: `/`)

**Returns**: Physical URI like `gs://bucket/staging/dataset/train/manifest.jsonl`

### resolve_ocean_uri_from_config()

**Purpose**: Resolve URI using a configuration dictionary
**Implementation**: [uri_resolver.py:69-96](../../core/uri_resolver.py#L69-L96)

```python
def resolve_ocean_uri_from_config(
    ocean_uri: str,
    config_dict: Dict
) -> str
```

**Parameters**:
- `ocean_uri` - Ocean URI to resolve
- `config_dict` - Dictionary with keys: `scheme`, `bucket`, `root`

**Returns**: Physical storage URI

### parse_ocean_uri()

**Purpose**: Parse Ocean URI into components
**Implementation**: [uri_resolver.py:99-141](../../core/uri_resolver.py#L99-L141)

```python
def parse_ocean_uri(ocean_uri: str) -> Dict[str, str]
```

**Parameters**:
- `ocean_uri` - Ocean URI to parse

**Returns**: Dictionary with parsed components

## Usage Patterns

### Modal Function with URI Resolution

```python
import modal
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri_from_config

app = modal.App("data-processor")

# Configuration passed as dictionary
OCEAN_CONFIG = {
    "scheme": "gcs",
    "bucket": "fundamental-ocean",
    "root": "/"
}

@app.function()
def process_data(ocean_uri: str):
    # Resolve Ocean URI to physical storage
    physical_uri = resolve_ocean_uri_from_config(ocean_uri, OCEAN_CONFIG)

    # Use with fsspec
    import fsspec
    with fsspec.open(physical_uri, "r") as f:
        data = f.read()

    # Process data
    result = process(data)

    # Construct output URI
    output_uri = ocean_uri.replace("input", "output")
    output_physical = resolve_ocean_uri_from_config(output_uri, OCEAN_CONFIG)

    # Write result
    with fsspec.open(output_physical, "w") as f:
        f.write(result)

# Call function
process_data.remote("ocean://staging/data/train/input/file.json")
```

### Lambda Function with URI Resolution

```python
import json
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

def lambda_handler(event, context):
    # Get configuration from environment
    import os
    store_scheme = os.environ["OCEAN_STORE_SCHEME"]
    store_bucket = os.environ["OCEAN_STORE_BUCKET"]

    # Resolve URI from event
    ocean_uri = event["uri"]
    physical_uri = resolve_ocean_uri(
        ocean_uri,
        store_scheme=store_scheme,
        store_bucket=store_bucket
    )

    # Process file
    import boto3
    s3 = boto3.client("s3")

    # Extract bucket and key from physical URI
    bucket, key = physical_uri.replace("s3://", "").split("/", 1)

    # Read file
    response = s3.get_object(Bucket=bucket, Key=key)
    data = response["Body"].read().decode("utf-8")

    # Process and return
    result = process(data)
    return {"statusCode": 200, "body": json.dumps(result)}
```

### URI Parsing for Routing

```python
from fundamental_ocean.core.uri_resolver import parse_ocean_uri

def route_by_area(uri: str):
    """Route processing based on URI area."""
    parts = parse_ocean_uri(uri)

    if parts["area"] == "staging":
        return process_staging_data(uri)
    elif parts["area"] == "curated":
        return process_curated_data(uri)
    elif parts["area"] == "raw":
        return process_raw_data(uri)
    else:
        raise ValueError(f"Unknown area: {parts['area']}")

def route_by_split(uri: str):
    """Route processing based on data split."""
    parts = parse_ocean_uri(uri)

    if parts["split"] == "train":
        return process_training_data(uri)
    elif parts["split"] == "test":
        return process_test_data(uri)
    elif parts["split"] == "val":
        return process_validation_data(uri)
    else:
        raise ValueError(f"Unknown split: {parts['split']}")
```

### Batch URI Resolution

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

# Configuration
STORE_SCHEME = "gcs"
STORE_BUCKET = "fundamental-ocean"

# Batch resolve URIs
ocean_uris = [
    "ocean://staging/data1/train/file1.json",
    "ocean://staging/data2/train/file2.json",
    "ocean://staging/data3/train/file3.json",
]

physical_uris = [
    resolve_ocean_uri(uri, STORE_SCHEME, STORE_BUCKET)
    for uri in ocean_uris
]

# Process batch
import fsspec
for physical_uri in physical_uris:
    with fsspec.open(physical_uri, "r") as f:
        data = f.read()
        process(data)
```

## Storage Scheme Resolution

### GCS Resolution

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

# Basic GCS resolution
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="gcs",
    store_bucket="my-bucket"
)
# Result: gs://my-bucket/staging/data/file.json

# With custom root
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="gcs",
    store_bucket="my-bucket",
    store_root="/ocean-prod"
)
# Result: gs://my-bucket/ocean-prod/staging/data/file.json
```

### S3 Resolution

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

# Basic S3 resolution
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="s3",
    store_bucket="ocean-storage"
)
# Result: s3://ocean-storage/staging/data/file.json

# With custom root
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="s3",
    store_bucket="ocean-storage",
    store_root="/data/ocean"
)
# Result: s3://ocean-storage/data/ocean/staging/data/file.json
```

### Local File Resolution

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

# Basic local resolution
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="file"
)
# Result: file:///staging/data/file.json

# With custom root
physical = resolve_ocean_uri(
    "ocean://staging/data/file.json",
    store_scheme="file",
    store_root="/home/user/ocean-data"
)
# Result: file:///home/user/ocean-data/staging/data/file.json
```

### Invalid URI Format

```python
from fundamental_ocean.core.uri_resolver import parse_ocean_uri

try:
    parts = parse_ocean_uri("gs://bucket/path/file.json")
except ValueError as e:
    print(f"Error: {e}")
    # Error: Not an ocean:// URI: gs://bucket/path/file.json
```

### Missing Bucket

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

try:
    physical = resolve_ocean_uri(
        "ocean://staging/data/file.json",
        store_scheme="gcs",
        store_bucket=None  # Missing bucket
    )
except ValueError as e:
    print(f"Error: {e}")
    # Error: store_bucket required for GCS storage
```

### Invalid Storage Scheme

```python
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

try:
    physical = resolve_ocean_uri(
        "ocean://staging/data/file.json",
        store_scheme="invalid",
        store_bucket="bucket"
    )
except ValueError as e:
    print(f"Error: {e}")
    # Error: Unknown storage scheme: invalid
```

### 1. Use Config Dictionaries in Serverless

```python
# ✅ GOOD: Pass config as dict
OCEAN_CONFIG = {
    "scheme": "gcs",
    "bucket": "fundamental-ocean",
    "root": "/"
}

@modal.function()
def process(uri: str):
    physical = resolve_ocean_uri_from_config(uri, OCEAN_CONFIG)

# ❌ BAD: Import full Ocean SDK in serverless
from fundamental_ocean import Ocean
@modal.function()
def process(uri: str):
    with Ocean() as ocean:  # Slow initialization
        physical = ocean.config.resolve_uri(uri)
```

### 2. Cache Configuration

```python
# ✅ GOOD: Cache config
import os

OCEAN_CONFIG = {
    "scheme": os.environ["OCEAN_STORE_SCHEME"],
    "bucket": os.environ["OCEAN_STORE_BUCKET"],
    "root": os.environ.get("OCEAN_STORE_ROOT", "/")
}

def resolve(uri: str) -> str:
    return resolve_ocean_uri_from_config(uri, OCEAN_CONFIG)

# ❌ BAD: Rebuild config each time
def resolve(uri: str) -> str:
    config = {
        "scheme": os.environ["OCEAN_STORE_SCHEME"],
        "bucket": os.environ["OCEAN_STORE_BUCKET"],
        "root": os.environ.get("OCEAN_STORE_ROOT", "/")
    }
    return resolve_ocean_uri_from_config(uri, config)
```

### 3. Validate URIs Early

```python
# ✅ GOOD: Validate before processing
def process_batch(uris: List[str]):
    # Validate all URIs first
    for uri in uris:
        if not uri.startswith("ocean://"):
            raise ValueError(f"Invalid Ocean URI: {uri}")

    # Then process
    for uri in uris:
        physical = resolve_ocean_uri(uri, "gcs", "bucket")
        process_file(physical)

# ❌ BAD: Fail mid-processing
def process_batch(uris: List[str]):
    for uri in uris:
        physical = resolve_ocean_uri(uri, "gcs", "bucket")
        process_file(physical)  # May fail on invalid URI
```

### 4. Use Parse for Routing

```python
# ✅ GOOD: Parse once, use multiple times
from fundamental_ocean.core.uri_resolver import parse_ocean_uri

def process(uri: str):
    parts = parse_ocean_uri(uri)

    # Route based on components
    if parts["area"] == "staging":
        handler = staging_handler
    elif parts["area"] == "curated":
        handler = curated_handler

    # Use other components
    dataset = parts["dataset"]
    split = parts["split"]

    return handler(dataset, split, uri)

# ❌ BAD: String manipulation
def process(uri: str):
    if "staging" in uri:
        handler = staging_handler
    elif "curated" in uri:
        handler = curated_handler

    # Fragile extraction
    parts = uri.split("/")
    dataset = parts[3]  # Breaks if format changes
```

## Comparison with OceanFilesystem

| Feature | URI Resolver | OceanFilesystem |
|---------|-------------|-----------------|
| **Import Weight** | Lightweight | Full SDK |
| **Dependencies** | None | fsspec, gcsfs, etc. |
| **Configuration** | Dict or params | OceanConfig object |
| **File Operations** | No | Yes (read, write, ls, etc.) |
| **Use Case** | Serverless, simple scripts | Full applications |
| **Initialization** | None needed | Requires config loading |

**When to Use**:
- **URI Resolver**: Modal functions, Lambda, lightweight scripts, testing
- **OceanFilesystem**: Full applications, CLI tools, complex workflows

## Related Documentation

- [Filesystem Operations](./filesystem.md) - Full-featured file operations
- [Configuration](./configuration.md) - Profile and config management
- [Ocean Class](./ocean-class.md) - Full Ocean SDK
- [Core Module Overview](./README.md) - Full core module documentation
