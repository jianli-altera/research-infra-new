# Ocean Processing Examples

This directory contains examples and guides for using Ocean's data processing capabilities.

## Contents

- **`MODAL_PROCESSING_GUIDE.md`** - Comprehensive guide to Modal processing with GCS
- **`ocean_process_graph_io.py`** - Example script for processing graph I/O data

## Quick Start

### 1. Deploy Modal App

```bash
# One-time setup - deploy the persistent Modal app
modal deploy fundamental_ocean/processing/modal_app.py
```

### 2. Set Up Environment

Create a `.env` file with your GCS credentials:

```bash
GCS_CREDENTIALS_JSON='{"type": "service_account", "project_id": "your-project", ...}'
```

### 3. Run a Processing Job

```bash
# Create a manifest of data to process
ocean select executions \
  --filter "t.source = 'benchmark'" \
  --limit 10 \
  --dataset test_processing \
  --split train \
  --out /tmp/manifests/test.jsonl

# Submit processing job
ocean process submit \
  --manifest /tmp/manifests/test.jsonl \
  --script examples/ocean_process_graph_io.py \
  --out gs://your-bucket/output/ \
  --env-from .env
```

## Architecture

Ocean's Modal processor provides:

1. **Freeform Processing**: Full control over I/O in your scripts
2. **GCS Integration**: Automatic authentication via `create_gcs_client()`
3. **Scalable Compute**: Configure CPU/memory/GPU per job
4. **Custom Packages**: Install additional dependencies per job

### How It Works

```
┌─────────────┐
│   Manifest  │  ← Select data to process
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ Your Script │  ← Define process() function
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ Modal App   │  ← Executes on Modal infrastructure
└──────┬──────┘
       │
       ▼
┌─────────────┐
│ GCS Output  │  ← Results saved to cloud storage
└─────────────┘
```

## Writing Processing Scripts

Your script must define a `process()` function:

```python
def process():
    """Process data from manifest."""
    
    # Access globals provided by Ocean
    entries = manifest["entries"]
    gcs_client = create_gcs_client()
    
    # Process each entry
    for entry in entries:
        data = ocean_helpers["read_entry"](entry)
        # ... your processing logic ...
    
    return {"status": "success", "count": len(entries)}
```

### Available Globals

- `manifest` - Manifest data with entries
- `output_uri` - Where to write output
- `ocean_helpers` - Helper functions dict
- `create_gcs_client()` - Get authenticated GCS client

## Examples

### Basic Processing

```python
def process():
    entries = manifest["entries"]
    results = []
    
    for entry in entries:
        # Read JSON from entry
        data = ocean_helpers["read_entry"](entry)
        
        # Extract fields
        results.append({
            "id": entry["meta"]["task_id"],
            "value": data.get("some_field"),
        })
    
    # Save as Parquet
    import pandas as pd
    df = pd.DataFrame(results)
    ocean_helpers["write_parquet"](df)
    
    return {"status": "success", "count": len(results)}
```

### GCS Processing

```python
def process():
    gcs_client = create_gcs_client()
    bucket = gcs_client.bucket("my-bucket")
    
    for entry in manifest["entries"]:
        # Read from GCS
        blob = bucket.blob("path/to/file.json")
        data = json.loads(blob.download_as_bytes())
        
        # Process and write back
        result = transform(data)
        
        output_blob = bucket.blob(f"output/{entry['meta']['id']}.json")
        output_blob.upload_from_string(json.dumps(result))
    
    return {"status": "success"}
```

## See Also

- [MODAL_PROCESSING_GUIDE.md](./MODAL_PROCESSING_GUIDE.md) - Detailed guide
- [ocean_process_graph_io.py](./ocean_process_graph_io.py) - Complete example
- Ocean CLI: `ocean process --help`
- Modal docs: https://modal.com/docs
