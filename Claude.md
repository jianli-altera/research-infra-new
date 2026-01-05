# AI Coding Assistant Guidelines

This file provides guidelines for AI coding assistants (Claude, Cursor, etc.) working on the research-infra project.

## Project Overview

**research-infra** is an AI agent training platform for spreadsheet automation. The system:
- Collects execution trajectories from agent-environment interactions
- Trains agents via supervised fine-tuning (SFT) on Modal
- Runs benchmarks to evaluate agent performance
- Stores results in a unified data lake (Ocean)

---

## Documentation Map

This repository contains Python packages for training infrastructure, benchmarking, and a Next.js frontend for viewing results. Use this map to find relevant documentation.

### Quick Reference

| I want to... | Go to |
|--------------|-------|
| Understand the overall codebase | [`AGENT_GUIDE.md`](AGENT_GUIDE.md) |
| Set up local development | [`DEV_SETUP.md`](DEV_SETUP.md) |
| Understand training architecture | [`ARCHITECTURE_DIAGRAM.md`](ARCHITECTURE_DIAGRAM.md) |
| Run SFT training | [`TRAINING_README.md`](TRAINING_README.md) |
| Work with the Ocean data SDK | [`fundamental-ocean/README.md`](fundamental-ocean/README.md) |
| Understand Ocean SDK architecture | [`fundamental-ocean/fundamental_ocean/docs/`](fundamental-ocean/fundamental_ocean/docs/) |
| Run or analyze benchmarks | [`benchmarking/README.md`](benchmarking/README.md) |
| Understand benchmark verification | [`benchmarking/docs/`](benchmarking/docs/) |
| Work on agent implementations | [`agent/`](agent/) (see `.md` files in directory) |
| Understand agent architecture patterns | [`agent/DEPLOYMENT_VS_AGENT_LOOP.md`](agent/DEPLOYMENT_VS_AGENT_LOOP.md) |
| Work on RL environment | [`rl_env/`](rl_env/) (README is placeholder) |
| View benchmark results (UI) | [`benchmark_ui/README.md`](benchmark_ui/README.md) |
| Use the Shortcut SDK | [`shortcut_sdk/README.md`](shortcut_sdk/README.md) |
| Set up monitoring | [`monitoring/docs/`](monitoring/docs/) |
| Understand data pipelines | [`data-pipeline/README.md`](data-pipeline/README.md) |
| Check code health metrics | [`codehealth/README.md`](codehealth/README.md) |
| Learn research workflows | [`RESEARCHER_GUIDE.md`](RESEARCHER_GUIDE.md) |
| Verify releases | [`RELEASE_VERIFICATION_GUIDE.md`](RELEASE_VERIFICATION_GUIDE.md) |

### Core Components Documentation

| Topic | Location | Description |
|-------|----------|-------------|
| **Ocean Data Layer** | [`fundamental-ocean/`](fundamental-ocean/) | Data storage and processing SDK for execution traces |
| **Benchmarking** | [`benchmarking/`](benchmarking/) | End-to-end benchmark testing with Modal + FastAPI |
| **Agent** | [`agent/`](agent/) | Agent loop implementations (see `.md` docs in directory) |
| **RL Environment** | [`rl_env/`](rl_env/) | Excel environment simulation (README is placeholder) |

### Supporting Services Documentation

| Topic | Location | Description |
|-------|----------|-------------|
| **Benchmark UI** | [`benchmark_ui/`](benchmark_ui/) | Next.js dashboard for benchmark results |
| **Shortcut SDK** | [`shortcut_sdk/`](shortcut_sdk/) | Python SDK for Shortcut API interactions |
| **Shortcut WebEnv** | [`shortcut_webenv/`](shortcut_webenv/) | Modal service for Playwright browser automation |
| **Data Pipeline** | [`data-pipeline/`](data-pipeline/) | LangSmith trace processing and data flows |
| **Monitoring** | [`monitoring/`](monitoring/) | Better Stack + Modal health checks |
| **Tools** | [`tools/`](tools/) | Utility CLIs (orchestrator replay, etc.) |
| **Render Scaling** | [`render_scaling/`](render_scaling/) | Dynamic scaling for Render deployments |

### Cross-Stack Topics

