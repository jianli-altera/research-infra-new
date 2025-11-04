## Data Flow

### Complete Pipeline

```
┌─────────────────────────────────────────────────────┐
│ 1. QUERY & MANIFEST (Local)                         │
└─────────────────────────────────────────────────────┘

ocean.manifests.from_executions(min_score=9.0)
  ↓ ExecutionQueries.query()
PostgreSQL: SELECT * FROM executions WHERE score >= 9.0
  ↓ create_entries_from_executions()
Manifest: [ManifestEntry(...), ...]
  ↓ Manifest.save()
GCS: gs://.../manifests/2024-10-21.jsonl

┌─────────────────────────────────────────────────────┐
│ 2. JOB SUBMISSION (Local)                           │
└─────────────────────────────────────────────────────┘

ocean.process.submit(manifest=..., script="...")
  ↓ ModalProcessor.submit()
Generate run_id, resolve URIs, read script
  ↓ ModalProcessor._submit_to_modal()
with job_app.run(detach=True):
    process.spawn(run_id, ...)
  ↓
Returns: {run_id, modal_app_id, ...}

┌─────────────────────────────────────────────────────┐
│ 3. CLOUD EXECUTION (Modal)                          │
└─────────────────────────────────────────────────────┘

process(run_id, manifest_uri, script_content, ...)
  ↓ load_manifest()
{"metadata": ..., "entries": [...]}
  ↓ fetch_dataset_from_manifest()
SQL: SELECT * WHERE agent_trace_id IN (...)
  ↓ exec(script_content)
user_module.process(dataset, "/output/temp")
  ↓ upload_directory_to_gcs()
GCS: gs://.../processed/{run_id}/
  ↓
Returns: {"status": "success", ...}

┌─────────────────────────────────────────────────────┐
│ 4. RETRIEVE (Local)                                 │
└─────────────────────────────────────────────────────┘

ocean.process.retrieve(run_id, dataset=...)
  ↓ resolve_ocean_uri()
ocean://... → gs://...
  ↓ download_folder_from_gcs()
Local: ./{run_id}/
```

