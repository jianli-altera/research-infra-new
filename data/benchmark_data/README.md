# Benchmark Score Analysis

This directory contains tools and data for analyzing benchmark scores from the `api-user` benchmark runs on `pv_release_v21` tasks.

## Overview

The analysis pipeline:
1. **Fetches** benchmark run data from the Benchmark API
2. **Stores** raw data in parquet format for efficient processing
3. **Visualizes** score distributions, task performance, and trends
4. **Applies** outlier removal (Z-score > 2) to filter anomalous runs

## Directory Structure

```
benchmark_data/
├── README.md                          # This file
├── 2025-12-09_to_2025-12-16/          # Time-ranged analysis folder
│   ├── benchmark_runs.parquet         # Run-level data
│   ├── task_scores.parquet            # Per-task scores
│   ├── task_statistics.csv            # Computed statistics
│   └── plots/                         # Generated visualizations
│       ├── task_score_boxplot.png
│       ├── task_score_boxplot_stats.png
│       ├── task_classification_scatter.png
│       ├── anomaly_reference_top30.png
│       ├── anomaly_reference_bottom30.png
│       └── score_over_time.png
└── [future date ranges]/              # Additional analyses
```

## Scripts

### 1. Fetch Benchmark Scores
**Script:** `data/scripts/fetch_benchmark_scores.py`

Fetches benchmark run data from the API and saves to parquet files.

**Configuration** (at top of file):
```python
START_DATE = datetime(2025, 12, 9, ...)   # Start of date range
END_DATE = datetime(2025, 12, 16, ...)    # End of date range
TARGET_USER = "api-user"                   # User who ran benchmarks
TARGET_TAG = "pv_release_v21"              # Task set tag
```

**Usage:**
```bash
# Set API key (required)
export BENCHMARK_API_KEY=<your-api-key>

# Run the script
uv run python -m data.scripts.fetch_benchmark_scores
```

**Output:**
- `benchmark_runs.parquet` - Run-level metadata (run_id, timestamp, status, avg_score)
- `task_scores.parquet` - Per-task scores for each run

### 2. Example Analysis (Reference Code)
**Script:** `data/scripts/example_analysis.py`

Contains 8 examples showing how to work with the data:

1. **Basic Statistics** - Load data, compute per-task stats
2. **Time Series** - Daily score trends
3. **Task Comparison** - Compare specific tasks side-by-side
4. **Heatmap** - Score heatmap by task and day
5. **Variance Analysis** - Find most/least variable tasks
6. **Run-Level Analysis** - Analyze benchmark runs
7. **Custom Filtering** - Filter by date, keyword, performance
8. **Export** - Export to CSV, JSON, pivot tables

**Usage:**
```bash
uv run python -m data.scripts.example_analysis
```

### 3. Visualize Scores
**Script:** `data/scripts/visualize_benchmark_scores.py`

Generates visualizations from the fetched data.

**Configuration** (at top of file):
```python
DATA_DIR = Path(...) / "benchmark_data" / "2025-12-09_to_2025-12-16"
```

**Usage:**
```bash
uv run python -m data.scripts.visualize_benchmark_scores
```

**Output plots:**

| Plot | Description |
|------|-------------|
| `task_score_boxplot.png` | Box plots showing score distribution per task |
| `task_score_boxplot_stats.png` | Box plots with numeric stats (Mean, P25-P75) |
| `task_classification_scatter.png` | 2D scatter: mean vs std, showing consistency |
| `anomaly_reference_top30.png` | Score ranges for best 30 tasks |
| `anomaly_reference_bottom30.png` | Score ranges for worst 30 tasks |
| `score_over_time.png` | Overall score trend over the time range |

## Data Schema

### benchmark_runs.parquet
| Column | Type | Description |
|--------|------|-------------|
| benchmark_run_id | string | Unique run identifier |
| created_at | datetime | When the run started |
| status | string | Run status (completed, running, etc.) |
| agent_commit_id | string | Git commit of the agent |
| created_by | string | User who started the run |
| agent_server_url | string | Agent server URL |
| avg_programmatic_score | float | Run-level average score |
| total_executions | int | Number of task executions |

### task_scores.parquet
| Column | Type | Description |
|--------|------|-------------|
| benchmark_run_id | string | Run this score belongs to |
| created_at | datetime | Run timestamp |
| task_id | string | Task identifier (e.g., v21_task_name) |
| avg_programmatic_score | float | Score for this task (0-10) |
| accuracy_avg/min/max | float | Accuracy verifier scores |
| spreadsheet_avg/min/max | float | Spreadsheet verifier scores |

## Outlier Removal Policy

The visualization script removes outliers using **Z-score > 2** per task:
- For each task, compute mean and std of scores
- Remove scores where |Z| > 2 (beyond 2 standard deviations)
- Removes ~3.7% of data (anomalous runs like infrastructure failures)

This can be disabled by calling `load_data(remove_outliers=False)`.

## Running a New Analysis

To analyze a different time range:

1. **Edit `fetch_benchmark_scores.py`:**
   ```python
   START_DATE = datetime(2025, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
   END_DATE = datetime(2025, 12, 8, 23, 59, 59, tzinfo=timezone.utc)
   ```

2. **Run the fetch script:**
   ```bash
   uv run python -m data.scripts.fetch_benchmark_scores
   ```
   This creates a new folder `benchmark_data/2025-12-01_to_2025-12-08/`

3. **Edit `visualize_benchmark_scores.py`:**
   ```python
   DATA_DIR = Path(...) / "benchmark_data" / "2025-12-01_to_2025-12-08"
   ```

4. **Run the visualization script:**
   ```bash
   uv run python -m data.scripts.visualize_benchmark_scores
   ```

## Key Insights (2025-12-09 to 2025-12-16)

**Data summary:**
- 130 benchmark runs (98 completed)
- 7,560 task score records (7,282 after outlier removal)
- 66 tasks in pv_release_v21
- Overall average score: ~6.2

**Task categories:**

| Category | Examples | Characteristics |
|----------|----------|-----------------|
| Consistently Good | `is_only_30_min_3_statements_model`, `knowbe4_precedent_transactions` | Mean >9, Std <1 |
| Consistently Bad | `privateco_turn9_creation`, `bonds_callsputs_simple` | Mean <1, Std <0.5 |
| High Variance | `target_corporation_annual_report`, `cre_waterfall` | Std >3, unpredictable |

## API Reference

The scripts use the Benchmark API:
- **Base URL:** `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`
- **Auth:** `Authorization: ApiKey <key>`
- **Key endpoints:**
  - `GET /v1/benchmark-runs?created_by=<user>` - List runs
  - `GET /v1/benchmark-runs/{run_id}` - Get run details with task scores
