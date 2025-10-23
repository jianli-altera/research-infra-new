# Utils Module Documentation

The `fundamental_ocean/utils` folder contains utility modules that provide shared infrastructure and helper functions for the project.

## Module Overview

### [modal_utils.py](../../utils/modal_utils.py)

Shared Modal app configuration for all cron jobs in the fundamental-ocean repository.

**Purpose**: Provides centralized configuration for Modal-based cloud deployments to ensure consistency across all cron jobs.

**Key Components**:

- **Base Image** (`base_image`):
  - Uses Debian slim with Python 3.11
  - Installs dependencies from `pyproject.toml`
  - Includes the `fundamental_ocean` package as a local Python source

- **Shared Volumes**:
  - `trace_volume` - Persistent storage for LangSmith traces
  - `benchmark_volume` - Persistent storage for benchmark data
  - `export_volume` - Persistent storage for export data

- **Secrets Configuration**:
  - `LANGSMITH_SECRET` - LangSmith API credentials
  - `POSTGRES_SECRET` - PostgreSQL database credentials
  - `GCS_SECRET` - Google Cloud Storage credentials
  - `ANTHROPIC_SECRET` - Anthropic API key

**Usage**: Import these shared resources in Modal cron jobs to maintain consistent configuration across all deployments.

**Note**: All secrets must be created in the Modal dashboard before deployment.

---

### [file_downloader.py](../../utils/file_downloader.py)

Utility module for downloading files from Google Cloud Storage (GCS).

**Purpose**: Provides functions to download benchmark task files and other assets from GCS buckets.

**Functions**:

#### `parse_gcs_uri(uri: str) -> tuple[str, str]`

Parses a GCS URI into its bucket and path components.

- **Args**:
  - `uri`: GCS URI in format `gs://bucket/path`
- **Returns**: Tuple of `(bucket_name, path)`
- **Raises**: `ValueError` if URI doesn't start with `gs://`

#### `download_file(file_path, output_dir, bucket_name=None, verbose=True) -> bool`

Downloads a single file from GCS to a local directory.

- **Args**:
  - `file_path`: Can be:
    - Full GCS URI (`gs://bucket/path`)
    - Bucket path starting with `/` (uses default or provided bucket)
    - Local path (will be skipped)
  - `output_dir`: Local directory to save the file
  - `bucket_name`: Optional GCS bucket name (uses default from config if not provided)
  - `verbose`: Whether to print download progress

- **Returns**: `True` if download succeeded, `False` otherwise

- **Path Handling**:
  - Automatically strips `data/` prefix from paths
  - Prepends `benchmarks/` to paths starting with `ten_tests/`
  - Handles various path conventions used in the project

#### `download_task_files(task_id, initial_files, reference_files, output_dir, bucket_name=None, verbose=True) -> dict`

Downloads initial and reference files for a benchmark task, organizing them into subdirectories.

- **Args**:
  - `task_id`: Task ID for organizing files
  - `initial_files`: List of paths to initial files
  - `reference_files`: List of paths to reference/golden files
  - `output_dir`: Base output directory
  - `bucket_name`: Optional GCS bucket name
  - `verbose`: Whether to print download progress

- **Returns**: Dictionary with keys:
  - `'initial'`: List of downloaded initial file paths
  - `'golden'`: List of downloaded reference file paths

- **Directory Structure**: Creates `{output_dir}/{task_id}/initial/` and `{output_dir}/{task_id}/golden/` subdirectories

**Usage**: Used by benchmark runners and evaluation scripts to fetch task files from cloud storage.

---

## Usage Examples

### Using Modal Utils

```python
from fundamental_ocean.utils.modal_utils import (
    base_image,
    trace_volume,
    benchmark_volume,
    LANGSMITH_SECRET,
    POSTGRES_SECRET,
)
from modal import App

app = App("my-cron-job")

@app.function(
    image=base_image,
    volumes={"/traces": trace_volume},
    secrets=[LANGSMITH_SECRET, POSTGRES_SECRET],
)
def my_scheduled_task():
    # Your task implementation
    pass
```

### Using File Downloader

```python
from pathlib import Path
from fundamental_ocean.utils.file_downloader import download_task_files

# Download task files
downloaded = download_task_files(
    task_id="task_001",
    initial_files=["gs://my-bucket/data/input.json"],
    reference_files=["gs://my-bucket/data/expected_output.json"],
    output_dir=Path("./downloads"),
    verbose=True
)

print(f"Initial files: {downloaded['initial']}")
print(f"Golden files: {downloaded['golden']}")
```

---

## Dependencies

- **modal**: For Modal cloud platform integration
- **google-cloud-storage**: For GCS file operations
- **fundamental_ocean.config**: For configuration management (GCS bucket settings)
