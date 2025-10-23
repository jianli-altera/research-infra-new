# API Reference

Complete API documentation with code cross-references.

**See Also**: [README](./README.md), [Architecture](./architecture.md), [Training Data Generation](./training-data-generation.md)

## Table of Contents

- [ProcessInterface](#processinterface) - User-facing SDK
- [ModalProcessor](#modalprocessor) - Job orchestration
- [Manifest](#manifest) - Data selection
- [ManifestInterface](#manifestinterface) - Manifest creation
- [Utility Functions](#utility-functions) - Helper functions
- [CLI Commands](#cli-commands) - Command-line interface

## ProcessInterface

**Location**: [process.py:15-152](../../processing/process.py#L15-L152)
**Purpose**: User-facing SDK interface
**Context**: See [Architecture - ProcessInterface](./architecture.md#processinterface)

### submit()

```python
def submit(
    manifest: str,
    script: str,
    packages: Optional[List[str]] = None,
    env_vars: Optional[Dict[str, str]] = None,
    include_files: Optional[List[str]] = None,
) -> Dict[str, Any]
```

**Code**: [process.py:34-76](../../processing/process.py#L34-L76)

Submit processing job to Modal.

**Parameters**:
- `manifest`: Manifest URI (local, ocean://, or gs://)
- `script`: Path to processor script (must define `process()` function)
- `packages`: Additional pip packages (e.g., `["pandas>=2.0.0", "numpy"]`)
- `env_vars`: Environment variables (e.g., `{"API_KEY": "secret"}`)
- `include_files`: Additional files to include

**Returns**:
```python
{
    "run_id": "ocean_data_proc_20241021_120000_abc123",
    "status": "submitted",
    "modal_function_id": "fc-abc123",
    "modal_app_id": "ap-xyz789",
    "output_uri": "gs://bucket/...",
    "output_path": "ocean://...",
    "manifest_uri": "gs://bucket/..."
}
```

**Code**: [process.py:78-92](../../processing/process.py#L78-L92)

List recent processing jobs.

**Parameters**: `limit` - Maximum jobs to return

**Returns**: List of job dicts from Modal

### retrieve()

```python
def retrieve(
    run_id: str,
    dataset: str,
    split: str = "train",
    list_only: bool = False,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]
```

**Code**: [process.py:94-152](../../processing/process.py#L94-L152)

Retrieve job outputs.

**Parameters**:
- `run_id`: Job ID
- `dataset`: Dataset name
- `split`: Data split (train/test/val)
- `list_only`: Only list files, don't download
- `output_dir`: Local directory (defaults to `./{run_id}`)

**Code**: [modal_processor.py:201-281](../../processing/modal_processor.py#L201-L281)

Internal method called by ProcessInterface.submit().

**Flow**:
1. Generate run_id
2. Determine output path
3. Read script content
4. Resolve URIs (ocean:// → gs://)
5. Prepare env vars
6. Submit to Modal

**See**: [Architecture - Job Submission Flow](./architecture.md#job-submission-flow)

### list_runs()

```python
def list_runs(limit: int = 20) -> List[Dict[str, Any]]
```

**Code**: [modal_processor.py:329-387](../../processing/modal_processor.py#L329-L387)

Lists recent jobs via Modal CLI (`modal app list --json`).

## Manifest

**Location**: [manifest.py:48-225](../../processing/manifest.py#L48-L225)
**Context**: See [Architecture - Manifest System](./architecture.md#manifest-system)

### Class Definition

```python
@dataclass
class Manifest:
    run_id: str
    created_at: datetime
    entries: List[ManifestEntry]
    query: Optional[str] = None
    sample_size: Optional[int] = None
    seed: Optional[int] = None
    dataset: Optional[str] = None
    split: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    uri: Optional[str] = None
```

### create()

```python
@classmethod
def create(cls, entries: List[ManifestEntry], run_id: Optional[str] = None, **kwargs) -> "Manifest"
```

**Code**: [manifest.py:66-75](../../processing/manifest.py#L66-L75)

Create manifest with auto-generated run_id.

**Code**: [manifest.py:77-128](../../processing/manifest.py#L77-L128)

Save to JSON Lines (metadata + entries).

**Code**: [manifest.py:130-176](../../processing/manifest.py#L130-L176)

Load from JSON Lines file.

### filter_entries()

```python
def filter_entries(self, predicate) -> "Manifest"
```

**Code**: [manifest.py:178-192](../../processing/manifest.py#L178-L192)

Create filtered manifest.

**Code**: [manifest.py:202-224](../../processing/manifest.py#L202-L224)

Calculate statistics (entry_count, total_bytes, unique_tasks, etc.).

### Magic Methods

**`__len__()`** - [manifest.py:194-196](../../processing/manifest.py#L194-L196): Number of entries
**`__iter__()`** - [manifest.py:198-200](../../processing/manifest.py#L198-L200): Iterate over entries

## ManifestEntry

**Location**: [manifest.py:27-44](../../processing/manifest.py#L27-L44)

```python
@dataclass
class ManifestEntry:
    uri: str                # ocean:// or physical URI
    sha256: str            # SHA256 checksum
    bytes: int             # Size in bytes
    meta: Dict[str, Any]   # Metadata (task_id, trace_id, score, etc.)
```

**Methods**:
- `to_json()` - [manifest.py:36-38](../../processing/manifest.py#L36-L38): Serialize to JSON
- `from_json()` - [manifest.py:40-44](../../processing/manifest.py#L40-L44): Deserialize from JSON

## ManifestInterface

**Location**: [manifests.py:18-350](../../processing/manifests.py#L18-L350)
**Context**: See [Architecture - Manifest Creation](./architecture.md#manifest-creation)

### from_executions()

```python
def from_executions(
    dataset: str,
    benchmark_run_id: Optional[str] = None,
    task_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    code_execution_environment: Optional[str] = None,
    min_score: Optional[float] = None,
    filter: Optional[str] = None,
    limit: Optional[int] = None,
    split: str = "train",
    sample: Optional[int] = None,
    seed: Optional[int] = None,
    run_id: Optional[str] = None,
) -> str
```

**Code**: [manifests.py:41-148](../../processing/manifests.py#L41-L148)

Create manifest from execution query.

**Returns**: Manifest URI

**Code**: [manifests.py:150-221](../../processing/manifests.py#L150-L221)

Create manifest from task query.

### from_verifications()

```python
def from_verifications(
    dataset: str,
    trace_id: Optional[str] = None,
    task_id: Optional[str] = None,
    benchmark_run_id: Optional[str] = None,
    min_score: Optional[float] = None,
    **kwargs
) -> str
```

**Code**: [manifests.py:223-298](../../processing/manifests.py#L223-L298)

Create manifest from verification query.

### from_raw()

```python
def from_raw(
    query: str,
    dataset: str,
    split: str = "train",
    **kwargs
) -> str
```

**Code**: [manifests.py:300-349](../../processing/manifests.py#L300-L349)

Create manifest from raw SQL query.

**Code**: [utils.py:20-54](../../processing/utils.py#L20-L54)

Load manifest from GCS or local file.

**Returns**: `{"metadata": {...}, "entries": [...]}`

### fetch_dataset_from_manifest()

```python
def fetch_dataset_from_manifest(manifest_data: Dict[str, Any]) -> List[Dict[str, Any]]
```

**Code**: [utils.py:57-160](../../processing/utils.py#L57-L160)

Fetch records from database using manifest IDs.

**Query Types**:
- `executions`: Query by `agent_trace_id`
- `tasks`: Query by `task_id`
- `verifications`: Query by `verification_id`

**Returns**: List of database records

### upload_directory_to_gcs()

```python
def upload_directory_to_gcs(local_dir: Path, gcs_uri: str)
```

**Code**: [utils.py:163-202](../../processing/utils.py#L163-L202)

Upload directory to GCS recursively.

## Modal Functions

### process()

```python
@job_app.function(
    image=updated_image,
    volumes={"/output": output_volume},
    timeout=3600 * 4,
    secrets=[GCS_SECRET],
)
def process(
    run_id: str,
    manifest_uri: str,
    script_content: str,
    output_path: str,
    env_vars: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]
```

**Code**: [modal_processor.py:36-181](../../processing/modal_processor.py#L36-L181)

Main Modal function executing processing jobs.

**Returns**:
```python
{
    "status": "success",  # or "failed"
    "duration_seconds": 123.45,
    "dataset_size": 100,
    "output_path": "gs://...",
    "result": {...},  # From user script
    "error": "...",  # If failed
    "traceback": "..."  # If failed
}
```

**Context**: See [Architecture - Modal Process Function](./architecture.md#modal-process-function)

## CLI Commands

**Context**: See [README - CLI Commands](./README.md#cli-commands)

### ocean process submit

```bash
ocean process submit \
  --manifest MANIFEST_URI \
  --script SCRIPT_PATH \
  [--packages PACKAGE ...]
```

Submit processing job.

### ocean process list

```bash
ocean process list [--limit N]
```

List recent jobs (default limit: 20).

### ocean process retrieve

```bash
ocean process retrieve RUN_ID \
  --dataset DATASET \
  [--split SPLIT] \
  [--list-only] \
  [--output-dir DIR]
```

Retrieve job outputs.

Create manifest from executions.

Create manifest from tasks.

### ocean select verifications

```bash
ocean select verifications \
  --dataset DATASET \
  [--min-score SCORE] \
  [--split SPLIT]
```

Create manifest from verifications.

### Common Exceptions

**FileNotFoundError**: Script or manifest not found
```python
try:
    job = ocean.process.submit(manifest="nonexistent.jsonl", script="missing.py")
except FileNotFoundError as e:
    print(f"File not found: {e}")
```

**ValueError**: Invalid manifest or empty results
```python
try:
    manifest_uri = ocean.manifests.from_executions(dataset="empty", min_score=10.0)
except ValueError as e:
    print(f"No results found: {e}")
```

**Modal Execution Errors**: Check Modal logs
```bash
modal app logs {job['modal_app_id']}
```

## Type Definitions

See [Architecture - Ocean URI Structure](./architecture.md#ocean-uri-structure) for config details.

- **OceanConfig**: Main config with profiles
- **ProfileConfig**: Profile with registry (database) and store (GCS) config
- **RegistryConfig**: Database DSN
- **StoreConfig**: GCS bucket configuration

## Next Steps

- 📖 **Overview**: [README.md](./README.md) for quick start
- 🏗️ **Architecture**: [architecture.md](./architecture.md) for system design
- 🔬 **Training Data**: [training-data-generation.md](./training-data-generation.md) for trace transformation
- 💻 **Code**: Explore [processing/](../../processing/) source code
