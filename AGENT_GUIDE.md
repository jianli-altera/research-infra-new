# Research Infra Agent Guide

**AI agent training platform for spreadsheet automation. Collect trajectories, train agents, run benchmarks, store results.**

**Version:** v0.1
**Last updated:** 2025-10-22

---

## PROJECT STATUS & KNOWN ISSUES

**This is an active research codebase with multiple contributors at different stages of completion.**

### Critical Issues to Be Aware Of:
1. **training/ and sft/ folders should be unified** - Both contain training code, not yet consolidated
2. **eval/ folder is mostly empty** - Placeholder for future evaluation framework
3. **rl_env/ needs cleanup** - Approved cleanup plan exists in `rl_env/plan/` (4-week timeline)
   - 3 environments doing similar things (consolidating to 2)
   - 101 print() statements with no production logging
   - 0% type hints (target: 100%)
   - 3.7% test coverage (target: 60%+)
   - Hardcoded credentials in git (2+ secrets)
4. **Benchmarking backend migrating to Ocean** - In-progress migration from direct PostgreSQL to Ocean SDK
5. **multicut is replacing longcut_proxy** - Active VM control plane rewrite

**When working on this codebase, always check if you're in a deprecated or migration area first.**

---

## 📚 Documentation

**Before working on any task, check for documentation in the relevant component directory.**

### Key Documentation Files:
- **This file** - High-level codebase navigation
- `README.md` - Project overview and quick start
- `ARCHITECTURE_DIAGRAM.md` - Deployment and runtime architecture
- `rl_env/plan/` - Approved cleanup roadmap (4-week implementation)
- `agent/` - Multiple `.md` files documenting agent architecture patterns
- `benchmarking/docs/` - Benchmarking architecture and guides
- `multicut/docs/` - Control plane system design

---

## Architecture

This repository contains **four major components**:

```
┌─────────────────────────────────────────────────────────────────┐
│ 1. OCEAN DATA LAYER                                             │
│    fundamental-ocean/ - Data storage and processing             │
│    📚 Docs: fundamental-ocean/fundamental_ocean/docs/           │
└─────────────────────────────────────────────────────────────────┘
   ↓ Stores execution traces & benchmark results
   ↓
┌─────────────────────────────────────────────────────────────────┐
│ 2. BENCHMARKING SYSTEM                                          │
│    benchmarking/ + benchmark_ui/                                │
│    - Run agents on tasks (Playwright automation)                │
│    - Verify results (programmatic + AI scoring)                 │
│    - Store in PostgreSQL → migrating to Ocean                   │
└─────────────────────────────────────────────────────────────────┘
   ↓ Generates training data
   ↓
┌─────────────────────────────────────────────────────────────────┐
│ 3. TRAINING & AGENT LOOP                                        │
│    agent/ + sft/ (+ training/ - to be unified)                  │
│    - Agent implementations with abstract base classes           │
│    - SFT training orchestration (Modal + verl)                  │
│    - Trajectory collection for RL                               │
└─────────────────────────────────────────────────────────────────┘
   ↓ Needs environment simulation
   ↓
┌─────────────────────────────────────────────────────────────────┐
│ 4. RL ENVIRONMENT & VM CONTROL                                  │
│    rl_env/ - Excel spreadsheet environment simulation           │
│    multicut/ - VM control plane (replacing longcut_proxy/)      │
│    - Manage Windows VMs for Excel automation                    │
│    - Session management and task execution                      │
└─────────────────────────────────────────────────────────────────┘
```

### Data Flow:

```
TRAINING PIPELINE:
━━━━━━━━━━━━━━━━
1. Agent Loop (agent/excel_agent_loop/) executes tasks
   ↓
2. RL Environment (rl_env/) simulates Excel via VMs (multicut/)
   ↓
3. Trajectories collected (states, actions, rewards)
   ↓
4. SFT Training (sft/orchestrator_sft_training.py) on Modal
   ↓
5. Checkpoints saved to GCS bucket


BENCHMARKING PIPELINE:
━━━━━━━━━━━━━━━━━━━━━
1. Task submission (benchmark_ui or CLI)
   ↓
2. Playwright runner (benchmarking/runners/) launches browser
   ↓
3. Agent executes task in Excel environment
   ↓
4. Verification (benchmarking/programmatic_verification/)
   ↓
5. Results stored: PostgreSQL + GCS
   ↓
6. Query database (fundamental-ocean/)


DATA QUERY PIPELINE:
━━━━━━━━━━━━━━━━━━━
Ocean → PostgreSQL → Type-safe Pydantic models
```

