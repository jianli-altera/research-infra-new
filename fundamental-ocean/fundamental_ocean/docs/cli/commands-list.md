# List Commands (`ocean list`)

List and inspect datasets, manifests, and other resources in the Ocean data lake.

## Overview

The `ocean list` command group provides visibility into datasets, manifests, and their metadata. It helps you discover available data, inspect manifest contents, and understand dataset structure.

**Purpose**: Explore and inspect Ocean data lake resources
**Implementation**: [commands_list.py](../../cli/commands_list.py)
**SDK Equivalent**: [DatasetManager](../core/dataset-management.md)

## Commands Overview

| Command | Purpose | Output |
|---------|---------|--------|
| `datasets` | List all datasets | Table/JSON of datasets with stats |
| `manifests` | List manifests | Table/JSON of manifest files |
| `manifest-details` | Show manifest details | Detailed breakdown of single manifest |

## `datasets` - List All Datasets

List all datasets in the Ocean data lake with statistics.

**Implementation**: [commands_list.py:19-77](../../cli/commands_list.py#L19-L77)

### Usage

```bash
ocean list datasets [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format:**
```
📊 Datasets in Ocean
┌──────────────────┬────────────┬───────────┬─────────┬────────────┐
│ Dataset          │ Splits     │ Manifests │ Entries │ Size (MB)  │
├──────────────────┼────────────┼───────────┼─────────┼────────────┤
│ training-data    │ train, val │ 12        │ 50,000  │ 2,450.32   │
│ validation-data  │ val, test  │ 5         │ 10,000  │ 478.12     │
│ sft-data         │ train      │ 8         │ 25,000  │ 1,234.56   │
└──────────────────┴────────────┴───────────┴─────────┴────────────┘

Total: 3 datasets
```

**JSON Format:**
```json
[
  {
    "name": "training-data",
    "splits": ["train", "val"],
    "manifest_count": 12,
    "total_entries": 50000,
    "total_size_mb": 2450.32,
    "created_at": "2024-10-21T12:00:00Z",
    "latest_manifest": "run_20241021_120000"
  },
  {
    "name": "validation-data",
    "splits": ["val", "test"],
    "manifest_count": 5,
    "total_entries": 10000,
    "total_size_mb": 478.12,
    "created_at": "2024-10-20T15:30:00Z",
    "latest_manifest": "run_20241020_153000"
  }
]
```

## `manifests` - List Manifests

List manifest files, optionally filtered by dataset and split.

**Implementation**: [commands_list.py:79-158](../../cli/commands_list.py#L79-L158)

### Usage

```bash
ocean list manifests [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--dataset` | TEXT | Filter by dataset name |
| `--split` | TEXT | Filter by split |
| `--format` | TEXT | Output format: table, json, detailed (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format:**
```
📑 Manifests
┌──────────────────────┬────────────────┬───────┬─────────┬────────────┬──────────────────┐
│ Run ID               │ Dataset        │ Split │ Entries │ Size (MB)  │ Created          │
├──────────────────────┼────────────────┼───────┼─────────┼────────────┼──────────────────┤
│ run_20241021_120000  │ training-data  │ train │ 5,000   │ 245.32     │ 2024-10-21 12:00 │
│ run_20241020_153000  │ training-data  │ train │ 3,000   │ 147.89     │ 2024-10-20 15:30 │
│ run_20241019_090000  │ training-data  │ val   │ 1,000   │ 49.12      │ 2024-10-19 09:00 │
└──────────────────────┴────────────────┴───────┴─────────┴────────────┴──────────────────┘

Total: 3 manifests
```

**JSON Format:**
```json
[
  {
    "uri": "ocean://staging/training-data/train/manifests/run_20241021_120000.jsonl",
    "run_id": "run_20241021_120000",
    "dataset": "training-data",
    "split": "train",
    "entry_count": 5000,
    "total_size_mb": 245.32,
    "created_at": "2024-10-21T12:00:00Z",
    "query": "min_score>=9.5"
  }
]
```

**Detailed Format:**
```
📄 Manifest: run_20241021_120000
   URI: ocean://staging/training-data/train/manifests/run_20241021_120000.jsonl
   Dataset: training-data (train)
   Entries: 5,000
   Size: 245.32 MB
   Created: 2024-10-21 12:00:00
   Query: min_score>=9.5

📄 Manifest: run_20241020_153000
   URI: ocean://staging/training-data/train/manifests/run_20241020_153000.jsonl
   Dataset: training-data (train)
   Entries: 3,000
   Size: 147.89 MB
   Created: 2024-10-20 15:30:00
   Query: agent_name='longcut'
```

## `manifest-details` - Show Manifest Details

Display detailed information about a specific manifest including breakdowns and statistics.

**Implementation**: [commands_list.py:160-221](../../cli/commands_list.py#L160-L221)

### Usage

```bash
ocean list manifest-details IDENTIFIER [OPTIONS]
```

### Arguments

| Argument | Type | Description |
|----------|------|-------------|
| `IDENTIFIER` | TEXT | Manifest URI or run ID (required) |

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--dataset` | TEXT | Dataset name (required if using run ID) |
| `--split` | TEXT | Split (default: train, required if using run ID) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

```
📋 Manifest Details: run_20241021_120000

URI: ocean://staging/training-data/train/manifests/run_20241021_120000.jsonl
Created: 2024-10-21 12:00:00
Dataset: training-data (train)
Query: min_score>=9.5 AND agent_name='longcut'

📊 Statistics:
   Entries: 5,000
   Total size: 245.32 MB
   Unique tasks: 850

📁 By Source:
   spreadsheet: 3,000
   excel: 2,000

🤖 By Model:
   claude-3-5-sonnet: 4,500
   claude-3-opus: 500

📈 Score Distribution:
   Score 9.5: 2,000 entries
   Score 9.6: 1,500 entries
   Score 9.7: 800 entries
   Score 9.8: 500 entries
   Score 9.9: 150 entries
   Score 10.0: 50 entries
```

### Details Included

- **Basic Info**: URI, creation time, dataset, split, query
- **Statistics**: Total entries, size, unique tasks
- **Breakdowns**:
  - By source (spreadsheet, excel, etc.)
  - By model (claude-3-5-sonnet, etc.)
  - Score distribution
  - By task (if applicable)

## Common Workflows

### Discover Available Data

```bash
# 1. List all datasets
ocean list datasets

# 2. Explore manifests for a dataset
ocean list manifests --dataset training-data

# 3. Inspect specific manifest
ocean list manifest-details run_20241021_120000 --dataset training-data
```

### Compare Manifests

```bash
# List all manifests for dataset
ocean list manifests --dataset training-data --format json > manifests.json

# Parse with jq
cat manifests.json | jq '.[] | {run_id, entries: .entry_count, size: .total_size_mb}'

# Compare two manifests
ocean list manifest-details run_20241021_120000 --dataset training-data > manifest_v1.txt
ocean list manifest-details run_20241020_153000 --dataset training-data > manifest_v2.txt
diff manifest_v1.txt manifest_v2.txt
```

### Find Latest Manifest

```bash
# Get latest manifest for dataset
ocean list manifests --dataset training-data --format json \
  | jq 'sort_by(.created_at) | reverse | .[0]'
```

### Audit Dataset Composition

```bash
# Get detailed breakdown
ocean list manifest-details run_20241021_120000 --dataset training-data

# Check source distribution
ocean list manifest-details run_20241021_120000 --dataset training-data \
  | grep "By Source:" -A 10

# Check model distribution
ocean list manifest-details run_20241021_120000 --dataset training-data \
  | grep "By Model:" -A 10
```

### Track Dataset Growth

```bash
# List all manifests with creation dates
ocean list manifests --dataset training-data --format json \
  | jq '.[] | {created: .created_at, entries: .entry_count}'

# Get total entries over time
ocean list manifests --dataset training-data --format json \
  | jq 'group_by(.created_at | split("T")[0]) | map({date: .[0].created_at | split("T")[0], total: map(.entry_count) | add})'
```

## URI Resolution

Manifest identifiers can be specified as:

### Full Ocean URI

```bash
ocean list manifest-details \
  ocean://staging/training-data/train/manifests/run_20241021_120000.jsonl
```

### Run ID with Dataset

```bash
ocean list manifest-details run_20241021_120000 \
  --dataset training-data \
  --split train
```

**Resolution**: CLI constructs full URI from components:
```
run_20241021_120000 + --dataset training-data + --split train
  ↓
ocean://staging/training-data/train/manifests/run_20241021_120000.jsonl
```

**Implementation**: [commands_list.py:172-184](../../cli/commands_list.py#L172-L184)

## Output Formats

### Table Format

- **Rich formatting**: Colors, borders, aligned columns
- **Compact**: Fits in terminal width
- **Human-readable**: Easy to scan visually

### JSON Format

- **Machine-readable**: Parse with `jq`, Python, etc.
- **Complete**: All fields included
- **Scriptable**: Use in pipelines and automation

### Detailed Format

- **Multi-line**: One manifest per block
- **Comprehensive**: Shows all metadata
- **Query info**: Includes selection criteria

### Manifest Not Found

```bash
$ ocean list manifest-details nonexistent --dataset training-data
❌ Error: Manifest not found

📍 Resolved to: ocean://staging/training-data/train/manifests/nonexistent.jsonl
```

### Missing Dataset Option

```bash
$ ocean list manifest-details run_20241021_120000
❌ Error: --dataset is required when using run ID
```

### No Manifests Found

```bash
$ ocean list manifests --dataset nonexistent-dataset
No manifests found
```

## Performance Notes

- **Listing datasets**: Scans cloud storage directory structure (fast)
- **Listing manifests**: Lists files in dataset directories (fast)
- **Manifest details**: Downloads and parses full manifest file (slower for large manifests)

**Tip**: Use `--dataset` and `--split` filters to narrow results and improve performance.

## Related Commands

- **[ocean select](./commands-select.md)** - Create new manifests
- **[ocean process](./commands-process.md)** - Process manifest data
- **[ocean db](./commands-db.md)** - Query source data

## SDK Integration

All list commands use DatasetManager:

**Implementation**: [commands_list.py:27](../../cli/commands_list.py#L27)

```python
with Ocean(profile=profile, config_path=config) as ocean:
    dm = DatasetManager(ocean.config, ocean.profile)
    datasets = dm.list_datasets()
```

**See Also**:
- [DatasetManager](../core/dataset-management.md) - SDK dataset operations
- [Ocean URI System](../core/README.md#ocean-uri-system) - URI structure
- [Filesystem Operations](../core/filesystem.md) - Low-level file access
