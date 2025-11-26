# Data Models Documentation

This document describes the data models in `fundamental_ocean/models.py` and how they relate to each other, particularly in the context of a benchmark run.

## Overview

A **BenchmarkRun** tracks multiple task executions. Each execution has an **AgentTrace** that captures the AI conversation. Executions can spawn **VerificationResults** to validate outputs.

## Core Models

### BenchmarkRun
Tracks an entire benchmark run containing multiple task executions.

**Key Fields:**
- `benchmark_run_id`: Unique identifier
- `benchmark_type`: "shortcut" or "longcut"
- `task_runs`: Dict of task_id → TaskRun (what to run)
- `status`: Overall run status (PENDING, RUNNING, COMPLETED, FAILED, etc.)
- `status_by_execution_id`: Dict tracking individual execution status
- `api_url`: URL of the agent being tested
- `agent_commit_id`: Git commit of agent code
- `metadata`: Additional run info

### BenchmarkExecution
Represents a single task execution within a benchmark run.

**Key Fields:**
- `benchmark_run_id`: Links to parent BenchmarkRun
- `task_id`: Task being executed (e.g., "Task_35")
- `agent_trace`: **Required** - AgentTrace with conversation history
- `output_files`: Files created during execution
- `verification_ids`: List of spawned verifications
- `started_at`/`ended_at`/`duration_ms`: Timing info
- `metadata`: Share links, video files, etc.
- `execution_context`: Environment info (URLs, versions)

### AgentTrace
Captures the AI conversation and execution details for every execution.

**Key Fields:**
- `agent_name`: "shortcut", "longcut", or "verifier"
- `model`: AI model used (e.g., "claude-3-5-sonnet")
- `message_history`: Full conversation
- `langgraph_trace`: Execution trace
- `tools`: Tools used during execution

### VerificationResult
Results from verifying an execution's output.

**Key Fields:**
- `verification_id`: Unique identifier
- `benchmark_run_id`: Parent benchmark run
- `task_id`: Task being verified
- `type`: Verification type (ACCURACY, SPREADSHEET_BENCHMARK, ROOT_CAUSE, etc.)
- `score`: Verification score (0-10)
- `reason`: Explanation of the score
- `verifier_trace`: Optional AgentTrace for the verifier

### Task
Definition of a benchmark task.

**Key Fields:**
- `task_id`: Unique identifier
- `description`: User query/task description
- `initial_files`: Input files
- `golden_files`: Expected output files
- `tags`: Categorization tags
- `split`: "train" or "test"

### TaskRun
Defines execution parameters for a task within a benchmark run.

**Key Fields:**
- `task_id`: Task identifier
- `task_repeat_count`: How many times to run
- `verifier_repeat_counts_per_task_repeat`: Dict of verification type → count

## Data Flow

### 1. Create Benchmark Run
```
BenchmarkRun
├── benchmark_run_id: "benchmark_20250120_143022"
├── task_runs: {
│   "Task_35": TaskRun(task_repeat_count=2, verifiers={ACCURACY: 1})
│ }
└── status: "PENDING"
```

### 2. Execute Tasks
Each task creates a BenchmarkExecution with AgentTrace:
```
BenchmarkExecution
├── benchmark_run_id: "benchmark_20250120_143022"
├── task_id: "Task_35"
├── agent_trace: AgentTrace(
│   ├── model: "claude-3-5-sonnet"
│   ├── message_history: [messages...]
│   └── tools: [tools...]
│   )
└── output_files: ["output.xlsx"]
```

### 3. Run Verifications
Each execution spawns VerificationResults:
```
VerificationResult
├── task_id: "Task_35"
├── type: "accuracy_verification"
├── score: 8.5
└── verifier_trace: AgentTrace(...)
```

### 4. Track Status
```
BenchmarkRun.status_by_execution_id = {
  "exec_123": "COMPLETED",
  "exec_124": "RUNNING"
}
```

## Key Relationships

1. **BenchmarkRun → BenchmarkExecution** (one-to-many)
   - Linked via `benchmark_run_id`

2. **BenchmarkExecution → AgentTrace** (one-to-one, required)
   - Every execution has exactly one AgentTrace
   - Contains conversation history and model info

3. **BenchmarkExecution → VerificationResult** (one-to-many)
   - Linked via `verification_ids`

4. **VerificationResult → AgentTrace** (one-to-one, optional)
   - Verifications can have their own AgentTrace

5. **Task → TaskRun** (one-to-many)
   - Same task can run in multiple benchmark runs

## Status Types

**BenchmarkRunStatusType:**
- PENDING, RUNNING, COMPLETED, FAILED, CANCELLED, TIMEOUT, PARTIAL

**ExecutionStatusType:**
- RUNNING, COMPLETED, FAILED, CANCELLED, TIMEOUT, PARTIAL

**VerificationType:**
- ACCURACY, SPREADSHEET_BENCHMARK, ROOT_CAUSE, PLACEMENT, OVERWRITING, HARDCODING
