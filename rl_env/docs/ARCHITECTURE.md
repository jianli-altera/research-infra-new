# RL_ENV Architecture Documentation

> **Last Updated**: 2025-10-20
> **Version**: 1.0
> **Owner**: Engineering Infrastructure Team

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [System Overview](#system-overview)
3. [Three Environment Paradigms](#three-environment-paradigms)
4. [Core Components](#core-components)
5. [Data Flow](#data-flow)
6. [Integration Points](#integration-points)
7. [Modal Infrastructure](#modal-infrastructure)
8. [Design Patterns](#design-patterns)

---

## Executive Summary

The **rl_env** package is the foundational reinforcement learning infrastructure for our Excel AI agent platform. It provides three distinct environment abstractions that enable agents to interact with spreadsheets for evaluation, testing, and training.

### Key Statistics

- **Total Lines of Code**: 3,561 lines
- **Environments**: 3 (spreadsheet_env, sheet_env, orchestrator_env)
- **External Services**: 4+ Modal endpoints
- **Primary Use Cases**: Agent training, benchmark testing, research experiments

### Primary Goals

1. **Agent Training**: Enable LangGraph-based agents to learn spreadsheet manipulation
2. **Benchmark Testing**: Evaluate agent performance against golden files
3. **Research**: Support experimentation with persistent state and checkpoints
4. **Scalability**: Leverage Modal for serverless execution

---

## System Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    RL_ENV PACKAGE                           │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────┐  ┌──────────────────┐               │
│  │ agent_tool_patch │  │ Three Environments│              │
│  │  (LangGraph)     │  │                   │              │
│  └─────────┬────────┘  ├──────────────────┤              │
│            │           │ 1. spreadsheet   │              │
│            │           │    _env (legacy) │              │
│            │           │                  │              │
│            └──────────►│ 2. sheet_env     │◄─────┐       │
│                        │    (production)  │      │       │
│                        │                  │      │       │
│                        │ 3. orchestrator  │      │       │
│                        │    _env (research)│     │       │
│                        └──────────────────┘      │       │
│                                                  │       │
└──────────────────────────────────────────────────┼───────┘
                                                   │
                         ┌─────────────────────────┘
                         │
          ┌──────────────┴──────────────┐
          │ External Modal Services     │
          ├─────────────────────────────┤
          │ • Session Manager           │
          │ • Agent Proxy               │
          │ • Benchmark Service         │
          │ • Verification Service      │
          └─────────────────────────────┘
```

### Component Distribution

| Component | Lines | Purpose | Status |
|-----------|-------|---------|--------|
| **sheet_env** | 1,013 | Production client | Active |
| **orchestrator_env** | 1,173 | Research sandboxes | Active |
| **spreadsheet_env** | 261 | Legacy HTTP client | Deprecated |
| **agent_tool_patch** | 69 | LangGraph integration | Active |

---

## Three Environment Paradigms

Our infrastructure offers three distinct environments, each designed for specific use cases:

### 1. spreadsheet_env (Legacy)

**File**: `rl_env/envs/spreadsheet_env/spreadsheet_env.py` (261 lines)

**Purpose**: First-generation HTTP client for remote spreadsheet interaction

**Architecture**:
- Direct async/await HTTP calls to longcut-proxy API
- Simple session lifecycle: start → execute → stop
- JavaScript code execution on Excel VMs

**When to Use**:
- Simple proof-of-concept testing
- Minimal dependency requirements
- Direct HTTP control needed

**Status**: ⚠️ Deprecated - Migrate to sheet_env for new projects

---

### 2. sheet_env (Production)

**File**: `rl_env/envs/sheet_env/sheet_env_client.py` (1,013 lines)

**Purpose**: Comprehensive production-grade environment for agent deployment

**Architecture**:
```
SpreadsheetEnv (Facade)
├── SheetSessionClient    → Session lifecycle management
├── AgentClient            → Code execution & checkpoints
├── BenchmarkClient        → Task definition loading
└── VerificationClient     → Result validation
```

**Key Features**:
- ✅ **Checkpoint System**: Full state recovery with tool_call_sequence tracking
- ✅ **Verification Integration**: Built-in result validation against golden files
- ✅ **Factory Pattern**: `from_task(task_id)` for simplified initialization
- ✅ **Comprehensive Error Handling**: Timeouts, retries, detailed error messages
- ✅ **LangGraph Ready**: Direct integration with agent frameworks

**When to Use**:
- Production agent deployments
- Benchmark testing workflows
- Agent training with checkpoints
- Result verification required

**Status**: ✅ Active - Recommended for all new projects

---

### 3. orchestrator_env (Research)

**Files**:
- `rl_env/envs/orchestrator_env/incremental_leader_agent_modal.py` (608 lines)
- `rl_env/envs/orchestrator_env/kernel_manager.py` (565 lines)

**Purpose**: Advanced Modal-based sandboxes with persistent Jupyter kernels

**Architecture**:
```
Modal App (sheet_leader_env)
├── init_sandbox()      → Create sandboxed Linux VM
├── execute_cell()      → Python code execution
├── sandbox_status()    → Query notebook state
└── get_solution_patch() → Git diff extraction

      ↓
Modal Sandbox (per run)
├── Kernel Manager (FastAPI on port 8899)
│   ├── NotebookKernel → Jupyter kernel manager
│   └── nbformat → Notebook persistence
├── Volumes
│   ├── /sandbox_files → Shared artifacts
│   └── /libs/latest   → Pre-built libraries
└── Environment
    ├── Python 3.12
    ├── Git + ripgrep
    └── SpreadsheetEnv initialized
```

**Key Features**:
- ✅ **Persistent Execution**: Jupyter kernel maintains state across cells
- ✅ **Notebook Format**: Full nbformat serialization
- ✅ **Git Tracking**: Automatic change detection
- ✅ **Serverless Scale**: Modal auto-scaling per request
- ✅ **Resource Control**: CPU/memory limits per sandbox

**When to Use**:
- Research experiments requiring persistent state
- Multi-cell Python execution workflows
- Git-based solution tracking
- Isolated compute environments

**Status**: ✅ Active - For advanced research use cases

---

## Core Components

### 4.1 Agent Tool Patch (LangGraph Integration)

**File**: `rl_env/agent_tool_patch/execute_code.py` (69 lines)

**Purpose**: Bridge between LangGraph agents and rl_env

```python
# Usage pattern
from rl_env.agent_tool_patch.execute_code import execute_code_tool

# In agent graph
config = {"configurable": {"spreadsheet_env": env}}

# Tool automatically extracts env and executes
tools = [execute_code_tool]
```

**Data Model**:
```python
class ExecuteCodeInput(BaseModel):
    description: str  # Gerund-based action (e.g., "Calculating totals")
    code: str         # JavaScript code to execute
    tool_call_id: Annotated[str, InjectedToolCallId]  # Auto-injected
```

**Integration Flow**:
```
LangGraph Agent
  → execute_code_tool(description, code)
    → Extract config.configurable["spreadsheet_env"]
      → env.execute_code(code)
        → Returns ToolMessage
  → Agent processes result
```

---

### 4.2 Sheet Session Client

**Location**: `sheet_env_client.py:397-457`

**Responsibilities**:
- Create/delete spreadsheet sessions
- Poll session readiness (status=="active" && is_alive==True)
- Configure VM, API, and agent URLs

**Key Methods**:

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `create_session()` | `POST /sessions` | Initialize Excel VM |
| `get_session()` | `GET /sessions/{session_id}` | Poll status |
| `delete_session()` | `DELETE /sessions/{session_id}` | Cleanup |

**Session State Tracking**:
```python
{
  "status": "active",        # Session lifecycle state
  "is_alive": True,          # VM health check
  "vm_id": "vm-123",         # Virtual machine ID
  "last_lease": "2025-...",  # Heartbeat timestamp
}
```

---

### 4.3 Agent Client

**Location**: `sheet_env_client.py:263-391`

**Responsibilities**:
- Execute code on agent proxy
- Manage checkpoint/restore operations
- Poll for execution results

**Key Methods**:

| Method | Purpose | Timeout |
|--------|---------|---------|
| `execute_code(code, tool_call_id, session_id)` | Execute JavaScript | 300s |
| `restore_checkpoint(tool_call_id, checkpoint_id)` | Restore state | 300s |
| `get_checkpoint(checkpoint_id)` | Download output file | 30s |

**Checkpoint System**:
```python
# Tool call sequence tracking
env.tool_call_sequence = [
    "call_code_abc123",  # Checkpoint 1
    "call_code_def456",  # Checkpoint 2
    "call_code_ghi789",  # Checkpoint 3 (current)
]

# Restore to checkpoint 1
await env.restore_checkpoint("call_code_abc123")

# Get output file from checkpoint 2
file_bytes = await env.get_checkpoint("call_code_def456")
```

---

### 4.4 Benchmark Client

**Location**: `sheet_env_client.py:112-137`

**Responsibilities**:
- Load task definitions from benchmark service
- Fetch initial files and references

**Task Definition Structure**:
```python
{
  "user_query": "Calculate monthly sales totals",
  "initial_file": "gs://bucket/tasks/task_001/input.xlsx",
  "file_uploads": [
    "gs://bucket/tasks/task_001/reference_data.csv"
  ],
  "tags": ["accuracy", "calculation"]
}
```

**Integration**:
```python
# Factory pattern
env, task_def = await SpreadsheetEnv.from_task("Task_3")
print(task_def["user_query"])
```

---

### 4.5 Verification Client

**Location**: `sheet_env_client.py:143-257`

**Responsibilities**:
- Validate agent output against golden files
- Support programmatic and AI-based verification
- Return annotated comparison files

**Verification Flow**:
```python
# Execute solution
result = await env.execute_code(solution_code)

# Get output
checkpoint_id = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(checkpoint_id)

# Verify
verification = await env.verify_with_bytes(
    task_id="Task_3",
    file_bytes=output_bytes,
    benchmark_id="run_001",
    summarize=True
)

# Result
{
  "success": True,
  "score": 0.95,
  "verification_type": "accuracy",
  "annotated_file": "/path/to/diff.xlsx",
  "reasoning": "95% cells correct..."
}
```

---

### 4.6 Kernel Manager (Orchestrator)

**File**: `orchestrator_env/kernel_manager.py` (565 lines)

**Purpose**: FastAPI service running in Modal sandbox, managing Jupyter kernels

**Architecture**:
```
Modal Sandbox
├── Uvicorn server on port 8899
├── FastAPI app
└── NotebookKernel instances
    ├── AsyncKernelManager
    ├── nbformat notebooks
    └── cloudpickle checkpoints
```

**Key Features**:
- **Lazy Initialization**: Kernel starts on first cell execution
- **State Persistence**: Serialize/deserialize with cloudpickle
- **Output Capture**: stdout, stderr, display data, errors
- **Git Integration**: Track code changes with `git diff`

**Endpoints**:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | Health check |
| `/create` | POST | Create notebook |
| `/exec` | POST | Execute cell |
| `/notebook/{id}` | GET | Get notebook state |
| `/checkpoint/{id}` | POST | Save checkpoint |

**Notebook State**:
```python
{
  "notebook_id": "main",
  "cells_executed": 5,
  "cells": [
    {
      "cell_type": "code",
      "source": "print('Hello')",
      "outputs": [{"name": "stdout", "text": "Hello\n"}]
    },
    ...
  ]
}
```

---

## Data Flow

### 5.1 Sheet Environment Execution Flow

```
┌────────────────────────────────────────────────────────────┐
│ 1. INITIALIZATION                                          │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  SpreadsheetEnv.from_task("Task_3")                        │
│    │                                                        │
│    ├─► BenchmarkClient.get_task_definition()              │
│    │     └─► GET /tests/Task_3                            │
│    │           → {user_query, initial_file, file_uploads}  │
│    │                                                        │
│    └─► SpreadsheetEnv(initial_file_path=...)              │
│          └─► Returns (env, task_def)                       │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 2. SESSION SETUP                                           │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  env.setup(timeout_seconds=120)                            │
│    │                                                        │
│    ├─► SheetSessionClient.create_session()                │
│    │     └─► POST /sessions                               │
│    │           {session_id, init_file_url, vm_id, ...}    │
│    │                                                        │
│    └─► SheetSessionClient.wait_for_session()              │
│          ├─► Poll: GET /sessions/{session_id}             │
│          ├─► Check: status=="active" && is_alive==True    │
│          ├─► Exponential backoff (5s, 10s, 20s, ...)      │
│          └─► Returns: True if ready, False if timeout     │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 3. CODE EXECUTION                                          │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  env.execute_code(code, description="Calculating totals")  │
│    │                                                        │
│    ├─► Generate: tool_call_id = "call_code_abc123"        │
│    ├─► Append: tool_call_sequence.append(tool_call_id)    │
│    │                                                        │
│    └─► AgentClient.execute_code()                         │
│          ├─► POST /{session_id}/events                    │
│          │     {name: "execute-code", data: {code, ...}}  │
│          │                                                  │
│          └─► GET /{tool_call_id}/exec?timeout=300         │
│                ├─► Wait for execution completion          │
│                └─► Returns: {status, logs, details}       │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 4. CHECKPOINT RETRIEVAL                                    │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  checkpoint_id = env.tool_call_sequence[-1]                │
│  output_bytes = await env.get_checkpoint(checkpoint_id)    │
│    │                                                        │
│    └─► AgentClient.get_checkpoint()                       │
│          └─► GET /{checkpoint_id}/checkpoint              │
│                └─► Returns: Excel file bytes              │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 5. VERIFICATION                                            │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  verification = await env.verify_with_bytes(               │
│      task_id="Task_3",                                     │
│      file_bytes=output_bytes                               │
│  )                                                          │
│    │                                                        │
│    └─► VerificationClient.verify_with_bytes()             │
│          └─► POST /learning/verify-with-file              │
│                Multipart: {output_file, task_id, ...}     │
│                  └─► Programmatic verification            │
│                        └─► Returns: {score, type, ...}    │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 6. CLEANUP                                                 │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  await env.teardown()                                      │
│    │                                                        │
│    └─► SheetSessionClient.delete_session()                │
│          └─► DELETE /sessions/{session_id}                │
│                └─► VM cleanup and resource release         │
│                                                             │
└────────────────────────────────────────────────────────────┘
```

---

### 5.2 Orchestrator Sandbox Flow

```
┌────────────────────────────────────────────────────────────┐
│ 1. SANDBOX INITIALIZATION                                  │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  POST /init_sandbox                                        │
│  {                                                          │
│    instance_id: "experiment_1",                            │
│    run_id: "run_001",                                      │
│    notebook_id: "main",                                    │
│    task_id: "Task_3"                                       │
│  }                                                          │
│    │                                                        │
│    ├─► Check sandbox_registry for existing sandbox        │
│    │                                                        │
│    ├─► modal.Sandbox.create()                             │
│    │     ├─ Image: build_sandbox_image()                  │
│    │     ├─ Volumes: {                                     │
│    │     │    "/sandbox_files": sandbox_volume,           │
│    │     │    "/libs": longcut_py_volume                  │
│    │     │  }                                              │
│    │     ├─ Environment: {RUN_ID, TASK_ID, ...}           │
│    │     ├─ Run: /scripts/kernel_manager.py               │
│    │     └─ Encrypted port: 8899                          │
│    │                                                        │
│    ├─► wait_for_kernel_manager_health()                   │
│    │     └─► Poll GET /health until 200 OK                │
│    │                                                        │
│    ├─► Get tunnel RPC URL                                 │
│    │     sandbox.tunnels()[8899].url → "https://..."      │
│    │                                                        │
│    ├─► POST {rpc_url}/create                              │
│    │     {notebook_id: "main"}                            │
│    │                                                        │
│    ├─► POST {rpc_url}/exec                                │
│    │     {notebook_id: "main", code: scaffolding_import}  │
│    │     └─► Execute initialization cell                  │
│    │           ├─ Import SpreadsheetEnv                   │
│    │           ├─ Setup session                           │
│    │           ├─ Load task definition                    │
│    │           └─ Get workbook summary                    │
│    │                                                        │
│    ├─► Store in registry                                  │
│    │     sandbox_registry[key] = {                        │
│    │       sandbox_id, rpc_url, instance_id, ...         │
│    │     }                                                 │
│    │                                                        │
│    └─► Returns: {                                         │
│          status: "success",                               │
│          sandbox_id: "sb-xyz",                            │
│          rpc_url: "https://...",                          │
│          first_cell_output: "..."                         │
│        }                                                   │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 2. CELL EXECUTION                                          │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  POST /execute_cell                                        │
│  {                                                          │
│    instance_id: "experiment_1",                            │
│    run_id: "run_001",                                      │
│    notebook_id: "main",                                    │
│    cell_content: "print('Hello')"                          │
│  }                                                          │
│    │                                                        │
│    ├─► Lookup sandbox in registry                         │
│    │                                                        │
│    ├─► POST {rpc_url}/exec                                │
│    │     {notebook_id, code}                              │
│    │       │                                               │
│    │       └─► NotebookKernel.execute()                   │
│    │             ├─ Execute in Jupyter kernel             │
│    │             ├─ Capture stdout/stderr                 │
│    │             ├─ Serialize notebook (nbformat)         │
│    │             └─ Track git changes                     │
│    │                                                        │
│    └─► Returns: {                                         │
│          success: true,                                   │
│          cell_index: 2,                                   │
│          stdout: "Hello\n",                               │
│          stderr: "",                                      │
│          error: null,                                     │
│          git_changes: ["modified: solution.py"]           │
│        }                                                   │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 3. STATUS QUERY                                            │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  GET /sandbox_status?instance_id=...&run_id=...           │
│    │                                                        │
│    ├─► Lookup in registry                                 │
│    │                                                        │
│    ├─► GET {rpc_url}/notebook/{notebook_id}               │
│    │                                                        │
│    └─► Returns: {                                         │
│          exists: true,                                    │
│          is_setup: true,                                  │
│          cells_executed: 5,                               │
│          instance_id: "experiment_1",                     │
│          run_id: "run_001"                                │
│        }                                                   │
│                                                             │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│ 4. SOLUTION EXTRACTION                                     │
├────────────────────────────────────────────────────────────┤
│                                                             │
│  POST /get_solution_patch                                  │
│    │                                                        │
│    ├─► Health check: sandbox.exec("echo", "test")         │
│    │                                                        │
│    ├─► Stage changes:                                     │
│    │     sandbox.exec("bash", "-c", "git add -A")         │
│    │                                                        │
│    ├─► Get diff:                                          │
│    │     sandbox.exec("bash", "-c", "git diff --staged")  │
│    │                                                        │
│    └─► Returns: {                                         │
│          success: true,                                   │
│          patch: "diff --git a/solution.py..."            │
│        }                                                   │
│                                                             │
└────────────────────────────────────────────────────────────┘
```

---

## Integration Points

### 6.1 External Services

All environments integrate with four primary Modal services:

#### Session Management Service
- **URL**: `https://fairies-training2--multicut-server-multicut-server.modal.run`
- **Purpose**: Manage Excel VM lifecycle
- **Endpoints**:
  - `POST /sessions` - Create session
  - `GET /sessions/{session_id}` - Get status
  - `DELETE /sessions/{session_id}` - Cleanup

#### Agent Proxy Service
- **URL**: `https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents`
- **Purpose**: Execute code and manage checkpoints
- **Endpoints**:
  - `POST /{session_id}/events` - Post execution event
  - `GET /{tool_call_id}/exec` - Poll for result
  - `GET /{checkpoint_id}/checkpoint` - Download output file

#### Benchmark Service
- **URL**: `https://shortcut-longdev--benchmark-service-benchmark-api.modal.run`
- **Purpose**: Provide task definitions and test cases
- **Endpoints**:
  - `GET /tests/{task_id}` - Get task definition
  - `GET /files/{path}` - Download files

#### Verification Service
- **URL**: `https://shortcut-longdev--verification-api-verification-api.modal.run`
- **Purpose**: Validate agent output
- **Endpoints**:
  - `POST /learning/verify-with-file` - Verify output

---

### 6.2 LangGraph Integration

The `agent_tool_patch` module provides seamless LangGraph integration:

```python
from rl_env.envs.sheet_env import SpreadsheetEnv
from rl_env.agent_tool_patch.execute_code import execute_code_tool
from langgraph.prebuilt import create_react_agent

# Create environment
env, task_def = await SpreadsheetEnv.from_task("Task_3")
await env.setup()

# Create agent with injected environment
config = {"configurable": {"spreadsheet_env": env}}
agent = create_react_agent(
    model=llm,
    tools=[execute_code_tool],
)

# Agent automatically uses environment
result = agent.invoke(
    {"messages": [{"role": "user", "content": task_def["user_query"]}]},
    config=config
)
```

**Tool Extraction Pattern**:
```python
# In execute_code_tool implementation
async def execute_code(code: str, config: RunnableConfig):
    cfg = config.get("configurable", {})
    env = cfg.get("spreadsheet_env")
    result = await env.execute_command(code)
    return ToolMessage(content=result["content"])
```

---

## Modal Infrastructure

### 7.1 Modal Apps

#### Orchestrator App
- **Name**: `sheet_leader_env`
- **File**: `orchestrator_env/incremental_leader_agent_modal.py`
- **Endpoints**: 4 FastAPI functions
  - `init_sandbox` - 600s timeout
  - `execute_cell` - 300s timeout
  - `sandbox_status` - No timeout
  - `get_solution_patch` - No timeout

#### Volume Builder App
- **Name**: `build-longcut-volume`
- **File**: `orchestrator_env/utils/build_longcut_volume.py`
- **Purpose**: Pre-build shared library cache
- **Usage**: `modal run --env training2 <file>`

---

### 7.2 Modal Resources

#### Images

**App Image** (`build_app_image()`):
- Base: Debian slim + Python 3.12
- Packages: fastapi, httpx, pydantic, modal
- Files: kernel_manager.py, rl_env source

**Sandbox Image** (`build_sandbox_image()`):
- Base: Debian slim + Python 3.12
- Tools: git, ripgrep, curl, wget, vim
- Python packages: jupyter_client, nbformat, cloudpickle
- Files: /scripts/kernel_manager.py, rl_env source

#### Volumes

**sandbox_volume** (`spreadsheet_orchestrator_agent_volume`):
- Mount: `/sandbox_files`
- Purpose: Shared execution artifacts
- Contents: Notebooks, outputs, state

**longcut_py_volume** (`longcut_py_volume`):
- Mount: `/libs`
- Purpose: Pre-built library cache
- Contents: `/mnt/latest/` → longcut library

#### Sandboxes

**Configuration**:
```python
cpu = 1.0              # 1 CPU core
memory = 10240         # 10GB RAM
timeout = 3600         # 1 hour max
idle_timeout = 600     # 10 min idle
```

**Resources**:
- Encrypted tunnel on port 8899
- Git repository at /workspace
- Environment variables injected
- Volumes mounted

---

## Design Patterns

### 8.1 Facade Pattern (sheet_env)

**SpreadsheetEnv** combines four clients into a unified interface:

```python
class SpreadsheetEnv:
    def __init__(self):
        self.session_client = SheetSessionClient(...)
        self.agent_client = AgentClient(...)
        self.benchmark_client = BenchmarkClient(...)
        self.verification_client = VerificationClient(...)

    async def setup(self):
        """Delegates to session_client"""

    async def execute_code(self):
        """Delegates to agent_client"""

    async def verify_with_file(self):
        """Delegates to verification_client"""
```

**Benefits**:
- Simplified API for consumers
- Single import point
- Encapsulated complexity

---

### 8.2 Factory Pattern

**Task-based initialization**:

```python
# Factory method
env, task_def = await SpreadsheetEnv.from_task("Task_3")

# Equivalent to:
task_def = await BenchmarkClient.get_task_definition("Task_3")
env = SpreadsheetEnv(initial_file_path=task_def["initial_file"])
```

**Benefits**:
- Simplified initialization
- Automatic configuration
- Reduced boilerplate

---

### 8.3 Registry Pattern (orchestrator_env)

**Sandbox lifecycle tracking**:

```python
# Store sandbox metadata
sandbox_registry[key] = {
    "sandbox_id": str,
    "rpc_url": str,
    "created_at": timestamp,
    "instance_id": str,
    "run_id": str,
}

# Lookup for subsequent calls
sandbox_info = sandbox_registry[get_sandbox_key(instance_id, run_id)]
```

**Benefits**:
- Decouple creation from usage
- Support concurrent sandboxes
- Enable state persistence

---

### 8.4 Checkpoint/Restore Pattern

**State management via tool_call_sequence**:

```python
# Track execution history
env.tool_call_sequence = ["call_1", "call_2", "call_3"]

# Restore to earlier state
await env.restore_checkpoint("call_1")

# Resume from checkpoint
env.tool_call_sequence = ["call_1"]  # Reset sequence
```

**Benefits**:
- Fault tolerance
- Experimentation support
- Time-travel debugging

---

## Next Steps

- **[API Reference](API_REFERENCE.md)** - Detailed method documentation
- **[Quick Start Guide](QUICK_START.md)** - Get started in 5 minutes
- **[Deployment Guide](DEPLOYMENT.md)** - Production deployment
- **[Production Gaps](PRODUCTION_GAPS.md)** - Critical issues and fixes

---

**Questions?** Contact the Engineering Infrastructure team or open an issue in GitHub.