---

## Tech Stack

### Data Layer (Ocean)
- **Python API** with Pydantic models
- **PostgreSQL** backend with 3-layer query architecture
- **Modal** for distributed processing
- **psycopg2** for raw SQL queries

### Training Infrastructure
- **Modal** for distributed training (H100/H200 GPUs)
- **verl** framework for RL/SFT training
- **WandB** for experiment tracking
- **GCS** for checkpoint storage
- **Ray** for distributed execution

### Benchmarking
- **Modal** for sandboxed execution
- **FastAPI** backend server
- **Playwright** for browser automation
- **PostgreSQL** for results storage
- **GCS** for artifact storage
- **Next.js + React** frontend (benchmark_ui/)

### VM Control
- **AWS EC2** for Windows VMs
- **Modal** for API server deployment
- **FastAPI** for control plane API
- **WebSockets** for real-time communication

---

## Project Structure

### Root-Level Files

**What belongs at the root:**
- **Documentation only** (`.md` files) - High-level guides and architecture docs
- **Configuration only** - `pyproject.toml`, `uv.lock`, `.gitignore`, `LICENSE`
- **No scripts** - All scripts go in `scripts/` directory
- **No code** - All implementation code goes in component directories

```
├── README.md                   # ✅ Project overview
├── AGENT_GUIDE.md             # ✅ Codebase navigation
├── ARCHITECTURE_DIAGRAM.md    # ✅ Deployment architecture
├── TRAINING_README.md         # ✅ Training guide
├── DEV_SETUP.md              # ✅ Development setup
├── LICENSE                    # ✅ License file
├── pyproject.toml            # ✅ UV workspace config
├── uv.lock                   # ✅ Dependency lock
├── .gitignore                # ✅ Git config
└── scripts/                  # ✅ Deployment/utility scripts
    ├── deploy-frontend-dev.sh
    ├── deploy-modal-dev.sh
    ├── ocean-migrate.sh
    └── fetch_modal_secret.py
```

**What does NOT belong at the root:**
- ❌ Python implementation files (`.py`) - goes in component directories
- ❌ Shell scripts at root level - goes in `scripts/`
- ❌ Design/planning documents - goes in component `docs/` or delete after implementation
- ❌ Test files - goes in component `tests/`
- ❌ Build artifacts or generated files

### Component Structure