| Topic | Python Backend | Frontend |
|-------|----------------|----------|
| **Benchmark Results** | [`benchmarking/service/`](benchmarking/service/) | [`benchmark_ui/`](benchmark_ui/) |
| **Data Storage** | [`fundamental-ocean/`](fundamental-ocean/) | N/A |
| **Agent Execution** | [`agent/`](agent/) + [`rl_env/`](rl_env/) | N/A |

---

## Essential Documentation

When working on this codebase, always consult these key documents:

### Core References

1. **[AGENT_GUIDE.md](AGENT_GUIDE.md)** - Complete codebase navigation
   - Start here for understanding the repository structure
   - Component overviews and relationships
   - Key entry points and data flows

2. **[DEV_SETUP.md](DEV_SETUP.md)** - Local development environment
   - Prerequisites and installation
   - Database and Modal setup
   - Development workflow

3. **[TRAINING_README.md](TRAINING_README.md)** - SFT training guide
   - Modal deployment for training
   - Checkpoint management
   - GCS artifact storage

### Specialized Guides

- **[ARCHITECTURE_DIAGRAM.md](ARCHITECTURE_DIAGRAM.md)** - Training deployment architecture
- **[RESEARCHER_GUIDE.md](RESEARCHER_GUIDE.md)** - Research workflows and experiments
- **[RELEASE_VERIFICATION_GUIDE.md](RELEASE_VERIFICATION_GUIDE.md)** - Release verification process
- **[fundamental-ocean/fundamental_ocean/docs/](fundamental-ocean/fundamental_ocean/docs/)** - Ocean SDK design docs
- **[monitoring/docs/](monitoring/docs/)** - Monitoring setup and proposals

### Benchmark Analysis

- **[benchmarking/docs/README.md](benchmarking/docs/README.md)** - Benchmarking system documentation index
  - [architecture/overview.md](benchmarking/docs/architecture/overview.md) - System architecture and data flow
  - [task_running/overview.md](benchmarking/docs/task_running/overview.md) - How tasks execute
  - [verification/](benchmarking/docs/verification/) - Scoring and verification strategies
  - [howto/](benchmarking/docs/howto/) - How-to guides for common tasks

---

## Component Architecture

### When to Use These Docs

1. **Before starting work** on any component
2. **When debugging** complex issues across multiple systems
3. **When planning** architecture changes or refactors
4. **When adding tests** to understand what's critical
5. **When onboarding** to understand system design

### Core Components

Each core component has its own README and documentation:

**1. Ocean Data Layer** (`fundamental-ocean/`)
- Data storage and processing layer for execution traces
- Python SDK + CLI tool
- PostgreSQL backend with Modal-based distributed processing

**2. Benchmarking System** (`benchmarking/`)
- End-to-end benchmark testing for AI agents
- Modal-based service with FastAPI endpoints
- Dual verification: programmatic + AI-based scoring

**3. Agent Implementations** (`agent/`)
- Agent loop implementations for training
- Multiple architecture docs in directory (`.md` files)
- Key docs: `DEPLOYMENT_VS_AGENT_LOOP.md`, `PRODUCTION_VS_TRAINING.md`
- Main code: `excel_agent_loop/orchestrator_excel_agent_loop.py`

**4. RL Environment** (`rl_env/`)
- Excel spreadsheet environment simulation
- Environment definitions for training
- Note: README is a placeholder; explore `envs/` subdirectory

### Integration with Work

**When fixing bugs**:
1. Read the relevant component's README to understand the system
2. Check for known issues in this document's "Known Issues" section
3. Verify your fix doesn't break existing behavior

**When adding features**:
1. Review architecture docs for related components
2. Follow existing patterns and design decisions
3. Add tests for new functionality

**When refactoring**:
1. Understand system boundaries from architecture docs
2. Check for dependencies across components
3. Ensure test coverage before and after changes

### File Reference Format

Code paths in documentation should be **clickable links**:
- Format: `` [`path/to/file.py`](path/to/file.py) ``
- Include line numbers when relevant: `:106-173`
- Navigate directly from docs to source code

---

## Package Manager & Workspace

This project uses **uv** as the package manager with a workspace configuration.

### Workspace Members

