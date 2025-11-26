# Execute Code Trace Extraction and Replay

This directory contains scripts to extract `execute_code` traces from LLM conversation logs and replay them using the shortcut_sdk. Also includes a load testing tool for performance testing.

## Overview

The workflow consists of 3-4 steps:

1. **Extract conversation from GCS parquet** → `example.json`
2. **Extract execute_code traces** → `execute_code_traces.json`
3. **Replay traces using shortcut_sdk** → Execute codes on headless server
4. **[Optional] Load test** → Run concurrent sessions for performance testing

## Scripts

### 1. `tools/traces/cli/conversion/parquet_to_json.py`
Extracts conversations from GCS parquet files.

```bash
python3 tools/traces/cli/conversion/parquet_to_json.py \
  --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-24/00-01.parquet \
  --output example.json \
  --min-messages 10
```

**Output:** `example.json` - Full conversation with all turns and tool calls

### 2. `data/extract_execute_code_traces.py`
Extracts all `execute_code` tool calls from a conversation JSON.

```bash
python3 data/extract_execute_code_traces.py \
  --input example.json \
  --output data/execute_code_traces.json
```

**Output:** `execute_code_traces.json` - Contains:
```json
{
  "conversation_id": "...",
  "trace_id": "...",
  "num_execute_code_traces": 23,
  "execute_code_traces": [
    {
      "turn_index": 2,
      "tool_call_id": "toolu_...",
      "code": "async function execute() { ... }",
      "description": "Analyzing the attached workbook structure"
    }
  ]
}
```

### 3. `data/replay_execute_code_traces.py`
Replays execute_code traces using shortcut_sdk's WorkbookClient.

```bash
# Replay all traces (new session per trace)
python3 data/replay_execute_code_traces.py \
  --input data/execute_code_traces.json \
  --base-url http://localhost:3000/api

# Replay with session reuse (faster)
python3 data/replay_execute_code_traces.py \
  --input data/execute_code_traces.json \
  --base-url http://localhost:3000/api \
  --reuse-session

# Replay specific traces only
python3 data/replay_execute_code_traces.py \
  --input data/execute_code_traces.json \
  --trace-indices 0 1 2 \
  --delay 1.0

# Save results to file
python3 data/replay_execute_code_traces.py \
  --input data/execute_code_traces.json \
  --output replay_results.json
```

**Features:**
- Session reuse option (faster) or new session per trace (isolated)
- Configurable delay between executions
- Selective trace replay by index
- Detailed success/failure reporting
- Optional JSON output of results

### 4. Load Testing Tools
Comprehensive async load testing suite for performance testing.

**Location:** `shortcut_sdk/examples/headless_server_loadtest/`

**Tools included:**
- `load_test_execute_code.py` - Async load test runner with aiohttp
- `run_load_tests.sh` - Automated test suite (1, 2, 5, 10, 20, 50, 100 sessions)
- `analyze_load_test_results.py` - Performance analysis and reporting
- `README.md` - Complete load testing documentation

**Quick Start:**
```bash
cd shortcut_sdk/examples/headless_server_loadtest

# Run full load test suite
./run_load_tests.sh

# Analyze results
python3 analyze_load_test_results.py \
  --input-dir load_test_results \
  --output analysis.json \
  --export-csv
```

**Key Features:**
- True async I/O with asyncio + aiohttp for high concurrency
- Configurable session start delays (staggered ramp-up)
- Configurable execution delays (pacing between requests)
- Performance metrics: throughput, latency, success rates
- Server distribution tracking (Fly.io auto-scaling visibility)

See `shortcut_sdk/examples/headless_server_loadtest/README.md` for detailed usage

## Example Workflow

```bash
# Navigate to the load test directory
cd shortcut_sdk/examples/headless_server_loadtest

# Step 1: Extract conversation from GCS (run from project root)
python3 ../../../tools/traces/cli/conversion/parquet_to_json.py \
  --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-24/00-01.parquet \
  --output data/example.json \
  --min-messages 10

# Step 2: Extract execute_code traces
python3 data/extract_execute_code_traces.py \
  --input data/example.json \
  --output data/execute_code_traces.json

# Step 3: Replay traces (requires headless server running)
python3 data/replay_execute_code_traces.py \
  --input data/execute_code_traces.json \
  --base-url http://localhost:3000/api \
  --reuse-session

# Step 4 (Optional): Run load test
./run_load_tests.sh
```

## Requirements

- Python 3.10+
- Modal CLI (for GCS access)
- shortcut_sdk installed
- Access to:
  - GCS bucket: `conversation-traces-prod`
  - Headless server endpoint (e.g., `http://localhost:3000/api`)

## Notes

- The headless server must be running before replaying traces
- Session reuse (`--reuse-session`) is faster but shares state between executions
- Without session reuse, each trace gets a fresh workbook session
- Some traces may fail if they depend on previous state (e.g., reading data that was written earlier)
