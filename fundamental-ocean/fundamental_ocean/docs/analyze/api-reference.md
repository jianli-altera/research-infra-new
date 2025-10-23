# API Reference

Complete API documentation for the Kraken Agent analysis system.

**See Also**: [README](./README.md), [Architecture](./architecture.md), [Modal Deployment](./modal-deployment.md)

## KrakenAgent

**Location**: [kraken_agent.py:44-384](../../analyze/kraken_agent.py#L44-L384)

Main orchestrator for the analysis system.

### Constructor

```python
KrakenAgent(model_name: str = "claude-sonnet-4-5-20250929")
```

**Parameters**:
- `model_name` - Claude model identifier

### summary_process

```python
summary_process(instruction: str, benchmark_run_id: str) -> str
```

**Purpose**: Run SQL templates for benchmark overview

**Parameters**:
- `instruction` - Analysis instruction
- `benchmark_run_id` - Benchmark identifier

**Returns**: Report markdown

**Code**: [kraken_agent.py:373-375](../../analyze/kraken_agent.py#L373-L375)

### task_process

```python
task_process(instruction: str, benchmark_run_id: str, task_id: str) -> str
```

**Purpose**: Analyze specific task with detective investigation

**Parameters**:
- `instruction` - Analysis instruction
- `benchmark_run_id` - Benchmark identifier
- `task_id` - Task identifier

**Returns**: Report markdown with detective analysis

**Code**: [kraken_agent.py:377-384](../../analyze/kraken_agent.py#L377-L384)

### process_with_command

```python
process_with_command(
    instruction: str,
    command: str = "research",
    benchmark_run_id: str = "unknown_benchmark",
    task_id: str = "unknown_task"
) -> str
```

**Purpose**: Route to appropriate workflow

**Parameters**:
- `instruction` - Analysis instruction
- `command` - "summary", "benchmark-task", or "research"
- `benchmark_run_id` - Benchmark identifier
- `task_id` - Task identifier

**Returns**: Report or result

**Code**: [kraken_agent.py:287-344](../../analyze/kraken_agent.py#L287-L344)

## KrakenAgentClient

**Location**: [kraken_client.py](../../analyze/kraken_client.py)

Client for calling Modal functions.

### Constructor

```python
KrakenAgentClient()
```

### summary_analysis

```python
summary_analysis(
    benchmark_run_id: str,
    instruction: str = "Analyze benchmark execution...",
    model_name: str = "claude-sonnet-4-5-20250929"
) -> KrakenAnalysisResponse
```

**Purpose**: Execute summary analysis via Modal

**Returns**: `KrakenAnalysisResponse(success, result, error)`

### task_analysis

```python
task_analysis(
    benchmark_run_id: str,
    task_id: str,
    instruction: str = "Analyze task execution...",
    model_name: str = "claude-sonnet-4-5-20250929"
) -> KrakenAnalysisResponse
```

**Purpose**: Execute task analysis with detective investigation

**Returns**: `KrakenAnalysisResponse(success, result, error)`

## Data Models

**Location**: [models.py](../../analyze/models.py)

### KrakenAnalysisRequest

```python
class KrakenAnalysisRequest(BaseModel):
    instruction: str
    command: str  # "summary", "benchmark-task", "query"
    benchmark_run_id: str
    task_id: Optional[str] = None
    model_name: str = "claude-sonnet-4-5-20250929"
```

**Code**: [models.py:5-12](../../analyze/models.py#L5-L12)

### KrakenAnalysisResponse

```python
class KrakenAnalysisResponse(BaseModel):
    success: bool
    result: str  # Report content or error message
    error: Optional[str] = None
```

**Code**: [models.py:14-18](../../analyze/models.py#L14-L18)

## Agent Tools

**Location**: [agent_tools.py](../../analyze/agent_tools.py)
**See**: [agent-tools.md](./agent-tools.md)

### write_file

```python
write_file(content: str, directory: str, file_type: FileType, task_id: str = None) -> str
```

**Purpose**: Save JSON data or Markdown reports

**Code**: [agent_tools.py:112-144](../../analyze/agent_tools.py#L112-L144)

### list_files

```python
list_files(directory: str, file_type: FileType = None, task_id: str = None) -> str
```

**Purpose**: Browse directory structure

**Code**: [agent_tools.py:146-168](../../analyze/agent_tools.py#L146-L168)

### read_file

```python
read_file(directory: str, file_type: FileType, task_id: str = None) -> str
```

**Purpose**: Read data or report files

**Code**: [agent_tools.py:170-186](../../analyze/agent_tools.py#L170-L186)

### run_code

```python
run_code(code: str) -> str
```

**Purpose**: Execute Python in persistent session

**Code**: [agent_tools.py:191-249](../../analyze/agent_tools.py#L191-L249)

### grep

```python
grep(pattern: str, benchmark_run_id: str, file_type: FileType, task_id: str = None) -> str
```

**Purpose**: Search JSON with deduplication

**Code**: [agent_tools.py:266-315](../../analyze/agent_tools.py#L266-L315)

## CLI Commands

### ocean analyze summary

```bash
ocean analyze summary <benchmark_run_id> [--model MODEL]
```

**Purpose**: Generate benchmark summary

**Output**: Report to stdout
**Files**: `data/summary/data.json`, `report/summary/report.md`

### ocean analyze benchmark-task

```bash
ocean analyze benchmark-task <benchmark_run_id> <task_id> [--model MODEL]
```

**Purpose**: Analyze specific task failure

**Output**: Report with detective analysis to stdout
**Files**: `data/tasks/<task_id>/data.json`, `report/tasks/<task_id>/report.md`

## ResearchAgentLoop

**Location**: [research_agent_loop.py](../../analyze/research_agent_loop.py)
**See**: [research-workflow.md](./research-workflow.md)

### Constructor

```python
ResearchAgentLoop(model_name: str = "claude-sonnet-4-5-20250929")
```

**Code**: [research_agent_loop.py:54-66](../../analyze/research_agent_loop.py#L54-L66)

### process

```python
process(
    instruction: str,
    command: str = "summary",
    research_files: List[str] = None,
    benchmark_run_id: str = "unknown_benchmark",
    task_id: str = "unknown_task"
) -> Dict[str, Any]
```

**Returns**: `{"instruction", "findings", "research_files", "status"}`

**Code**: [research_agent_loop.py:223-277](../../analyze/research_agent_loop.py#L223-L277)

## ReportGenerationAgentLoop

**Location**: [report_agent_loop.py](../../analyze/report_agent_loop.py)
**See**: [report-generation.md](./report-generation.md)

### Constructor

```python
ReportGenerationAgentLoop(model_name: str = "claude-sonnet-4-5-20250929")
```

**Code**: [report_agent_loop.py:56-69](../../analyze/report_agent_loop.py#L56-L69)

### process

```python
process(
    instruction: str,
    research_files: List[str],
    output_mode: Dict[str, str],
    benchmark_run_id: str = "unknown_benchmark",
    task_id: str = "unknown_task",
    command_type: str = "query"
) -> str
```

**Returns**: Generated report content

**Code**: [report_agent_loop.py:334-379](../../analyze/report_agent_loop.py#L334-379)

## Next Steps

- 📖 [README](./README.md) - Overview
- 🏗️ [architecture.md](./architecture.md) - System design
- 🛠️ [agent-tools.md](./agent-tools.md) - Tools
- 🔬 [research-workflow.md](./research-workflow.md) - Research
- 📊 [report-generation.md](./report-generation.md) - Reports
- ☁️ [modal-deployment.md](./modal-deployment.md) - Deployment

## Related

- [LangGraph Docs](https://langchain-ai.github.io/langgraph/) - Multi-agent patterns
- [Modal Docs](https://modal.com/docs) - Cloud deployment