```
research-infra/
├── fundamental-ocean/     # Ocean data SDK
├── agent/                 # Agent implementations
├── rl_env/               # RL environment
├── benchmarking/         # Benchmarking service
├── shortcut_sdk/         # Python SDK
├── shortcut_webenv/      # Web environment service
├── render_scaling/       # Render scaling API
├── tools/                # Utility CLIs
├── eval/                 # Evaluation (placeholder)
└── data-pipeline/        # Data pipeline
```

### Quick Start

```bash
# Create virtual environment
uv venv --python 3.12
source .venv/bin/activate

# Install all dependencies
uv sync

# Optional: Install pre-commit hooks
uv run pre-commit install --allow-missing-config
```

---

## Key Technologies

| Category | Technologies |
|----------|--------------|
| **Core** | Python 3.10+, uv workspace |
| **Compute** | Modal (serverless), GCS (storage) |
| **ML/Training** | verl (from Modal image), LangGraph, LangChain, OpenAI |
| **Data** | PostgreSQL, SQLAlchemy, Alembic, DuckDB, PyArrow |
| **Web** | FastAPI, Uvicorn, Next.js, TypeScript, Tailwind |
| **Automation** | Playwright (browser automation) |
| **Monitoring** | Better Stack, Render |

---

## Planning System

When asked to plan or when complex work is needed:

1. **Create a plan** in `plans/<plan-name>-<date>.md`

2. **Use this format:**

   - Clear phases (numbered: 1, 2, 3...)
   - Subtasks within each phase as checkmarks: `- [ ]` (pending) or `- [x]` (done)

   **Important:** ALL phases must use checkmarks for their sub-tasks. Each checkmark should correspond to a single commit. The checkmark should be marked `- [x]` in the same commit that completes the sub-task.

   Example:

   ```markdown
   ## Phase 1: Core Implementation
   - [x] 1a: Add data models
   - [x] 1b: Implement core logic
   - [ ] 1c: Add error handling

   ## Phase 2: Testing
   - [ ] 2a: Add unit tests
   - [ ] 2b: Add integration tests
   ```

3. **Always update** the plan as you work:
   - Change status: TODO → IN_PROGRESS → DONE
   - Check off tasks and commit as completed
   - Add notes when making changes
   - Update "Last Updated"
   - Link to relevant GitHub issues and PRs when possible

4. **Mark DONE only when**:
   - All tasks are checked
   - All completion criteria are met
   - Changes are committed and tested

5. **Read existing plans** before starting related work

---

## CI/CD Checks Before Creating PRs

**CRITICAL**: Before creating a PR or pushing code, ALWAYS run these checks locally:

```bash
# 1. Format code
uv run ruff format .

# 2. Run linting
uv run ruff check .

# 3. Run type checking (where configured)
uv run mypy [relevant-files]

# 4. Run tests
uv run pytest

# 5. If all pass, then commit and push
git add -A
git commit -m "Your commit message"
git push
```

### Required Checks

1. **Ruff formatting**: `uv run ruff format --check .`
2. **Ruff linting**: `uv run ruff check .`
3. **Type checking**: `uv run mypy [files]` (where configured)
4. **Unit tests**: `uv run pytest`

### If CI/CD Fails

- **Ruff format errors**: Run `uv run ruff format .` to auto-fix
- **Lint errors**: Run `uv run ruff check --fix .` or fix manually
- **Type errors**: Fix type annotations in your code
- **Test failures**: Fix failing tests or update tests if behavior changed intentionally

**Never push code that fails local CI/CD checks.** Always run checks before pushing.

### After Pushing/Creating PR: Monitor CI/CD

After pushing or creating a PR, **always monitor CI/CD status** until all checks pass:

```bash
# Watch CI/CD status (updates every 10 seconds)
gh pr checks <PR_NUMBER> --watch

# Or check once
gh pr checks <PR_NUMBER>
```

**If any check fails**:
1. Review the failure in the GitHub Actions logs
2. Fix the issue locally
3. Run checks again to verify the fix
4. Commit and push the fix
5. Monitor CI/CD again until all pass

**Do not mark PR as ready for review until all CI/CD checks pass.**

### GitHub Workflows

The repository has several CI/CD workflows in `.github/workflows/`:

| Workflow | Purpose |
|----------|---------|
| `test.yml` | Python tests, linting, type checking |
| `python-formatting.yml` | Ruff format checks |
| `prettier-check.yml` | JavaScript formatting (benchmark_ui) |
| `deploy-modal-services.yml` | Auto-deploy Modal services |
| `deploy-main-bench.yml` | Main branch deployments |
| `protect-migration-files.yml` | Schema migration protection |
| `cleanup-stale-benchmarks.yml` | Stale benchmark cleanup |

