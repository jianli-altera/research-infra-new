# How to Backfill Agent Traces for Previous Benchmark Runs

This guide shows how to retroactively fetch and link agent traces from LangSmith to benchmark executions that are missing trace data.

## Overview

When benchmark runs complete, sometimes the agent trace data doesn't get properly linked to the executions in the Ocean database. Backfilling is the process of:

1. Fetching traces from LangSmith using the benchmark run IDs
2. Matching traces to executions via `client_id`
3. Updating execution records with the correct `agent_trace_id`

**When to use backfilling:**
- Executions exist in the database but have no `agent_trace` data
- You need to retrieve traces for historical benchmark runs
- Trace linking failed during the original benchmark execution

---

## Quick Start

```python
from datetime import datetime, timedelta
from fundamental_ocean import Ocean
from fundamental_ocean.migration.programmatic_migration_utils.db_utils import (
    find_agent_trace_by_client_id,
)
from benchmarking.service.utils import construct_client_id, fetch_traces_from_langsmith

# Single benchmark run
benchmark_run_id = "benchmark_20251022_062238_458d8b51"

# Get execution start time
with Ocean() as ocean:
    executions = ocean.executions.query(benchmark_run_id=benchmark_run_id)
    start_times = [e.started_at for e in executions if e.started_at]
    execution_start_time = min(start_times) if start_times else datetime.now() - timedelta(days=1)

# Fetch traces from LangSmith
fetch_traces_from_langsmith(
    start_time=execution_start_time,
    project="longcut-benchmark",
    save_to_db=True,
    local_save=False,
    hours_window=2, # How many hours forward you want to look for traces, recommend 2
)

# Update executions with agent_trace_id
with Ocean() as ocean:
    executions = ocean.executions.query(benchmark_run_id=benchmark_run_id)
    for execution in executions:
        trial_number = execution.metadata.get("trial_number")
        client_id = construct_client_id(benchmark_run_id, execution.task_id, trial_number)
        traces = find_agent_trace_by_client_id(client_id)
        
        if traces and len(traces) == 1:
            agent_trace_id, agent_trace = traces[0]
            ocean.executions.update(execution.id, agent_trace_id=agent_trace_id)
            print(f"✅ Updated {client_id}")
```

---

## Batch Backfilling (Recommended)

For multiple benchmark runs, batch processing is **much faster** - it uses a single API call instead of multiple sequential calls.

```python
from datetime import datetime, timedelta
from fundamental_ocean import Ocean
from fundamental_ocean.migration.programmatic_migration_utils.db_utils import (
    find_agent_trace_by_client_id,
)
from benchmarking.service.utils import construct_client_id, fetch_traces_from_langsmith


def backfill_traces_batch(benchmark_run_ids: list[str]):
    """Fetch traces for multiple benchmark runs at once using OR filter"""
    
    # Get earliest start time across all benchmark runs
    execution_start_time = None
    with Ocean() as ocean:
        for run_id in benchmark_run_ids:
            executions = ocean.executions.query(benchmark_run_id=run_id)
            if executions:
                start_times = [e.started_at for e in executions if e.started_at]
                if start_times:
                    min_time = min(start_times)
                    if not execution_start_time or min_time < execution_start_time:
                        execution_start_time = min_time

    # Fallback to 8pm yesterday if no executions found
    if not execution_start_time:
        yesterday = datetime.now() - timedelta(days=1)
        execution_start_time = yesterday.replace(
            hour=20, minute=0, second=0, microsecond=0
        )
        print(f"📅 Fallback to manual start time: {execution_start_time}")
    else:
        print(f"📅 Found earliest execution start: {execution_start_time}")

    # Fetch ALL traces at once using OR filter (ONE API call!)
    print(f"\n🚀 Fetching traces for {len(benchmark_run_ids)} benchmark runs in ONE batch...")
    fetch_traces_from_langsmith(
        start_time=execution_start_time,
        project="longcut-benchmark",
        save_to_db=True,
        local_save=False,
        hours_window=7,
    )

    # Update executions for each benchmark run
    print("\n📝 Updating executions...")
    with Ocean() as ocean:
        for run_id in benchmark_run_ids:
            executions = ocean.executions.query(benchmark_run_id=run_id)
            for execution in executions:
                trial_number = execution.metadata.get("trial_number")
                client_id = construct_client_id(run_id, execution.task_id, trial_number)
                traces = find_agent_trace_by_client_id(client_id)
                
                if traces and len(traces) == 1:
                    agent_trace_id, agent_trace = traces[0]
                    ocean.executions.update(execution.id, agent_trace_id=agent_trace_id)
                    print(f"✅ Updated {client_id} -> {agent_trace_id}")
                elif not traces:
                    print(f"⚠️  No trace found for {client_id}")
                else:
                    print(f"❌ Multiple traces ({len(traces)}) found for {client_id}")


# Usage
benchmark_run_ids = [
    "benchmark_20251022_062333_dc6d697d",
    "benchmark_20251022_062238_458d8b51",
    "benchmark_20251022_062040_70278406",
]

backfill_traces_batch(benchmark_run_ids)
```