```
fundamental-ocean/
├── fundamental-ocean/          # 1. Ocean Data Lake
│   ├── fundamental_ocean/      # Main package
│   │   ├── core/              # Ocean, Executions, Tasks, Manifests
│   │   ├── db/                # 3-layer DB architecture
│   │   │   ├── database.py    # Layer 1: Raw SQL
│   │   │   ├── executions.py  # Layer 2: Query builders
│   │   │   └── helpers/       # Query utilities
│   │   ├── cli/               # CLI commands
│   │   ├── models.py          # Pydantic models (Layer 3)
│   │   ├── processing/        # Modal processing
│   │   └── alembic/           # DB migrations
│   └── pyproject.toml
│
├── agent/                      # 2A. Agent Implementation & Training Loop
│   ├── agent_loop.py          # CORE: 56KB async LLM manager
│   ├── abstract/              # Base classes for adaptation
│   │   ├── base_execution_manager.py
│   │   ├── base_session_manager.py
│   │   ├── base_generation_backend.py
│   │   └── (other base classes)
│   ├── excel_agent_loop/      # MAIN AGENT LOOP
│   │   └── orchestrator_excel_agent_loop.py  # 125KB orchestrator
│   ├── excel_agent/           # Production agent
│   │   ├── production_excel_agent.py
│   │   ├── generation_backend.py
│   │   ├── modal_sandbox_client.py
│   │   └── (execution managers)
│   ├── generation/            # Checkpoint generation
│   └── utils/                 # Utilities
│
├── sft/                        # 2B. Supervised Fine-Tuning
│   └── orchestrator_sft_training.py  # Modal SFT deployment
│
├── training/                   # ⚠️ TO BE UNIFIED WITH sft/
│   └── (training utilities)
│
├── rl_env/                     # 3. RL Environment (⚠️ CLEANUP IN PROGRESS)
│   ├── envs/                  # Spreadsheet environments
│   │   ├── sheet_env/         # PRIMARY (after cleanup)
│   │   ├── spreadsheet_env/   # Legacy (consolidating)
│   │   └── orchestrator_env/  # Legacy (deprecating)
│   ├── plan/                  # ⭐ APPROVED CLEANUP PLAN (4 weeks)
│   │   ├── EXECUTIVE_SUMMARY.md
│   │   ├── CLEANUP_ROADMAP.md
│   │   ├── base.py           # New base protocol
│   │   ├── config.py         # Centralized config
│   │   └── (migration tools)
│   └── tests/                 # Tests (3.7% coverage → 60%)
│
├── multicut/                   # 4A. VM Control Plane (NEW)
│   ├── servers/
│   │   ├── api_server/        # FastAPI control plane
│   │   ├── cli/               # Modal deployment
│   │   ├── scheduler/         # Job scheduler
│   │   └── vm_provider/       # AWS EC2 management
│   ├── agent_proxy/           # LangGraph proxy
│   ├── cutlet/                # Agent on VMs
│   └── webenv/                # Web environment control
│
├── longcut_proxy/              # 4B. ⚠️ DEPRECATED (use multicut)
│   └── (legacy VM proxy)
│
├── benchmarking/               # 5. Benchmark Runner & Verification
│   ├── service/               # Modal service + FastAPI
│   │   ├── main.py           # Entry point (run_shortcut, etc)
│   │   ├── routes/           # API endpoints
│   │   └── deployment/       # Modal configuration
│   ├── runners/               # Playwright automation
│   ├── programmatic_verification/  # Scoring engine
│   │   ├── verification_core.py
│   │   └── verifier_definitions/
│   ├── type/                  # Data models
│   └── cli/                   # Command-line tools
│
├── benchmark_ui/               # 6. React/Next.js Frontend
│   ├── app/                   # Next.js pages
│   └── components/            # React components
│
├── tools/                      # 7. Utilities
│   └── orchestrator_replay/   # Session replay & debugging
│
├── eval/                       # ⚠️ MOSTLY EMPTY (future)
├── rl_data/                    # ⚠️ STUB (future)
├── deployment/                 # Deployment configs
└── downloads/                  # Downloaded artifacts
```

---

## Core Principles

1. **⭐ Four components, different maturity levels** - Ocean is production-ready, rl_env needs cleanup, eval is stub
2. **⭐ Check migration status first** - Before working on a module, check if it's deprecated or being migrated
3. **Abstract base classes for agents** - agent/abstract/ provides interfaces for adaptation
4. **Modal for distribution** - Training, benchmarking, and VM control all use Modal
5. **Registry-based agent discovery** - `@register("agent_name")` for loose coupling
6. **Ocean for data storage** - Storage and processing of execution traces
7. **3-layer database architecture** - Raw SQL → Query builders → Pydantic models
8. **File mounting, not imports** - Deployment scripts mount code, don't import it
9. **PostgreSQL + GCS storage** - Migrating to full Ocean integration
10. **Approved plans exist** - Check `rl_env/plan/` and `benchmarking/plans/` for improvement roadmaps

---

## Module Boundaries

**When working on a module, understand its dependencies and status:**