---

## Deployment

### Modal Deployments

Most services deploy to Modal. Common commands:

```bash
# Deploy Modal services (dev)
./scripts/deploy-modal-dev.sh

# Deploy frontend (dev)
./scripts/deploy-frontend-dev.sh

# Run SFT training
modal run --detach --env training sft/orchestrator_sft_training.py

# Deploy Modal services (automated via CI/CD)
# See .github/workflows/deploy-modal-services.yml
```

### Development Environment Isolation

| Resource | Dev Pattern |
|----------|-------------|
| Database | Separate `dev` schema in GCP CloudSQL |
| Modal apps | Prefix with `{username}-` (e.g., `{user}-benchmark-service`) |
| GCS paths | Use `dev/` prefix where applicable |

---

## CLI Entry Points

| Command | Purpose | Package |
|---------|---------|---------|
| `ocean` | Ocean SDK CLI | fundamental-ocean |
| `shortcut-load-test` | Load testing tool | shortcut_sdk |
| `spreadjs-server` | Web environment service | shortcut_webenv |
| `orch-replay` | Orchestrator replay | tools |

---

## Data Flow Architecture

```
TRAINING PIPELINE:
━━━━━━━━━━━━━━━━━━
Agent Loop (agent/excel_agent_loop/)
    ↓ executes tasks
RL Environment (rl_env/) simulates Excel
    ↓ collects
Execution Trajectories
    ↓ stored in
Ocean Data Layer (fundamental-ocean/)
    ↓ used for
SFT Training (sft/ on Modal)
    ↓ saves
Checkpoints to GCS


BENCHMARKING PIPELINE:
━━━━━━━━━━━━━━━━━━━━━━
Benchmark Task Definition
    ↓
SDK Runner (benchmarking/runners/)
    ↓ Playwright automation
Programmatic Verification (cell-by-cell)
    ↓ + AI Scoring
Results Storage (PostgreSQL → Ocean)
    ↓
Benchmark UI (benchmark_ui/)
```

---

## Security Considerations

When working with this codebase:

1. **API Keys and Secrets**: Never commit credentials to git
   - Use environment variables or Modal secrets
   - Check for hardcoded credentials before committing

2. **Database Access**: Use parameterized queries
   - SQLAlchemy ORM handles this automatically
   - Never construct raw SQL with string interpolation

3. **Modal Deployments**: Use appropriate secret handling
   - See Modal documentation for secret management

---

## Known Issues & Active Work

| Area | Issue | Status |
|------|-------|--------|
| `rl_env/` | Needs cleanup (logging, type hints, test coverage) | Known issue |
| `rl_env/` | Hardcoded credentials need removal | Known issue |
| `rl_env/` | print() statements need proper logging | Known issue |
| `eval/` | Empty placeholder | Future evaluation framework |
| Benchmarking | PostgreSQL → Ocean migration | In progress |

**Be aware of these when working on related components.**

---

## Python Coding Standards

### Formatting

```bash
# Format with Ruff
uv run ruff format .

# Check linting
uv run ruff check .

# Fix auto-fixable issues
uv run ruff check --fix .
```

### Type Hints

- Add type hints to new code
- Use Pydantic for data validation
- Run mypy for type checking where configured

### Testing

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov

# Run specific test file
uv run pytest path/to/test_file.py
```

---

## Frontend (benchmark_ui)

The benchmark UI is a separate Next.js application:

```bash
cd benchmark_ui

# Install dependencies
pnpm install

# Run development server
pnpm run dev

# Build for production
pnpm run build

# Run linting
pnpm run lint
```

Configuration is in `.env.local` for environment variables.

---

## Getting Help

- **Codebase navigation**: Start with [`AGENT_GUIDE.md`](AGENT_GUIDE.md)
- **Component-specific docs**: Check README.md in each package directory
- **Architecture questions**: See [`ARCHITECTURE_DIAGRAM.md`](ARCHITECTURE_DIAGRAM.md)
- **Research workflows**: See [`RESEARCHER_GUIDE.md`](RESEARCHER_GUIDE.md)
