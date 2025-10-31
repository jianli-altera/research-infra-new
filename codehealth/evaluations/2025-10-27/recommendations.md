# Prioritized Recommendations

**Date:** 2025-10-27
**Current Score:** 2.4 / 5.0 (Needs Work)
**Target Score:** 3.0 / 5.0 (Good)
**Estimated Effort:** 80-100 hours

---

## Executive Summary

To reach 3.0 (Good), focus on **high-impact documentation and type safety fixes**. The codebase has solid infrastructure but poor documentation and type safety create barriers. Quick wins exist in documentation and abstract method fixes.

---

## High Impact (Do First)

### 1. Fix agent/README.MD - Expand from 1-Line Stub
**Current:** [agent/README.MD:1](agent/README.MD#L1) contains: "the agent loop will eventually live in this folder."
**Impact:** CRITICAL - Blocks AI and human understanding of 1,124-line agent_loop.py
**Effort:** 2-4 hours

**Action Items:**
- [ ] Document AgentLoop class and its Ray actor pattern
- [ ] Explain abstract base classes and their implementations
- [ ] Show example of creating a new agent
- [ ] Link to excel_agent/ as reference implementation
- [ ] Document Modal deployment pattern

**Template:**
```markdown
# Agent System

Production agent loop with abstract base classes for extensibility.

## Quick Start

```python
from agent.agent_loop import AgentLoop
from agent.excel_agent import ExcelAgentComponents

# Configure and run agent
loop = AgentLoop(components=ExcelAgentComponents())
result = await loop.run_task(task)
```

## Architecture

- `agent_loop.py` - Core orchestration with Ray actors
- `abstract/` - Base classes (generation, execution, session)
- `excel_agent/` - Reference implementation
- `excel_agent_loop/` - Training orchestration

[Continue with class diagrams, examples, deployment...]
```

**Validation:**
- [ ] New contributor can understand agent system in 15 minutes
- [ ] AI agent can generate correct agent code from README

---

### 2. Add `raise NotImplementedError` to All Abstract Methods
**Current:** [agent/abstract/*.py](agent/abstract/) use `pass` instead of `raise NotImplementedError`
**Impact:** HIGH - Silent failures when subclass forgets implementation
**Effort:** 1 hour

**Action Items:**
```python
# ❌ BEFORE (9 files affected)
@abstractmethod
def backend_type(self) -> str:
    """Get the backend type identifier."""
    pass

# ✅ AFTER
@abstractmethod
def backend_type(self) -> str:
    """Get the backend type identifier."""
    raise NotImplementedError(
        f"{self.__class__.__name__} must implement backend_type()"
    )
```

**Files to Fix:**
- [ ] agent/abstract/base_code_extractor.py
- [ ] agent/abstract/base_execution_manager.py
- [ ] agent/abstract/base_generation_backend.py
- [ ] agent/abstract/base_llm_server_manager.py
- [ ] agent/abstract/base_logging_manager.py
- [ ] agent/abstract/base_sandbox_client.py
- [ ] agent/abstract/base_session_manager.py
- [ ] agent/abstract/base_truncation_strategy.py

**Validation:**
- [ ] Incomplete subclass raises clear error instead of returning None
- [ ] All abstract methods checked

---

### 3. Audit Ocean SDK Unimplemented Methods
**Current:** [fundamental-ocean/fundamental_ocean/core/ocean.py:216-266](fundamental-ocean/fundamental_ocean/core/ocean.py#L216) - 4 public methods crash
**Impact:** CRITICAL - SDK appears complete but has unusable methods
**Effort:** 4 hours

**Action Items:**
1. **Decide for each method:**
   - Implement immediately (if straightforward)
   - Mark as experimental/private (rename to `_validate`)
   - Remove from public API
   - Document as "planned future feature"

2. **If removing:**
```python
# Remove these methods or rename to _private:
def validate(...): raise NotImplementedError(...)
def publish(...): raise NotImplementedError(...)
def access(...): raise NotImplementedError(...)
def registry(...): raise NotImplementedError(...)
```

3. **If keeping, document in README:**
```markdown
## Ocean SDK Status

| Feature | Status | Notes |
|---------|--------|-------|
| executions | ✅ Production | Full CRUD |
| tasks | ✅ Production | Full CRUD |
| verifications | ✅ Production | Full CRUD |
| validate | ⚠️ Experimental | Coming in v0.2 |
| publish | 📋 Planned | Q1 2025 |
```

**Validation:**
- [ ] No public method crashes on first call
- [ ] Documentation matches implementation status
- [ ] Users know what's usable vs planned

---

### 4. Verify All Documentation Examples Run
**Current:** [agent/*.md](agent/) examples reference non-existent imports
**Impact:** CRITICAL - Copy-paste from docs fails immediately
**Effort:** 8 hours

**Action Items:**

**Phase 1: Fix Import Paths (2 hours)**
- [ ] Audit all code blocks in agent/*.md
- [ ] Fix verl import assumptions (only in Modal Docker)
- [ ] Replace `from verl.experimental.agent_loop.*` with actual imports
- [ ] Document which examples run locally vs Modal-only

**Phase 2: Add Example Verification (6 hours)**
- [ ] Extract all code blocks from .md files
- [ ] Create .github/workflows/test-docs.yml
- [ ] Run extracted examples in CI (pytest with doctest)
- [ ] Badge in README showing example status

**Template for docs:**
```markdown
## Example: Training Agent

<!-- doctest: +SKIP (requires Modal environment) -->
```python
# This example runs in Modal deployment only
from agent.agent_loop import AgentLoop

# [Rest of example]
```

**Local development example:**
```python
# This example runs locally with: uv run python example.py
from agent.excel_agent import ExcelAgentComponents

# [Rest of example]
```
```

**Validation:**
- [ ] CI runs all local examples
- [ ] Modal-only examples clearly marked
- [ ] Zero copy-paste failures for local examples

---

## Medium Impact (Do Second)

### 5. Replace `Any` with Specific Types (Abstract Directory First)
**Current:** 82 files use `Any` type hint
**Impact:** MEDIUM - Destroys type inference and AI agent navigation
**Effort:** 16 hours total (4 hours for abstract/ directory)

**Action Items:**

**Phase 1: Fix Abstract Base Classes (4 hours)**
```python
# ❌ BEFORE
@abstractmethod
def build_output(self, state: SessionState) -> Any:
    """Build output from session state."""

# ✅ AFTER
from typing import TypeVar, Generic
T = TypeVar('T')

class BaseSessionManager(ABC, Generic[T]):
    @abstractmethod
    def build_output(self, state: SessionState) -> T:
        """Build output from session state."""
```

**Files (Priority Order):**
1. [ ] agent/abstract/base_session_manager.py
2. [ ] agent/abstract/base_generation_backend.py
3. [ ] agent/abstract/base_execution_manager.py
4. [ ] agent/abstract/base_code_extractor.py
5. [ ] agent/abstract/base_sandbox_client.py

**Phase 2: Fix Implementations (12 hours)**
- [ ] agent/excel_agent/*.py
- [ ] benchmarking/ critical paths
- [ ] fundamental-ocean/ core APIs

**Validation:**
- [ ] mypy passes with strict mode
- [ ] Abstract directory has zero `Any` types
- [ ] Implementations inherit correct generic types

---

### 6. Fix Tests with `except Exception: pass`
**Current:** 16+ files with bare `pass` in exception handlers
**Impact:** MEDIUM - Inflates coverage, hides real bugs
**Effort:** 4 hours

**Action Items:**

**Pattern to Fix:**
```python
# ❌ BEFORE
try:
    result = ocean.executions.create(execution, verifications)
    if result:
        ocean.executions.delete(result.id)
except Exception:
    pass  # Expected if there are constraints

# ✅ AFTER
try:
    result = ocean.executions.create(execution, verifications)
    assert result is not None, "Create should return result"
    ocean.executions.delete(result.id)
except IntegrityError as e:
    # Expected: duplicate key constraint
    assert "unique constraint" in str(e).lower()
except Exception as e:
    pytest.fail(f"Unexpected exception: {e}")
```

**Files (Priority Order):**
1. [ ] fundamental-ocean/fundamental_ocean/tests/test_atomic_operations.py:177
2. [ ] benchmarking/service/routes/benchmark_routes.py:652, 671, 680
3. [ ] benchmarking/service/utils.py:127, 574
4. [ ] benchmarking/service/routes/visualization_routes.py:133
5. [ ] All remaining files with `except Exception: pass`

**Validation:**
- [ ] Tests fail on unexpected exceptions
- [ ] Expected exceptions have specific assertions
- [ ] Code coverage remains same (but meaningful)

---

### 7. Create Verified Examples Directory
**Current:** Examples scattered, many broken
**Impact:** MEDIUM - Frustrates humans trying to learn
**Effort:** 8 hours

**Action Items:**

**Create examples/ Structure:**
```
examples/
├── README.md                    # Index of all examples
├── 01-quickstart/
│   ├── README.md               # 5-min quickstart
│   ├── minimal_agent.py        # Simplest working agent
│   └── test_example.py         # Verify it runs
├── 02-ocean-queries/
│   ├── README.md
│   ├── query_executions.py
│   └── test_example.py
├── 03-benchmarking/
│   ├── README.md
│   ├── run_benchmark.py
│   └── test_example.py
└── 04-custom-agent/
    ├── README.md
    ├── custom_agent.py
    └── test_example.py
```

**Each Example Must:**
- [ ] Have explanatory comments
- [ ] Be self-contained (copy-paste works)
- [ ] Include expected output
- [ ] Have test that verifies it runs
- [ ] Be listed in examples/README.md

**Validation:**
- [ ] All examples pass CI
- [ ] New contributor completes quickstart in 5 minutes
- [ ] Examples cover 80% of common use cases

---

### 8. Document Deprecated Areas in Root README
**Current:** Warnings scattered across multiple docs
**Impact:** MEDIUM - Confusing for contributors
**Effort:** 2 hours

**Action Items:**

**Add to Root README.md:**
```markdown
## ⚠️ Known Issues & Deprecations

**Before contributing, be aware of these active migrations:**

| Component | Status | Migration | Timeline |
|-----------|--------|-----------|----------|
| `training/` | ⚠️ Deprecated | Consolidating to `sft/` | Q1 2025 |
| `longcut_proxy/` | ❌ Deprecated | Use `multicut/` | Complete |
| `eval/` | 📋 Placeholder | Not yet implemented | Q2 2025 |
| `rl_env/` | ⚠️ Needs cleanup | See [cleanup plan](rl_env/plan/) | 4 weeks |

**For full details, see [AGENT_GUIDE.md](AGENT_GUIDE.md#project-status--known-issues)**

**Before making changes:**
1. ✅ Check if you're in a deprecated area
2. ✅ Read relevant cleanup plans
3. ✅ Coordinate with maintainers
```

**Also Update:**
- [ ] README.md (add table above)
- [ ] AGENT_GUIDE.md (link to README table)
- [ ] CONTRIBUTING.md (reference deprecation table)

**Validation:**
- [ ] Single source of truth for deprecations
- [ ] Contributors check deprecation status first
- [ ] Fewer PRs to deprecated areas

---

## Low Impact (Do Later)

### 9. Add Docstring Coverage Enforcement
**Current:** ~30-40% docstring coverage estimated
**Impact:** LOW - Gradual improvement, not blocking
**Effort:** 2 hours setup + ongoing

**Action Items:**

**Add to pyproject.toml:**
```toml
[tool.interrogate]
ignore-init-method = true
ignore-init-module = true
ignore-magic = true
ignore-module = false
ignore-nested-functions = true
ignore-private = true
ignore-semiprivate = false
fail-under = 50  # Start at 50%, increase gradually
exclude = ["tests", "docs"]
```

**Add to CI (.github/workflows/test.yml):**
```yaml
- name: Check docstring coverage
  run: |
    uv pip install interrogate
    interrogate -v fundamental_ocean/
```

**Gradual Enforcement:**
- Month 1: Fail at 50% (current ~40%, forces improvement)
- Month 2: Increase to 60%
- Month 3: Increase to 70%
- Month 4: Increase to 80%

**Validation:**
- [ ] CI fails if docstring coverage drops
- [ ] Coverage increases over time
- [ ] New code requires docstrings

---

### 10. Increase Test Coverage from 13% to 40%
**Current:** 55 test files for 427 Python files (12.9%)
**Impact:** LOW - Long-term quality, not immediate blocker
**Effort:** 40+ hours

**Action Items:**

**Phase 1: Test Critical Paths (16 hours)**
Focus on files with high complexity/usage:
- [ ] agent/agent_loop.py (currently untested)
- [ ] benchmarking/service/app.py (integration tests)
- [ ] fundamental-ocean/fundamental_ocean/core/ocean.py (core SDK)

**Phase 2: Test New Code (ongoing)**
- [ ] Require tests for all new PRs (in CONTRIBUTING.md)
- [ ] Enforce in PR template checklist
- [ ] Track coverage trend (should never decrease)

**Phase 3: Expand CI (4 hours)**
Currently only tests fundamental-ocean/. Expand:
```yaml
# .github/workflows/test.yml
- name: Run tests
  run: |
    uv run pytest fundamental-ocean/ -v --cov=fundamental_ocean
    uv run pytest benchmarking/tests/ -v --cov=benchmarking
    uv run pytest multicut/webenv/tests/ -v --cov=multicut
```

**Validation:**
- [ ] Coverage increases from 13% to 40%
- [ ] All packages tested in CI
- [ ] New PRs don't decrease coverage

---

## Implementation Roadmap

### Week 1: Documentation Foundations (20 hours)
- [ ] Day 1-2: Fix agent/README.MD (Rec #1)
- [ ] Day 2-3: Add NotImplementedError to abstract methods (Rec #2)
- [ ] Day 3-4: Audit Ocean SDK methods (Rec #3)
- [ ] Day 4-5: Document deprecated areas (Rec #8)

**Milestone:** Documentation is trustworthy. Abstract methods fail-fast.

---

### Week 2: Examples & Type Safety (20 hours)
- [ ] Day 1-2: Fix documentation examples (Rec #4)
- [ ] Day 3-4: Replace `Any` in abstract/ (Rec #5, Phase 1)
- [ ] Day 4-5: Create verified examples directory (Rec #7)

**Milestone:** Copy-paste from docs works. Type hints in critical paths.

---

### Week 3: Test Quality (20 hours)
- [ ] Day 1-2: Fix tests with bare pass (Rec #6)
- [ ] Day 3-5: Add tests for critical paths (Rec #10, Phase 1)

**Milestone:** Tests actually test. Critical paths covered.

---

### Week 4: Polish & Validation (20 hours)
- [ ] Day 1: Setup docstring enforcement (Rec #9)
- [ ] Day 2-3: Replace `Any` in implementations (Rec #5, Phase 2)
- [ ] Day 4: Expand CI testing (Rec #10, Phase 3)
- [ ] Day 5: Validation & documentation update

**Milestone:** Quality enforcement in place. Ready for 3.0 re-evaluation.

---

## Expected Score Improvement

| Area | Current | After Week 4 | Improvement |
|------|---------|--------------|-------------|
| Documentation | 1.75 | 2.75 | +1.0 |
| Type Safety | 2.0 | 2.75 | +0.75 |
| Examples | 1.75 | 2.75 | +1.0 |
| Testing | 2.0 | 2.5 | +0.5 |
| **Overall** | **2.4** | **3.0** | **+0.6** |

---

## Quick Wins (Do This Week)

For immediate impact with minimal effort:

1. **Fix agent/README.MD** (2-4 hours) → Unblocks understanding
2. **Add NotImplementedError** (1 hour) → Prevents silent bugs
3. **Document deprecations** (2 hours) → Reduces confusion
4. **Fix 5 worst tests** (2 hours) → Improves test confidence

**Total: 7-9 hours → Significant quality improvement**

---

## Success Metrics

### Quantitative
- [ ] Documentation score: 1.75 → 2.75 (+57%)
- [ ] Type Safety score: 2.0 → 2.75 (+37%)
- [ ] Examples score: 1.75 → 2.75 (+57%)
- [ ] Test coverage: 13% → 40% (+207%)
- [ ] Overall score: 2.4 → 3.0 (+25%)

### Qualitative
- [ ] New contributor onboards in <2 hours (currently 4-6 hours)
- [ ] Copy-paste from docs has 90%+ success rate (currently ~30%)
- [ ] AI agents generate correct code 70%+ of time (currently ~40%)
- [ ] Contributors report increased confidence

---

## Ongoing Maintenance

**After reaching 3.0, maintain quality:**

### Monthly
- [ ] Review docstring coverage trend
- [ ] Check test coverage hasn't decreased
- [ ] Verify examples still run (CI should catch)
- [ ] Update deprecation status

### Quarterly
- [ ] Re-run codebase evaluation
- [ ] Update documentation for major changes
- [ ] Increase quality thresholds (docstrings 50→60%, tests 40→50%)

### Annually
- [ ] Full codebase audit
- [ ] Compare to industry standards (Flask, Django)
- [ ] Set new quality goals

---

## Resources & References

### Tools Needed
- interrogate (docstring coverage)
- pytest-cov (test coverage)
- mypy (type checking)
- pre-commit (automation)

### Documentation
- [EVALUATION_METHODOLOGY.md](../../EVALUATION_METHODOLOGY.md)
- [EVALUATION_RUBRICS.md](../../EVALUATION_RUBRICS.md)
- [Google Engineering Practices](https://google.github.io/eng-practices/)

### Benchmarks
- Django (5.0): https://github.com/django/django
- Flask (4.0): https://github.com/pallets/flask
- FastAPI (4.0): https://github.com/tiangolo/fastapi

---

## Questions?

- See [score.md](score.md) for detailed scoring evidence
- See [summary.md](summary.md) for executive overview
- Contact: Open issue in repository for questions

---

*These recommendations are based on ruthless evaluation using strict industry standards. Implementing high-impact items first provides maximum ROI.*
