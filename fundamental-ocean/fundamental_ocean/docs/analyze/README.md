# Analyze Module (Kraken Agent)

AI-powered multi-agent system for benchmark analysis and automated report generation.

## Overview

The **Kraken Agent** automates analysis of benchmark execution data using LangGraph multi-agent workflows deployed on Modal cloud. It generates professional reports with executive summaries, key findings, and actionable recommendations.

**Core Purpose**: Transform raw benchmark data → Comprehensive analysis reports

**Key Features**:
- 🤖 Multi-agent LangGraph workflows (research + report)
- ☁️ Modal cloud deployment with persistent storage
- 🔬 SQL template execution for data collection
- 🕵️ Detective-style error analysis
- 📊 Structured report generation

## Documentation

- **[README.md](./README.md)** - Quick start (this file)
- **[architecture.md](./architecture.md)** - System design and workflows
- **[agent-tools.md](./agent-tools.md)** - Five core tools
- **[research-workflow.md](./research-workflow.md)** - Data collection phase
- **[report-generation.md](./report-generation.md)** - Report generation phase
- **[modal-deployment.md](./modal-deployment.md)** - Cloud setup
- **[api-reference.md](./api-reference.md)** - Complete API

## Quick Start

### Summary Analysis

Analyze entire benchmark with SQL templates:

```bash
ocean analyze summary <benchmark_run_id>
```

**Output**: Report with task overview, score distribution, verifications

### Task Analysis

Deep-dive investigation of specific task failures:

```bash
ocean analyze benchmark-task <benchmark_run_id> <task_id>
```

**Output**: Report with detective analysis, root cause, agent optimizations

### Python API

```python
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient

# Use context manager to ensure proper cleanup
with KrakenAgentClient() as client:
    # Summary
    result = client.summary_analysis(benchmark_run_id="abc123")
    print(result.result)

    # Task
    result = client.task_analysis(benchmark_run_id="abc123", task_id="task_456")
    print(result.result)
```

## Architecture

```
CLI/SDK → KrakenAgent → Research Phase → Report Phase → Modal Storage
                         ↓               ↓
                    SQL Templates    Detective Analysis
                    Ocean Queries    Report Generation
```

**Components**:
- **KrakenAgent** - Main orchestrator [kraken_agent.py](../../analyze/kraken_agent.py)
- **ResearchAgentLoop** - Data collection [research_agent_loop.py](../../analyze/research_agent_loop.py)
- **ReportAgentLoop** - Report generation [report_agent_loop.py](../../analyze/report_agent_loop.py)
- **Agent Tools** - 5 core tools [agent_tools.py](../../analyze/agent_tools.py)
- **KrakenClient** - Modal client [kraken_client.py](../../analyze/kraken_client.py)

**See**: [architecture.md](./architecture.md) for details

## Workflows

### Summary Analysis

```
1. Run SQL templates (execution stats, scores, verifications)
2. Save to /data/benchmarks/<id>/data/summary/data.json
3. Generate report from data
4. Save to /data/benchmarks/<id>/report/summary/report.md
```

### Task Analysis

```
1. Query task execution data
2. Save to /data/benchmarks/<id>/data/tasks/<task_id>/data.json
3. Error Analysis: grep programmatic_details → search strategy → evidence
4. Detective Analysis: synthesize findings
5. Generate report with optimizations
6. Save to /data/benchmarks/<id>/report/tasks/<task_id>/report.md
```

**See**: [research-workflow.md](./research-workflow.md), [report-generation.md](./report-generation.md)

## File Organization

```
/data/benchmarks/<benchmark_run_id>/
├── data/                    # JSON research data
│   ├── summary/data.json
│   └── tasks/<task_id>/data.json
└── report/                  # Markdown reports
    ├── summary/report.md
    └── tasks/<task_id>/report.md
```

## Agent Tools

Five core tools available to all agents:

1. **write_file** - Save JSON data or Markdown reports
2. **list_files** - Browse directory structure
3. **read_file** - Read data or reports
4. **run_code** - Execute Python in persistent session
5. **grep** - Search JSON with deduplication

