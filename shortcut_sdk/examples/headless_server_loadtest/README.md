# Load Testing Guide

This guide explains how to run comprehensive load tests and analyze the results.

## Directory Structure

```
headless_server_loadtest/
├── data/                           # Data files and utilities
│   ├── README_EXECUTE_CODE_REPLAY.md  # Detailed workflow documentation
│   ├── execute_code_traces.json       # Sample trace data
│   ├── extract_execute_code_traces.py # Extract traces from conversations
│   └── replay_execute_code_traces.py  # Replay traces for validation
├── load_test_execute_code.py       # Main load test runner (async)
├── run_load_tests.sh               # Automated test suite script
├── analyze_load_test_results.py    # Results analysis tool
└── README.md                       # This file
```

## Quick Start

### Run Full Load Test (1-60 concurrent sessions)

```bash
# Run the automated test suite
./run_load_tests.sh
```

This will:
- Run 60 tests with 1-60 concurrent sessions
- Save results to `load_test_results/results_{N}_sessions.json`
- Take approximately 2-3 hours to complete
- Include 2-second delays between tests to avoid overwhelming the server

### Run Custom Range

For a custom range (e.g., 1-10 sessions):

```bash
mkdir -p load_test_results

for i in {1..10}; do
    python3 load_test_execute_code.py \
        --input data/execute_code_traces.json \
        --base-url https://shortcut-headless.fly.dev \
        --concurrent-sessions $i \
        --session-start-delay 0.1 \
        --output load_test_results/results_${i}_sessions.json \
        --quiet
    sleep 2
done
```

### Analyze Results

After tests complete, analyze the relationship between load and performance:

```bash
# Generate comprehensive analysis report
python3 analyze_load_test_results.py \
    --input-dir load_test_results \
    --output load_test_analysis.json \
    --export-csv
```

This produces:
- **Terminal report**: Detailed metrics and insights
- **JSON file**: Full analysis data for programmatic use
- **CSV file**: Data points for Excel/graphing tools

## What Gets Analyzed

The analysis script examines:

1. **Optimal Concurrency**: Best throughput with ≥95% success rate
2. **Degradation Point**: Where avg duration increases >50% from baseline
3. **Max Throughput**: Highest traces/second achieved
4. **Success Rates**: Session and trace success percentages
5. **First Failure**: Concurrency level where failures begin
6. **Server Scaling**: How many server instances handled the load
7. **Performance Trends**: Duration and throughput changes across load levels

## Sample Output

```
======================================================================
LOAD TEST ANALYSIS REPORT
======================================================================

Total tests:       60
Concurrency range: 1 - 60 sessions

======================================================================
KEY INSIGHTS
======================================================================

✓ Optimal concurrency: 25 sessions
  Throughput at optimal: 15.2 traces/sec

⚠ Performance degradation starts at: 30 sessions

📊 Max observed throughput: 18.5 traces/sec
✓ Average success rate: 98.5%
✗ First failure at: 45 concurrent sessions

======================================================================
DETAILED METRICS BY CONCURRENCY
======================================================================

Sessions  Avg Duration      Min      Max  Throughput  Success
                  (ms)     (ms)     (ms)      (tr/s)     Rate
----------------------------------------------------------------------
       1        750.00      750      750        2.67   100.0%
       2        825.50      780      871        4.85   100.0%
       3       1050.33      720     1290        5.71   100.0%
     ...
      25       2100.00     1800     2500       15.20   100.0%
      30       2850.00     2100     3200       14.50    99.0%
     ...
```

## Understanding the Metrics

### Avg Session Duration
- **Lower is better** for individual session performance
- **Expected to increase** with more concurrent sessions (resource contention)
- **Sharp increases** indicate server bottlenecks

### Throughput (traces/second)
- **Higher is better** for overall system capacity
- Should **increase linearly** with concurrency up to a point
- **Plateaus or decreases** indicate saturation

### Success Rate
- **100% is ideal**
- **<95%** indicates system stress
- **First failures** mark the reliability threshold

### Server Distribution
- Shows Fly.io auto-scaling behavior
- More servers = system is scaling out to handle load
- Uneven distribution may indicate load balancing issues

## Tips for Running Tests

1. **Start small**: Test 1-10 sessions first to verify setup
2. **Monitor costs**: Each session creates a Fly.io instance
3. **Off-peak testing**: Run during low-traffic periods
4. **Incremental runs**: Can stop and restart at any point
5. **Save results**: Results are cumulative - partial runs are still useful

## Customizing Tests

### Test with Specific Traces

Use `--trace-indices` to test specific code patterns:

```bash
python3 load_test_execute_code.py \
    --input data/execute_code_traces.json \
    --base-url https://shortcut-headless.fly.dev \
    --concurrent-sessions 10 \
    --trace-indices 6 7 8 9 \
    --output quick_test.json
```

### Adjust Session Start Delay

Control ramp-up speed:

```bash
# Slower ramp-up (500ms between starts)
--session-start-delay 0.5

# Faster ramp-up (50ms between starts)
--session-start-delay 0.05

# Simultaneous start (no delay)
--session-start-delay 0
```

