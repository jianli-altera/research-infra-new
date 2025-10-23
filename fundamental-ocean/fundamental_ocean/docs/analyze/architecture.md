# Architecture

Technical architecture of the Kraken Agent multi-agent analysis system.

**See Also**: [README](./README.md), [Research Workflow](./research-workflow.md), [Report Generation](./report-generation.md), [API Reference](./api-reference.md)

## Component Overview

```
User (CLI/SDK)
  ↓
KrakenAgent Orchestrator
  ├─→ ResearchAgentLoop (data collection)
  └─→ ReportAgentLoop (report generation)
      ↓
Agent Tools (write_file, list_files, read_file, run_code, grep)
  ↓
Modal Volume Storage (/data/benchmarks/<id>/)
```

**Files**:
- [kraken_agent.py:44-384](../../analyze/kraken_agent.py#L44-L384) - Main orchestrator
- [research_agent_loop.py](../../analyze/research_agent_loop.py) - Research phase
- [report_agent_loop.py](../../analyze/report_agent_loop.py) - Report phase
- [agent_tools.py](../../analyze/agent_tools.py) - Tool ecosystem

## Why Multi-Agent?

**Problem**: Analysis needs distinct capabilities - data queries, code execution, detective work, report writing

**Solution**: Specialized agents with clear roles:
- **Research Agents** - Data gathering and analysis
- **Report Agents** - Synthesizing findings into reports
- **Tool Sharing** - All agents access same tools

**Benefits**: Modularity, composability, maintainability, observability

## Kraken Agent Orchestrator

**Code**: [kraken_agent.py:44-384](../../analyze/kraken_agent.py#L44-L384)

### Initialization

```python
class KrakenAgent:
    def __init__(self, model_name="claude-sonnet-4-5-20250929"):
        self.llm = ChatAnthropic(model=model_name, temperature=0.1, max_tokens=64000)
        self.research_loop = ResearchAgentLoop(model_name)
        self.report_loop = ReportGenerationAgentLoop(model_name)
        self.graph = self._build_graph()
```

**Features**:
- Claude Sonnet 4 (64k tokens)
- Low temperature (0.1) for consistency
- LangSmith tracing
- LangGraph workflow

### Command Routing

```python
def process_with_command(instruction, command, benchmark_run_id, task_id):
    if command == "summary":
        analysis_result = self._run_summary_analysis(benchmark_run_id)
        return self._report_phase(state, "summary")

    elif command == "benchmark-task":
        analysis_result = self._run_per_task_analysis(benchmark_run_id, task_id)
        return self._report_phase(state, "benchmark-task")

    else:
        return self._execute_langgraph_workflow(...)
```

**Routing**:
- `summary` → SQL templates → Report
- `benchmark-task` → Task query → Detective analysis → Report
- Other → Full LangGraph workflow

### LangGraph Workflow

```python
workflow = StateGraph(KrakenAgentState)
workflow.add_node("research_phase", self._research_phase)
workflow.add_node("report_phase", self._report_phase)
workflow.set_entry_point("research_phase")
workflow.add_edge("research_phase", "report_phase")
workflow.add_edge("report_phase", END)
```

**State**:
```python
class KrakenAgentState(TypedDict):
    messages: List[BaseMessage]
    instruction: str
    benchmark_run_id: str
    task_id: str
    research_findings: List[str]
    report_content: str
    current_phase: str
```

## Research Phase

**Code**: [research_agent_loop.py](../../analyze/research_agent_loop.py)
**See**: [research-workflow.md](./research-workflow.md)

### Agent Flow

```
InitialPlanAgent (create plan)
  ↓
ActorAgent (gather info)
  ├→ CodingAgent (execute code) → back to Actor
  └→ UpdatePlanAgent (update plan) → back to Actor
     ↓
    END
```

### SQL Templates (Summary)

**Code**: [kraken_agent.py:179-236](../../analyze/kraken_agent.py#L179-L236)

```python
# Import Ocean
TOOLS["run_code"].invoke({"code": "from fundamental_ocean.core.ocean import Ocean"})
TOOLS["run_code"].invoke({"code": "ocean = Ocean()"})

# Execute templates
for template_name, query in SQL_TEMPLATES.items():
    result = TOOLS["run_code"].invoke({"code": f"ocean.db.execute({query!r})"})
    results.append({"template_name": template_name, "result": result})

# Save
TOOLS["write_file"].invoke({"content": json.dumps(results), ...})
```

### Task Query

**Code**: [kraken_agent.py:238-285](../../analyze/kraken_agent.py#L238-L285)

```python
# Query task
executions = TOOLS["run_code"].invoke({
    "code": f"ocean.executions.query(benchmark_run_id='{id}', task_id='{tid}')"
})

# Handle multi-trial
if "[]" in executions:
    executions = TOOLS["run_code"].invoke({"code": f"...task_id='{tid}_run_1')"})

# Save
TOOLS["write_file"].invoke({"content": executions, "task_id": tid, ...})
```

## Report Phase

**Code**: [report_agent_loop.py](../../analyze/report_agent_loop.py)
**See**: [report-generation.md](./report-generation.md)

### Agent Flow

```
PlannerAgent (list files, create structure)
  ↓
  ├─→ summary → FinalizerAgent
  └─→ benchmark-task → ErrorAnalysisAgent → FinalizerAgent
                        (detective work)
```

### Detective Analysis

**Only for task analysis**:

1. **Extract programmatic details** (grep)
2. **Generate search strategy** (LLM → search terms)
3. **Conduct targeted searches** (grep each term)
4. **Detective analysis** (LLM synthesizes evidence)

```python
# 1. Get error details
programmatic_details = TOOLS["grep"].invoke({
    "pattern": "programmatic_details",
    "benchmark_run_id": id,
    "task_id": tid
})

# 2. Generate search strategy
search_strategy = llm.invoke(SEARCH_STRATEGY_PROMPT.format(
    programmatic_details=programmatic_details
))
search_terms = parse_terms(search_strategy)

# 3. Search for evidence
for term in search_terms:
    evidence = TOOLS["grep"].invoke({"pattern": term, ...})

# 4. Analyze
detective_analysis = llm.invoke(DETECTIVE_ANALYSIS_PROMPT.format(
    programmatic_details=programmatic_details,
    evidence_found=evidence
))
```

### Report Finalization

**Code**: [report_agent_loop.py:231-332](../../analyze/report_agent_loop.py#L231-L332)

```python
# Read data
if command_type == "summary":
    data = TOOLS["read_file"].invoke({"directory": id, "file_type": DATA})
    prompt = REPORT_FINALIZER_SUMMARY_PROMPT
elif command_type == "benchmark-task":
    programmatic_details = TOOLS["grep"].invoke({"pattern": "programmatic_details", ...})
    detective_analysis = state["context"].get("error_analysis")
    prompt = REPORT_FINALIZER_BENCHMARK_TASK_PROMPT

# Generate report
report = llm.invoke([SystemMessage(prompt), HumanMessage(...)])

# Save
TOOLS["write_file"].invoke({"content": report.content, "file_type": REPORT, ...})
```

## Agent Tools

**Code**: [agent_tools.py](../../analyze/agent_tools.py)
**See**: [agent-tools.md](./agent-tools.md)

### File Path Resolution

```python
def get_file_path(base_path, file_type, task_id) -> Path:
    """
    DATA + None → /data/benchmarks/<id>/data/summary/data.json
    DATA + task → /data/benchmarks/<id>/data/tasks/<task_id>/data.json
    REPORT + None → /data/benchmarks/<id>/report/summary/report.md
    REPORT + task → /data/benchmarks/<id>/report/tasks/<task_id>/report.md
    """
```

### Persistent Python Session

```python
_persistent_python_process = None  # Global

def run_code(code: str) -> str:
    global _persistent_python_process
    if _persistent_python_process is None:
        _persistent_python_process = subprocess.Popen(["python3", "-i"], ...)

    # Send code, read output
    _persistent_python_process.stdin.write(code + "\n")
    return output
```

**Benefit**: Imports and variables persist (Ocean instance, etc.)

### Grep Deduplication

```python
_grep_cache = set()  # Global

def grep(pattern, ...):
    matches = search_json_object(data, pattern)

    # Filter duplicates
    new_matches = [m for m in matches if normalize(m) not in _grep_cache]
    _grep_cache.update(normalize(m) for m in new_matches)

    return f"Found {len(new_matches)} new matches"
```

**Benefit**: Reduces token usage in multi-grep searches

## Data Flow

### Summary Analysis

```
1. CLI: ocean analyze summary <id>
2. KrakenClient → Modal function
3. KrakenAgent._run_summary_analysis()
   - Import Ocean (run_code)
   - Execute SQL templates (run_code)
   - Save data.json (write_file)
4. KrakenAgent._report_phase("summary")
   - Read data.json (read_file)
   - Generate report (LLM)
   - Save report.md (write_file)
5. Return report to user
```

### Task Analysis

```
1. CLI: ocean analyze benchmark-task <id> <task_id>
2. KrakenClient → Modal function
3. KrakenAgent._run_per_task_analysis()
   - Query executions (run_code)
   - Save data.json (write_file)
4. KrakenAgent._report_phase("benchmark-task")
   - ErrorAnalysisAgent:
     - Grep programmatic_details
     - Generate search strategy (LLM)
     - Grep for evidence
     - Detective analysis (LLM)
   - FinalizerAgent:
     - Generate report with optimizations (LLM)
     - Save report.md (write_file)
5. Return report to user
```

## LangSmith Tracing

```python
@traceable(name="Research Phase", run_type="chain")
def _research_phase(self, state): ...

@traceable(name="Report Phase", run_type="chain")
def _report_phase(self, state): ...

@traceable(name="Summary Analysis Workflow", run_type="chain")
def _run_summary_analysis(self, benchmark_run_id): ...
```

**View traces**: https://smith.langchain.com/ → project "ocean-kraken"

## Performance

### Timings

- **Summary Analysis**: 30-90 seconds
  - SQL execution: 10-30s
  - Report generation: 20-60s

- **Task Analysis**: 55-160 seconds
  - Query execution: 5-10s
  - Detective analysis: 30-90s
  - Report generation: 20-60s

### Token Usage

- **Model**: Claude Sonnet 4 (64k context)
- **Grep deduplication**: 50-80% reduction in duplicates
- **Persistent session**: Reduces import overhead

### Costs (Modal)

- Summary: ~$0.001-0.002 per run
- Task: ~$0.002-0.004 per run
- Storage (1000 benchmarks): ~$0.50/month

## Extension Points

### Add New Agent

1. Create agent loop class
2. Define state TypedDict
3. Implement agent functions
4. Build LangGraph workflow
5. Integrate into KrakenAgent

### Add New Tool

1. Define tool function
2. Add to TOOLS registry: `StructuredTool.from_function(func)`
3. Document in agent prompts

### Add Report Format

1. Add prompt to constants.py
2. Add command_type handling in _report_phase
3. Update conditional routing
4. Implement finalizer logic

## Next Steps

- 🔬 [research-workflow.md](./research-workflow.md) - Data collection details
- 📊 [report-generation.md](./report-generation.md) - Report generation details
- 🛠️ [agent-tools.md](./agent-tools.md) - Tool documentation
- ☁️ [modal-deployment.md](./modal-deployment.md) - Deployment guide
- 📚 [api-reference.md](./api-reference.md) - Complete API

## Related

- [README](./README.md) - Overview
- [LangGraph Docs](https://langchain-ai.github.io/langgraph/) - Multi-agent patterns
- [Modal Docs](https://modal.com/docs) - Cloud deployment
