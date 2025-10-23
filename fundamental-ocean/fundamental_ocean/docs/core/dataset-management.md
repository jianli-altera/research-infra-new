# Dataset Management

List, inspect, and manage datasets and manifests in Ocean.

## Overview

The `DatasetManager` class provides operations for discovering and inspecting datasets and manifests in the Ocean data lake. It offers a high-level view of what data is available, including statistics and metadata.

**Implementation**: [dataset_manager.py](../../core/dataset_manager.py)

## DatasetManager Class

### Initialization

**Implementation**: [dataset_manager.py:43-54](../../core/dataset_manager.py#L43-L54)

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

# Use default configuration and profile
dm = DatasetManager()

# Use specific profile
dm = DatasetManager(profile="dev")

# Use custom configuration
from fundamental_ocean.core.config import OceanConfig
from pathlib import Path
config = OceanConfig.load(Path("./my-config.toml"))
dm = DatasetManager(config=config, profile="prod")
```

## Data Models

### DatasetInfo

**Purpose**: Information about a dataset
**Implementation**: [dataset_manager.py:14-24](../../core/dataset_manager.py#L14-L24)

```python
@dataclass
class DatasetInfo:
    name: str                          # Dataset name
    splits: List[str]                  # Available splits (train/test/val)
    manifest_count: int                # Number of manifests
    total_entries: int                 # Total entries across all manifests
    total_size_mb: float              # Total size in megabytes
    created_at: Optional[datetime]    # Latest manifest creation time
    latest_manifest: Optional[str]    # URI of latest manifest
```

**Returns**: List of `DatasetInfo` objects

**Output**:
```
Dataset: training-data
  Splits: train, test
  Manifests: 5
  Total entries: 10,000
  Total size: 2048.50 MB
  Latest: 2024-10-21 12:00:00

Dataset: high-quality-sft
  Splits: train
  Manifests: 2
  Total entries: 5,000
  Total size: 1024.25 MB
  Latest: 2024-10-20 10:30:00
```

### list_manifests()

**Purpose**: List manifests, optionally filtered by dataset and split
**Implementation**: [dataset_manager.py:98-173](../../core/dataset_manager.py#L98-L173)

```python
def list_manifests(
    dataset: Optional[str] = None,
    split: Optional[str] = None
) -> List[ManifestInfo]
```

**Parameters**:
- `dataset` - Filter by dataset name (optional)
- `split` - Filter by split (train/test/val) (optional)

**Returns**: List of `ManifestInfo` objects, sorted by creation time (newest first)

### get_manifest_details()

**Purpose**: Get detailed information about a specific manifest
**Implementation**: [dataset_manager.py:231-288](../../core/dataset_manager.py#L231-L288)

```python
def get_manifest_details(manifest_uri: str) -> Dict[str, Any]
```

**Parameters**:
- `manifest_uri` - URI of the manifest file

**Returns**: Dictionary with detailed manifest information

**Response Structure**:
```python
{
    "manifest": "ocean://staging/training-data/train/manifests/run.jsonl",
    "run_id": "run_20241021_120000",
    "created_at": "2024-10-21T12:00:00",
    "dataset": "training-data",
    "split": "train",
    "query": "SELECT * FROM executions WHERE ...",
    "stats": {
        "entry_count": 1000,
        "total_mb": 512.0,
        "avg_entry_mb": 0.512,
        "min_entry_mb": 0.1,
        "max_entry_mb": 2.5
    },
    "breakdown": {
        "by_source": {
            "benchmark_run_123": 600,
            "benchmark_run_456": 400
        },
        "by_task": {
            "Task_01": 100,
            "Task_02": 150,
            "Task_03": 200,
            ...
        },
        "by_model": {
            "claude-3-opus": 500,
            "claude-3-sonnet": 500
        },
        "score_distribution": {
            "9": 400,
            "10": 600
        }
    }
}
```

## Common Workflows

### Discover Available Datasets

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

# List all datasets
datasets = dm.list_datasets()

print(f"Found {len(datasets)} datasets:\n")

for ds in datasets:
    print(f"📊 {ds.name}")
    print(f"   Splits: {', '.join(ds.splits)}")
    print(f"   {ds.total_entries:,} entries ({ds.total_size_mb:.2f} MB)")
    print(f"   {ds.manifest_count} manifest(s)")
    print(f"   Latest: {ds.created_at.strftime('%Y-%m-%d %H:%M')}")
    print()
```

### Find Latest Manifest

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

# Get all manifests for a dataset
manifests = dm.list_manifests(dataset="training-data", split="train")

# Manifests are sorted by created_at (newest first)
if manifests:
    latest = manifests[0]
    print(f"Latest manifest: {latest.uri}")
    print(f"Created: {latest.created_at}")
    print(f"Entries: {latest.entry_count:,}")
    print(f"Run ID: {latest.run_id}")
else:
    print("No manifests found")
```

### Analyze Dataset Composition

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

# Get latest manifest
manifests = dm.list_manifests(dataset="training-data", split="train")
latest_uri = manifests[0].uri

# Get detailed breakdown
details = dm.get_manifest_details(latest_uri)

# Analyze composition
print(f"Dataset: {details['dataset']}")
print(f"Total entries: {details['stats']['entry_count']:,}\n")

print("Composition by Task:")
by_task = details['breakdown']['by_task']
total = sum(by_task.values())
for task, count in sorted(by_task.items(), key=lambda x: x[1], reverse=True)[:10]:
    percentage = (count / total) * 100
    print(f"  {task}: {count:,} ({percentage:.1f}%)")

print("\nComposition by Model:")
by_model = details['breakdown']['by_model']
for model, count in sorted(by_model.items(), key=lambda x: x[1], reverse=True):
    percentage = (count / total) * 100
    print(f"  {model}: {count:,} ({percentage:.1f}%)")

print("\nScore Distribution:")
scores = details['breakdown']['score_distribution']
for score in sorted(scores.keys(), key=int):
    count = scores[score]
    percentage = (count / total) * 100
    bar = '█' * int(percentage / 2)
    print(f"  Score {score}: {bar} {count:,} ({percentage:.1f}%)")
```

### Compare Manifests

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

# Get two manifests to compare
manifests = dm.list_manifests(dataset="training-data", split="train")
manifest_a = manifests[0]
manifest_b = manifests[1]

print(f"Comparing manifests:")
print(f"  A: {manifest_a.created_at} - {manifest_a.entry_count:,} entries")
print(f"  B: {manifest_b.created_at} - {manifest_b.entry_count:,} entries")
print()

# Get details
details_a = dm.get_manifest_details(manifest_a.uri)
details_b = dm.get_manifest_details(manifest_b.uri)

# Compare entry counts
diff = manifest_a.entry_count - manifest_b.entry_count
print(f"Entry count difference: {diff:+,}")

# Compare sizes
size_diff = manifest_a.total_size_mb - manifest_b.total_size_mb
print(f"Size difference: {size_diff:+.2f} MB")

# Compare models
models_a = set(details_a['breakdown']['by_model'].keys())
models_b = set(details_b['breakdown']['by_model'].keys())
print(f"\nModels only in A: {models_a - models_b}")
print(f"Models only in B: {models_b - models_a}")
print(f"Common models: {models_a & models_b}")
```

### Track Dataset Growth

```python
from fundamental_ocean.core.dataset_manager import DatasetManager
import matplotlib.pyplot as plt

dm = DatasetManager()

# Get all manifests for a dataset
manifests = dm.list_manifests(dataset="training-data", split="train")

# Sort by creation time (oldest first)
manifests.sort(key=lambda m: m.created_at)

# Extract data for plotting
dates = [m.created_at for m in manifests]
entry_counts = [m.entry_count for m in manifests]
sizes_mb = [m.total_size_mb for m in manifests]

# Plot growth over time
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

ax1.plot(dates, entry_counts, marker='o')
ax1.set_title("Dataset Entry Count Over Time")
ax1.set_ylabel("Entry Count")
ax1.grid(True)

ax2.plot(dates, sizes_mb, marker='o', color='orange')
ax2.set_title("Dataset Size Over Time")
ax2.set_ylabel("Size (MB)")
ax2.set_xlabel("Date")
ax2.grid(True)

plt.tight_layout()
plt.savefig("dataset_growth.png")
print("Chart saved to dataset_growth.png")
```

## Integration with Ocean SDK

### Via Ocean Class

**Implementation**: [ocean.py](../../core/ocean.py) (DatasetManager not directly exposed)

```python
from fundamental_ocean import Ocean
from fundamental_ocean.core.dataset_manager import DatasetManager

# Get configuration from Ocean
with Ocean() as ocean:
    config = ocean.config
    profile = ocean.profile

# Use with DatasetManager
dm = DatasetManager(config=config, profile=profile)
datasets = dm.list_datasets()
```

### Via CLI

While `DatasetManager` doesn't have direct CLI commands, you can create custom scripts:

```python
#!/usr/bin/env python3
"""List datasets in Ocean."""

from fundamental_ocean.core.dataset_manager import DatasetManager
import sys

def main():
    dm = DatasetManager()

    datasets = dm.list_datasets()

    if not datasets:
        print("No datasets found")
        return

    print(f"{'Dataset':<30} {'Splits':<15} {'Manifests':<10} {'Entries':<15} {'Size (MB)':<12}")
    print("-" * 92)

    for ds in datasets:
        splits_str = ','.join(ds.splits)
        print(f"{ds.name:<30} {splits_str:<15} {ds.manifest_count:<10} {ds.total_entries:<15,} {ds.total_size_mb:<12.2f}")

if __name__ == "__main__":
    main()
```

### 1. Cache Dataset Listings

```python
# ✅ GOOD: Cache expensive operations
from fundamental_ocean.core.dataset_manager import DatasetManager
from functools import lru_cache

@lru_cache(maxsize=1)
def get_datasets():
    dm = DatasetManager()
    return dm.list_datasets()

# Use cached version
datasets = get_datasets()

# ❌ BAD: List repeatedly
dm = DatasetManager()
for i in range(10):
    datasets = dm.list_datasets()  # Slow, repeated GCS calls
```

### 2. Filter Early

```python
# ✅ GOOD: Filter at query time
dm = DatasetManager()
train_manifests = dm.list_manifests(dataset="my-data", split="train")

# ❌ BAD: Filter after fetching all
all_manifests = dm.list_manifests()
train_manifests = [m for m in all_manifests if m.dataset == "my-data" and m.split == "train"]
```

### 3. Handle Missing Data

```python
# ✅ GOOD: Check before accessing
dm = DatasetManager()
manifests = dm.list_manifests(dataset="my-data", split="train")

if not manifests:
    print("No manifests found")
else:
    latest = manifests[0]
    details = dm.get_manifest_details(latest.uri)
    print(f"Latest manifest has {details['stats']['entry_count']} entries")

# ❌ BAD: Assume data exists
manifests = dm.list_manifests(dataset="my-data", split="train")
latest = manifests[0]  # IndexError if no manifests
```

### 4. Use Details for Deep Analysis

```python
# ✅ GOOD: Use get_manifest_details() for analysis
dm = DatasetManager()
manifests = dm.list_manifests(dataset="my-data")
latest = manifests[0]

# Get detailed breakdown
details = dm.get_manifest_details(latest.uri)
by_task = details['breakdown']['by_task']
top_tasks = sorted(by_task.items(), key=lambda x: x[1], reverse=True)[:10]

# ❌ BAD: Parse manifest file manually
import json
from fundamental_ocean.core.filesystem import OceanFilesystem

fs = OceanFilesystem()
content = fs.read_text(latest.uri)
# Manual parsing and analysis...
```

### Missing Dataset

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

manifests = dm.list_manifests(dataset="nonexistent")

if not manifests:
    print("Dataset 'nonexistent' has no manifests")
```

### Invalid Manifest URI

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

try:
    details = dm.get_manifest_details("ocean://invalid/path/manifest.jsonl")
except Exception as e:
    print(f"Error reading manifest: {e}")
```

### Filesystem Errors

```python
from fundamental_ocean.core.dataset_manager import DatasetManager

dm = DatasetManager()

try:
    datasets = dm.list_datasets()
except Exception as e:
    print(f"Error listing datasets: {e}")
    print("Check your configuration and permissions")
```

## Related Documentation

- [Filesystem Operations](./filesystem.md) - Underlying file operations
- [Configuration](./configuration.md) - Profile and storage configuration
- [Ocean Class](./ocean-class.md) - Full Ocean SDK
- [Processing Module](../processing/README.md) - Manifest creation and processing
- [Core Module Overview](./README.md) - Full core module documentation
