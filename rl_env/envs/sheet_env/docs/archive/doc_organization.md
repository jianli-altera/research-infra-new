# Documentation Organization Plan

**Date:** 2025-10-27
**Status:** Proposed
**Author:** Claude Code Review

## Executive Summary

Reorganize Sheet Environment SDK documentation to improve:
- **Human discoverability**: Clear hierarchy, task-oriented guides, less redundancy
- **Agent efficiency**: Structured metadata, quick lookup tables, file location patterns
- **Maintainability**: Separate user docs from design docs, consistent formatting

**Key principle:** Keep archive/ and plan/ directories intact. No deletions, only reorganization and additions.

---

## Current State Assessment

### Strengths
✅ Comprehensive coverage of all components
✅ Good code examples throughout
✅ Multiple entry points (README, quickstart, user guide)
✅ Well-documented client APIs
✅ Working examples/ and tests/ directories

### Issues
❌ Heavy overlap between README.md, quickstart.md, user_guide.md, docs/clients/README.md
❌ Not obvious which doc to read first or when
❌ Limited cross-referencing between related concepts
❌ Design docs (DESIGN.md, PLAN.md, PRAGMATIC_REDESIGN.md) mixed with user docs
❌ No structured metadata for AI agent navigation
❌ Missing troubleshooting guides

---

## Proposed Structure (Simplified)

```
rl_env/envs/sheet_env/
├── README.md                          # 🎯 START HERE - Streamlined (30% shorter)
├── plan/                              # ✅ KEEP - Planning docs
│   ├── doc_organization.md            # 🆕 THIS FILE
│   └── [other plans]
├── docs/
│   ├── INDEX.md                       # 🆕 Simple navigation (just links)
│   ├── NAVIGATION.md                  # 🆕 OPTIONAL: Lightweight agent guide
│   ├── archive/                       # ✅ KEEP - Historical docs
│   ├── contributing/                  # 🆕 OPTIONAL: Developer docs
│   │   └── design-decisions/          # 🆕 Design docs moved here
│   │       ├── pragmatic-redesign.md  # MOVED from docs/
│   │       ├── design.md              # MOVED from docs/
│   │       └── plan.md                # MOVED from docs/
│   ├── clients/                       # ✅ KEEP as-is
│   │   ├── README.md
│   │   ├── agent-client.md
│   │   ├── session-client.md
│   │   ├── benchmark-client.md
│   │   └── verification-client.md
│   ├── quickstart.md                  # ✅ KEEP + add navigation header
│   ├── user_guide.md                  # ✅ KEEP + add navigation header
│   ├── api_reference.md               # ✅ KEEP + add navigation header
│   └── TESTING.md                     # ✅ KEEP as-is
├── examples/                          # ✅ KEEP structure as-is
└── tests/                             # ✅ KEEP structure as-is
```

**Key Changes from Original Plan:**
- ❌ No YAML frontmatter (too much maintenance)
- ❌ No examples/README.md (examples are self-explanatory)
- ❌ No detailed troubleshooting/ directory (keep in user_guide.md)
- ❌ No separate getting-started/ or guides/ directories (use existing docs)
- ✅ Just move design docs and add simple navigation
- ✅ Streamline main README.md
- ✅ Add lightweight INDEX.md for quick lookup

---

## Key Changes (Pragmatic Approach)

### 1. Minimal New Structure
- `docs/INDEX.md` - Simple navigation hub (just organized links)
- `docs/NAVIGATION.md` - OPTIONAL lightweight guide for AI agents
- `docs/contributing/design-decisions/` - Move design docs here

### 2. Reorganization (Moves Only)
- Move `docs/DESIGN.md` → `docs/contributing/design-decisions/design.md`
- Move `docs/PLAN.md` → `docs/contributing/design-decisions/plan.md`
- Move `docs/PRAGMATIC_REDESIGN.md` → `docs/contributing/design-decisions/pragmatic-redesign.md`

### 3. Streamline Existing (Light Touch)
- Simplify main `README.md` (30-40% shorter)
- Add navigation headers to existing docs (quickstart, user_guide, api_reference)
- Keep all existing detailed content in place