| Module | Path | Status | Dependencies | Purpose |
|--------|------|--------|-------------|---------|
| **Ocean** | `fundamental-ocean/` | ✅ Production | PostgreSQL, Modal | Data storage & processing |
| **Agent Loop** | `agent/` | ✅ Production | verl, rl_env, Modal | Agent implementation |
| **SFT Training** | `sft/` | ✅ Production | agent/, Modal, verl | SFT orchestration |
| **Training Utils** | `training/` | ⚠️ Unify with sft/ | - | Training utilities |
| **RL Environment** | `rl_env/` | ⚠️ Cleanup approved | multicut/ | Excel simulation |
| **Multicut** | `multicut/` | ✅ Active dev | AWS, Modal | VM control plane |
| **Longcut Proxy** | `longcut_proxy/` | ❌ Deprecated | - | Legacy VM proxy |
| **Benchmarking** | `benchmarking/` | ✅ Production | Ocean, rl_env | Benchmark runner |
| **Benchmark UI** | `benchmark_ui/` | ✅ Production | benchmarking/ | Web frontend |
| **Eval** | `eval/` | ⚠️ Stub | - | Future eval framework |
| **RL Data** | `rl_data/` | ⚠️ Stub | - | Future data utilities |
| **Tools** | `tools/` | ✅ Production | - | Session replay |

### Status Legend:
- ✅ **Production**: Ready to use, actively maintained
- ⚠️ **In Progress**: Usable but cleanup/migration planned
- ❌ **Deprecated**: Don't use, being replaced

---

## Component Entry Points

### 1. Ocean Data Layer

**Key Files:**
- `fundamental_ocean/core/ocean.py` - Main Ocean class
- `fundamental_ocean/db/` - Database layer
- `fundamental_ocean/models.py` - Pydantic models

**Documentation:**
- **[Ocean Documentation](fundamental-ocean/fundamental_ocean/docs/README.md)** - Implementation details

---

### 2. Training & Agent Loop

**Agent Registration (runs in Modal):**
```python
# agent/excel_agent_loop/orchestrator_excel_agent_loop.py
from verl.experimental.agent_loop.agent_loop import AgentLoopBase, register

@register("orchestrator_excel_agent")
class OrchestratorExcelAgentLoop(AgentLoopBase):
    async def rollout(self, prompts: List[str]) -> Trajectories:
        # Collect trajectories for training
        pass
```

**SFT Training Deployment:**
```bash
# Deploy SFT training (14B model, 8 H200 GPUs)
modal run --detach --env training sft/orchestrator_sft_training.py

# Custom: 0.5B model, 4 H100 GPUs
modal run --detach --env training sft/orchestrator_sft_training.py \
  --initial-model-path "Qwen/Qwen2.5-Coder-0.5B-Instruct" \
  --gpu-spec "H100:4" \
  --nproc-per-node 4
```

**Key Architecture:**
```
Deployment Script (local)
  └─> Mounts agent/ directory to Modal
      └─> verl.trainer.fsdp_sft_trainer (in container)
          └─> Looks up _agent_loop_registry["orchestrator_excel_agent"]
              └─> Imports OrchestratorExcelAgentLoop
                  └─> Collects trajectories
                      └─> PPO optimization
```

**Key Files:**
- `agent/agent_loop.py:1` - Core async LLM manager (56KB)
- `agent/excel_agent_loop/orchestrator_excel_agent_loop.py:1` - Main agent loop (125KB)
- `agent/abstract/base_*.py` - Adapter pattern base classes
- `sft/orchestrator_sft_training.py:1` - Modal SFT deployment

**Documentation:**
- `agent/ADAPTER_STRATEGY_PATTERN.md` - Adapter pattern guide
- `agent/DEPLOYMENT_VS_AGENT_LOOP.md` - Deployment architecture
- `agent/NO_DEPENDENCIES_PROOF.md` - Dependency analysis
- `agent/CLEAN_SEPARATION_GUIDE.md` - Clean architecture guide

---

### 3. RL Environment

**⚠️ IMPORTANT: Check `rl_env/plan/` for approved cleanup roadmap before making changes!**

**Current Usage (will change):**
```python
# Three environments exist (consolidating to 2)
from rl_env.envs.sheet_env import SpreadsheetEnv  # PRIMARY (after cleanup)
from rl_env.envs.spreadsheet_env import SpreadsheetEnv  # Legacy
from rl_env.envs.orchestrator_env import ...  # Legacy

env = SpreadsheetEnv(task_id="task_123")
observation = env.reset()
result = env.step(action)
```

