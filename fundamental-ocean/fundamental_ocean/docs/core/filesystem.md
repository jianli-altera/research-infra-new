# Filesystem Operations

Unified file operations across multiple storage backends using Ocean URIs.

## Overview

The `OceanFilesystem` class provides a storage-agnostic interface for file operations, automatically handling the complexities of different storage backends (GCS, S3, local filesystem). It resolves Ocean URIs (`ocean://`) to physical storage URIs and uses `fsspec` for unified access.

**Implementation**: [filesystem.py](../../core/filesystem.py)

## OceanFilesystem Class

### Initialization

**Implementation**: [filesystem.py:19-30](../../core/filesystem.py#L19-L30)

```python
from fundamental_ocean.core.filesystem import OceanFilesystem

# Use default configuration and profile
fs = OceanFilesystem()

# Use specific profile
fs = OceanFilesystem(profile="dev")

# Use custom configuration
from fundamental_ocean.core.config import OceanConfig
config = OceanConfig.load(Path("./my-config.toml"))
fs = OceanFilesystem(config=config, profile="prod")
```

### URI Resolution

**Implementation**: [filesystem.py:32-41](../../core/filesystem.py#L32-L41)

```python
fs = OceanFilesystem()

# Resolve Ocean URI to physical storage URI
physical = fs.resolve_uri("ocean://staging/data/train/manifest.jsonl")
# Result (if using GCS): gs://fundamental-ocean/staging/data/train/manifest.jsonl

# Already physical URI (pass-through)
physical = fs.resolve_uri("gs://my-bucket/path/file.json")
# Result: gs://my-bucket/path/file.json
```

## File Operations

### exists() - Check File/Directory Existence

**Implementation**: [filesystem.py:80-90](../../core/filesystem.py#L80-L90)

```python
fs = OceanFilesystem()

# Check if file exists
if fs.exists("ocean://staging/data/train/manifest.jsonl"):
    print("Manifest exists")

# Check directory
if fs.exists("ocean://staging/data/train/"):
    print("Directory exists")

# Works with physical URIs too
if fs.exists("gs://fundamental-ocean/staging/data/file.json"):
    print("GCS file exists")
```

### makedirs() - Create Directories

**Implementation**: [filesystem.py:92-100](../../core/filesystem.py#L92-L100)

```python
fs = OceanFilesystem()

# Create directory and all parents
fs.makedirs("ocean://staging/new-dataset/train/manifests/")

# Don't raise error if exists
fs.makedirs("ocean://staging/existing-dataset/train/", exist_ok=True)

# Raise error if exists
fs.makedirs("ocean://staging/new-dir/", exist_ok=False)
```

### open() - Open Files

**Implementation**: [filesystem.py:102-114](../../core/filesystem.py#L102-L114)

```python
fs = OceanFilesystem()

# Read mode
with fs.open("ocean://staging/data/input.json", "r") as f:
    content = f.read()

# Write mode
with fs.open("ocean://staging/data/output.json", "w") as f:
    f.write('{"result": "success"}')

# Binary read
with fs.open("ocean://staging/data/model.pkl", "rb") as f:
    model = pickle.load(f)

# Binary write
with fs.open("ocean://staging/data/data.pkl", "wb") as f:
    pickle.dump(data, f)
```

### read_text() - Read Text Files

**Implementation**: [filesystem.py:116-127](../../core/filesystem.py#L116-L127)

```python
fs = OceanFilesystem()

# Read text file
content = fs.read_text("ocean://staging/data/train/manifest.jsonl")
print(content)

# Read with specific encoding
content = fs.read_text("ocean://staging/data/file.txt", encoding="utf-8")

# Process line by line
content = fs.read_text("ocean://staging/data/manifest.jsonl")
for line in content.splitlines():
    entry = json.loads(line)
    print(entry)
```

### write_text() - Write Text Files

**Implementation**: [filesystem.py:129-144](../../core/filesystem.py#L129-L144)

```python
fs = OceanFilesystem()

# Write text file
fs.write_text(
    "ocean://staging/data/output.json",
    '{"status": "completed"}'
)

# Write with specific encoding
fs.write_text(
    "ocean://staging/data/file.txt",
    "Hello, Ocean!",
    encoding="utf-8"
)

# Write JSONL
import json
entries = [{"id": 1}, {"id": 2}]
content = "\n".join(json.dumps(e) for e in entries)
fs.write_text("ocean://staging/data/manifest.jsonl", content)
```

**Note**: `write_text()` automatically creates parent directories if they don't exist.

### ls() - List Directory Contents

**Implementation**: [filesystem.py:146-159](../../core/filesystem.py#L146-L159)

```python
fs = OceanFilesystem()

# List files (simple)
files = fs.ls("ocean://staging/data/train/")
for file_path in files:
    print(file_path)

# List with details
files = fs.ls("ocean://staging/data/train/", detail=True)
for file_path, file_info in files.items():
    print(f"{file_path}:")
    print(f"  Size: {file_info['size']} bytes")
    print(f"  Type: {file_info['type']}")  # 'file' or 'directory'
    if 'modified' in file_info:
        print(f"  Modified: {file_info['modified']}")
```

### copy() - Copy Files/Directories

**Implementation**: [filesystem.py:161-197](../../core/filesystem.py#L161-L197)

```python
fs = OceanFilesystem()

# Copy single file
fs.copy(
    "ocean://staging/source/data.json",
    "ocean://staging/dest/data.json"
)

# Copy directory recursively
fs.copy(
    "ocean://staging/source-dataset/train/",
    "ocean://staging/backup-dataset/train/",
    recursive=True
)

# Copy between different storage backends
fs.copy(
    "gs://source-bucket/data.json",
    "s3://dest-bucket/data.json"
)

# Copy from local to cloud
fs.copy(
    "file:///tmp/local-data.json",
    "ocean://staging/data/uploaded.json"
)
```

**Cross-Filesystem Copy**: When copying between different storage backends, files are transferred through memory. For large files or directories, consider using backend-specific tools.

### construct_uri() - Build URIs from Templates

**Implementation**: [filesystem.py:199-251](../../core/filesystem.py#L199-L251)

```python
fs = OceanFilesystem()

# Basic manifest URI
uri = fs.construct_uri(
    template="manifests",
    dataset="training-data",
    split="train"
)
# Result: ocean://staging/training-data/train/manifests/

# Staging data URI
uri = fs.construct_uri(
    template="staging",
    dataset="my-data",
    split="train",
    format="parquet"
)
# Result: ocean://staging/my-data/train/parquet/

# Curated data URI with version
uri = fs.construct_uri(
    template="curated",
    dataset="high-quality",
    version="v1.0",
    split="train",
    format="parquet"
)
# Result: ocean://curated/v1.0/high-quality/train/parquet/

# Raw data URI
from datetime import datetime
uri = fs.construct_uri(
    template="raw",
    source="langsmith",
    date=datetime.now().strftime("%Y-%m-%d")
)
# Result: ocean://raw/langsmith/2024-10-21/
```

**Available Templates**: See [Configuration Templates](./configuration.md#uri-templates)

## Storage Backends

### Google Cloud Storage (GCS)

**Configuration**:
```toml
[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"
root = "/"
```

**URI Format**: `gs://bucket/path/file.json`

**Authentication**:
- Uses `gcloud` credentials by default
- Custom credentials via environment variables
- See [migration/utils/gcs_utils.py](../../migration/utils/gcs_utils.py) for authentication setup

**Implementation**: [filesystem.py:54-75](../../core/filesystem.py#L54-L75)

```python
fs = OceanFilesystem(profile="prod")

# Ocean URI resolves to GCS
fs.write_text(
    "ocean://staging/data/file.json",
    '{"data": "value"}'
)
# Writes to: gs://fundamental-ocean/staging/data/file.json

# Direct GCS URI
fs.read_text("gs://fundamental-ocean/path/file.json")
```

### Amazon S3

**Configuration**:
```toml
[profile.staging.store]
scheme = "s3"
bucket = "ocean-staging"
root = "/ocean-data"
```

**URI Format**: `s3://bucket/path/file.json`

**Authentication**:
- Uses AWS credentials from `~/.aws/credentials`
- Or environment variables: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

```python
fs = OceanFilesystem(profile="staging")

# Ocean URI resolves to S3
fs.write_text(
    "ocean://staging/data/file.json",
    '{"data": "value"}'
)
# Writes to: s3://ocean-staging/ocean-data/staging/data/file.json

# Direct S3 URI
fs.read_text("s3://ocean-staging/path/file.json")
```

### Local Filesystem

**Configuration**:
```toml
[profile.dev.store]
scheme = "file"
root = "/tmp/ocean-data"
```

**URI Format**: `file:///absolute/path/file.json`

```python
fs = OceanFilesystem(profile="dev")

# Ocean URI resolves to local path
fs.write_text(
    "ocean://staging/data/file.json",
    '{"data": "value"}'
)
# Writes to: file:///tmp/ocean-data/staging/data/file.json

# Direct file URI
fs.read_text("file:///tmp/local-file.json")
```

## Advanced Usage

### get_fs() - Get Underlying Filesystem

**Implementation**: [filesystem.py:43-78](../../core/filesystem.py#L43-L78)

```python
fs = OceanFilesystem()

# Get filesystem and path for a URI
filesystem, path = fs.get_fs("ocean://staging/data/file.json")

# Use fsspec filesystem directly
with filesystem.open(path, "r") as f:
    content = f.read()

# Advanced fsspec operations
filesystem.info(path)  # Get file metadata
filesystem.walk(path)  # Walk directory tree
filesystem.glob(f"{path}/*.json")  # Pattern matching
```

**Use Cases**:
- Advanced fsspec features not exposed by OceanFilesystem
- Performance optimization for batch operations
- Integration with fsspec-compatible libraries

### Batch Operations

```python
fs = OceanFilesystem()

# List all manifests
manifest_dir = "ocean://staging/data/train/manifests/"
manifest_files = fs.ls(manifest_dir, detail=False)

# Read multiple files
manifests = []
for file_path in manifest_files:
    if file_path.endswith(".jsonl"):
        content = fs.read_text(file_path)
        manifests.append(content)

# Process batch
results = process_manifests(manifests)

# Write batch results
for i, result in enumerate(results):
    fs.write_text(
        f"ocean://staging/data/train/processed/result_{i}.json",
        json.dumps(result)
    )
```

### Streaming Large Files

```python
fs = OceanFilesystem()

# Stream read large file
with fs.open("ocean://staging/data/large-file.jsonl", "r") as f:
    for line in f:
        record = json.loads(line)
        process(record)

# Stream write large file
with fs.open("ocean://staging/data/output.jsonl", "w") as f:
    for record in generate_records():
        f.write(json.dumps(record) + "\n")
```

### Complete Workflow

```python
from fundamental_ocean.core.filesystem import OceanFilesystem
import json

fs = OceanFilesystem()

# 1. Check if input exists
input_uri = "ocean://staging/input/train/data.jsonl"
if not fs.exists(input_uri):
    raise FileNotFoundError(f"Input not found: {input_uri}")

# 2. Read and process
content = fs.read_text(input_uri)
records = [json.loads(line) for line in content.splitlines()]
processed = [process_record(r) for r in records]

# 3. Create output directory
output_dir = "ocean://staging/output/train/"
fs.makedirs(output_dir, exist_ok=True)

# 4. Write results
results_uri = f"{output_dir}results.jsonl"
result_content = "\n".join(json.dumps(r) for r in processed)
fs.write_text(results_uri, result_content)

# 5. List outputs
outputs = fs.ls(output_dir, detail=True)
for path, info in outputs.items():
    print(f"Created: {path} ({info['size']} bytes)")
```

### Cross-Storage Migration

```python
fs = OceanFilesystem()

# List source files
source_dir = "ocean://staging/old-dataset/train/"
files = fs.ls(source_dir, detail=False)

# Copy to new location
dest_dir = "ocean://staging/new-dataset/train/"
fs.makedirs(dest_dir, exist_ok=True)

for file_path in files:
    if file_path.endswith(".json"):
        filename = file_path.split("/")[-1]
        dest_path = f"{dest_dir}{filename}"
        fs.copy(file_path, dest_path)
        print(f"Migrated: {filename}")
```

### Directory Sync

```python
fs = OceanFilesystem()

source = "ocean://staging/source-data/train/"
dest = "ocean://staging/backup-data/train/"

# Ensure destination exists
fs.makedirs(dest, exist_ok=True)

# List source files
source_files = {f.split("/")[-1]: f for f in fs.ls(source, detail=False)}

# List destination files
dest_files = {f.split("/")[-1]: f for f in fs.ls(dest, detail=False)}

# Copy missing files
for filename, source_path in source_files.items():
    if filename not in dest_files:
        dest_path = f"{dest}{filename}"
        fs.copy(source_path, dest_path)
        print(f"Synced: {filename}")
```

### File Not Found

```python
fs = OceanFilesystem()

try:
    content = fs.read_text("ocean://staging/nonexistent/file.json")
except FileNotFoundError as e:
    print(f"File not found: {e}")
```

### Permission Errors

```python
fs = OceanFilesystem()

try:
    fs.write_text("ocean://staging/protected/file.json", "data")
except PermissionError as e:
    print(f"Permission denied: {e}")
    print("Check your GCS/S3 credentials")
```

### Storage Backend Errors

```python
fs = OceanFilesystem()

try:
    fs.copy("ocean://source/file.json", "ocean://dest/file.json")
except Exception as e:
    print(f"Storage error: {e}")
    # Could be network error, quota exceeded, etc.
```

### 1. Use Ocean URIs

```python
# ✅ GOOD: Use Ocean URIs
fs.read_text("ocean://staging/data/file.json")

# ❌ BAD: Hardcode physical URIs
fs.read_text("gs://fundamental-ocean/staging/data/file.json")
```

**Why**: Ocean URIs work across different profiles and storage backends.

### 2. Check Existence Before Operations

```python
# ✅ GOOD
if fs.exists("ocean://staging/data/file.json"):
    content = fs.read_text("ocean://staging/data/file.json")
else:
    print("File not found")

# ❌ BAD
try:
    content = fs.read_text("ocean://staging/data/file.json")
except FileNotFoundError:
    print("File not found")
```

### 3. Use Context Managers for File Handles

```python
# ✅ GOOD
with fs.open("ocean://staging/data/file.json", "r") as f:
    content = f.read()

# ❌ BAD
f = fs.open("ocean://staging/data/file.json", "r")
content = f.read()
f.close()  # May not be called if error occurs
```

### 4. Use construct_uri() for Consistency

```python
# ✅ GOOD
uri = fs.construct_uri(
    template="manifests",
    dataset="my-data",
    split="train"
)

# ❌ BAD
uri = f"ocean://staging/my-data/train/manifests/"  # Hardcoded structure
```

### 5. Batch Operations for Performance

```python
# ✅ GOOD: Batch read
filesystem, base_path = fs.get_fs("ocean://staging/data/train/")
files = filesystem.glob(f"{base_path}*.json")
contents = [filesystem.cat(f) for f in files]

# ❌ BAD: Individual reads
files = fs.ls("ocean://staging/data/train/")
contents = [fs.read_text(f) for f in files]
```

## Related Documentation

- [Configuration](./configuration.md) - Storage backend configuration
- [URI Resolution](./uri-resolution.md) - Standalone URI utilities
- [Ocean Class](./ocean-class.md) - Using filesystem with Ocean SDK
- [Core Module Overview](./README.md) - Full core module documentation
