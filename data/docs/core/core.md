# Core Module

**Shared infrastructure used by all pipelines.**

Location: `src/core/`

---

## Purpose

Provides reusable components so other modules don't duplicate functionality.

---

## Structure

```
src/core/
├── config.py              # Centralized constants
├── benchmark_api/         # HTTP client for benchmark platform
├── verification/          # Compare agent output vs golden files
├── split/                 # Create init/golden pairs
├── download/              # File downloads
└── utils/                 # Common utilities
```

---

## Why Each Component

### config.py
**Function**: Single source of truth for all constants
**Why**: Avoid hardcoded values scattered across codebase

### benchmark_api/
**Function**: Talk to benchmark platform (create tasks, run agents, get results)
**Why**: Centralize API logic, handle retries and rate limiting in one place

### verification/
**Function**: Compare Excel files cell-by-cell with configurable tolerance
**Why**: Determine if agent output matches expected solution

### split/
**Function**: Take single file and separate into init (template) and golden (solution)
**Why**: Agent needs separate starting point and target to evaluate against

### download/
**Function**: Download files from URLs with retry
**Why**: Fetch remote resources reliably

### utils/
**Function**: Utilities for Excel I/O, logging, naming, text processing
**Why**: Avoid duplicating common operations

---

## Why Core Exists

**Reusability** - Don't repeat API client code in every pipeline
**Consistency** - Same verification logic everywhere
**Maintenance** - Fix bugs in one place, all pipelines benefit
**Testing** - Test shared code once, thoroughly

---

## Key Dependencies

- **httpx** - Async HTTP
- **pandas** - DataFrame comparison for verification
- **openpyxl** - Excel manipulation
- **python-calamine** - Fast Excel loading

---

**See:** [task_generation.md](task_generation.md) for how pipeline uses these components.
