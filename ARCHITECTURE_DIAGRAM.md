# Architecture Diagram: Training Infrastructure Deployment

> **📖 Scope**: This document covers **training infrastructure deployment architecture** (Modal, verl, agent loops).
>
> For other architecture documentation:
> - **Ocean SDK architecture**: See [Ocean SDK Docs](fundamental-ocean/fundamental_ocean/docs/README.md)
> - **Overall system integration**: See [AGENT_GUIDE.md](AGENT_GUIDE.md)
> - **Benchmarking architecture**: See [Benchmarking Docs](benchmarking/docs/README.md)

## 🎯 The Complete Picture

```
┌─────────────────────────────────────────────────────────────────┐
│ YOUR LOCAL MACHINE                                              │
│                                                                 │
│  orchestrated_coding_agent/jeffrey/scripts/                    │
│  ├── flex_orchestrator.py                                      │
│  │   ├─> Builds Modal image                                    │
│  │   ├─> Mounts: verl/ directory                               │
│  │   ├─> Configures: Ray, volumes, env vars                    │
│  │   └─> Launches: run_orchestrator_flex.sh                    │
│  │                                                               │
│  └── flex_orchestrator.sh                                       │
│      └─> Wrapper that calls flex_orchestrator.py               │
│                                                                 │
│  training-infra/deployment/                                    │
│  └── excel_agent_deployment.py                                 │
│      ├─> Builds Modal image                                    │
│      ├─> Mounts: agent/ directory                              │
│      ├─> Configures: PYTHONPATH                                │
│      └─> Launches: verl training                               │
│                                                                 │
│  NO IMPORTS BETWEEN DEPLOYMENT SCRIPTS!                        │
│  Each is self-contained.                                       │
└──────────────────────┬──────────────────────────────────────────┘
                       │
                       │ modal run -d
                       │ (deploys code + config)
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│ MODAL CONTAINER                                                 │
│                                                                 │
│  /workspace/                                                    │
│  ├── verl/                        # verl framework (from image) │
│  │   └── experimental/                                          │
│  │       └── agent_loop/                                        │
│  │           └── agent_loop.py   # verl's base classes         │
│  │                                                               │
│  ├── agent/                       # Your agent code (mounted)   │
│  │   ├── excel_agent_loop/                                      │
│  │   │   └── orchestrator_excel_agent_loop.py                  │
│  │   │       └─> Imports: verl.AgentLoopBase                   │
│  │   │       └─> Registers: "orchestrator_excel_agent"         │
│  │   │                                                           │
│  │   └── excel_agent/                                           │
│  │       └── excel_agent.py                                     │
│  │           └─> Imports: verl.AgentLoopBase                   │
│  │           └─> Registers: "excel_agent"                      │
│  │                                                               │
│  └── recipe/orchestrator/                                       │
│      └── run_orchestrator_flex.sh  # Training script           │
│          └─> Runs: verl.trainer.fsdp_sft_trainer               │
│                                                                 │
│  Runtime Flow:                                                  │
│  1. Training script starts                                     │
│  2. verl reads config: agent_name="orchestrator_excel_agent"   │
│  3. verl looks up in registry                                  │
│  4. verl imports: OrchestratorExcelAgentLoop                   │
│  5. Agent runs, generates trajectories                         │
│  6. PPO optimizes based on trajectories                        │
│                                                                 │
│  NO CONNECTION TO DEPLOYMENT SCRIPTS!                          │
│  They already finished and exited.                             │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🔍 Import Flow Analysis

### Deployment Scripts (Run Locally):

```python
# flex_orchestrator.py
import modal              # ✅
import subprocess          # ✅
from pathlib import Path  # ✅

# ❌ Does NOT import:
# from agent.excel_agent_loop import ...
# from verl import ...

# Just mounts files:
.add_local_dir(TRANSFER_DIR, ...)
```

### Agent Implementation (Runs in Modal):

```python
# orchestrator_excel_agent_loop.py
from verl.experimental.agent_loop.agent_loop import AgentLoopBase  # ✅
from verl.tools.schemas import ToolResponse  # ✅
import httpx  # ✅