---

## Key Parameters

### `fetch_traces_from_langsmith()`

- **`start_time`** (datetime): 
  - When to start looking for traces
  - Use earliest execution start time or fallback to manual time

- **`project`** (str): 
  - LangSmith project name (typically `"longcut-benchmark"`)

- **`save_to_db`** (bool): 
  - `True`: Save traces to Ocean database (required for backfilling)

- **`local_save`** (bool): 
  - `True`: Also save traces to local JSON files
  - `False`: Only save to database (recommended for backfilling)

- **`hours_window`** (int): 
  - How many hours after `start_time` to search
  - Default: 7 hours

### `construct_client_id()`

Creates the unique identifier used to match traces to executions:

```python
client_id = construct_client_id(
    benchmark_run_id="benchmark_20251022_062238_458d8b51",
    task_id="Task_35",
    trial_number=1
)
# Result: "benchmark_20251022_062238_458d8b51_Task_35_trial_1"
```

---

## Common Patterns

### Check Which Executions Need Backfilling

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    missing_traces = [e for e in executions if not e.agent_trace]
    print(f"Executions without traces: {len(missing_traces)}/{len(executions)}")
    
    for execution in missing_traces:
        print(f"  - {execution.task_id}")
```

### Verify Backfill Success

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    with_traces = sum(1 for e in executions if e.agent_trace)
    total = len(executions)
    
    print(f"✅ {with_traces}/{total} executions have traces ({with_traces/total*100:.1f}%)")
    
    # Check for message history
    with_messages = sum(
        1 for e in executions 
        if e.agent_trace and e.agent_trace.message_history
    )
    print(f"📝 {with_messages}/{total} have message history")
```

### Backfill with Custom Time Window

```python
from datetime import datetime, timedelta

# For older benchmark runs, expand the search window
custom_start = datetime(2025, 10, 20, 8, 0, 0)  # October 20, 8am

fetch_traces_from_langsmith(
    start_time=custom_start,
    project="longcut-benchmark",
    save_to_db=True,
    local_save=False,
    hours_window=24,  # Search 24 hours instead of 7
)
```

### Save Traces Locally for Inspection

```python
# Save traces to local JSON files for debugging
fetch_traces_from_langsmith(
    start_time=execution_start_time,
    project="longcut-benchmark",
    save_to_db=True,
    local_save=True,  # Enable local saving
    hours_window=7,
)
# Creates: benchmark_20251022_062238_458d8b51_traces.json
```

---

## Troubleshooting

### No Traces Found

```python
traces = find_agent_trace_by_client_id(client_id)
if not traces:
    print(f"⚠️  No trace found for {client_id}")
```

**Solutions:**
- Verify the `client_id` is correct (check `trial_number` in metadata)
- Expand the time window with larger `hours_window`
- Check if the trace exists in LangSmith project
- Verify the `project` name is correct

### Execution Start Time Not Available

```python
if not execution_start_time:
    # Manual fallback
    custom_time = datetime(2025, 10, 22, 6, 0, 0)
    print(f"Using manual start time: {custom_time}")
```

---

## Performance Tips

1. **Batch multiple runs together**: Use list of `benchmark_run_ids` instead of processing one at a time
2. **Minimize time window**: Use actual execution start times instead of broad windows
3. **Avoid local_save for large batches**: Only save to DB unless debugging
4. **Use hours_window wisely**: Most benchmarks complete within 7 hours

---

## Related Resources

- [retrieve_agent_traces.md](./retrieve_agent_traces.md) - How to query executions with traces
- [SDK_API_SPEC.md](../../SDK_API_SPEC.md) - Complete Ocean SDK API documentation
- `ocean.executions.update()` - Update execution records
- `ocean.executions.query()` - Query executions by benchmark run