**Future Usage (after cleanup):**
```python
from rl_env.envs.sheet_env import SpreadsheetEnv
from rl_env.config import settings
from rl_env.exceptions import RetryableError

env = SpreadsheetEnv(task_id="task_123")
# Fully typed, logged, tested
```

**Cleanup Status:**
- **Plan**: 4 weeks, approved by CTO
- **ROI**: $40K investment → $203K annual return (5x in Year 1)
- **Implementation files**: All in `rl_env/plan/`
- **Key metrics**:
  - Type coverage: 0% → 100%
  - Test coverage: 3.7% → 60%+
  - print() count: 101 → 0
  - Environments: 3 → 2
  - Hardcoded secrets: 2 → 0

**Key Files:**
- `rl_env/envs/sheet_env/sheet_env.py:1` - Primary environment (after cleanup)
- `rl_env/plan/EXECUTIVE_SUMMARY.md` - Cleanup plan overview
- `rl_env/plan/CLEANUP_ROADMAP.md` - Detailed 4-week roadmap
- `rl_env/plan/base.py` - New base protocol (ready)
- `rl_env/plan/config.py` - Centralized config (ready)

---

### 4. VM Control Plane

**⚠️ Use multicut/ (NEW), not longcut_proxy/ (DEPRECATED)**

**Multicut Control Plane:**
```bash
# Start API server
uv run -m multicut.servers.cli.main

# API server runs on port 8000
# Manages EC2 VMs, sessions, and agent communication
```

**Cutlet Agent (on VMs):**
```bash
# Runs on each Windows VM
uv run -m multicut.cutlet.main

# Sends heartbeats to API server
# Executes commands from control plane
```

**Architecture:**
```
Agent Request
  ↓
API Server (multicut/servers/api_server/)
  ↓
VM Provider (AWS EC2)
  ↓
Cutlet Agent (on VM)
  ↓
Excel Application
```

**Key Files:**
- `multicut/servers/api_server/app.py:1` - FastAPI control plane
- `multicut/cutlet/main.py:1` - VM agent
- `multicut/docs/system_design/architecture.md` - System design
- `longcut_proxy/` - ❌ DO NOT USE (deprecated)

---

### 5. Benchmarking System

**Modal Deployment:**
```bash
# Deploy service
./benchmarking/service/deploy_dev.sh

# Teardown
./benchmarking/service/teardown_dev.sh
```

**Run Benchmarks:**
```python
# Via Modal function
import modal
run_shortcut = modal.Function.lookup("benchmark-dev", "run_shortcut")
result = run_shortcut.remote(task_definition)

# Or via API
import requests
response = requests.post("http://localhost:8000/benchmarks", json={
    "task_definition": {...}
})
```

**API Endpoints:**
```
GET  /benchmarks                 # List benchmark runs
GET  /benchmarks/{request_id}    # Get specific run
GET  /scores/{request_id}        # Verification scores
POST /visualize                  # Generate diff visualizations
GET  /tests                      # List test tasks
POST /tests                      # Submit new test
```

**Workflow:**
```
1. Task Submission
   ↓
2. run_shortcut() or run_longcut()
   ↓
3. Playwright Runner (browser automation)
   ↓
4. Agent Execution (Excel environment)
   ↓
5. run_verification() x N (parallel)
   ↓
6. Programmatic + AI scoring (0-10)
   ↓
7. Store: PostgreSQL + GCS
   ↓
8. Query via Ocean
```

**Key Files:**
- `benchmarking/service/main.py:1` - Modal functions (run_shortcut, run_verification)
- `benchmarking/runners/playwright_runner.py:1` - Browser automation
- `benchmarking/programmatic_verification/verification_core.py:1` - Scoring engine
- `benchmarking/service/app.py:1` - FastAPI server

---

### 6. Benchmark Frontend

**Development:**
```bash
cd benchmark_ui
pnpm install
pnpm dev
# Runs on http://localhost:3000
```

