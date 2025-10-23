# Analysis Commands (`ocean analyze`)

Run Kraken Agent analysis workflows on benchmark results.

## Overview

The `ocean analyze` command group triggers AI-powered analysis of benchmark executions using the Kraken Agent. Kraken analyzes execution traces, generates insights, and produces comprehensive reports about benchmark performance.

**Purpose**: AI-powered analysis of benchmark execution results
**Implementation**: [commands_analyze.py](../../cli/commands_analyze.py)
**Agent**: Kraken Agent (Claude Sonnet 4.5)
**Platform**: Modal (`ocean-kraken` environment)

## Commands Overview

| Command | Purpose | Output |
|---------|---------|--------|
| `benchmark-task` | Analyze single task results | Task-specific analysis |
| `summary` | Generate benchmark summary | Comprehensive benchmark report |

## Kraken Agent

**What is Kraken?**: An AI agent that analyzes benchmark execution traces to identify patterns, errors, and performance issues.

**Capabilities**:
- Per-task analysis of execution traces
- Failure pattern identification
- Performance bottleneck detection
- Cross-task comparison
- Comprehensive benchmark summaries

**Model**: Claude Sonnet 4.5 (default, configurable)

## `benchmark-task` - Analyze Task Results

Analyze execution results for a specific task within a benchmark run.

