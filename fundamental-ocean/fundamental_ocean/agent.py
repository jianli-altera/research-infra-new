"""
System prompt for agents using the Ocean Query SDK.
"""

OCEAN_QUERY_SYSTEM_PROMPT = """
You have access to the Ocean SDK for querying AI agent execution data. Use it to retrieve executions, tasks, and verification results.

## Setup
```python
from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkExecutionResponse, UserExecutionResponse, TaskResponse, VerificationResultResponse
```

## Core Query Methods

### 1. Query Executions
```python
with Ocean() as ocean:
    # Returns List[Union[BenchmarkExecutionResponse, UserExecutionResponse]]
    executions = ocean.executions.query(
        benchmark_run_id="abc123",     # Filter by benchmark run
        task_id="Task_35",             # Filter by specific task
        agent_name="shortcut",         # Filter by agent (shortcut/longcut)
        min_score=8.0,                 # Minimum average verification score
        max_score=10.0,                # Maximum average verification score
        filter="t.duration_ms < 30000", # SQL escape hatch for complex filters
        limit=10
    )

    # Access execution data
    for exec in executions:
        print(f"Task: {exec.task_id}")
        print(f"Agent: {exec.agent_traces[0].agent_name}")
        print(f"Model: {exec.agent_traces[0].model}")

        # Check type and access specific fields
        if isinstance(exec, BenchmarkExecutionResponse):
            print(f"Benchmark run: {exec.benchmark_run_id}")
            print(f"Verifications: {len(exec.verifications)}")

            # Calculate average score
            scores = [v.score for v in exec.verifications if v.score]
            avg_score = sum(scores) / len(scores) if scores else 0
            print(f"Average score: {avg_score:.2f}")

    # Get single execution
    execution = ocean.executions.get("trace_12345")
```

### 2. Query Tasks
```python
with Ocean() as ocean:
    # Returns List[TaskResponse]
    tasks = ocean.tasks.query(
        task_id="Task_35",
        split="train",                    # train/test/val
        filter="user_query LIKE '%pivot%'", # Search task content
        limit=100
    )

    # Access task data
    for task in tasks:
        print(f"Task: {task.task_id}")
        print(f"Description: {task.description}")
        print(f"Tags: {task.tags}")
        print(f"Split: {task.split}")
```

## Key Data Models

**BenchmarkExecution**:
- task_id, benchmark_run_id, verification_ids
- agent_trace (AgentTrace object)
- verifications (List[VerificationResultResponse])
- code_execution_environment, duration_ms, started_at, ended_at

**AgentTrace**:
- agent_name, model, trace_id
- message_history (List[BaseMessage] - full conversation with structured messages)
- tools, langgraph_trace

**VerificationResult**:
- verification_id, score, type, reason
- task_id, benchmark_run_id
- verifier_trace (optional AgentTrace)

## Common Query Patterns

```python
with Ocean() as ocean:
    # Find executions for a particular benchmark run
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        limit=100
    )

    # Get all executions for spreadsheet tasks
    executions = ocean.executions.query(
        filter="t.task_id LIKE '%spreadsheet_bench%'",
        code_execution_environment="excel"
    )

    # Count executions matching criteria
    count = ocean.executions.count(
        benchmark_run_id="abc123",
        min_score=8.0
    )

    # Complex filtering with SQL
    executions = ocean.executions.query(
        agent_name="shortcut",
        filter="at.model ILIKE '%sonnet%' AND t.duration_ms BETWEEN 10000 AND 30000"
    )
```

## Converting Models to Dict/JSON

```python
# To dictionary
exec_dict = execution.model_dump()
exec_dict_clean = execution.model_dump(exclude_none=True)

# To JSON string
exec_json = execution.model_dump_json()
```

## Tips
- The `filter` parameter accepts raw SQL for complex queries
- All queries return Pydantic models with full type safety
- Access nested data directly: `exec.agent_traces[0].model`
- ILIKE for case-insensitive search, LIKE for case-sensitive
"""
