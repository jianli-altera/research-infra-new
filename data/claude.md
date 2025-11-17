# Claude Instructions

**Training data generation platform for Excel AI agent. Generates synthetic tasks, verifies agent solutions, and builds training datasets at scale.**

---

## 🔗 API Reference

**Benchmark API Documentation (Source of Truth):**
https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs#/

All API endpoint signatures, request/response formats, and parameters are defined in the OpenAPI docs above. Always refer to this documentation when working with the benchmark API.

---

## 📚 Documentation

**Before working on ANY task, read relevant documentation first.**

**Required reading order:**

1. **[CLAUDE.md](CLAUDE.md)** (this file) - Core principles and workflow
2. **[docs/overview.md](docs/overview.md)** - Architecture overview
3. **[docs/README.md](docs/README.md)** - Documentation index
4. Module-specific docs in `docs/core/` as needed

**Always check docs before coding:**

- Read docs to understand current architecture
- Update docs if you change architecture or approach
- When in doubt, start with overview.md

---

## 🤖 Agent Workflow

**Every time you work on this codebase, follow this workflow:**

### 1. Context First (Always Read Before Writing)

```
User request → Read claude.md → Read relevant docs → Understand context → Then act
```

**Never skip reading context.** Even if you think you know the answer, read the docs first.

### 2. Be Concise and Clear

**Writing Style:**

- **Code**: Clean, self-documenting, minimal comments
- **Docs**: Concise markdown, present tense, principles over implementation details
- **Responses**: Direct answers only, no preamble ("Here's what I'll do...") or postamble ("I've completed...")
- **Explanations**: Only when specifically asked or when complexity requires it

**Examples:**

```
❌ "I'll now read the documentation to understand the current approach..."
✅ [Just read the docs]

❌ "I've updated the file to add Git LFS support for Excel files."
✅ [Show the changes or commit message]

✅ "Added Git LFS tracking for: .xlsx, .pdf, .csv" [Only if user needs to know]
```

### 3. Single Source of Truth

- Check if information already exists before creating new docs
- Link to existing sources, don't duplicate
- Update existing docs rather than creating new ones

### 4. Documentation Types

**Architecture docs** (`docs/core/`) - Module structure, data flow, component responsibilities
**Setup docs** (`docs/setup_guide.md`) - Environment setup, installation, configuration
**Code** - Implementation, exact functions, data structures
**Comments** - Only when code intent is unclear

**Examples**:

```
✅ "Focus on tasks with objective verification criteria"
❌ "Run cell-by-cell comparison with 1% tolerance using numpy"

✅ "Agent transforms raw materials into verifiable tasks"
❌ "Agent follows 5 steps: Extract → Create → Refine → Eval → Verify"

✅ "Track large files with Git LFS"
❌ "Track .xlsx, .pdf with `git lfs track '*.xlsx'`"
```

### 5. Python Environment Setup

**Always use `uv` for Python package management.**

```bash
# Initial setup (first time):
uv sync                    # Creates .venv/ and installs all dependencies from pyproject.toml

# Running Python scripts/modules:
uv run python script.py
uv run -m module.name
uv run pytest

# Installing new packages:
uv add <package>           # Adds to pyproject.toml and installs
uv add --dev <package>     # Add development dependency

# Removing packages:
uv remove <package>
```

**Why `uv`:**

- 10-100x faster than pip
- Better dependency resolution
- No manual venv activation needed with `uv run`
- Automatic dependency syncing from pyproject.toml

### 6. Working with this Codebase

```bash
# Before making changes:
1. Read CLAUDE.md (this file)
2. Read docs/overview.md
3. Read specific module docs in docs/core/ as needed
4. Understand the "why" before the "how"

# When making changes:
1. Keep it simple and focused
2. Follow existing patterns
3. Update docs if architecture changes
4. Test on small samples first

# After making changes:
1. Verify docs are still accurate
2. Commit with clear message
3. Conversations auto-sync (Git LFS enabled)
```

### 7. File Organization

**NEVER create files in the root directory unless they are standard project files.**

**Documentation files:**

- ✅ `docs/core/` - Module architecture documentation
- ✅ `docs/` - Setup guides and general docs
- ❌ Root directory - NO stray .md files (except standard like README.md, CLAUDE.md)

**Python files:**

- ✅ Organized in appropriate module directories (`src/`, `scripts/`, `tests/`)
- ❌ Root directory - NO stray .py files

**Before creating any file:**

1. Check if similar content exists - update instead of creating
2. Determine correct location based on file type
3. If unsure where documentation belongs, put in `docs/` to be filed later
4. Never create files in root unless standard (README.md, CLAUDE.md, requirements.txt, etc.)

**Examples:**

```
❌ analysis.md, notes.md, temp.py in root directory
✅ docs/analysis.md or docs/core/feature.md
✅ src/utils/helper.py

❌ module_notes.md in root
✅ docs/core/module_name.md

❌ test_script.py in root
✅ scripts/test_script.py or tests/test_script.py
```

