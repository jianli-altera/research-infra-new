# Release Verification Guide

This guide walks through how to run the release verification script to analyze benchmark performance across all 4 verification metrics (accuracy, hardcodes, overwriting, placement).

## Prerequisites

- Git
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager

## Step 1: Install uv (if not already installed)

```bash
# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Or via Homebrew
brew install uv

# Or via pip
pip install uv
```

## Step 2: Clone the Repository

```bash
git clone https://github.com/lyfegame/research-infra.git
cd research-infra
```

## Step 3: Set Up Development Environment

```bash
# Create virtual environment
uv venv

# Activate virtual environment
source .venv/bin/activate  # On macOS/Linux
# OR
.venv\Scripts\activate     # On Windows

# Install dependencies
uv sync
```

This will install all required packages including the benchmarking tools and verification libraries.

## Step 4: Run the Release Verification Script

```bash
uv run -m data.scripts.release.verify_benchmark <benchmark_id>
```

**Example:**
```bash
uv run -m data.scripts.release.verify_benchmark benchmark_20251117_215310_9d1c06f0
```

## What the Script Does

The script performs 4 steps automatically for any benchmark run:

1. **Downloads benchmark outputs** - Fetches all task outputs from the specified benchmark run
2. **Downloads reference tasks** - Gets the corresponding task definitions (e.g., pv_release_v21 tasks) for verification. These are cached locally after the first run
3. **Runs all verifiers** - Evaluates outputs against the golden reference files using 4 metrics:
   - **Accuracy** - Correctness of the output values compared to golden data
   - **Hardcodes** - Detects hardcoded values instead of formulas
   - **Overwriting** - Checks if agent overwrote existing data inappropriately
   - **Placement** - Verifies data is placed in correct cells
4. **Extracts durations** - Analyzes task execution timing and performance

## Output Files

Results are saved to `local_data/<benchmark_id>/`:

### Main Output Files

1. **`_verification.json`** - Complete verification results
   - Overall statistics (total, verified, failed)
   - Per-verifier averages
   - Individual task scores for all 4 metrics

2. **`_task_durations.csv`** - Timing analysis
   - Duration in milliseconds, seconds, and minutes
   - Status (completed/failed)
   - Verification scores per run

3. **Task output directories** - `v21_<task_name>_run_X/`
   - Contains agent output Excel files

### Generate Summary Reports

After running the script, you can generate additional summaries:

#### Task Accuracy Summary (CSV)

```bash
python -c "
import json, csv
from collections import defaultdict

with open('local_data/<benchmark_id>/_verification.json') as f:
    data = json.load(f)

task_scores = defaultdict(list)
for result in data['results']:
    task_id = result['task_id']
    base_task = '_'.join(task_id.split('_')[:-2])
    run_num = task_id.split('_')[-1]
    accuracy = result['scores'].get('accuracy')
    if accuracy is not None:
        task_scores[base_task].append((run_num, accuracy))

task_data = []
for task, scores in task_scores.items():
    scores.sort(key=lambda x: x[0])
    run_scores = [s[1] for s in scores]
    avg = sum(run_scores) / len(run_scores)
    task_data.append((task, run_scores, avg))

task_data.sort(key=lambda x: x[2])

with open('local_data/<benchmark_id>/task_accuracy_summary.csv', 'w', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['Rank', 'Task', 'Run_1', 'Run_2', 'Run_3', 'Average'])
    for i, (task, scores, avg) in enumerate(task_data, 1):
        writer.writerow([i, task, f'{scores[0]:.4f}', f'{scores[1]:.4f}', f'{scores[2]:.4f}', f'{avg:.4f}'])

print('Saved to: local_data/<benchmark_id>/task_accuracy_summary.csv')
"
```

Replace `<benchmark_id>` with your actual benchmark ID.

## Example Output

```
[2025-11-17 14:22:11] [INFO] Benchmark ID: benchmark_20251117_215310_9d1c06f0
[2025-11-17 14:22:11] [INFO] Output directory: local_data/benchmark_20251117_215310_9d1c06f0
...
[2025-11-17 14:26:53] [INFO] Verification complete!
[2025-11-17 14:26:53] [INFO] Results saved to:
[2025-11-17 14:26:53] [INFO]   - local_data/.../verification.json
[2025-11-17 14:26:53] [INFO]   - local_data/.../_task_durations.csv
```

### Sample Verification Summary

```json
{
  "run_id": "benchmark_20251117_215310_9d1c06f0",
  "total": 198,
  "verified": 198,
  "failed": 0,
  "verifiers": {
    "accuracy": {
      "count": 198,
      "avg": 0.523,
      "min": 0.0,
      "max": 1.0
    },
    "hardcodes": {
      "count": 183,
      "avg": 0.771,
      "min": 0.0,
      "max": 1.0
    },
    "overwriting": {
      "count": 180,
      "avg": 0.972,
      "min": 0.0,
      "max": 1.0
    },
    "placement": {
      "count": 180,
      "avg": 0.931,
      "min": 0.0,
      "max": 1.0
    }
  }
}
```

## Troubleshooting

### Authentication Issues

If you encounter authentication errors, check that you have proper API access configured in `data/src/core/config.py`.

### Missing Dependencies

If packages are missing:
```bash
uv sync --refresh
```

### Cache Issues

To re-download reference tasks (clears the cached task definitions):
```bash
rm -rf local_data/<task_tag>
# Example: rm -rf local_data/pv_release_v21
```

## Script Location

The verification script is located at:
- Main script: `data/scripts/release/verify_benchmark.py`
- Utilities: `data/scripts/release/utils.py`

## Additional Resources

- [Main README](README.md) - Repository overview
- [Agent Guide](AGENT_GUIDE.md) - Complete codebase navigation
- [Benchmarking README](benchmarking/README.md) - Benchmarking system details
