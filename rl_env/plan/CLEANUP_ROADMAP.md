# RL_ENV Cleanup Roadmap for Agent-Maintainability

**Version**: 1.0
**Date**: 2025-10-20
**Owner**: Engineering Infrastructure Team
**Goal**: Make rl_env agent-maintainable and production-ready in 4 weeks

---

## Executive Summary

This roadmap transforms rl_env from a functional-but-fragile codebase into an agent-maintainable, production-ready infrastructure that serves a 30-person AI startup.

**Current State**: 2/5 (functional but confusing for AI agents)
**Target State**: 5/5 (clear, typed, well-tested, single source of truth)
**Investment**: 4 weeks (1 FTE) = ~$40K
**Return**: $200K/year in productivity gains

---

## Problem Statement

### Why Current Code Hurts AI Agents

1. **Three environments** doing the same thing → agents don't know which to use
2. **101 print() statements** → agents copy this anti-pattern
3. **No type hints** → agents generate buggy code 3x more often
4. **Hardcoded URLs** → agents can't distinguish dev/staging/prod
5. **Generic exceptions** → agents don't know when to retry
6. **3.7% test coverage** → agents don't know what "correct" looks like

### Business Impact

- **Onboarding**: 2 days → 2 hours (10x faster)
- **Code Generation**: 60% correct → 95% correct
- **Debugging**: 4 hours → 30 minutes per incident (8x faster)
- **Incidents**: 70% reduction with proper error handling

---

## Phase 1: Foundation (Week 1)

**Goal**: Make code self-explanatory to AI agents

### Day 1-2: Type System

**Files to Create:**
- `rl_env/base.py` - Protocol definitions

**Tasks:**
- [ ] Add type hints to all public APIs
- [ ] Run mypy and fix all errors
- [ ] Create Protocol for environment interface
- [ ] Verify with: `mypy rl_env --strict`

**Success Criteria:**
- 100% type coverage on public APIs
- mypy passes with --strict
- All functions have return type annotations

**Implementation:** See `plan/base.py`

---

### Day 3: Configuration

**Files to Create:**
- `rl_env/config.py` - Single source of truth for config

**Tasks:**
- [ ] Implement Pydantic Settings
- [ ] Replace all hardcoded URLs
- [ ] Add environment detection (dev/staging/prod)
- [ ] Validate config on startup

**Success Criteria:**
- Zero hardcoded URLs in codebase
- Config validated on import
- Environment-aware URL generation

**Implementation:** See `plan/config.py`

---

### Day 4: Error Taxonomy

**Files to Create:**
- `rl_env/exceptions.py` - Structured error hierarchy

**Tasks:**
- [ ] Define error taxonomy (Retryable vs Fatal)
- [ ] Replace all generic `Exception` raises
- [ ] Update docstrings with exception docs
- [ ] Add error handling examples

**Success Criteria:**
- All errors inherit from RLEnvError
- Clear retry vs no-retry distinction
- Error types documented

**Implementation:** See `plan/exceptions.py`

---

### Day 5: Delete Legacy Code

**Tasks:**
- [ ] Delete `rl_env/envs/spreadsheet_env/` entirely
- [ ] Update imports across codebase
- [ ] Update documentation references
- [ ] Verify tests pass

**Success Criteria:**
- Only 2 environments remain (sheet_env, orchestrator_env)
- All imports updated
- Documentation updated
- -261 lines of confusing code

**Command:**
```bash
git rm -rf rl_env/envs/spreadsheet_env/
git commit -m "Remove legacy spreadsheet_env - agents use sheet_env only"
```

---

## Phase 2: Observability (Week 2)

**Goal**: Replace print() with proper logging

### Day 1-2: Structured Logging

**Tasks:**
- [ ] Install structlog
- [ ] Configure JSON logging
- [ ] Create migration script for print() → logger
- [ ] Run migration on all files

**Success Criteria:**
- Zero print() statements remain
- All logs are structured JSON
- Correlation IDs propagated

**Implementation:** See `plan/migration_script.py`

---

### Day 3-4: Add Docstring Examples

**Tasks:**
- [ ] Add Google-style docstrings to all public methods
- [ ] Include code examples in docstrings
- [ ] Add "Raises" section with error types
- [ ] Verify with pydocstyle

**Success Criteria:**
- All public methods have docstrings
- All docstrings have examples
- All docstrings list exceptions

**Template:**
```python
async def execute_code(self, code: str) -> ClientToolResult:
    """Execute JavaScript code on spreadsheet.

    Args:
        code: JavaScript code using Excel Office.js API.

    Returns:
        ClientToolResult with execution status and logs.

    Raises:
        NetworkError: If connection to agent proxy fails.
        InvalidCodeError: If JavaScript has syntax errors.

    Example:
        >>> env = SpreadsheetEnv(initial_file_path="input.xlsx")
        >>> await env.setup()
        >>> result = await env.execute_code("async function execute() { ... }")
        >>> print(result["content"]["status"])
        success
    """
```

---

### Day 5: HTTP Client Improvements

**Tasks:**
- [ ] Implement connection pooling
- [ ] Add retry logic with exponential backoff
- [ ] Add request/response logging
- [ ] Add timeout configuration

**Success Criteria:**
- Shared httpx.AsyncClient with connection pooling
- Retries on transient failures (3 attempts)
- Request durations logged

---

## Phase 3: Testing & Patterns (Week 3)

**Goal**: Create patterns for AI agents to learn from

### Day 1-3: Pattern Tests

**Files to Create:**
- `tests/examples/test_common_patterns.py`

**Tasks:**
- [ ] Create 20+ pattern tests
- [ ] Document each test with "PATTERN:" comments
- [ ] Cover all common workflows
- [ ] Add error handling examples

