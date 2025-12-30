# Chart Benchmark V1

Scoring utilities for the Chart Benchmark - evaluating AI agent performance on Excel charting tasks.

## Quick Start

```bash
cd research-infra/data

# Score a benchmark run
python -m src.chart_benchmark.verifier_chart --benchmark-id benchmark_20251226_abc123

# Score a single task
python -m src.chart_benchmark.verifier_chart --task h15 --agent-output /path/to/output.xlsx

# Upload tasks to benchmark site (uses generic upload script)
python -m scripts.api.tasks_upload --dir ../../shortcut-data/data/sources/chart_benchmark/v1 --execute

# Run integration tests (requires headless server)
HEADLESS_SERVER=http://localhost:3000 pytest src/chart_benchmark/tests/ -v
```

## Overview

| Metric | Value |
|--------|-------|
| Total Tasks | 16 |
| Scoring | 50% Property + 50% Data |

---

## Module Structure

The chart benchmark code is split into focused modules:

```
data/src/chart_benchmark/
├── __init__.py             # Package exports
├── extraction.py           # Chart extraction via headless SpreadJS (~470 lines)
├── scoring.py              # Property & data scoring logic (~540 lines)
├── verifier_chart.py       # CLI, orchestration, benchmark API (~720 lines)
├── chart_benchmark_v1.json # Expected properties for all 16 tasks
└── README.md               # This file

data/src/chart_benchmark/tests/
├── __init__.py             # Package marker
├── conftest.py             # Pytest fixtures (server check, local fixtures)
├── test_extraction.py      # Integration tests for chart extraction
└── fixtures/               # Test xlsx files (self-contained, no external deps)
```

### Module Responsibilities

| Module | Purpose |
|--------|---------|
| `extraction.py` | SpreadJS communication, JS extraction code, `extract_chart_data()` |
| `scoring.py` | All matchers, `score_properties()`, `score_data()`, `score_chart()` |
| `verifier_chart.py` | CLI, benchmark API, task finding, orchestration |

### Programmatic Usage

```python
# Extract chart data from Excel
from chart_benchmark.extraction import extract_chart_data

result = extract_chart_data(Path("output.xlsx"))
print(f"Found {result['totalCharts']} charts")

# Score a chart against expected properties
from chart_benchmark.scoring import score_chart

score = score_chart(
    actual_chart=result["charts"][0],
    golden_chart=golden_result["charts"][0],
    expected_props={"chartType": "scatter", "seriesCount": 2},
)
print(f"Final score: {score['final_score']}/10")
```

---

## How It Works

### Chart Extraction

Both property and data scoring rely on **Headless SpreadJS** to extract chart information from Excel files. The `extract_chart_data()` function uploads an Excel file to a headless SpreadJS server and executes JavaScript code to inspect the workbook's chart objects.

A single extraction call returns:
```json
{
  "totalCharts": 1,
  "charts": [{
    "chartType": 12,
    "chartTypeName": "ColumnClustered",
    "title": "Monthly Revenue",
    "seriesCount": 2,
    "series": [
      {"name": "Revenue", "values": [425, 380, 510, ...]},
      {"name": "Profit %", "values": [32.5, 28.2, 35.8, ...]}
    ],
    "legend.visible": true,
    "legend.position": "right",
    "yAxis.min": 0,
    "yAxis.max": 1000,
    "yAxis.title": "Revenue ($K)"
  }]
}
```

This extraction is used for both:
1. **Property scoring** - Compare chart type, title, axis config, legend settings against expected values
2. **Data scoring** - Compare series values against the golden file's series values

### Scoring Flow

```
Agent Output (xlsx)  ──→  Headless SpreadJS  ──→  Extracted Properties + Data
                                                          │
Golden File (xlsx)   ──→  Headless SpreadJS  ──→  Extracted Data
                                                          │
                                                          ▼
                                             ┌─────────────────────────┐
                                             │   Property Matching     │
                                             │   (vs chart_benchmark   │
                                             │        _v1.json)        │
                                             │   → Property Score      │
                                             ├─────────────────────────┤
                                             │   Data Matching         │
                                             │   (vs golden.xlsx)      │
                                             │   → Data Score          │
                                             └─────────────────────────┘
                                                          │
                                                          ▼
                                             Final = 50% Prop + 50% Data
```

---

## Repository Structure

Chart Benchmark spans two repositories:

### research-infra (this repo)
```
data/
├── src/chart_benchmark/
│   ├── __init__.py             # Package exports
│   ├── extraction.py           # Chart extraction via SpreadJS
│   ├── scoring.py              # Property & data scoring
│   ├── verifier_chart.py       # CLI and orchestration
│   ├── chart_benchmark_v1.json # Expected properties for all tasks
│   └── README.md               # This file
├── src/chart_benchmark/tests/
│   ├── __init__.py             # Package marker
│   ├── conftest.py             # Test fixtures
│   ├── test_extraction.py      # Extraction integration tests
│   └── fixtures/               # Test xlsx files
└── scripts/api/
    └── tasks_upload.py         # Generic task upload script
```

### shortcut-data (task data)

Task data files follow the standard benchmark pattern:
```
data/sources/chart_benchmark/v1/
└── {task_name}/
    ├── prompt.txt   # Task description (uploaded to benchmark site)
    ├── tags.txt     # Comma-separated tags (uploaded)
    ├── init.xlsx    # Initial file for agent (uploaded)
    └── golden.xlsx  # Expected output (uploaded)
```

**Note:** Expected chart properties for scoring are stored in `chart_benchmark_v1.json` in this repo, NOT in shortcut-data. This keeps chart-specific scoring logic separate from the generic task data.

---

## chart_benchmark_v1.json

This file contains expected chart properties and scoring weights for all tasks. Example entry:

