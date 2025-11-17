# Scripts Directory

**One-off utilities and development helpers.**

Location: `scripts/`

---

## Purpose

Non-production code for analysis, diagnostics, migration, and development tasks.

---

## Structure

```
scripts/
├── count_discard_queries.py    # Analyze discarded queries
└── [other scripts as needed]
```

---

## Why Scripts Directory Exists

**Problem**: Need quick tools for analysis and one-time operations, but don't want to bloat production code.

**Solution**: Separate directory for temporary/utility code.

---

## Scripts vs Core Code

| Aspect | scripts/ | src/ |
|--------|----------|------|
| Purpose | Utilities, one-time tasks | Production application |
| Tests | Minimal/none | Comprehensive |
| Maintenance | Ad-hoc | Actively maintained |
| Documentation | Comments/docstrings | Full API docs |

---

## Current Scripts

### count_discard_queries.py
**Function**: Analyze queries discarded during pipeline
**Why**: Understand what's being filtered out, improve prompts
**Usage**: `uv run python scripts/count_discard_queries.py`

---

## Script Categories

**Analysis** - Understand patterns in data/results
**Diagnostic** - Troubleshoot issues
**Migration** - One-time data transformations
**Development** - Speed up development workflow

---

## When to Create Script

**Good reasons**:
- One-time operation
- Quick analysis
- Prototype before building feature
- Development helper

**Bad reasons** (move to src/):
- Repeated operations
- Critical functionality
- Complex logic needing tests

---

## Promotion Path

If script used repeatedly or becomes critical:
1. Refactor into proper module in src/
2. Add comprehensive tests
3. Document as API
4. Delete original script

---

## Running Scripts

```bash
# Run from project root
cd /path/to/shortcut-data
uv run python scripts/script_name.py
```

Scripts can import from src/:
```python
from src.core.utils.excel import load_workbook
from src.core.config import DATA_DIR
```

---

## Best Practices

**Do**:
- Keep simple and focused
- Document purpose and usage
- Use existing src/core utilities

**Don't**:
- Add complex business logic (move to src/)
- Commit large output files
- Hardcode paths (use config)

---

**See:** [core/core.md](core/core.md) for utilities scripts can reuse.
