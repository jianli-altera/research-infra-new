## FinalizerAgent

**Purpose**: Generate final report

**Code**: [report_agent_loop.py:231-332](../../analyze/report_agent_loop.py#L231-L332)

**Process**:
1. Read data files (read_file tool)
2. For task reports: incorporate detective analysis
3. Generate markdown report (LLM with format prompt)
4. Save report (write_file tool)

**Prompts** ([constants.py](../../analyze/constants.py)):
- REPORT_FINALIZER_SUMMARY_PROMPT
- REPORT_FINALIZER_BENCHMARK_TASK_PROMPT
- REPORT_FINALIZER_QUERY_PROMPT

## Report Formats

### Summary Report

```markdown
# Executive Summary
# Key Findings
  - Issue, Expected Behavior, Actual Behavior
# Task Context
```

### Task Report

```markdown
# Executive Summary
# Key Findings
  - Issue (with programmatic details)
  - Expected vs Actual Behavior
# Agent Optimizations
  - Prompt optimization (1 sentence)
  - Tool optimization (1 sentence)
# Task Context
  - Turn number where error occurred
```

## State Management

**Code**: [report_agent_loop.py:35-52](../../analyze/report_agent_loop.py#L35-L52)

```python
class ReportAgentState(TypedDict):
    messages: List[BaseMessage]
    context: ReportContext
    report_plan: Optional[str]
    report_content: str
```

## Integration with KrakenAgent

**Code**: [kraken_agent.py:135-176](../../analyze/kraken_agent.py#L135-L176)

Report phase called after research phase, receives findings via state.

## Tools Used

- **list_files** - Browse research files
- **read_file** - Read data.json
- **grep** - Search for errors and evidence
- **write_file** - Save report.md

**See**: [agent-tools.md](./agent-tools.md)

## Next Steps

- 🛠️ [agent-tools.md](./agent-tools.md) - Tools
- 🔬 [research-workflow.md](./research-workflow.md) - Research phase
- 🏗️ [architecture.md](./architecture.md) - System design
- 📚 [api-reference.md](./api-reference.md) - API docs
