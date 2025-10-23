# Research Workflow

Data collection phase of the Kraken Agent system.

**See Also**: [README](./README.md), [Architecture](./architecture.md), [Agent Tools](./agent-tools.md), [Report Generation](./report-generation.md)

## Overview

**Location**: [research_agent_loop.py](../../analyze/research_agent_loop.py)

The Research Phase collects benchmark data. For summary/task commands, uses direct SQL/query execution (faster than full agent loop).

## Summary Analysis

**Purpose**: Comprehensive benchmark overview via SQL templates

**Code**: [kraken_agent.py:179-236](../../analyze/kraken_agent.py#L179-L236)

**Process**:
1. Import Ocean SDK (persistent session)
2. Execute SQL templates from [constants.py](../../analyze/constants.py)
3. Save results to `/data/benchmarks/<id>/data/summary/data.json`

**SQL Templates**:
- Execution statistics (COUNT, AVG, MIN, MAX scores)
- Score distribution (grouped by ranges)
- Verification data
- Failure patterns

## Task Analysis

**Purpose**: Extract execution data for specific task

**Code**: [kraken_agent.py:238-285](../../analyze/kraken_agent.py#L238-L285)

**Process**:
1. Import Ocean SDK
2. Query: `ocean.executions.query(benchmark_run_id, task_id)`
3. Handle multi-trial: retry with `task_id + "_run_1"` if empty
4. Save to `/data/benchmarks/<id>/data/tasks/<task_id>/data.json`

## Multi-Agent Loop

For custom research (not summary/task), full LangGraph workflow.

**Agents**:
- **InitialPlanAgent** - Creates research plan
- **ActorAgent** - Gathers information
- **CodingAgent** - Executes code
- **UpdatePlanAgent** - Updates plan

**Flow**:
```
InitialPlan → Actor ⇄ Coding / UpdatePlan → END
```

**Routing Logic** ([research_agent_loop.py:193-203](../../analyze/research_agent_loop.py#L193-L203)):
- < 2 findings → CodingAgent
- 2-3 findings → UpdatePlanAgent
- ≥ 4 findings → END

## State Management

**Code**: [research_agent_loop.py:32-52](../../analyze/research_agent_loop.py#L32-L52)

```python
class ResearchAgentState(TypedDict):
    messages: List[BaseMessage]
    context: ResearchContext
    research_plan: Optional[str]
    findings: List[str]
```

## Integration with KrakenAgent

**Code**: [kraken_agent.py:104-133](../../analyze/kraken_agent.py#L104-L133)

Research phase called first in workflow, findings passed to report phase via state.

## Tools Used

- **run_code** - Execute Ocean queries
- **write_file** - Save research data
- **list_files** - Browse available data

**See**: [agent-tools.md](./agent-tools.md)

## Next Steps

- 📊 [report-generation.md](./report-generation.md) - Report phase
- 🛠️ [agent-tools.md](./agent-tools.md) - Tools
- 🏗️ [architecture.md](./architecture.md) - System design
- 📚 [api-reference.md](./api-reference.md) - API docs
