# Project Structure Overview

**Training data generation platform for Excel AI agent.**

---

## Directory Organization

```
shortcut-data/
├── src/                    # Application code
├── data/                   # Raw and generated data
├── tests/                  # Test suites
├── scripts/                # Utility scripts
├── docs/                   # Documentation
├── pyproject.toml          # Dependencies
└── CLAUDE.md               # Development workflow
```

---

## Core Modules

**src/core/** - Shared infrastructure (API client, verification, utilities)
**src/task_generation/** - 6-step pipeline (preprocess → generate → refine → split → screen → filter)
**src/preprocessors/** - Convert various sources to standard format
**src/spreadsheetbench/** - Benchmark evaluation (binary correctness)

---

## Data Flow

```
Raw materials (data/sources/)
    ↓
Preprocessors standardize
    ↓
Pipeline generates tasks
    ↓
Verification filters quality
    ↓
Training dataset (data/generated/)
```

---

## Why This Organization

**Modularity** - Each component has clear responsibility
**Reusability** - Core utilities shared across pipelines
**Testability** - Clean separation enables comprehensive testing
**Scalability** - Async architecture supports 300+ concurrent agents
**Maintainability** - Single source of truth for config and utilities

---

## Key Configuration

**pyproject.toml** - Python dependencies, project metadata
**src/core/config.py** - API settings, thresholds, concurrency limits
**.gitattributes** - Git LFS for large files (Excel, PDF)

---

## Development Tools

**uv** - Fast package manager (`uv sync`, `uv run`)
**pytest** - Testing framework
**ruff** - Linting and formatting
**Git LFS** - Large file tracking

---

## Module Documentation

- [core/core.md](core/core.md) - Shared infrastructure
- [core/task_generation.md](core/task_generation.md) - Training pipeline
- [core/spreadsheetbench.md](core/spreadsheetbench.md) - Benchmark evaluation
- [core/preprocessors.md](core/preprocessors.md) - Source adapters
- [data.md](data.md) - Data organization
- [tests.md](tests.md) - Test structure
- [scripts.md](scripts.md) - Utility scripts

---

## Architectural Principles

**Async by default** - All I/O operations non-blocking
**Configuration centralized** - Single config file
**Single responsibility** - One purpose per module
**Test-driven** - Tests before implementation for core logic
**90% threshold** - Ship fast, iterate on real user feedback

---

**Start here, then read module-specific docs as needed.**