**Key Files:**
- `benchmark_ui/app/page.tsx` - Main page
- `benchmark_ui/components/` - React components

---

## Common Tasks

### Task 1: Query Execution Traces

**Use Ocean:**

```python
# Query and process execution traces
from fundamental_ocean import Ocean

with Ocean() as ocean:
    executions = ocean.executions.query(
        benchmark_run_id="abc123",
        min_score=8.0
    )

    for exec in executions:
        print(f"{exec.task_id}: {exec.agent_trace.model}")
```

**See:**
- [fundamental-ocean/README.md](fundamental-ocean/README.md) - Ocean overview
- [fundamental-ocean/fundamental_ocean/docs/README.md](fundamental-ocean/fundamental_ocean/docs/README.md) - Complete documentation

---

### Task 2: Run a Benchmark

**Deploy and run:**

```bash
# 1. Deploy service
cd benchmarking
./service/deploy_dev.sh

# 2. Submit task (Python API)
modal run service.main::run_shortcut \
  --task-definition '{"task_id": "task_123", ...}'

# 3. Check results
curl http://localhost:8000/benchmarks/{request_id}
```

**See:** `benchmarking/README.md` | `benchmarking/service/main.py:1`

---

### Task 3: Train an Agent (SFT)

**Deploy training job:**

```bash
# Default: 14B model, 8 H200 GPUs
modal run --detach --env training sft/orchestrator_sft_training.py

# Monitor on WandB dashboard
# Checkpoints saved to GCS bucket
```

**Register new agent:**

```python
# agent/my_agent_loop/my_agent.py
from verl.experimental.agent_loop.agent_loop import AgentLoopBase, register

@register("my_agent")
class MyAgentLoop(AgentLoopBase):
    async def rollout(self, prompts):
        # Implementation
        pass

# Update sft/orchestrator_sft_training.py config:
# agent_name="my_agent"
```

**See:** `agent/README.MD` | `sft/orchestrator_sft_training.py:1`

---

### Task 4: Work on RL Environment

**⚠️ BEFORE EDITING: Read the cleanup plan!**

```bash
# 1. Read the plan
cat rl_env/plan/EXECUTIVE_SUMMARY.md
cat rl_env/plan/CLEANUP_ROADMAP.md

# 2. Understand current issues
# - 3 environments (pick sheet_env as primary)
# - No logging (101 print() statements)
# - No type hints
# - Hardcoded secrets
# - 3.7% test coverage

# 3. Follow cleanup phases (4 weeks)
# Week 1: Foundation (type hints, config, base classes)
# Week 2: Testing (unit tests, integration tests)
# Week 3: Hardening (error taxonomy, logging)
# Week 4: Polish (consolidate envs, documentation)
```

**Key patterns from cleanup plan:**

```python
# NEW: Type-safe config
from rl_env.config import settings

# NEW: Clear error semantics
from rl_env.exceptions import RetryableError, NetworkError

# NEW: Structured logging
from rl_env.logging import get_logger
logger = get_logger(__name__)
```

**See:** `rl_env/plan/` | `rl_env/README.MD`

---

### Task 5: Deploy VM Control Plane

**Multicut deployment:**

```bash
# 1. Start control plane
cd multicut
uv run -m multicut.servers.cli.main

# 2. On each Windows VM, start cutlet agent
uv run -m multicut.cutlet.main

# 3. API available at http://localhost:8000/api
```

**Key endpoints:**
- `/api/vms` - List VMs
- `/api/sessions` - Manage sessions
- `/api/agent/*` - Agent communication

**See:** `multicut/README.md` | `multicut/docs/system_design/architecture.md`

---

## Environment Variables

```bash
# Ocean Data Lake
DATABASE_URL=postgresql://user:pass@host:5432/ocean
MODAL_TOKEN_ID=...
MODAL_TOKEN_SECRET=...

# Training (Modal env: training)
GCS_BUCKET=fundamental-checkpoints
WANDB_API_KEY=...
WANDB_PROJECT=excel-agent-training

# Benchmarking
BENCHMARK_DB_URL=postgresql://...
GCS_VOLUME=/data

# Multicut VM Control
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
API_SERVER_URL=http://localhost:8000/api

# ⚠️ RL_ENV: Hardcoded credentials being migrated
# See rl_env/plan/config.py for centralized config approach
```

