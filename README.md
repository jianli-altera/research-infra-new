# Fundamental Ocean

<<<<<<< HEAD
<<<<<<< HEAD
A powerful SDK and CLI for querying databases, creating data manifests, and processing AI agent execution traces.

## Features

🔍 **Data Querying** - Query executions, tasks, and verifications with type-safe SDK or flexible CLI
📦 **Manifest Creation** - Select and package data for processing workflows  
⚡ **Data Processing** - Run distributed processing jobs on Modal
🏷️ **Type Safety** - Pydantic models for SDK with full IDE support
📊 **Export Formats** - JSON, CSV, or formatted tables
=======
A powerful command-line interface for querying PostgreSQL databases with advanced filtering capabilities, smart SQL generation, and rich JSON export features. Now includes the Ocean Agent - an AI-powered benchmark analysis tool with LangGraph integration and Modal sandbox support.
=======
A powerful command-line interface for querying PostgreSQL databases with advanced filtering capabilities, smart SQL generation, and rich JSON export features.
>>>>>>> cd215c3 (Updated README.md)

## Features

🚀 **Smart Query Building**
- Automatic WHERE/HAVING clause detection
- Support for aggregate functions with proper SQL generation
- Nested field exclusion with dot notation

🔍 **Advanced Filtering**
- Filter executions, verifications, and tasks
- Support for complex conditions with AND, OR, parentheses
- Aggregate function support (AVG, COUNT, MIN, MAX)

📊 **Multiple Output Formats**
- Table format (human-readable, default)
- JSON format (with full nested data and selective field exclusion)
- CSV format (spreadsheet-compatible)

🎛️ **Flexible Configuration**
- Environment variable configuration
- No hardcoded credentials
- Easy deployment and sharing
>>>>>>> d245d47 (Agent running on Modal)

## Installation

```bash
# From Google Cloud Artifact Registry (requires access)
uv pip install --extra-index-url https://oauth2accesstoken:$(gcloud auth print-access-token)@us-central1-python.pkg.dev/fundamental-labs/fundamental-pypi fundamental-ocean

# From github (requires access)
uv pip install fundamental-ocean @ git+https://github.com/lyfegame/fundamental-ocean.git

# From source
git clone https://github.com/altera-ai/fundamental-ocean.git
cd fundamental-ocean
uv pip install -e .
```

## Quick Start

### 1. Data Querying

**SDK:**
```python
from fundamental_ocean import Ocean

ocean = Ocean()

# Query executions with type-safe models
executions = ocean.executions.query(
    benchmark_run_id="abc123", 
    min_score=8.0,
    limit=10
)

for exec in executions:
    print(f"{exec.task_id}: {exec.agent_trace.model}")
    if hasattr(exec, 'verifications'):
        avg_score = sum(v.score for v in exec.verifications) / len(exec.verifications)
        print(f"Average score: {avg_score:.2f}")
```

**CLI:**
```bash
# Query executions
ocean db executions --benchmark-run-id abc123 --min-score 8.0 --limit 10

# Export to JSON
ocean db executions --filter "avg_verification_score > 8" --format json > results.json

# Query tasks
ocean tasks --split train --limit 100
```

### 2. Creating Manifests (Data Selection)

**SDK:**
```python
# Create manifest from executions
manifest_uri = ocean.manifests.from_executions(
    dataset="high-score-excel",
    benchmark_run_id="abc123",
    min_score=8.0,
    split="train",
    sample=100,  # Random sample
    seed=42
)
print(f"Created: {manifest_uri}")

# Create from tasks
manifest_uri = ocean.manifests.from_tasks(
    dataset="spreadsheet-tasks",
    split="test",
    filter="user_query LIKE '%pivot%'"
)
```

**CLI:**
```bash
# Select executions and create manifest
ocean select executions \
  --dataset high-score-excel \
  --benchmark-run-id abc123 \
  --min-score 8.0 \
  --split train \
  --sample 100

# Select tasks
ocean select tasks \
  --dataset spreadsheet-tasks \
  --split test \
  --filter "user_query LIKE '%pivot%'"
```

### 3. Data Processing

**SDK:**
```python
# Submit processing job
job = ocean.process.submit(
    manifest="ocean://staging/my-dataset/train/manifests/2024-01-01T00-00-00Z.jsonl",
    script="processors/my_processor.py",
    packages=["pandas", "numpy"],
    env_vars={"API_KEY": "secret"}
)

print(f"Job ID: {job['run_id']}")
print(f"Status: {job['status']}")

# Check job status
status = ocean.process.status(job['run_id'])
print(f"Progress: {status['processed']}/{status['total']} entries")

# List recent jobs
jobs = ocean.process.list(limit=10)
```

**CLI:**
```bash
# Submit processing job
ocean process submit \
  --manifest ocean://staging/my-dataset/train/manifests/2024-01-01T00-00-00Z.jsonl \
  --script processors/my_processor.py

# Check status
ocean process status proc_20240101_120000_abc123

# List jobs
ocean process list --limit 10
```

## Core Capabilities

<<<<<<< HEAD
<<<<<<< HEAD
### Querying
- **Executions**: Agent execution traces with verification scores
- **Tasks**: Benchmark task definitions
- **Verifications**: Individual verification results
- **Raw SQL**: Direct database access for complex queries

### Manifest Creation
- Select data from query results
- Package into versioned manifests
- Support for sampling and splitting
- Automatic URI generation
=======
### Core CLI Commands
=======
>>>>>>> cd215c3 (Updated README.md)
- **`executions`**: Query execution traces with aggregated verification scores
- **`verifications`**: Query individual verification results
- **`tasks`**: Query task definitions with performance statistics
- **`schema`**: Show database table schemas
- **`examples`**: Show detailed usage examples

## Field Reference
>>>>>>> d245d47 (Agent running on Modal)

### Processing
- Distributed processing on Modal
- Custom processor scripts
- Progress tracking
- Result retrieval

## Models (SDK)

```python
from fundamental_ocean.models import (
    BenchmarkExecution,  # Execution with verifications
    UserExecution,       # User-created execution
    Task,                # Benchmark task
    VerificationResult,  # Verification score
    AgentTrace          # Agent conversation
)
```

## Advanced Examples

### Complex Filtering
```python
# SDK with filter escape hatch
executions = ocean.executions.query(
    agent_name="shortcut",
    filter="at.model ILIKE '%sonnet%' AND t.duration_ms < 30000"
)

# CLI equivalent
ocean db executions --agent shortcut --filter "at.model ILIKE '%sonnet%' AND t.duration_ms < 30000"
```

<<<<<<< HEAD
### Processing Pipeline
```python
# 1. Query data
executions = ocean.executions.query(min_score=9.0)

# 2. Create manifest
manifest_uri = ocean.manifests.from_executions(
    dataset="high-quality",
    min_score=9.0
)

# 3. Process data
job = ocean.process.submit(
    manifest=manifest_uri,
    script="enhance_traces.py"
)

# 4. Monitor progress
while True:
    status = ocean.process.status(job['run_id'])
    if status['status'] == 'completed':
        break
    time.sleep(10)
```
=======
### CSV Format
Comma-separated values suitable for spreadsheet applications and data analysis tools.
>>>>>>> cd215c3 (Updated README.md)
