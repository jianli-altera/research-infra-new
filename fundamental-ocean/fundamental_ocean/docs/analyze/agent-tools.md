# Agent Tools

Five core tools for the Kraken Agent multi-agent system.

**See Also**: [README](./README.md), [Architecture](./architecture.md), [Research Workflow](./research-workflow.md), [Report Generation](./report-generation.md)

## Overview

**Location**: [agent_tools.py](../../analyze/agent_tools.py)

Five tools available to all agents:
1. **write_file** - Save JSON data or Markdown reports
2. **list_files** - Browse directory structure
3. **read_file** - Read data or reports
4. **run_code** - Execute Python in persistent session
5. **grep** - Search JSON with deduplication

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

### FileType Enum

```python
class FileType(Enum):
    DATA = "data"      # JSON files
    REPORT = "report"  # Markdown files
```

### Path Resolution

**Code**: [agent_tools.py:51-96](../../analyze/agent_tools.py#L51-L96)

```python
def get_file_path(base_path, file_type, task_id) -> Path:
    """
    DATA + None → .../data/summary/data.json
    DATA + task_id → .../data/tasks/<task_id>/data.json
    REPORT + None → .../report/summary/report.md
    REPORT + task_id → .../report/tasks/<task_id>/report.md
    """
```

## Tool 1: write_file

**Code**: [agent_tools.py:112-144](../../analyze/agent_tools.py#L112-L144)

```python
write_file(
    content: str,
    directory: str,  # benchmark_run_id
    file_type: FileType = FileType.REPORT,
    task_id: str = None
) -> str
```

**Data Processing**: For DATA type, extracts Pydantic models or parses JSON

## Tool 2: list_files

**Code**: [agent_tools.py:146-168](../../analyze/agent_tools.py#L146-L168)

```python
list_files(
    directory: str,
    file_type: FileType = None,
    task_id: str = None
) -> str
```

**Output**: Tree-structured listing with indentation

## Tool 3: read_file

**Code**: [agent_tools.py:170-186](../../analyze/agent_tools.py#L170-L186)

```python
read_file(
    directory: str,
    file_type: FileType = FileType.REPORT,
    task_id: str = None
) -> str
```

**Multi-trial Support**: If file not found, tries `task_id + "_run_1"`

## Tool 4: run_code

**Code**: [agent_tools.py:188-249](../../analyze/agent_tools.py#L188-L249)

```python
run_code(code: str) -> str
```

**Persistent Session**:
```python
_persistent_python_process = None  # Global

def run_code(code):
    global _persistent_python_process
    if _persistent_python_process is None:
        _persistent_python_process = subprocess.Popen(["python3", "-i"], ...)
    # Send code, read output
```

**Benefits**:
- Imports persist (Ocean SDK loaded once)
- Variables persist (Ocean instance reused)
- Fast execution (<10ms after first call)

## Tool 5: grep

**Code**: [agent_tools.py:266-315](../../analyze/agent_tools.py#L266-L315)

```python
grep(
    pattern: str,
    benchmark_run_id: str,
    file_type: FileType = FileType.DATA,
    task_id: str = None
) -> str
```

**Deduplication**:
```python
_grep_cache = set()  # Global cache

def grep(pattern, ...):
    matches = search_json_object(data, pattern)

    # Filter seen content
    new_matches = [m for m in matches if normalize(m) not in _grep_cache]
    _grep_cache.update(normalize(m) for m in new_matches)

    return f"Found {len(new_matches)} new matches"
```

**Search Algorithm**:
- Recursively searches JSON keys and values
- Case-insensitive substring matching
- Returns JSON path for each match

**Benefits**: 50-80% reduction in duplicate content shown to LLM

## Tool Registry

**Code**: [agent_tools.py:348-356](../../analyze/agent_tools.py#L348-L356)

```python
from langchain_core.tools import StructuredTool

TOOLS = {
    "write_file": StructuredTool.from_function(func=write_file),
    "list_files": StructuredTool.from_function(func=list_files),
    "read_file": StructuredTool.from_function(func=read_file),
    "run_code": StructuredTool.from_function(func=run_code),
    "grep": StructuredTool.from_function(func=grep)
}
```

All agents access tools through this registry for proper LangGraph integration.

## Performance

- **Persistent Python**: ~100ms startup, <10ms subsequent calls
- **Grep Deduplication**: 50-80% token reduction
- **Modal Volume I/O**: 10-50ms latency

## Next Steps

- 🔬 [research-workflow.md](./research-workflow.md) - Tool usage in research
- 📊 [report-generation.md](./report-generation.md) - Tool usage in reports
- 🏗️ [architecture.md](./architecture.md) - System design
- 📚 [api-reference.md](./api-reference.md) - Complete API

## Related

- [README](./README.md) - Overview
- [Agent Tools Source](../../analyze/agent_tools.py) - Implementation