**Related**: See [Training Data Generation](./training-data-generation.md#transformation-pipeline) for trace processing details

## Processor Scripts

**Purpose**: Define data transformation logic
**Interface**: `process(dataset, output_path) -> Dict`

### Training Data Processors

**Orchestrator Scripts** - See [Training Data Generation](./training-data-generation.md#orchestrator-processor-scripts)

- **[final_sft_data_generator.py](../../processing/scripts/orchestrator_processor/final_sft_data_generator.py)** - Single trace → notebook + conversation
- **[process_graph_io_data_v2.py](../../processing/scripts/orchestrator_processor/process_graph_io_data_v2.py)** - Batch processing with multiprocessing
- **[graph.py](../../processing/scripts/orchestrator_processor/graph.py)** - Agent graph definition
- **[auto_generated_script.py](../../processing/scripts/orchestrator_processor/auto_generated_script.py)** - Execution template

**Details**: See [Orchestrator Processor Scripts](./training-data-generation.md#orchestrator-processor-scripts)

## Ocean URI Structure

Processing uses Ocean URIs for organizing manifests and outputs. For complete URI documentation, see [Core URI Resolution Guide](../core/uri-resolution.md).

**Quick Reference**:
- **Format**: `ocean://staging/{dataset}/{split}/{type}/{identifier}`
- **Resolution**: Configured via profile in `~/.ocean/config.yaml`

**Processing Directory Structure**:
```
gs://my-bucket/ocean-data/
└── {dataset}/
    └── {split}/          # train, test, val
        ├── manifests/    # Manifest files
        │   └── {run_id}.jsonl
        └── processed/    # Processing outputs
            └── {run_id}/
                ├── notebook/
                ├── conversation/
                └── ...
```

**See Also**: [URI Resolution](../core/uri-resolution.md), [Configuration](../core/configuration.md)

## Modal Execution

### Ephemeral Apps

**Why**: Isolation, tracking, cleanup
**How**: Create new app per job with `job_app.run(detach=True)`

```python
# Module-level app definition
job_app = modal.App("ocean-processing")

# Per-job execution
with job_app.run(detach=True):
    job_app_id = job_app.app_id  # Unique per execution
    call = process.spawn(...)
```

**Tracking**: `modal app logs {job_app_id}`

### Resource Configuration

**Default**:
- CPU: 2 vCPUs
- Memory: 4GB
- Timeout: 4 hours (14,400 seconds)
- Volume: `/output` (persistent across invocations)

**Customization**: Edit [@job_app.function() decorator](../../processing/modal_processor.py#L37-L42)

## Utility Functions

**Location**: [utils.py](../../processing/utils.py)
**Purpose**: Helper functions for Modal execution
**API Docs**: [Utility Functions](./api-reference.md#utility-functions)

### load_manifest()

**Code**: [utils.py:20-54](../../processing/utils.py#L20-L54)
**Purpose**: Load manifest from GCS or local file
**Returns**: `{"metadata": {...}, "entries": [...]}`

### fetch_dataset_from_manifest()

**Code**: [utils.py:57-160](../../processing/utils.py#L57-L160)
**Purpose**: Fetch records from database using manifest IDs
**Query Types**:
- `executions`: Query by `agent_trace_id` (TEXT)
- `tasks`: Query by `task_id` (TEXT)
- `verifications`: Query by `verification_id` (TEXT)

**Implementation**: Batch `IN` query with up to ~10,000 IDs

### upload_directory_to_gcs()

**Code**: [utils.py:163-202](../../processing/utils.py#L163-L202)
**Purpose**: Upload all files in directory to GCS
**Behavior**: Recursively uploads files, preserving structure

### Job Failures

**Common Errors**:
1. **ImportError**: Missing package in script → Add to `packages` parameter
2. **DatabaseError**: Connection timeout → Check DATABASE_DSN env var
3. **GCSError**: Permission denied → Verify GCS_SECRET in Modal
4. **ScriptError**: Exception in user code → Check Modal logs
5. **Timeout**: Exceeds 4 hours → Use sampling or split into smaller jobs

**Error Response**:
```python
{
    "status": "failed",
    "duration_seconds": 123.45,
    "error": "Exception message",
    "traceback": "Full stack trace..."
}
```

**Debugging**: `modal app logs {job['modal_app_id']}`

### Retry Strategy

**No automatic retries** - Jobs must be manually resubmitted

**Idempotent Processing**: Design processors to handle re-runs safely
```python
def process(dataset, output_path):
    output_dir = Path(output_path)
    existing = {f.name for f in output_dir.glob("*.json")}

    for record in dataset:
        output_file = f"result_{record['id']}.json"
        if output_file in existing:
            continue  # Skip already processed
        # ... process and write
```

## Performance

### Manifest Size

**Optimal**: 100-10,000 entries
**Large**: 10,000+ entries (consider splitting)

### Database Queries

**Batch IN queries**: Efficient up to ~10,000 IDs
**Larger datasets**: Consider pagination or splitting manifests

### GCS Operations

**Upload**: Parallel uploads for many small files
**Download**: Stream large files, parallel downloads
**Caching**: Consider caching frequently accessed manifests locally

## Security

### Authentication

**GCS**: Via Modal Secret (`GCS_SECRET`)
```python
import modal

secrets=[modal.Secret.from_name("googlecloud-secret", environment_name="main")]
```

**Database**: Via environment variable (`DATABASE_DSN`)
```python
all_env_vars["DATABASE_DSN"] = profile_config.registry.dsn
```

### Isolation

- **Separate Modal app** per job
- **Fresh container** per execution
- **Isolated filesystem** (only `/output` volume)

### Data Security

**In Transit**: HTTPS for GCS, encrypted PostgreSQL connections
**At Rest**: GCS default encryption, CloudSQL encryption
**Access Control**: GCS bucket policies, PostgreSQL RBAC

## Next Steps

- 📖 **Overview**: [README.md](./README.md) for quick start
- 🔬 **Training Data**: [training-data-generation.md](./training-data-generation.md) for trace transformation
- 📚 **API**: [api-reference.md](./api-reference.md) for complete API docs
- 💻 **Code**: Explore [processing/](../../processing/) source code