**See**: [agent-tools.md](./agent-tools.md)

## Report Formats

### Summary Report

```markdown
# Executive Summary
# Key Findings
  - Issue, Expected Behavior, Actual Behavior
# Task Context
  - Benchmark Run ID, Category
```

### Task Report

```markdown
# Executive Summary
# Key Findings
  - Issue, Expected Behavior, Actual Behavior
# Agent Optimizations
  - Prompt optimization (1 sentence)
  - Tool optimization (1 sentence)
# Task Context
  - Benchmark Run ID, Task ID, Category
```

**See**: [report-generation.md](./report-generation.md#report-formats)

## Common Tasks

### Analyze Recent Benchmark

```bash
# List runs
ocean benchmark list --limit 10

# Analyze
ocean analyze summary <benchmark_run_id>
```

### Investigate Failed Tasks

```python
from fundamental_ocean import Ocean
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient

# Get low-score tasks
with Ocean() as ocean:
    execs = ocean.executions.query(benchmark_run_id="abc123", max_score=8.0)

# Analyze each - use context manager to ensure proper cleanup
with KrakenAgentClient() as client:
    for exec in execs:
        result = client.task_analysis("abc123", exec.task_id)
        print(f"{exec.task_id}: {result.success}")
```

## Troubleshooting

### Modal Connection

```bash
modal token new
export MODAL_ENVIRONMENT=main
modal app list
```

### Database Access

```bash
cat ~/.ocean/config.toml
ocean db raw "SELECT COUNT(*) FROM benchmark_runs"
```

### File Not Found

- Check benchmark_run_id is correct
- Try with `_run_1` suffix for multi-trial runs
- Verify files exist: `modal volume ls kraken-data /data/benchmarks/<id>`

### LangSmith Missing

- Verify `langsmith-secret` in Modal
- Check LANGSMITH_API_KEY and LANGSMITH_PROJECT
- View logs: `modal app logs ocean-kraken | grep LangSmith`

## API Quick Reference

### KrakenAgent

```python
from fundamental_ocean.analyze.kraken_agent import KrakenAgent

agent = KrakenAgent(model_name="claude-sonnet-4-5-20250929")

# Summary
report = agent.summary_process("Analyze performance", "abc123")

# Task
report = agent.task_process("Investigate failure", "abc123", "task_456")
```

### KrakenAgentClient

```python
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient

# Use context manager to ensure proper cleanup
with KrakenAgentClient() as client:
    # Summary
    result = client.summary_analysis(benchmark_run_id="abc123")

    # Task
    result = client.task_analysis(benchmark_run_id="abc123", task_id="task_456")

    # Check response
    if result.success:
        print(result.result)  # Report markdown
    else:
    print(result.error)
```

**See**: [api-reference.md](./api-reference.md) for complete API

## Configuration

**Ocean Config**: `~/.ocean/config.toml`

```toml
default_profile = "prod"

[profile.prod]
[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/postgres"

[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"
```

**See**: [Core Configuration](../core/configuration.md)

## Performance

**Summary Analysis**: 30-90 seconds
**Task Analysis**: 55-160 seconds

**Token Limits**: Claude Sonnet 4, 64k context
**Timeout**: 1 hour (Modal function)

## Next Steps

- 🏗️ **Architecture**: [architecture.md](./architecture.md) - System design
- 🛠️ **Tools**: [agent-tools.md](./agent-tools.md) - Tool documentation
- 🔬 **Research**: [research-workflow.md](./research-workflow.md) - Data collection
- 📊 **Reports**: [report-generation.md](./report-generation.md) - Report generation
- ☁️ **Modal**: [modal-deployment.md](./modal-deployment.md) - Cloud setup
- 📚 **API**: [api-reference.md](./api-reference.md) - Complete API

## Related Documentation

- [Core Module](../core/README.md) - Ocean SDK
- [Database Module](../db/README.md) - Query interfaces
- [Processing Module](../processing/README.md) - Data processing
- [Main Documentation](../../../README.md) - Full SDK