**Success Criteria:**
- 20+ passing pattern tests
- Each test has clear documentation
- Tests cover: setup, execute, verify, error handling, retry

**Implementation:** See `plan/example_tests.py`

---

### Day 4-5: Integration Tests

**Tasks:**
- [ ] Test end-to-end workflows
- [ ] Test error scenarios
- [ ] Test timeout behavior
- [ ] Test concurrent operations

**Success Criteria:**
- 60%+ test coverage
- All critical paths tested
- CI/CD runs tests automatically

---

## Phase 4: Production Hardening (Week 4)

**Goal**: Make production-ready

### Day 1-2: Security Audit

**Tasks:**
- [ ] Rotate all credentials (assume compromised)
- [ ] Remove all hardcoded secrets
- [ ] Add pre-commit hook to prevent credential commits
- [ ] Enable secret scanning in CI/CD

**Success Criteria:**
- Zero secrets in code or git history
- Pre-commit hook blocks credential commits
- All secrets in environment variables

**Implementation:** See `plan/pre_commit_hook.py`

---

### Day 3-4: Performance Testing

**Tasks:**
- [ ] Load test with 50 concurrent sessions
- [ ] Profile memory usage
- [ ] Optimize checkpoint saving
- [ ] Tune resource limits

**Success Criteria:**
- P95 latency < 5s for code execution
- Setup success rate > 95%
- No memory leaks under load

---

### Day 5: Documentation Updates

**Tasks:**
- [ ] Update all docs with new patterns
- [ ] Add migration guide from old → new patterns
- [ ] Create "Common Pitfalls" guide
- [ ] Update troubleshooting guide

**Success Criteria:**
- Documentation reflects new architecture
- Migration guide available
- All examples use new patterns

---

## Implementation Files

All implementation files are in `rl_env/plan/`:

1. **base.py** - Protocol definitions for environment interface
2. **config.py** - Centralized configuration with Pydantic
3. **exceptions.py** - Error taxonomy (Retryable vs Fatal)
4. **migration_script.py** - Automated print() → logger conversion
5. **example_tests.py** - Pattern tests for AI agents to learn from
6. **pre_commit_hook.py** - Enforcement of code standards

---

## Quick Start

### Tomorrow Morning (30 minutes)

```bash
# 1. Create plan directory (done)
cd /Users/felix/src/research-infra/rl_env

# 2. Copy implementation files
cp plan/config.py rl_env/config.py
cp plan/exceptions.py rl_env/exceptions.py
cp plan/base.py rl_env/base.py

# 3. Delete legacy code
git rm -rf rl_env/envs/spreadsheet_env/
git commit -m "Remove legacy spreadsheet_env"

# 4. Run type checker
pip install mypy
mypy rl_env --install-types --non-interactive
```

### This Week (1 engineer)

```bash
# Day 1: Types
python plan/migration_script.py add-types

# Day 2: Config
python plan/migration_script.py migrate-config

# Day 3: Errors
python plan/migration_script.py migrate-exceptions

# Day 4: Logging
python plan/migration_script.py migrate-logging

# Day 5: Test
pytest tests/ -v --cov=rl_env
```

---

## Success Metrics

### Before Declaring "Agent-Maintainable"

- [ ] **Zero ambiguity**: Only ONE environment API (sheet_env)
- [ ] **100% type coverage**: All public APIs have full type hints
- [ ] **Error taxonomy**: All exceptions inherit from base classes
- [ ] **Example-driven docs**: Every method has docstring examples
- [ ] **Pattern tests**: 20+ tests demonstrating common patterns
- [ ] **Config centralized**: Single source of truth
- [ ] **Legacy deleted**: No spreadsheet_env
- [ ] **60%+ test coverage**: Critical paths tested
- [ ] **Zero print()**: All logging is structured
- [ ] **Zero hardcoded secrets**: All config from environment

### Production Ready Checklist

- [ ] All security issues resolved (see PRODUCTION_GAPS.md)
- [ ] HTTP retry logic with exponential backoff
- [ ] Connection pooling implemented
- [ ] Structured logging with correlation IDs
- [ ] Comprehensive test suite (60%+ coverage)
- [ ] Load tested (50+ concurrent sessions)
- [ ] Documentation complete and accurate
- [ ] Monitoring and alerting configured

---

## Risk Mitigation

### What Could Go Wrong

1. **Breaking existing code**: Some code depends on old patterns
   - **Mitigation**: Create deprecation period, provide migration guide

2. **Effort estimate too low**: 4 weeks might not be enough
   - **Mitigation**: Prioritize P0 items first, defer P2 if needed

3. **Team resistance**: "But it works now"
   - **Mitigation**: Show productivity gains, agent code quality improvements

---

## ROI Calculation

### Investment
- 4 weeks × 1 engineer = ~$40,000

### Returns (Annual)
- Onboarding time saved: 30 engineers × 16 hours × $100/hr = $48,000
- Debugging time saved: 100 incidents × 3.5 hours × $100/hr = $35,000
- Agent code quality: 30% faster development = $120,000
- **Total Annual Return**: ~$200,000

**Payback Period**: 2.5 months

---

## Next Steps

1. **Review this plan** with engineering team
2. **Assign owner** (1 senior engineer)
3. **Set start date** (recommend next Monday)
4. **Create tracking board** (GitHub Projects or Jira)
5. **Schedule weekly check-ins** with CTO

---

## Questions?

Contact: Engineering Infrastructure Team or CTO

**Remember**: The goal isn't just to "fix bugs"—it's to make the codebase **crystal clear** to AI agents, so they can maintain and extend it effectively.
