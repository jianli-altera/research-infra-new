# Module Organization Documentation

Implementation-agnostic documentation of codebase organization. Focus on structure, purpose, and relationships without implementation details.

## Documentation Index

### Quick Start
**[overview.md](overview.md)** - High-level project structure and relationships (start here)

### Core Modules
- **[core/core.md](core/core.md)** - Shared infrastructure (API client, verification, utilities)
- **[core/task_generation.md](core/task_generation.md)** - 6-step training data pipeline
- **[core/spreadsheetbench.md](core/spreadsheetbench.md)** - Benchmark evaluation pipeline

### Supporting Components
- **[core/preprocessors.md](core/preprocessors.md)** - Data source adapters
- **[data.md](data.md)** - Data storage organization
- **[tests.md](tests.md)** - Test suite structure
- **[scripts.md](scripts.md)** - Utility scripts

## For New Developers

1. Read [overview.md](overview.md) - Understand overall structure
2. Read [core/core.md](core/core.md) - Learn shared infrastructure
3. Read [core/task_generation.md](core/task_generation.md) - Understand main workflow
4. Browse others as needed

## Task-Specific Guides

| Task | Read |
|------|------|
| Adding new data source | [core/preprocessors.md](core/preprocessors.md) |
| Modifying pipeline | [core/task_generation.md](core/task_generation.md) |
| Working with verification | [core/core.md](core/core.md) |
| Adding tests | [tests.md](tests.md) |
| Running benchmark | [core/spreadsheetbench.md](core/spreadsheetbench.md) |
| Understanding data layout | [data.md](data.md) |
| Creating utility script | [scripts.md](scripts.md) |

## Module Quick Reference

| Module | Path | Purpose |
|--------|------|---------|
| Core | `src/core/` | Shared infrastructure |
| Task Generation | `src/task_generation/` | Training pipeline |
| Preprocessors | `src/preprocessors/` | Source adapters |
| SpreadsheetBench | `src/spreadsheetbench/` | Benchmark evaluation |
| Tests | `tests/` | Test suites |
| Scripts | `scripts/` | Utility scripts |
| Data | `data/` | Data storage |

## Key Files

| File | Purpose |
|------|---------|
| `pyproject.toml` | Dependencies and config |
| `src/core/config.py` | Centralized configuration |
| `src/core/benchmark_api/client.py` | API client |
| `src/core/verification/verifier_accuracy.py` | Verification logic |
| `src/task_generation/pipeline.py` | Pipeline orchestrator |
| `tests/conftest.py` | Shared test fixtures |

## Data Directories

| Directory | Purpose |
|-----------|---------|
| `data/sources/` | Raw materials |
| `data/generated/` | Training datasets |
| `data/good_runs/` | Archived successful runs |

## Documentation Principles

**Focus on**: Structure, organization, purpose, relationships
**Avoid**: Function names, algorithms, code snippets, low-level details

**Example**:
- ✅ "Verification module compares agent output against golden files"
- ❌ "The verify_accuracy() function uses pandas.DataFrame.equals()"

## Maintenance

**Update when**:
- Adding new module/component
- Reorganizing directories
- Changing module boundaries
- Modifying relationships

**Don't update for**:
- Implementation details
- Every function change
- Temporary changes

## Related Documentation

- **[CLAUDE.md](../CLAUDE.md)** - Development workflow
- **Module READMEs** - Technical details (e.g., `src/core/benchmark_api/README.md`)
- **[tests/README.md](../tests/README.md)** - Test documentation

---

**Remember**: These docs describe organization, not implementation. For code details, read the code.
