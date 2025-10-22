# How to Retrieve Agent Executions by Benchmark Run ID

This guide shows how to retrieve agent executions from the Ocean database using `benchmark_run_id`.

## Overview

Use `ocean.executions.query()` to retrieve executions. The method returns typed Pydantic models with all execution data including agent traces, verifications, and metadata.

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
```

---

## Key Response Fields

### BenchmarkExecutionResponse

**Identification:**
- `id` (str): Unique execution identifier (trace ID)
- `benchmark_run_id` (str): Benchmark run this execution belongs to
- `task_id` (str): Task identifier (e.g., "Task_35_run_1")

**Agent Trace:**
- `agent_trace.agent_name` (str): Agent identifier (e.g., "shortcut", "longcut")
- `agent_trace.model` (str): LLM model used
- `agent_trace.message_history` (list[dict]): Complete conversation/tool call history

**Execution:**
- `duration_ms` (float | None): Execution duration in milliseconds
- `output_files` (list[str] | None): Files produced by the agent
- `code_execution_environment` (str | None): Environment ("excel", "spreadjs", etc.)

**Verification:**
- `verifications` (list[VerificationResultResponse] | None): Full verification results
  - `score` (float | None): Verification score (0.0-10.0)
  - `reason` (str | None): Explanation of the score
  - `type` (str | None): Verification type
- `avg_verification_score` (float | None): Average score across all verifications
- `verification_count` (int | None): Number of verifications run

**Metadata:**
- `metadata` (dict | None): Share links, video paths, network traces, etc.
- `execution_context` (dict | None): Deployment URL, version, config, etc.

---

## Common Usage Patterns

### Basic Query and Iteration

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    for execution in executions:
        print(f"Task: {execution.task_id}")
        print(f"Score: {execution.avg_verification_score}")
        print(f"Duration: {execution.duration_ms / 1000:.2f}s")
```

### Access Verification Details

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    for execution in executions:
        if execution.verifications:
            for v in execution.verifications:
                print(f"{execution.task_id} - {v.type}: {v.score}/10 - {v.reason}")
```

### Filter Results

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    # High-scoring executions only
    high_score = ocean.executions.query(
        benchmark_run_id="run_abc123",
        min_score=8.0
    )
    
    # Specific agent and environment
    filtered = ocean.executions.query(
        benchmark_run_id="run_abc123",
        agent_name="shortcut",
        code_execution_environment="excel"
    )
    
    # Specific task
    task_exec = ocean.executions.query(
        benchmark_run_id="run_abc123",
        task_id="Task_35"
    )
```

### Export Message History

```python
from fundamental_ocean import Ocean
import json

with ocean as Ocean():
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    for execution in executions:
        if execution.agent_trace and execution.agent_trace.message_history:
            filename = f"{execution.task_id}_{execution.id}_messages.json"
            with open(filename, 'w') as f:
                json.dump(execution.agent_trace.message_history, f, indent=2)
```

### Export to DataFrame

```python
from fundamental_ocean import Ocean
import pandas as pd

with ocean as Ocean():
    executions = ocean.executions.query(benchmark_run_id="run_abc123")
    
    data = [{
        'trace_id': e.id,
        'task_id': e.task_id,
        'agent_name': e.agent_trace.agent_name if e.agent_trace else None,
        'model': e.agent_trace.model if e.agent_trace else None,
        'duration_s': e.duration_ms / 1000 if e.duration_ms else None,
        'avg_score': e.avg_verification_score,
    } for e in executions]
    
    df = pd.DataFrame(data)
    df.to_csv('benchmark_results.csv', index=False)
```

---

## Other Useful Methods

### Count Executions

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    total = ocean.executions.count(benchmark_run_id="run_abc123")
    high_score_count = ocean.executions.count(
        benchmark_run_id="run_abc123",
        min_score=8.0
    )
```

### Get Single Execution

```python
from fundamental_ocean import Ocean

with ocean as Ocean():
    execution = ocean.executions.get("trace_abc123")
```

### Serialization

All models are Pydantic models:

```python
exec_dict = execution.model_dump()  # to dict
exec_json = execution.model_dump_json(indent=2)  # to JSON
exec_dict_clean = execution.model_dump(exclude_none=True)  # exclude None values
```

---

## Related Resources

- [SDK_API_SPEC.md](../../SDK_API_SPEC.md) - Complete API documentation
- `ocean.benchmark_runs` - Query benchmark run metadata
- `ocean.tasks` - Query task definitions
- `ocean.verifications` - Query verification results directly