### 4. What We're NOT Doing (Too Much Maintenance)
- ❌ YAML frontmatter on all docs
- ❌ Separate directories for getting-started/, guides/, reference/
- ❌ examples/README.md catalog
- ❌ Detailed troubleshooting/ directory
- ❌ Breadcrumbs on every page
- ❌ Visual diagrams (nice-to-have, not critical)

---

## Implementation Plan (Pragmatic for Small Team)

### Phase 1: Quick Wins (Do This First) ⚡
**Goal:** Maximum impact with minimal effort
**Time:** 1-2 hours
**Team:** 1 person

**Tasks:**
1. ✅ Create `plan/doc_organization.md` (this file)
2. Create `docs/INDEX.md` - Simple navigation hub (just bullet links)
3. Move design docs to keep them separate:
   - `docs/DESIGN.md` → `docs/contributing/design-decisions/design.md`
   - `docs/PLAN.md` → `docs/contributing/design-decisions/plan.md`
   - `docs/PRAGMATIC_REDESIGN.md` → `docs/contributing/design-decisions/pragmatic-redesign.md`
4. Add simple "📍 You are here" section to top of main README.md

**Why:** Immediate navigation improvement with minimal maintenance burden

### Phase 2: Streamline Existing (Optional, When Time Allows)
**Goal:** Reduce redundancy in current docs
**Time:** 2-3 hours
**Team:** 1 person

**Tasks:**
1. Simplify main `README.md`:
   - Cut length by 30-40% (remove duplicated content)
   - Keep: Overview, installation, quick example, links to detailed docs
   - Remove: Detailed API docs (point to docs/ instead)

2. Add simple navigation block to top of these files:
   - `docs/quickstart.md` → "Part of: Getting Started | See also: [user_guide.md, api_reference.md]"
   - `docs/user_guide.md` → "Part of: Guides | See also: [quickstart.md, clients/]"
   - `docs/api_reference.md` → "Part of: Reference | See also: [clients/]"

3. Add "📍 Where to find things" section to main README:
   ```markdown
   ## 📍 Where to Find Things
   - **Getting Started**: README.md → docs/quickstart.md → docs/user_guide.md
   - **API Reference**: docs/api_reference.md + docs/clients/
   - **Examples**: examples/clients/ (organized by client type)
   - **Design Docs**: docs/contributing/design-decisions/
   - **Tests**: tests/unit/ and tests/integration/
   ```

**Why:** Makes existing docs easier to navigate without creating new ones

### Phase 3: Agent-Friendly Additions (If Needed)
**Goal:** Help AI agents navigate efficiently
**Time:** 1 hour
**Team:** 0.5 person (can be done as needed)