# ❌ Does NOT import:
# from jeffrey.scripts.flex_orchestrator import ...
# from deployment.excel_agent_deployment import ...

# Just implements interface:
@register("orchestrator_excel_agent")
class OrchestratorExcelAgentLoop(AgentLoopBase):
    ...
```

### verl Training Framework (Runs in Modal):

```python
# verl.trainer.fsdp_sft_trainer (verl's code, not yours)
from verl.experimental.agent_loop.agent_loop import _agent_loop_registry

config = load_config()
agent_name = config.rollout.name  # "orchestrator_excel_agent"

# ✅ Imports via registry:
agent_class = _agent_loop_registry[agent_name]
agent = agent_class(...)
```

**NO CIRCULAR DEPENDENCIES!** `(`✧)`

---

## 🎯 The "Dependency" Is Just Configuration

The ONLY connection between deployment and agent:

```python
# Deployment script has configuration:
AGENT_CODE_PATH = "/home/jackie/proj/training-infra/agent"
AGENT_NAME = "orchestrator_excel_agent"  # String reference

# Agent code has matching registration:
@register("orchestrator_excel_agent")  # ← Same string
class OrchestratorExcelAgentLoop(AgentLoopBase):
    ...
```

**This is loose coupling via convention** - not tight coupling via imports! `(￣ω￣)`

---

## 📂 Recommended File Organization

### Current State (Scattered):

```
orchestrated_coding_agent/
├── jeffrey/scripts/
│   ├── flex_orchestrator.py     # Jeffrey's deployment
│   └── flex_orchestrator.sh
│
└── training-infra/
    ├── agent/
    │   └── excel_agent_loop/    # Agent code
    │       └── orchestrator_excel_agent_loop.py
    │
    └── sft/
        └── orchestrator_sft_training.py  # Your deployment
```

### Recommended (Organized):

```
training-infra/
├── deployment/                           # All deployment scripts
│   ├── excel_agent_deployment.py        # Clean version
│   ├── flex_deployment.py               # Jeffrey's (optional move)
│   └── sft_deployment.py                # Your SFT deployment
│
└── agent/                                # All agent code
    ├── excel_agent_loop/
    │   └── orchestrator_excel_agent_loop.py
    └── excel_agent/
        └── excel_agent.py
```

**Benefits:**
- ✅ Clear separation: deployment/ vs agent/
- ✅ No name confusion
- ✅ Easy to find scripts
- ✅ Still no code dependencies!

---

## 💡 Quick Reference

| Question | Answer |
|----------|--------|
| Does agent import flex_orchestrator? | ❌ NO |
| Does flex_orchestrator import agent? | ❌ NO |
| How do they connect? | Via file mounting + registry string |
| Is refactoring needed? | ❌ NO - already clean! |
| What's the "dependency"? | Just file path configuration |

---

## 🎓 Summary

**Your Question:**
> "How should we not depend on jeffrey's flex_orchestrator?"

**My Answer:**
> **You already don't!** `ψ(｀∇´)ψ`

**Proof:**
```bash
$ grep -r "flex_orchestrator" training-infra/agent/*.py
# Result: (no matches)
```

**What's confusing you:**
- Both have "orchestrator" in the name
- Both are in the same repo
- Both related to training

**But they're cleanly separated:**
- Different directories
- Different imports
- Different responsibilities
- Connected only via file mounting + registry

**You don't need to refactor anything!** The architecture is correct.

## Related Documentation

### Ocean SDK Architecture
For the Ocean SDK data layer architecture:
- **[Ocean SDK Documentation](fundamental-ocean/fundamental_ocean/docs/README.md)** - Architecture overview and all components
- **[Core Module Architecture](fundamental-ocean/fundamental_ocean/docs/core/README.md)** - Ocean class and configuration
- **[Database Architecture](fundamental-ocean/fundamental_ocean/docs/db/architecture.md)** - Two-layer query system
- **[Processing Architecture](fundamental-ocean/fundamental_ocean/docs/processing/architecture.md)** - Distributed processing design

### Project Documentation
- **[Agent Guide](AGENT_GUIDE.md)** - Complete codebase navigation
- **[README](README.md)** - Quick start and overview
- **[Training Setup](TRAINING_README.md)** - SFT training with Modal