---

## Development Quick Start

```bash
# 1. Clone repository
git clone https://github.com/lyfegame/research-infra.git
cd research-infra

# 2. Setup virtual environment (workspace root)
uv venv && source .venv/bin/activate
uv sync

# 3. Install specific components (workspace members)
uv pip install -e fundamental-ocean/
uv pip install -e agent/
uv pip install -e benchmarking/
uv pip install -e multicut/

# 4. Configure Modal
modal config set-environment training

# 5. Setup database (for Ocean)
cd fundamental-ocean
alembic upgrade head

# 6. Verify installation
python -c "from fundamental_ocean import Ocean; print('Ocean ready')"
```

---

## Testing

```bash
# Ocean tests
cd fundamental-ocean
pytest tests/

# RL Environment tests (⚠️ 3.7% coverage, improving to 60%+)
cd rl_env
pytest tests/

# Benchmarking tests
cd benchmarking
pytest tests/

# Agent tests
cd agent
pytest tests/
```

---

## Key Design Patterns

### 1. Registry-Based Agent Discovery

**Problem**: Deployment scripts can't import agent code (different environments)
**Solution**: String-based registry with `@register` decorator

```python
# Agent implementation (agent/excel_agent_loop/orchestrator_excel_agent_loop.py)
@register("orchestrator_excel_agent")
class OrchestratorExcelAgentLoop(AgentLoopBase):
    pass

# Deployment script (sft/orchestrator_sft_training.py)
# Just sets string config:
agent_name = "orchestrator_excel_agent"

# verl framework discovers agent at runtime:
agent_class = _agent_loop_registry[agent_name]
```

**See:** `agent/DEPLOYMENT_VS_AGENT_LOOP.md` | `ARCHITECTURE_DIAGRAM.md`

---

### 2. Adapter Pattern for Base Classes

**Problem**: Different deployment environments need different implementations
**Solution**: Abstract base classes with clean interfaces

```python
# Base interfaces (agent/abstract/)
class BaseExecutionManager:
    async def execute_code(self, code: str) -> Dict

class BaseSessionManager:
    async def create_session(self) -> str
    async def get_session(self, session_id: str) -> Session

# Implementations
class ModalNotebookExecutionManager(BaseExecutionManager):
    # Modal-specific execution

class InteractiveNotebookSessionManager(BaseSessionManager):
    # Interactive session management
```

**See:** `agent/ADAPTER_STRATEGY_PATTERN.md`

---

### 3. 3-Layer Database Architecture

**Problem**: Type safety vs. flexibility in database queries
**Solution**: 3 layers with clear responsibilities

```
Layer 1: Raw SQL (db/database.py)
  ↓ psycopg2 connection
Layer 2: Query Builders (db/executions.py, db/tasks.py)
  ↓ SQL string generation with filters
Layer 3: Pydantic Models (models.py)
  ↓ Type-safe interfaces
```

```python
# Layer 3: Type-safe usage
executions = ocean.executions.query(min_score=8.0)
# → Layer 2: Builds SQL with filters
# → Layer 1: Executes raw query
# → Layer 3: Returns List[BenchmarkExecution]
```

**See:** `fundamental_ocean/db/`

---

### 4. File Mounting, Not Imports

**Problem**: Deployment scripts run locally, agent code runs in Modal
**Solution**: Mount files as volumes, discover via registry

```python
# Deployment script (local machine)
image = modal.Image.debian_slim().add_local_dir(
    local_path="./agent",
    remote_path="/workspace/agent"
)

# NO IMPORTS of agent code!
# Just configuration:
agent_name = "orchestrator_excel_agent"  # String reference
```

**See:** `ARCHITECTURE_DIAGRAM.md`

---

## Migration & Deprecation Guide

### Active Migrations:

1. **longcut_proxy → multicut**
   - **Status**: Active development
   - **Action**: Use `multicut/` for all new VM control work
   - **Timeline**: longcut_proxy will be removed after full migration