**Tasks:**
1. Create lightweight `docs/NAVIGATION.md` for agents (not humans):
   ```markdown
   # Quick Navigation for AI Agents

   ## Source Code Locations
   - Main class: `sheet_env_sdk/env.py:SpreadsheetEnv`
   - Clients: `sheet_env_sdk/clients/*.py`
   - Models: `sheet_env_sdk/models.py`

   ## Common Tasks
   - Install: See README.md#installation
   - Basic usage: See docs/quickstart.md
   - Task workflow: See examples/clients/workflows/task_based_workflow.py
   - API reference: See docs/api_reference.md

   ## Troubleshooting
   - Session errors: Check docs/user_guide.md#troubleshooting
   - Execution errors: Check docs/user_guide.md#error-handling
   ```

**Why:** Simple lookup table for agents, no maintenance overhead

---

## Detailed Specifications (Simplified)

### 1. docs/INDEX.md Structure (Simple Version)

```markdown
# Sheet Environment SDK - Documentation Index

## 📖 Documentation

**Start here:**
- [README.md](../README.md) - Overview and installation
- [Quick Start](quickstart.md) - Get started in 5 minutes
- [User Guide](user_guide.md) - Complete usage guide

**API Reference:**
- [API Reference](api_reference.md) - Main SpreadsheetEnv class
- [Client APIs](clients/) - Individual client documentation
  - [AgentClient](clients/agent-client.md)
  - [SheetSessionClient](clients/session-client.md)
  - [BenchmarkClient](clients/benchmark-client.md)
  - [VerificationClient](clients/verification-client.md)

**Examples:**
- [examples/clients/workflows/](../examples/clients/workflows/) - Complete workflows
- [examples/clients/agent/](../examples/clients/agent/) - Agent client examples
- [examples/clients/benchmark/](../examples/clients/benchmark/) - Benchmark client examples
- [examples/clients/verification/](../examples/clients/verification/) - Verification examples

**Testing:**
- [TESTING.md](TESTING.md) - How to test the SDK
- [tests/unit/](../tests/unit/) - Unit tests
- [tests/integration/](../tests/integration/) - Integration tests

**Contributing:**
- [Design Decisions](contributing/design-decisions/) - Why we built it this way
  - [Pragmatic Redesign](contributing/design-decisions/pragmatic-redesign.md)
  - [Design](contributing/design-decisions/design.md)
  - [Plan](contributing/design-decisions/plan.md)

**Archive:**
- [archive/](archive/) - Historical documentation

## 🔍 Quick Lookup

| I want to... | See... |
|--------------|--------|
| Install the SDK | [README.md#installation](../README.md#installation) |
| Run my first example | [Quick Start](quickstart.md) |
| Execute code on spreadsheet | [User Guide - Code Execution](user_guide.md#code-execution) |
| Work with benchmark tasks | [User Guide - Working with Tasks](user_guide.md#working-with-tasks) |
| Verify outputs | [User Guide - Verification](user_guide.md#verification-workflows) |
| Understand architecture | [API Reference - Architecture](api_reference.md#architecture) |
| Handle errors | [User Guide - Error Handling](user_guide.md#error-handling) |
| Run tests | [TESTING.md](TESTING.md) |
```

### 2. docs/NAVIGATION.md Structure (Optional - For AI Agents)

```markdown
# Quick Navigation for AI Agents

> This is a lightweight lookup table for AI assistants. Humans should use [INDEX.md](INDEX.md) instead.

## Source Code Locations

| Component | File Path | Class/Function |
|-----------|-----------|----------------|
| Main environment | `sheet_env_sdk/env.py` | `SpreadsheetEnv` |
| Agent client | `sheet_env_sdk/clients/agent_client.py` | `AgentClient` |
| Session client | `sheet_env_sdk/clients/session_client.py` | `SheetSessionClient` |
| Benchmark client | `sheet_env_sdk/clients/benchmark_client.py` | `BenchmarkClient` |
| Verification client | `sheet_env_sdk/clients/verification_client.py` | `VerificationClient` |
| Models | `sheet_env_sdk/models.py` | Pydantic models |
| Config | `sheet_env_sdk/config.py` | `Config` class |
| Exceptions | `sheet_env_sdk/exceptions.py` | Error types |

## Documentation Locations

| Topic | File Path |
|-------|-----------|
| Getting started | `docs/quickstart.md` |
| Complete guide | `docs/user_guide.md` |
| API reference | `docs/api_reference.md` |
| Client APIs | `docs/clients/*.md` |
| Testing | `docs/TESTING.md` |
| Design decisions | `docs/contributing/design-decisions/` |

## Example Locations

| Use Case | File Path |
|----------|-----------|
| Basic execution | `examples/clients/workflows/basic_code_execution.py` |
| Task workflow | `examples/clients/workflows/task_based_workflow.py` |
| Complete workflow | `examples/clients/workflows/complete_task_workflow.py` |
| Checkpoint management | `examples/clients/agent/checkpoint_management.py` |

## Common Patterns

### Create and use environment
See: `docs/quickstart.md`, `examples/clients/workflows/basic_code_execution.py`

### Execute code
See: `docs/user_guide.md#reading-and-writing-data`, `sheet_env_sdk/env.py:execute_code`

### Work with tasks
See: `docs/user_guide.md#working-with-tasks`, `examples/clients/workflows/task_based_workflow.py`

### Verify outputs
See: `docs/user_guide.md#verification-workflows`, `sheet_env_sdk/env.py:verify_with_bytes`

## Troubleshooting Locations

| Error/Issue | See |
|-------------|-----|
| SessionError | `docs/user_guide.md#session-not-ready` |
| ExecutionError | `docs/user_guide.md#code-execution-timeout` |
| VerificationError | `docs/user_guide.md#verification-fails` |
| NetworkError | `docs/user_guide.md#network-errors` |
```

### 3. Navigation Header Template (Add to Existing Docs)

```markdown
# Examples Catalog

## 📁 Directory Structure

### Workflows (Complete end-to-end)
- `workflows/basic_code_execution.py` - Simplest workflow: create, execute, teardown
- `workflows/task_based_workflow.py` - Working with benchmark tasks
- `workflows/complete_task_workflow.py` - Full task lifecycle with verification

### By Client
- `agent/` - AgentClient examples (code execution, checkpoints)
- `session/` - SheetSessionClient examples (session management)
- `benchmark/` - BenchmarkClient examples (task fetching)
- `verification/` - VerificationClient examples (output verification)

## 🏃 How to Run

### Prerequisites
```bash
# Install SDK with dev dependencies
cd rl_env/envs/sheet_env
pip install -e ".[dev]"
```

### Basic Usage
```bash
# Run any example
python examples/clients/workflows/basic_code_execution.py

# With custom configuration
export SHEET_ENV_BEARER_TOKEN=your_token
python examples/clients/workflows/task_based_workflow.py
```

### Running All Examples
```bash
# Run all workflow examples
for file in examples/clients/workflows/*.py; do
    echo "Running $file..."
    python "$file"
done
```

## 📊 Example Matrix

### Workflows

| Use Case | Example File | Concepts Covered | Difficulty |
|----------|-------------|------------------|------------|
| Hello World | `workflows/basic_code_execution.py` | Setup, execute, teardown | Beginner |
| Task solving | `workflows/task_based_workflow.py` | from_task, verification | Beginner |
| Complete task | `workflows/complete_task_workflow.py` | Full lifecycle | Intermediate |

### Agent Client

| Use Case | Example File | Concepts Covered | Difficulty |
|----------|-------------|------------------|------------|
| Basic execution | `agent/basic_execution.py` | Execute code, check status | Beginner |
| Checkpoints | `agent/checkpoint_management.py` | Save/restore states | Intermediate |
| Validation | `agent/with_validation.py` | Error handling, validation | Intermediate |

### Session Client

| Use Case | Example File | Concepts Covered | Difficulty |
|----------|-------------|------------------|------------|
| Session lifecycle | `session/basic_usage.py` | Create, wait, delete | Beginner |

### Benchmark Client

| Use Case | Example File | Concepts Covered | Difficulty |
|----------|-------------|------------------|------------|
| Fetch task | `benchmark/basic_usage.py` | Get task definition | Beginner |
| Download files | `benchmark/download_files.py` | File URL access | Beginner |
| Batch tasks | `benchmark/fetch_multiple.py` | Concurrent fetching | Intermediate |

### Verification Client

| Use Case | Example File | Concepts Covered | Difficulty |
|----------|-------------|------------------|------------|
| Verify output | `verification/basic_usage.py` | Verify with file/bytes | Beginner |
| Batch verify | `verification/batch.py` | Multiple verifications | Intermediate |

## 📚 Related Documentation

- [Getting Started](../docs/getting-started/) - Installation and first steps
- [Guides](../docs/guides/) - Task-oriented how-to guides
- [API Reference](../docs/reference/) - Complete API documentation
- [Troubleshooting](../docs/troubleshooting/) - Common problems

## 🤝 Contributing Examples

To add a new example:

1. Place it in the appropriate directory (`workflows/`, `agent/`, etc.)
2. Follow the naming convention: `descriptive_name.py`
3. Add docstring explaining what it demonstrates
4. Update this README with a new entry in the matrix
5. Test that it runs successfully

See [Contributing Guide](../docs/contributing/) for more details.
```

### 4. YAML Frontmatter Template

Add to the top of each new markdown file:

```yaml
---
title: "Document Title"
category: getting-started | guides | reference | troubleshooting | contributing
audience: [user, agent, contributor]
keywords: [relevant, search, terms]
related:
  - relative/path/to/related/doc.md
  - relative/path/to/example.py
code_location: sheet_env_sdk/module.py  # if applicable
last_updated: 2025-10-27
---
```

### 5. Cross-Link Template

Add to top and bottom of each doc:

```markdown
← [Back to Index](../INDEX.md) | [Parent Section](../section/) | [Next Doc](next.md) →

---

## Related Documentation
- [Related Doc 1](path/to/doc1.md) - Brief description
- [Related Example](../../examples/path/to/example.py) - Brief description
- [Troubleshooting](../troubleshooting/relevant.md) - Brief description

---

← [Back to Index](../INDEX.md) | [Parent Section](../section/) | [Next Doc](next.md) →
```

### 6. API Reference Method Template

Use consistent format for all method documentation:

```markdown
## Method: `method_name()`

**Location:** `sheet_env_sdk/module.py:line_number`

### Signature
```python
async def method_name(
    param1: Type1,
    param2: Type2 = default,
    *,
    kwonly: Type3 = default
) -> ReturnType
```

### Parameters

| Name | Type | Default | Description |
|------|------|---------|-------------|
| `param1` | `Type1` | required | Description of param1 |
| `param2` | `Type2` | `default` | Description of param2 |
| `kwonly` | `Type3` | `default` | Description of keyword-only param |

### Returns

`ReturnType` - Description of return value

### Raises

- `ExceptionType1` - When this error occurs
- `ExceptionType2` - When this error occurs

### Example

```python
# Basic usage
result = await obj.method_name(param1_value)

# With optional parameters
result = await obj.method_name(
    param1_value,
    param2=custom_value,
    kwonly=custom_kwonly
)

# Error handling
try:
    result = await obj.method_name(param1_value)
except ExceptionType1 as e:
    print(f"Error: {e}")
```

### See Also

- [Related Method](other-method.md)
- [Guide: Using This Method](../../guides/guide-name.md)
- [Example: Method Usage](../../../examples/path/to/example.py)
```

---

## Success Metrics (Pragmatic)

### Phase 1 Success (1-2 hours)
- ✅ `docs/INDEX.md` exists with simple organized links
- ✅ Design docs moved to `docs/contributing/design-decisions/`
- ✅ Main README.md has "📍 Where to Find Things" section
- ✅ No broken links

### Phase 2 Success (Optional, 2-3 hours)
- ✅ Main README.md is 30-40% shorter
- ✅ Key docs have simple navigation headers
- ✅ Clear separation: user docs vs design docs

### Phase 3 Success (Optional, 1 hour)
- ✅ `docs/NAVIGATION.md` created for AI agents (if needed)
- ✅ Agent can find source code locations quickly

---

## Maintenance Guidelines (Minimal Overhead)

### When Adding New Documentation
1. Add file to appropriate location (docs/, docs/clients/, etc.)
2. Add entry to `docs/INDEX.md` with brief description
3. Add simple navigation header: `> 📍 Part of: ... | See also: ...`
4. That's it! No fancy metadata needed.

### When Updating Existing Documentation
1. Keep old links working (don't break URLs)
2. Update INDEX.md if title/purpose changes significantly
3. Keep it simple

### When Archiving Documentation
1. Move to `docs/archive/` directory
2. Add note at top: "⚠️ ARCHIVED: See [new location](link)"
3. Update INDEX.md to point to archive location

---

## Future Considerations (Not Now)

These are explicitly out of scope for small team, but could revisit if team grows:

1. **Versioned docs** (docs/v1/, docs/v2/) - Only when SDK has breaking changes
2. **Auto-generated API docs** (Sphinx, mkdocs) - Only if manual docs become burden
3. **Separate doc hosting** (GitHub Pages) - Only if significant benefit
4. **YAML frontmatter** - Only if using doc generation tools
5. **Detailed troubleshooting section** - Can expand user_guide.md if needed
6. **Visual diagrams** - Nice to have, but not critical

---

## References

- [Divio Documentation System](https://documentation.divio.com/) - Inspiration for structure
- [Google Developer Docs Style Guide](https://developers.google.com/style)
- [Write the Docs](https://www.writethedocs.org/guide/)
- [GitHub Docs](https://docs.github.com/en) - Example of good structure

---

## Approval & Sign-off

**Proposed by:** Claude Code Review
**Date:** 2025-10-27
**Status:** Awaiting approval

**Reviewers:**
- [ ] Product owner
- [ ] Technical lead
- [ ] Documentation maintainer

**Approved:** ___________
**Date:** ___________
