# Processing Module

Distributed data processing system for transforming AI agent execution traces into training data.

## Overview

The Processing module enables distributed processing jobs on [Modal](https://modal.com) to convert raw LangGraph agent execution traces into formats suitable for training language models.

**Core Purpose**: Transform graph execution traces → Jupyter notebooks + conversation JSON for supervised fine-tuning (SFT).

**Key Features**:
- 📦 Manifest-based reproducible data selection
- ☁️ Cloud execution on Modal infrastructure
- 🔄 Trace transformation (graph → training data)
- 🎯 Training data generation for LLMs

## Documentation Structure

- **[README.md](./README.md)** (this file) - Quick start and overview
- **[architecture.md](./architecture.md)** - Component design and data flow (see [ProcessInterface](./architecture.md#processinterface), [ModalProcessor](./architecture.md#modalprocessor), [Manifests](./architecture.md#manifest-system))
- **[training-data-generation.md](./training-data-generation.md)** - How traces become training data (see [The Problem](./training-data-generation.md#the-problem), [Transformation Pipeline](./training-data-generation.md#transformation-pipeline))
- **[api-reference.md](./api-reference.md)** - Complete API docs with code refs

## Quick Start

### 1. Create Manifest

**Code**: See [ManifestInterface.from_executions()](./api-reference.md#from_executions) in API reference
**Implementation**: [manifests.py:41-148](../../processing/manifests.py#L41-L148)

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    manifest_uri = ocean.manifests.from_executions(
        dataset="training-traces",
        min_score=9.0,
        sample=1000,
        seed=42
    )
```

### 2. Submit Job

**Code**: See [ProcessInterface.submit()](./api-reference.md#submit) in API reference
**Implementation**: [process.py:34-76](../../processing/process.py#L34-L76)

```python
job = ocean.process.submit(
    manifest=manifest_uri,
    script="processors/my_processor.py",
    packages=["pandas", "numpy"]
)

print(f"Job ID: {job['run_id']}")
print(f"Modal App: {job['modal_app_id']}")
```

### 3. Retrieve Results

**Code**: See [ProcessInterface.retrieve()](./api-reference.md#retrieve) in API reference
**Implementation**: [process.py:94-152](../../processing/process.py#L94-L152)

```python
# List outputs
ocean.process.retrieve(
    run_id=job['run_id'],
    dataset="training-traces",
    list_only=True
)

# Download
ocean.process.retrieve(
    run_id=job['run_id'],
    dataset="training-traces",
    output_dir="./training_data"
)
```

## Why Processing?

**Problem**: Raw agent traces contain node executions, edge decisions, and state transitions but aren't usable for training.

**Solution**: Post-processing transforms traces into:
1. **Jupyter Notebooks** - Executable step-by-step agent execution
2. **Conversation JSON** - Chat format for model training

**Details**: See [Why It's Needed](./training-data-generation.md#why-processing-is-needed) and [The Problem](./training-data-generation.md#the-problem)

## Core Components

### 1. Manifests

**Purpose**: Define what data to process
**Format**: JSON Lines (metadata + entries)
**Docs**: [Manifest System](./architecture.md#manifest-system)
**Code**: [manifest.py](../../processing/manifest.py), [manifests.py](../../processing/manifests.py)

```python
# Create manifest
manifest = Manifest.create(
    entries=[ManifestEntry(uri="ocean://...", sha256="...", bytes=1024, meta={...})],
    dataset="my-dataset",
    split="train"
)

# Save to cloud
manifest.save("ocean://staging/my-dataset/train/manifests/2024-10-21.jsonl")
```

**Details**: [Manifest API Reference](./api-reference.md#manifest)

### 2. Processor Scripts

**Purpose**: Define how to process data
**Interface**: Implement `process(dataset, output_path)`
**Example**: [example_processor.py](../../processing/scripts/example_processor.py)

```python
def process(dataset: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
    """Process dataset and write outputs."""
    for record in dataset:
        # Transform trace data
        notebook = transform_to_notebook(record)

        # Write output
        with open(f"{output_path}/{record['trace_id']}.ipynb", 'w') as f:
            json.dump(notebook, f)

    return {"status": "success", "processed": len(dataset)}
```

**Custom Processors**: See [Writing Processors](./architecture.md#processor-scripts) in architecture docs

### 3. Modal Execution

**Purpose**: Run processing jobs in the cloud
**Timeout**: 4 hours
**Isolation**: Ephemeral app per job
**Docs**: [Modal Execution](./architecture.md#modal-execution)
**Code**: [modal_processor.py:36-181](../../processing/modal_processor.py#L36-L181)

**Flow**:
```
Local → ModalProcessor.submit() → Modal App → process() → GCS
```

**Details**: See [Data Flow](./architecture.md#data-flow) in architecture docs

### 4. SDK Interface

**Purpose**: User-facing API
**Class**: `ProcessInterface`
**Methods**: `submit()`, `list()`, `retrieve()`
**Docs**: [ProcessInterface API](./api-reference.md#processinterface)
**Code**: [process.py:15-152](../../processing/process.py#L15-L152)

## Architecture Overview

**Detailed Diagram**: See [Architecture](./architecture.md#component-architecture)

```
Query DB → Create Manifest → Submit Job → Modal Execution → Retrieve Results
           [manifests.py]    [process.py]  [modal_processor.py]
```

**Components**:
- [ProcessInterface](./architecture.md#processinterface) - User API
- [ModalProcessor](./architecture.md#modalprocessor) - Job orchestration
- [Manifest System](./architecture.md#manifest-system) - Data selection
- [Modal Function](./architecture.md#modal-process-function) - Cloud execution

## Training Data Generation

**What**: Converts raw LangGraph traces into training examples
**Why**: Raw traces aren't suitable for model training
**How**: Combines node/edge/state traces into notebooks + conversations

**Key Concepts**:
- [Trace Structure](./training-data-generation.md#trace-structure) - What's in raw traces
- [Transformation Pipeline](./training-data-generation.md#transformation-pipeline) - How conversion works
- [Output Formats](./training-data-generation.md#output-formats) - Notebooks + conversations
- [What Traces Are Combined](./training-data-generation.md#what-traces-are-combined) - Node/edge/state flows

**Processor Scripts**:
- [final_sft_data_generator.py](../../processing/scripts/orchestrator_processor/final_sft_data_generator.py) - Single trace conversion
- [process_graph_io_data_v2.py](../../processing/scripts/orchestrator_processor/process_graph_io_data_v2.py) - Batch processing
- [graph.py](../../processing/scripts/orchestrator_processor/graph.py) - Agent graph definition

**Details**: See [Training Data Generation](./training-data-generation.md)

## File Structure

```
processing/
├── __init__.py
├── process.py              # ProcessInterface (user API)
├── modal_processor.py      # ModalProcessor + process() function
├── manifest.py             # Manifest + ManifestEntry classes
├── manifests.py            # ManifestInterface (manifest creation)
├── utils.py                # Helper functions
└── scripts/
    ├── example_processor.py           # Example processor
    └── orchestrator_processor/        # Training data scripts
        ├── final_sft_data_generator.py
        ├── process_graph_io_data_v2.py
        ├── graph.py
        └── auto_generated_script.py
```

## Examples

### Custom Processor

```python
#!/usr/bin/env python3
"""Filter high-score traces and extract features."""

def process(dataset, output_path):
    from pathlib import Path
    import json

    output_dir = Path(output_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Filter high scores
    high_scores = [r for r in dataset if r.get('avg_verification_score', 0) >= 9.0]

    # Extract features
    features = [{
        'trace_id': r.get('agent_trace', {}).get('trace_id'),
        'score': r.get('avg_verification_score'),
        'model': r.get('agent_trace', {}).get('model')
    } for r in high_scores]

    # Write output
    with open(output_dir / "features.jsonl", 'w') as f:
        for feature in features:
            f.write(json.dumps(feature) + '\n')

    return {"status": "success", "filtered": len(high_scores), "total": len(dataset)}
```

### Batch Processing Job

```python
# Select high-quality traces
manifest_uri = ocean.manifests.from_executions(
    dataset="sft-data",
    benchmark_run_id="my_benchmark",
    min_score=9.0,
    sample=5000
)

# Transform to training format
job = ocean.process.submit(
    manifest=manifest_uri,
    script="processing/scripts/orchestrator_processor/process_graph_io_data_v2.py"
)

# Monitor via Modal
print(f"View logs: modal app logs {job['modal_app_id']}")
```

## CLI Commands

**Detailed Reference**: See [CLI Commands](./api-reference.md#cli-commands)

```bash
# Create manifest
ocean select executions \
  --dataset training \
  --min-score 9.0 \
  --sample 5000

# Submit job
ocean process submit \
  --manifest ocean://staging/training/train/manifests/manifest.jsonl \
  --script my_processor.py

# List jobs
ocean process list --limit 10

# Retrieve outputs
ocean process retrieve <run_id> --dataset training --output-dir ./outputs
```

## Common Workflows

### High-Quality Training Data

**See Also**: [Training with Generated Data](./training-data-generation.md#training-with-generated-data)

```python
# 1. Select excellent executions
manifest_uri = ocean.manifests.from_executions(
    dataset="high-quality-sft",
    min_score=9.5,
    agent_name="longcut",
    sample=10000,
    seed=42
)

# 2. Transform to notebooks + conversations
job = ocean.process.submit(
    manifest=manifest_uri,
    script="scripts/orchestrator_processor/process_graph_io_data_v2.py"
)

# 3. Download training data
ocean.process.retrieve(
    run_id=job['run_id'],
    dataset="high-quality-sft",
    output_dir="./training_data"
)

# 4. Use for fine-tuning (see training-data-generation.md)
```

### Data Analysis

```python
manifest_uri = ocean.manifests.from_executions(
    dataset="analysis",
    agent_name="shortcut",
    code_execution_environment="spreadjs"
)

job = ocean.process.submit(
    manifest=manifest_uri,
    script="scripts/analyze_patterns.py"
)
```

## Troubleshooting

**Job Fails**: Check Modal logs with `modal app logs <app_id>`
**Import Error**: Add missing package to `packages` parameter
**Database Error**: Verify profile configuration in `~/.ocean/config.yaml`
**Timeout**: Default 4 hours, consider smaller batches or sampling

**More Details**: See [Error Handling](./architecture.md#error-handling) in architecture docs

## Ocean URIs

Processing uses Ocean URIs for manifest and output paths. See [Core URI Resolution Guide](../core/uri-resolution.md) for complete documentation.

**Quick Example**:
```
ocean://staging/training/train/manifests/2024-10-21.jsonl
→ gs://my-bucket/ocean-data/training/train/manifests/2024-10-21.jsonl
```

**Details**: [Ocean URI Structure](./architecture.md#ocean-uri-structure), [URI Resolution](../core/uri-resolution.md)

## Next Steps

- 📖 **Architecture**: Read [architecture.md](./architecture.md) for detailed component design
- 🔬 **Training Data**: Read [training-data-generation.md](./training-data-generation.md) for trace transformation
- 📚 **API**: Read [api-reference.md](./api-reference.md) for complete API documentation
- 💻 **Examples**: Explore [example_processor.py](../../processing/scripts/example_processor.py)
- 🎯 **Orchestrator**: Study [process_graph_io_data_v2.py](../../processing/scripts/orchestrator_processor/process_graph_io_data_v2.py)

## Related Documentation

- [Main Ocean SDK](../../../README.md) - Full SDK documentation
- [Database Schema Migrations](../migration/README.md) - Database schema management with Alembic
- [Data Migration](../data_migration/README.md) - Data import from GCS and LangSmith
- [Kraken Agent](../analyze/README.md) - Analysis tools
- [Validation](../validation/README.md) - Data integrity
