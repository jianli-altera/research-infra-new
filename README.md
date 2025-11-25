# Fundamental Ocean Research Infrastructure

AI agent training platform for spreadsheet automation. Collect trajectories, train agents, run benchmarks, and store results in a unified data lake.

## Quick Start

```bash
# Clone and setup
git clone https://github.com/lyfegame/research-infra.git
cd research-infra
uv venv && source .venv/bin/activate && uv sync

# Setup pre-commit hooks (optional but recommended)
uv run pre-commit install

# Run benchmarks
cd benchmarking && ./service/deploy_dev.sh

# Train agents
modal run --detach --env training sft/orchestrator_sft_training.py
```

**Note:** Pre-commit hooks are optional for local development. CI will enforce formatting on all PRs regardless of whether you have hooks installed locally.

## Documentation

### 🎯 Start Here
**[AGENT_GUIDE.md](AGENT_GUIDE.md)** - Complete codebase navigation, architecture, component status, and getting started guide.

### Additional Documentation
- **[Architecture Diagram](ARCHITECTURE_DIAGRAM.md)** - Training infrastructure deployment patterns
- **[Training Setup](TRAINING_README.md)** - SFT training with Modal
- **[Ocean Data Layer](fundamental-ocean/README.md)** - Data storage and processing

## Components

This repository contains four major components. For detailed information on each, see [AGENT_GUIDE.md](AGENT_GUIDE.md):

1. **Ocean** ([fundamental-ocean/](fundamental-ocean/)) - Data storage and processing layer
2. **Benchmarking System** ([benchmarking/](benchmarking/)) - Task execution & verification
3. **Training Infrastructure** ([agent/](agent/), [sft/](sft/)) - Agent training on Modal
4. **RL Environment** ([rl_env/](rl_env/), [multicut/](multicut/)) - Excel simulation & VM control

## Project Status

⚠️ **Active research codebase** - Components at different maturity levels. See [AGENT_GUIDE.md](AGENT_GUIDE.md) for:
- Component status (Production / In Progress / Deprecated)
- Known issues and migration guides
- Approved cleanup plans

## Code Formatting

This repository uses [Ruff](https://docs.astral.sh/ruff/) for code formatting and linting. Formatting is enforced in CI on all PRs.

### Local Setup (Optional)

Pre-commit hooks automatically format your code before each commit:

```bash
uv run pre-commit install --allow-missing-config
```

Now `ruff format` will run automatically before each commit.

### Manual Formatting

Format all Python files:
```bash
uv run ruff format .
```