---

## Mission

**Training data generation platform for Excel AI agent. Generates synthetic tasks, verifies agent solutions, and builds training datasets at scale.**

**Core insight**: Ship fast with 90% accuracy, learn from real users, iterate weekly. Data moat comes from real interactions, not perfect synthetic tasks.

---

## Core Principles

1. **Velocity > Perfection** - 90% accuracy threshold is intentional. Ship fast, iterate based on real feedback.
2. **Programmatic Verification** - No manual review at scale. Automated verification with 1% spot checks.
3. **Single Source of Truth** - Every piece of information has exactly ONE authoritative location.
4. **Async by Default** - All I/O operations use async/await for maximum throughput.
5. **Test-Driven Development** - Write tests before implementation for core logic.
6. **Real User Data First** - Real interactions are 10x more valuable than synthetic perfection.

---

## Documentation-Code Workflow

**When working on this codebase, follow this workflow for all significant changes:**

### Documentation Types

**Architecture Documentation (`docs/`)**

- Module structure, data flow, component responsibilities
- Updated when architecture or module organization changes
- Focus on "what" and "how" components interact

**Setup Documentation (`docs/setup_guide.md`)**

- Environment setup, installation, configuration
- Getting started instructions

**Code**

- Implementation details, exact functions, data structures
- The actual working system

### Documentation is Source of Truth For:

- **Module Architecture** - How modules interact, data flow patterns
- **Component Responsibilities** - What each module does
- **Setup Instructions** - How to configure and run the system

### Code is Source of Truth For:

- **Implementation Details** - Exact function signatures, class structures
- **Data Structures** - Task schemas, API contracts, file formats
- **Algorithms** - Verification logic, template generation, scraping
- **Business Logic** - Task distribution, verifier thresholds, concurrency limits

---

## Project Structure & Navigation

**See:** [overview.md](docs/overview.md) for complete architecture overview.

**Project structure**:

- `docs/core/` - Module-specific architecture docs
- `docs/setup_guide.md` - Environment setup
- `src/` - Core application code modules
- `scripts/` - Temporary scripts, tests, one-off utilities
- `tests/` - Production test suites

**Key files**:

- `CLAUDE.md` - This file (workflow and meta-instructions)
- `docs/overview.md` - Architecture overview
- `docs/README.md` - Module documentation index

---

## Architecture Overview

**See:** [overview.md](docs/overview.md) for architecture and pipeline details.

### Excel Agent Architecture

The Excel AI agent operates with this input/output structure:

**Inputs:**

- Main Excel file (edited in-place)
- Query (natural language task description)
- PDF attachments (optional, unlimited)
- Additional Excel attachments (optional)

**Operation:**

- Agent processes inputs in agentic loop
- Modifies main Excel file according to query
- Main Excel file is saved after completion

**Key constraint**: All task generation and verification must work within this I/O structure.

**Scale**: 300 agents can run concurrently currently. This capacity will increase rapidly over time. Parallelization is not a bottleneck.

---

## Verification Strategy

**Two verification modes:**

1. **Binary Verification** (`src/spreadsheetbench/`) - Strict correctness for benchmarks
2. **Accuracy-Based Verification** (`src/core/verification/`) - 90% threshold for training data

**Philosophy**: Focus on correctness first (does it work?), quality later (is it good?). Ship fast at 90% accuracy, learn from real users, iterate weekly.

---

## Test-Driven Development

**Write tests before implementation.**

### Workflow

```
Spec → Test → Implementation → Verify
```

**Steps:**

1. **Define spec** - What should this component do? What are inputs, outputs, edge cases?
2. **Write tests** - Cover happy path and failure modes
3. **Implement** - Make tests pass
4. **Refactor** - Clean up while tests stay green

**Why TDD:**

- **Clarity** - Forces precise thinking about requirements before coding
- **Confidence** - Changes won't break existing behavior
- **Documentation** - Tests show how code should be used
- **Design** - Testable code is usually better structured

**Balance:**

- TDD for core logic (verification, task generation, data transformation)
- Less critical for glue code, config, one-off scripts
- When experimenting, prototype fast, then add tests before productionizing

---

## Key Anti-Patterns

### ❌ Don't Do This

1. **Aim for 100% accuracy** - 90% threshold is intentional. Ship fast.
2. **Manual review at scale** - Programmatic only. Human spot checks (1%).
3. **Duplicate information** - Link to source of truth, don't copy.
4. **Synchronous operations** - Always `async`/`await` for I/O.
5. **Ignore user feedback** - Real interactions are 10x more valuable.
6. **Verbose responses** - Be concise, no preamble/postamble.
7. **Code before tests** - Define spec and write tests first for core logic.
8. **Create stray files in root** - All docs go in `docs/`, all code goes in proper modules.

---

## Git & Development

Git LFS is configured for large files. Conversations auto-sync to `.claude/conversations/` after every commit.

---

**Remember: Velocity > Perfection. Ship fast, learn from users, iterate weekly. The data moat is built from real interactions.**