### Add Execution Delay

Add pauses between code executions within sessions:

```bash
--execution-delay 0.3  # 300ms between executions
```

## Visualizing Results

The exported CSV can be imported into Excel, Google Sheets, or Python for visualization:

### Python Example

```python
import pandas as pd
import matplotlib.pyplot as plt

# Load data
df = pd.read_csv('load_test_analysis.csv')

# Plot throughput vs concurrency
plt.figure(figsize=(12, 6))
plt.plot(df['concurrent_sessions'], df['traces_per_second'], marker='o')
plt.xlabel('Concurrent Sessions')
plt.ylabel('Throughput (traces/sec)')
plt.title('Load Test: Throughput vs Concurrency')
plt.grid(True)
plt.savefig('throughput_analysis.png')

# Plot avg duration vs concurrency
plt.figure(figsize=(12, 6))
plt.plot(df['concurrent_sessions'], df['avg_session_duration_ms'], marker='o', color='orange')
plt.xlabel('Concurrent Sessions')
plt.ylabel('Avg Session Duration (ms)')
plt.title('Load Test: Response Time vs Concurrency')
plt.grid(True)
plt.savefig('duration_analysis.png')
```

## Detailed Timing Data

When you specify `--output`, the load test automatically exports three files with detailed timing breakdowns:

### 1. Session Timing CSV (`*_session_timing.csv`)

Per-session timing breakdown with:
- `session_creation_ms`: Time to create the session (separate from first trace)
- `first_trace_execution_ms`: Duration of the first trace execution
- `last_trace_execution_ms`: Duration of the last trace execution
- `session_deletion_ms`: Time to delete the session (separate from last trace)
- `start_timestamp` / `end_timestamp`: Absolute timestamps for analysis

**Example:**
```csv
session_index,session_id,server_id,start_timestamp,end_timestamp,session_creation_ms,first_trace_execution_ms,last_trace_execution_ms,session_deletion_ms,total_duration_ms,successful_traces,failed_traces,error
0,107bac73-...,d899452b2e4178,1764144390.35,1764144411.89,20416,855,78,84,21536,2,0,
1,04175402-...,d899452b2e4178,1764144390.45,1764144411.72,19839,906,324,92,21264,2,0,
```

### 2. Trace Timing CSV (`*_trace_timing.csv`)

Per-trace execution timing with:
- `trace_start_timestamp` / `trace_end_timestamp`: Absolute timestamps
- `trace_execution_ms`: Duration of individual trace execution
- `success`: Whether the trace succeeded
- Links to parent session via `session_index` and `session_id`

**Example:**
```csv
session_index,session_id,server_id,trace_index,turn_index,trace_start_timestamp,trace_end_timestamp,trace_execution_ms,success,description,error
0,107bac73-...,d899452b2e4178,0,25,1764144410.77,1764144411.62,855,True,Simple sheet creation test,
0,107bac73-...,d899452b2e4178,1,27,1764144411.72,1764144411.80,78,True,Testing workbook access,
```

### 3. Summary JSON (`*.json`)

High-level metrics including all timing fields in the `session_results` array.

## Using Timing Data for Analysis

The detailed CSV files enable advanced performance analysis:

```python
import pandas as pd

# Load session timing
sessions = pd.read_csv('results_10_sessions_session_timing.csv')

# Analyze session creation overhead
print(f"Avg session creation: {sessions['session_creation_ms'].mean():.0f}ms")
print(f"Avg session deletion: {sessions['session_deletion_ms'].mean():.0f}ms")

# Load trace timing
traces = pd.read_csv('results_10_sessions_trace_timing.csv')

# Analyze trace execution patterns
print(f"Avg trace execution: {traces['trace_execution_ms'].mean():.0f}ms")
print(f"Min trace execution: {traces['trace_execution_ms'].min()}ms")
print(f"Max trace execution: {traces['trace_execution_ms'].max()}ms")

# Find slow traces
slow_traces = traces[traces['trace_execution_ms'] > 1000]
print(f"Traces >1s: {len(slow_traces)}")

# Analyze by session
trace_stats = traces.groupby('session_index')['trace_execution_ms'].agg(['mean', 'min', 'max'])
print(trace_stats)
```

## Files Created

```
load_test_results/
├── results_1_sessions.json
├── results_1_sessions_session_timing.csv
├── results_1_sessions_trace_timing.csv
├── results_2_sessions.json
├── results_2_sessions_session_timing.csv
├── results_2_sessions_trace_timing.csv
├── ...
└── results_60_sessions.json

load_test_analysis.json       # Full analysis results
load_test_analysis.csv         # Data for graphing
```

## Troubleshooting

**Tests timing out**: Increase server capacity or reduce concurrency
**Connection errors**: Check Fly.io status and rate limits
**Inconsistent results**: Add longer delays between tests
**Memory issues**: Run tests in smaller batches (e.g., 1-20, 21-40, 41-60)
