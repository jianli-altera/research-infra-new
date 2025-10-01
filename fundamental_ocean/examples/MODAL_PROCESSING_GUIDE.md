# Ocean Modal Processing Guide

This guide shows how to use Ocean's Modal processor to run data processing jobs on Modal with GCS integration.

## Architecture Overview

The Modal processor allows you to:
- Run arbitrary Python processing scripts on Modal infrastructure
- Handle GCS authentication automatically
- Scale processing with configurable resources
- Install custom packages per job
- Process data from manifests with full I/O control

## Setup

### 1. Install Dependencies

```bash
pip install modal google-cloud-storage gcsfs
```

### 2. Deploy the Modal App

```bash
# Deploy the persistent Modal app (one-time setup)
modal deploy fundamental_ocean/processing/modal_app.py
```

### 3. Set Up GCS Authentication

Add your GCS credentials to your `.env` file:

```bash
# .env
GCS_CREDENTIALS_JSON='{"type": "service_account", "project_id": "...", ...}'
```

Or use GOOGLE_APPLICATION_CREDENTIALS:

```bash
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account-key.json
```

## Writing Processing Scripts

Your processing script must define a `process()` function that returns a dict:

```python
def process():
    """Main processing function called by Ocean."""
    
    # Access the manifest (automatically provided)
    entries = manifest["entries"]
    
    # Use ocean_helpers for common operations
    for entry in entries:
        data = ocean_helpers["read_entry"](entry)
        # ... process data ...
    
    # Use create_gcs_client() for GCS operations
    gcs_client = create_gcs_client()
    bucket = gcs_client.bucket("my-bucket")
    
    return {
        "status": "success",
        "processed_count": len(entries),
    }
```

### Available Globals

Your script has access to:

- `manifest`: Dict with manifest metadata and entries
- `output_uri`: Where to write output
- `ocean_helpers`: Dict of helper functions
  - `read_entry(entry)`: Read data from manifest entry
  - `write_parquet(df, partition=None)`: Write DataFrame as Parquet
  - `write_jsonl(records, partition=None)`: Write records as JSONL
  - `read_from_gcs(bucket, path)`: Read from GCS
  - `write_to_gcs(data, bucket, path)`: Write to GCS
- `create_gcs_client()`: Function to get authenticated GCS client

### Environment Variables

- `OCEAN_MANIFEST_URI`: URI to the manifest file
- `OCEAN_OUTPUT_URI`: Output location
- `OCEAN_CACHE_DIR`: Cache directory (/cache)
- `OCEAN_MANIFEST_JSON`: Manifest as JSON string
- `GCS_CREDENTIALS_JSON`: GCS service account credentials

## Example: Processing Graph I/O Data

Here's how to adapt `process_graph_io_data_v2.py` to work with Ocean:

```python
#!/usr/bin/env python3
"""
Ocean-compatible version of process_graph_io_data_v2.py

This script processes graph_io JSON files from GCS and generates
notebooks and conversations, saving results back to GCS.
"""

import json
import os
import tempfile
from pathlib import Path
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed

# Import your existing generator (ensure it's available in the environment)
from final_sft_data_generator import generate_notebook_and_conversation


def process():
    """Main processing function for Ocean."""
    
    # Get GCS client with authentication
    gcs_client = create_gcs_client()
    
    # Get processing parameters from manifest
    entries = manifest["entries"]
    output_uri = os.environ["OCEAN_OUTPUT_URI"]
    
    print(f"📊 Processing {len(entries)} trace files")
    
    # Configuration
    graph_file_path = "/path/to/graph.py"  # Or download from GCS
    max_workers = min(mp.cpu_count(), len(entries))
    
    successful = 0
    failed = 0
    
    for i, entry in enumerate(entries):
        print(f"Processing {i+1}/{len(entries)}: {entry['uri']}")
        
        try:
            # Download trace data from GCS
            trace_data = ocean_helpers["read_entry"](entry)
            
            # Convert format
            converted_trace = convert_new_format_to_expected_format(trace_data)
            
            # Create temp file
            with tempfile.NamedTemporaryFile(
                mode='w', suffix='.json', delete=False
            ) as temp_file:
                json.dump(converted_trace, temp_file, indent=2)
                temp_trace_file = temp_file.name
            
            try:
                # Generate notebook and conversation
                notebook_data, conversation_data = generate_notebook_and_conversation(
                    temp_trace_file, 
                    graph_file_path
                )
                
                # Save to GCS
                trace_id = entry["meta"].get("trace_id", f"trace_{i}")
                
                notebook_path = f"notebook/notebook_{trace_id}.ipynb"
                conversation_path = f"conversation/conversation_{trace_id}.json"
                
                # Write to GCS using helper
                ocean_helpers["write_to_gcs"](
                    json.dumps(notebook_data, indent=2).encode(),
                    bucket_name="your-output-bucket",
                    blob_path=notebook_path
                )
                
                ocean_helpers["write_to_gcs"](
                    json.dumps(conversation_data, indent=2).encode(),
                    bucket_name="your-output-bucket",
                    blob_path=conversation_path
                )
                
                successful += 1
                
            finally:
                # Clean up temp file
                if os.path.exists(temp_trace_file):
                    os.unlink(temp_trace_file)
                    
        except Exception as e:
            print(f"❌ Error processing entry: {e}")
            failed += 1
            continue
    
    return {
        "status": "success",
        "successful": successful,
        "failed": failed,
        "total": len(entries),
    }


def convert_new_format_to_expected_format(trace_data):
    """Convert new format to expected format for generator."""
    converted_trace = []
    runs = trace_data.get("runs", [])
    
    for i, run in enumerate(runs):
        converted_entry = run.copy()
        if "node_name" in converted_entry:
            converted_entry["name"] = converted_entry.pop("node_name")
        if "name" not in converted_entry:
            converted_entry["name"] = "unknown"
        if "step" not in converted_entry:
            converted_entry["step"] = i + 1
        converted_trace.append(converted_entry)
    
    return converted_trace
```

## Usage with Ocean CLI

### Step 1: Create a Manifest

First, select the data you want to process:

```bash
ocean select executions \
  --filter "t.source = 'benchmark' AND AVG(vr.score) > 8" \
  --limit 100 \
  --dataset graph_io_processing \
  --split train \
  --out /tmp/manifests/graph_io.jsonl
```

### Step 2: Submit Processing Job

```bash
ocean process submit \
  --manifest /tmp/manifests/graph_io.jsonl \
  --script examples/ocean_process_graph_io.py \
  --out gs://your-bucket/processed_output/ \
  --env-from .env \
  --resources "cpu=8,mem=16g,gpu=0"
```

### Step 3: Monitor Progress

```bash
# Get logs (once implemented)
ocean process logs proc_20250930_123456_abc123

# List recent jobs
ocean process list --limit 10
```

## Advanced: Custom Packages

If your script needs additional packages:

```bash
ocean process submit \
  --manifest /tmp/manifests/data.jsonl \
  --script my_script.py \
  --out gs://bucket/output/ \
  --packages torch==2.0.0 \
  --packages transformers \
  --packages your-custom-package
```

## Troubleshooting

### GCS Authentication Errors

If you see authentication errors:

1. Verify `GCS_CREDENTIALS_JSON` is set in `.env`
2. Check credentials are valid JSON
3. Ensure service account has proper permissions

### Script Errors

Your script must:
- Define a `process()` function
- Return a dict from `process()`
- Handle errors gracefully

### Resource Issues

If jobs fail due to resources:
- Increase memory: `--resources "cpu=8,mem=32g,gpu=0"`
- Process in smaller batches (create smaller manifests)
- Use `/cache` directory for large intermediate files

## Best Practices

1. **Test Locally First**: Test your processing script with a small subset before running on Modal
2. **Handle Errors**: Wrap processing in try/except blocks
3. **Use Caching**: Store large files in `/cache` directory
4. **Batch Processing**: Process data in reasonable batch sizes
5. **Monitor Costs**: Modal charges for compute time - optimize your scripts
6. **Version Control**: Keep your processing scripts in version control
7. **Log Liberally**: Print progress updates for debugging

## Next Steps

- See `examples/ocean_process_graph_io.py` for a complete example
- Read Modal docs: https://modal.com/docs
- Review Ocean CLI reference: `ocean process --help`
