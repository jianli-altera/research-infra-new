# Scripts Directory

Organized utility scripts for benchmark API operations, data analysis, and verification.

## Directory Structure

```
scripts/
├── api/                      # Benchmark API operations
│   ├── tasks_cleanup.py      # Delete tasks by tags
│   ├── tasks_count_by_tag.py # Count tasks with specific tag
│   ├── tasks_delete_unlabeled.py # Delete tasks without tags
│   ├── tasks_download_by_tags.py # Download tasks filtered by tags
│   ├── tasks_list_unlabeled.py   # List tasks without tags
│   ├── runs_download_and_verify.py # Download run outputs and verify
│   └── runs_download_outputs.py    # Download run outputs only
├── analysis/                 # Data analysis scripts
│   ├── aggregate_passing_tasks.py  # Aggregate passing tasks from runs
│   ├── analyze_success_rates.py    # Analyze task success rates
│   ├── compare_runs.py             # Compare two benchmark runs
│   └── count_discard_queries.py    # Count discarded tasks
└── verification/             # Verification utilities
    ├── check_ssb_dataset.py  # Check SSB dataset for issues
    └── verify_ssb_task.py    # Verify single SSB task
```

## Usage

All scripts use the `uv run -m` pattern for execution:

### API Operations

**Download tasks by tags:**
```bash
uv run -m scripts.api.tasks_download_by_tags programmatically_verifiable_tasks
uv run -m scripts.api.tasks_download_by_tags --require-all-tags tag1 tag2
uv run -m scripts.api.tasks_download_by_tags --output-dir custom/path tag1
```

**Count tasks:**
```bash
uv run -m scripts.api.tasks_count_by_tag
# Edit tag in script before running
```

**Cleanup tasks:**
```bash
uv run -m scripts.api.tasks_cleanup
# Edit tags in script before running
```

**List/delete unlabeled tasks:**
```bash
uv run -m scripts.api.tasks_list_unlabeled
uv run -m scripts.api.tasks_delete_unlabeled
```

**Download and verify runs:**
```bash
uv run -m scripts.api.runs_download_and_verify BENCHMARK_ID TASKS_DIR
uv run -m scripts.api.runs_download_and_verify --output-dir custom/path BENCHMARK_ID TASKS_DIR
```

### Analysis

**Analyze success rates:**
```bash
uv run -m scripts.analysis.analyze_success_rates path/to/scores.csv
```

**Compare runs:**
```bash
uv run -m scripts.analysis.compare_runs
# Edit run paths in script before running
```

**Count discard queries:**
```bash
uv run -m scripts.analysis.count_discard_queries path/to/step2_refinement
```

### Verification

**Check SSB dataset:**
```bash
uv run -m scripts.verification.check_ssb_dataset
```

**Verify SSB task:**
```bash
uv run -m scripts.verification.verify_ssb_task
# Edit task_id and paths in script before running
```

## Naming Conventions

**API scripts:**
- `tasks_*` - Operations on tasks (upload, download, tag management)
- `runs_*` - Operations on benchmark runs (download outputs, verify)

**Analysis scripts:**
- Descriptive verb_noun pattern (analyze_*, compare_*, count_*)

**Common patterns:**
- All scripts use `uv run -m scripts.{category}.{script_name}`
- Scripts with arguments use argparse
- Scripts with config use hardcoded values at top of main()
- All use structured logging via `src.core.utils.logger`
- API scripts use `BenchmarkAPIClient` from `src.core.benchmark_api.client`

## Migration Notes

**Deleted (obsolete/duplicate):**
- `download_pv_tasks.py` - Duplicate of `tasks_download_by_tags.py`
- `download_metadata_runs.py` - Obsolete
- `test_tag_operations.py` - Test script (move to tests/ if needed)
- `run_all_sources.sh` - Obsolete bash orchestration

**Key changes:**
- All API scripts now use `BenchmarkAPIClient` instead of raw HTTP clients
- Standardized naming: `{category}_{action}.py`
- Removed hardcoded absolute paths
- Added proper usage documentation in docstrings