2. **Benchmark backend → Ocean SDK**
   - **Status**: In progress
   - **Action**: Prefer Ocean SDK for querying benchmark results
   - **Current**: Direct PostgreSQL + GCS still works
   - **Future**: Full Ocean integration

3. **RL Environment Cleanup**
   - **Status**: Plan approved, ready to implement
   - **Action**: Read `rl_env/plan/` before making changes
   - **Timeline**: 4 weeks (Week 1: Foundation, Week 2: Testing, etc.)
   - **Key changes**: 3→2 environments, type hints, logging, config

4. **training/ → sft/ unification**
   - **Status**: Not started
   - **Action**: Avoid adding to `training/`, use `sft/` instead
   - **Timeline**: TBD

### Deprecated Components:

| Component | Status | Replacement | Action |
|-----------|--------|-------------|--------|
| `longcut_proxy/` | Deprecated | `multicut/` | Don't use |
| `training/` | To be unified | `sft/` | Use `sft/` for new code |
| `rl_env/envs/orchestrator_env/` | Consolidating | `sheet_env/` | Prefer sheet_env |
| `eval/` | Stub | TBD | Don't use yet |
| `rl_data/` | Stub | TBD | Don't use yet |

---

## Quick Reference

### Component Status Matrix:

| Component | Ready? | Docs | Entry Point |
|-----------|--------|------|-------------|
| Ocean | ✅ Yes | `fundamental-ocean/README.md` | Python API |
| Agent Loop | ✅ Yes | `agent/README.MD` | `@register` decorator |
| SFT Training | ✅ Yes | `sft/README.MD` | `modal run sft/orchestrator_sft_training.py` |
| RL Env | ⚠️ Cleanup | `rl_env/plan/` | `sheet_env.SpreadsheetEnv` |
| Multicut | ✅ Dev | `multicut/README.md` | `uv run -m multicut.servers.cli.main` |
| Benchmarking | ✅ Yes | `benchmarking/README.md` | `./service/deploy_dev.sh` |
| Benchmark UI | ✅ Yes | `benchmark_ui/` | `pnpm dev` |
| Longcut | ❌ No | - | Use multicut instead |
| Eval | ❌ No | - | Stub only |

### File Size Reference (for context):
- `agent/agent_loop.py` - 56KB (core LLM manager)
- `agent/excel_agent_loop/orchestrator_excel_agent_loop.py` - 125KB (main loop)
- `rl_env/` - 101 print() statements (cleanup target: 0)
- `rl_env/tests/` - 3.7% coverage (cleanup target: 60%+)

### Contact Points:
- **RL Environment cleanup**: See `rl_env/plan/CTO_INSIGHTS.md` for approval details
- **Training questions**: Check `agent/` documentation files
- **Data queries**: Use Ocean (`fundamental-ocean/`)
- **VM control**: Use multicut (`multicut/docs/`)

---

## Summary

**fundamental-ocean is a modular RL training platform for spreadsheet agents:**

1. **Ocean Data Lake** (`fundamental-ocean/`) - Query execution traces with type-safe API
2. **Agent Training** (`agent/` + `sft/`) - Train agents via SFT/RL on Modal
3. **RL Environment** (`rl_env/`) - Excel simulation (cleanup in progress)
4. **VM Control** (`multicut/`) - Manage Windows VMs for Excel automation
5. **Benchmarking** (`benchmarking/` + `benchmark_ui/`) - Run and score agent tasks

**Key characteristics:**
- ✅ Mature data layer (Ocean)
- ✅ Production training infrastructure (Modal + verl)
- ⚠️ RL environment needs cleanup (plan approved)
- ✅ Active VM control development (multicut)
- ⚠️ Some consolidation needed (training/sft, eval stub)

**Before working on ANY component:**
1. Check this guide for status (✅/⚠️/❌)
2. Read component-specific README
3. Check for migration plans (especially `rl_env/plan/`)
4. Understand if code is deprecated

**The codebase is agent-friendly with clear abstractions, but check status before diving in!**

---

**For detailed component documentation, see individual README.md files in each directory.**