```json
{
  "id": "h15_trendline",
  "metadata": {
    "expected_properties": {
      "chartType": "scatter",
      "title": "Revenue vs Marketing Spend",
      "trendline": { "type": "linear", "visible": true },
      "seriesCount": 1
    },
    "scoring": {
      "property_weight": 0.5,
      "data_weight": 0.5
    }
  }
}
```

To add a new task, append an entry to this JSON array.

---

## Setup

### 1. Clone Both Repositories

```bash
# Both repos should be in the same parent directory
~/Documents/dev/
├── research-infra/
└── shortcut-data/
```

The scripts automatically find `shortcut-data` relative to `research-infra`. Alternatively, set the `SHORTCUT_DATA_PATH` environment variable.

### 2. Environment Variables

```bash
# Optional: Override default server URL
export HEADLESS_SERVER=http://localhost:3000

# Optional: Override shortcut-data location
export SHORTCUT_DATA_PATH=/path/to/shortcut-data

# Required for benchmark API access
export BENCHMARK_API_KEY=your_api_key
```

### 3. Verify Setup

```bash
cd research-infra/data
python -m scripts.api.tasks_upload --dir ../../shortcut-data/data/sources/chart_benchmark/v1
```

Expected output: `Found 16 task directories` with valid tasks listed.

---

## Testing

### Integration Tests

Integration tests verify chart extraction works end-to-end with real Excel files:

```bash
cd research-infra/data

# Run all integration tests (requires headless server)
HEADLESS_SERVER=http://localhost:3000 pytest src/chart_benchmark/tests/ -v

# Tests auto-skip if server unavailable
pytest src/chart_benchmark/tests/ -v
```

Test coverage includes:
- Basic extraction structure validation
- Chart type detection
- Series data extraction
- Axis property extraction
- Multi-chart handling
- Special features (secondary axis, log scale)

---

## Scoring

### Unified Scorer

All tasks are scored by `verifier_chart.py`:

```
Final Score = (Property Score × 50%) + (Data Score × 50%)
```

### Property Scoring (50%)

Compares extracted chart properties against `expected_properties` in `chart_benchmark_v1.json`:

| Property | Matcher | Weight |
|----------|---------|--------|
| `chartType` | Family matching (column/bar, scatter/line) | 2 |
| `title` | Fuzzy keyword matching | 1 |
| `seriesCount` | Greater-than-or-equal | 1 |
| `legend.visible` | Boolean | 1 |
| `legend.position` | Exact string | 1 |
| `yAxis.min/max` | Numeric with tolerance | 1 |

### Data Scoring (50%)

Compares agent output series data against golden file:

1. Extract all series from both agent output and golden file
2. For each golden series, find best-matching agent series (order-independent)
3. Compare values cell-by-cell with 1% tolerance
4. Score = (matched cells / expected cells) × 10

---

## Baseline Results

From benchmark run `benchmark_20251226_5c855147`:

| Task | Final | Property | Data |
|------|-------|----------|------|
| h8_cross_sheet_data | **10.0** | 10.0 | 10.0 |
| h17_error_bars | **9.0** | 8.0 | 10.0 |
| h15_trendline | **8.6** | 7.1 | 10.0 |
| h14_negative_values | **8.3** | 6.7 | 10.0 |
| h6_series_names | **8.3** | 6.7 | 10.0 |
| h17_fix_data_range | **8.1** | 6.2 | 10.0 |
| h2_trendline_forecast | **7.9** | 5.7 | 10.0 |
| h18_smooth_lines | **7.9** | 5.7 | 10.0 |
| h16_log_scale | 5.4 | 5.7 | 5.0 |
| h5_axis_range | 5.4 | 5.0 | 5.7 |
| h11_multi_chart | 5.0 | 0.0 | 10.0 |
| h7_data_labels | 4.0 | 8.0 | 0.0 |
| h20_combo_chart | 3.8 | 2.5 | 5.0 |
| h19_display_units | 3.3 | 6.7 | 0.0 |
| h9_large_dataset | 1.8 | 3.3 | 0.3 |
| h1_combo_dual_axis | 0.6 | 1.2 | 0.0 |

**Average: 6.24/10**

---

## Adding a New Task

1. **Add task files** to shortcut-data:
   ```
   shortcut-data/data/sources/chart_benchmark/v1/{task_name}/
   ├── prompt.txt   # Task description
   ├── tags.txt     # Include "chart_benchmark_v1" and "creation" or "modification"
   ├── init.xlsx    # Initial Excel file
   └── golden.xlsx  # Expected output with correct chart
   ```

2. **Add scoring config** to `chart_benchmark_v1.json`:
   ```json
   {
     "id": "{task_name}",
     "expected_properties": {
       "chartType": "...",
       "title": "...",
       ...
     },
     "scoring": {
       "property_weight": 0.5,
       "data_weight": 0.5
     }
   }
   ```

3. **Upload to benchmark site**:
   ```bash
   cd research-infra/data
   python -m scripts.api.tasks_upload --dir ../../shortcut-data/data/sources/chart_benchmark/v1 --execute
   ```

---

## Troubleshooting

### "No module named 'shortcut_sdk'"

Use the research-infra venv:
```bash
cd research-infra/data
source ../.venv/bin/activate
python -m src.chart_benchmark.verifier_chart ...
```

### "Task not found"

Ensure shortcut-data is cloned and in the correct location:
```bash
ls ../../shortcut-data/data/sources/chart_benchmark/v1/
```

### API Timeouts

The benchmark API and Headless SpreadJS may have cold start delays. The scorer uses 60s timeouts for extraction.

### Integration Tests Skipped

If tests are skipped with "Headless SpreadJS server not available":
1. Start a local headless server, or
2. Set `HEADLESS_SERVER` to a running instance