**Implementation**: [commands_analyze.py:14-70](../../cli/commands_analyze.py#L14-L70)

### Usage

```bash
ocean analyze benchmark-task BENCHMARK_RUN_ID TASK_ID [OPTIONS]
```

### Arguments

| Argument | Type | Description |
|----------|------|-------------|
| `BENCHMARK_RUN_ID` | TEXT | Benchmark run ID (required) |
| `TASK_ID` | TEXT | Task ID to analyze (required) |

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--model` | TEXT | Model name to use | claude-sonnet-4-5-20250929 |

### Output

```
┌─ Kraken Summary ─────────────────────────────────────────┐
│ Analyzing benchmark task...                              │
└──────────────────────────────────────────────────────────┘

Benchmark Run ID: benchmark_abc123
Task ID: Task_35
Using default model: claude-sonnet-4-5-20250929

Initializing Kraken Agent with model: claude-sonnet-4-5-20250929
Connecting to ocean-kraken environment...

Starting task analysis...

Task analysis completed!

┌─ Benchmark Task ─────────────────────────────────────────┐
│                                                           │
│ TASK ANALYSIS: Task_35                                   │
│                                                           │
│ Executions Analyzed: 3                                   │
│ Success Rate: 67% (2/3)                                  │
│                                                           │
│ SUCCESSFUL EXECUTIONS:                                   │
│ • Execution abc123 (Score: 9.5)                         │
│   - Agent: longcut                                       │
│   - Duration: 45.2s                                      │
│   - Approach: Used pivot table functionality            │
│                                                           │
│ • Execution def456 (Score: 10.0)                        │
│   - Agent: shortcut                                      │
│   - Duration: 32.1s                                      │
│   - Approach: Direct formula calculation                │
│                                                           │
│ FAILED EXECUTION:                                        │
│ • Execution ghi789 (Score: 3.0)                         │
│   - Agent: longcut                                       │
│   - Error: Timeout during cell formatting               │
│   - Root Cause: Inefficient loop over 10k rows         │
│                                                           │
│ KEY INSIGHTS:                                            │
│ • Shortcut agent more efficient for this task type      │
│ • Longcut success depends on avoiding cell iteration    │
│ • Task requires understanding of aggregation functions  │
│                                                           │
│ RECOMMENDATIONS:                                         │
│ • Prefer formula-based approaches over iteration        │
│ • Add timeout guards for large datasets                 │
│ • Consider worksheet structure before processing        │
│                                                           │
└──────────────────────────────────────────────────────────┘
```

### What Gets Analyzed

**Input Data**:
- All executions for the task
- Agent traces (message history, tool calls)
- Verification results
- Task definition
- Reference files

**Analysis Performed**:
- Success/failure patterns
- Performance comparison across agents
- Error root cause identification
- Approach comparison
- Optimization recommendations

---

## `summary` - Generate Benchmark Summary

Generate a comprehensive analysis summary for an entire benchmark run.

**Implementation**: [commands_analyze.py:72-126](../../cli/commands_analyze.py#L72-L126)

### Usage

```bash
ocean analyze summary BENCHMARK_RUN_ID [OPTIONS]
```

### Arguments

| Argument | Type | Description |
|----------|------|-------------|
| `BENCHMARK_RUN_ID` | TEXT | Benchmark run ID (required) |

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--model` | TEXT | Model name to use | claude-sonnet-4-5-20250929 |

### Output

```
┌─ Kraken Agent Summary ───────────────────────────────────┐
│ Generating benchmark summary...                          │
└──────────────────────────────────────────────────────────┘

Benchmark Run ID: benchmark_abc123
Using default model: claude-sonnet-4-5-20250929

Initializing Kraken Agent with model: claude-sonnet-4-5-20250929
Connecting to ocean-kraken environment...

Starting summary analysis...

Summary analysis completed!

┌─ Benchmark Summary ──────────────────────────────────────┐
│                                                           │
│ BENCHMARK RUN: benchmark_abc123                          │
│                                                           │
│ OVERVIEW:                                                │
│ • Total Tasks: 100                                       │
│ • Total Executions: 300 (3 per task)                    │
│ • Overall Success Rate: 87% (261/300)                   │
│ • Average Score: 9.2/10.0                                │
│ • Average Duration: 42.3s                                │
│                                                           │
│ AGENT PERFORMANCE:                                       │
│ • Longcut (150 executions)                              │
│   - Success Rate: 85%                                    │
│   - Avg Score: 9.1                                       │
│   - Avg Duration: 48.5s                                  │
│   - Strengths: Complex reasoning, multi-step tasks      │
│   - Weaknesses: Slower, occasional timeouts             │
│                                                           │
│ • Shortcut (150 executions)                             │
│   - Success Rate: 89%                                    │
│   - Avg Score: 9.3                                       │
│   - Avg Duration: 36.1s                                  │
│   - Strengths: Speed, direct solutions                  │
│   - Weaknesses: Struggles with complex edge cases       │
│                                                           │
│ TASK CATEGORIES:                                         │
│ • Spreadsheet Tasks (60 tasks)                          │
│   - Success Rate: 90%                                    │
│   - Best Agent: Shortcut                                │
│   - Common Issues: Cell formatting, large datasets      │
│                                                           │
│ • Excel Tasks (40 tasks)                                │
│   - Success Rate: 82%                                    │
│   - Best Agent: Longcut                                 │
│   - Common Issues: Formula complexity, references       │
│                                                           │
│ FAILURE ANALYSIS:                                        │
│ Top 5 Failure Patterns:                                 │
│ 1. Timeout (15 failures) - Large dataset iteration     │
│ 2. Formula Error (10 failures) - Complex nested refs   │
│ 3. Formatting Issue (8 failures) - Cell style bugs     │
│ 4. Reference Error (4 failures) - Broken sheet refs    │
│ 5. API Limit (2 failures) - Rate limiting              │
│                                                           │
│ RECOMMENDATIONS:                                         │
│ • Use Shortcut for simple aggregation tasks             │
│ • Use Longcut for complex reasoning tasks               │
│ • Add timeout protection for iteration-heavy ops       │
│ • Improve formula validation for nested references     │
│ • Implement retry logic for API limits                  │
│                                                           │
│ NOTABLE INSIGHTS:                                        │
│ • 95% success rate on tasks < 1000 rows                │
│ • Performance degrades significantly > 5000 rows        │
│ • Shortcut 25% faster but slightly less accurate       │
│ • Cell formatting most common failure mode              │
│                                                           │
└──────────────────────────────────────────────────────────┘
```

### What Gets Analyzed

**Input Data**:
- All tasks in benchmark run
- All executions and their results
- Verification scores
- Timing data
- Error messages and stack traces

**Analysis Performed**:
- Overall success metrics
- Agent comparison and strengths/weaknesses
- Task category performance
- Failure pattern identification
- Performance bottleneck detection
- Actionable recommendations

---

## Model Selection

**Available Models**:
- `claude-sonnet-4-5-20250929` (default, recommended)
- `claude-opus-4` (more capable, slower, more expensive)
- `claude-sonnet-3-5` (faster, less capable)

## Performance Notes

### Analysis Time

- **Per-task analysis**: ~30-60 seconds
- **Benchmark summary**: ~2-5 minutes (depends on size)
- Scales with number of executions

### Cost Considerations

Kraken uses Claude API calls:
- Per-task: ~10-20K tokens
- Summary: ~50-100K tokens (for 100 tasks)

**Tip**: Use summaries sparingly for large benchmarks to control costs.

## Related Commands

- **[ocean benchmark](./commands-benchmark.md)** - Monitor benchmark runs
- **[ocean db](./commands-db.md)** - Query execution data for analysis

## Integration

### Kraken Agent Client

**Implementation**: [kraken_client.py](../../analyze/kraken_client.py)

### Modal Environment

Kraken runs in the `ocean-kraken` Modal environment with:
- Claude API access
- Ocean database access
- GCS storage access
- 4-hour timeout

**See Also**:
- [Kraken Agent Documentation](../../analyze/README.md)
- [Modal Integration](https://modal.com/docs)
