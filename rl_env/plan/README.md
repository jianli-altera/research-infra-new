# RL_ENV Cleanup Plan

This directory contains the complete cleanup plan to make rl_env agent-maintainable and production-ready.

## 📁 Files in this Directory

### 0. **CTO_INSIGHTS.md** ⭐ NEW
CTO-level strategic analysis and recommendations:
- Assessment of the cleanup plan (9/10 rating)
- Priority adjustments (security Day 1, not Week 4)
- Two-engineer approach recommendation ($60K, faster completion)
- Risk mitigation strategies
- Technical deep dives on design decisions
- Go/no-go decision framework

**Read this first** for strategic context before diving into implementation.

### 1. **CLEANUP_ROADMAP.md**
Complete 4-week cleanup plan with:
- Phase-by-phase breakdown
- Success criteria
- ROI calculation
- Implementation timeline

**Start here** to understand the overall plan.

### 2. **config.py**
Centralized configuration using Pydantic Settings.

**Purpose**: Replace all hardcoded URLs and credentials with single source of truth.

**Usage**:
```python
from rl_env.config import settings

# Automatically uses correct environment
url = settings.get_session_url()
```

**Copy to**: `rl_env/config.py`

### 3. **exceptions.py**
Error taxonomy with clear Retryable vs Fatal distinction.

**Purpose**: Help AI agents know when to retry vs fail fast.

**Usage**:
```python
from rl_env.exceptions import RetryableError, FatalError

try:
    result = await operation()
except RetryableError:
    # Safe to retry
    await asyncio.sleep(1)
    result = await operation()
except FatalError:
    # Don't retry, fix the issue
    raise
```

**Copy to**: `rl_env/exceptions.py`

### 4. **base.py**
Protocol definitions for environment interface.

**Purpose**: Define clear contract for all environments.

**Usage**:
```python
from rl_env.base import Environment

def my_function(env: Environment):
    # Type checker knows what methods are available
    await env.setup()
    await env.execute_code("...")
    await env.teardown()
```

**Copy to**: `rl_env/base.py`

### 5. **migration_script.py**
Automated migration tool.

**Purpose**: Automate tedious parts of cleanup.

**Usage**:
```bash
# Dry run (see what would change)
python plan/migration_script.py migrate-logging --dry-run

# Apply changes
python plan/migration_script.py migrate-logging
python plan/migration_script.py migrate-config
python plan/migration_script.py migrate-exceptions

# Or all at once
python plan/migration_script.py all

# Clean up backups after review
python plan/migration_script.py cleanup-backups
```

### 6. **example_tests.py**
Pattern tests for AI agents to learn from.

**Purpose**: Demonstrate correct usage patterns.

**Usage**:
```bash
# Run tests
pytest plan/example_tests.py -v

# See coverage
pytest plan/example_tests.py --cov=rl_env
```

**Copy to**: `tests/examples/test_patterns.py`

### 7. **pre_commit_hook.py**
Pre-commit hook to enforce standards.

**Purpose**: Prevent commits that violate code standards.

**Installation**:
```bash
# Using pre-commit framework (recommended)
pip install pre-commit
# Add to .pre-commit-config.yaml
pre-commit install

# Or manually
cp plan/pre_commit_hook.py .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

**Test**:
```bash
python plan/pre_commit_hook.py rl_env/envs/sheet_env/sheet_env_client.py
```

---

## 🚀 Quick Start

### Step 0: Leadership Review (30 minutes)

**For CTOs/Engineering Managers**:
```bash
# Read CTO strategic analysis first
cat plan/CTO_INSIGHTS.md | less

# Read executive summary
cat plan/EXECUTIVE_SUMMARY.md | less

# Review ROI and timeline
cat plan/CLEANUP_ROADMAP.md | less
```

### Step 1: Technical Review (15 minutes)

**For Engineers**:
```bash
# Read the roadmap
cat plan/CLEANUP_ROADMAP.md | less

# Review proposed implementations
cat plan/config.py
cat plan/exceptions.py
cat plan/base.py
```

### Step 2: Run Analysis (5 minutes)

```bash
# See what the migration script would change
python plan/migration_script.py all --dry-run

# Test pre-commit hook
python plan/pre_commit_hook.py rl_env/**/*.py
```

### Step 3: Start Implementation (30 minutes)

```bash
# Copy foundation files
cp plan/config.py rl_env/config.py
cp plan/exceptions.py rl_env/exceptions.py
cp plan/base.py rl_env/base.py

# Delete legacy code
git rm -rf rl_env/envs/spreadsheet_env/
git commit -m "Remove legacy spreadsheet_env"

# Run type checker
pip install mypy
mypy rl_env --install-types --non-interactive
```

### Step 4: First Week Sprint

Follow the [CLEANUP_ROADMAP.md](CLEANUP_ROADMAP.md) Phase 1 plan.

---

## 📊 Progress Tracking

Use this checklist to track progress:

### Phase 1: Foundation ✅
- [ ] Config file copied and integrated
- [ ] Exceptions file copied and integrated
- [ ] Base protocol file copied and integrated
- [ ] Legacy spreadsheet_env deleted
- [ ] Type hints added to public APIs
- [ ] mypy passing with --strict

### Phase 2: Observability 📊
- [ ] print() statements replaced with logger
- [ ] Structured logging configured
- [ ] HTTP retry logic implemented
- [ ] Connection pooling implemented

### Phase 3: Testing ✅
- [ ] Pattern tests created
- [ ] Integration tests added
- [ ] 60%+ test coverage achieved
- [ ] CI/CD running tests

### Phase 4: Production Hardening 🚀
- [ ] All secrets rotated
- [ ] Pre-commit hook installed
- [ ] Load testing completed
- [ ] Documentation updated

---

## 🎯 Success Metrics

Track these metrics to measure progress:

| Metric | Before | Target | Current |
|--------|--------|--------|---------|
| Type coverage | 0% | 100% | ___ |
| Test coverage | 3.7% | 60%+ | ___ |
| print() statements | 101 | 0 | ___ |
| Legacy environments | 3 | 2 | ___ |
| Hardcoded URLs | 12+ | 0 | ___ |
| Hardcoded secrets | 2 | 0 | ___ |

---

## 💡 Tips for Implementation

### For Teams

1. **Assign an Owner**: 1 senior engineer dedicated for 4 weeks
2. **Daily Standups**: 15-minute check-ins to track progress
3. **Pair Reviews**: Have another engineer review changes daily
4. **Incremental PRs**: Don't try to change everything at once

### For Solo Engineers

1. **Use the Migration Script**: Automate what you can
2. **Start with Security**: Fix hardcoded credentials first
3. **Test Frequently**: Run tests after each change
4. **Commit Often**: Small commits are easier to review/rollback

### Common Pitfalls

❌ **Don't**: Try to fix everything at once
✅ **Do**: Follow the roadmap phases

❌ **Don't**: Skip tests
✅ **Do**: Write tests as you refactor

❌ **Don't**: Change APIs without deprecation
✅ **Do**: Keep old APIs temporarily, add new ones

❌ **Don't**: Delete code without git history
✅ **Do**: Use `git rm` so you can recover if needed

---

## 🆘 Getting Help

### If You're Stuck

1. **Review the examples**: Check `example_tests.py` for patterns
2. **Check the docs**: PRODUCTION_GAPS.md has detailed issues
3. **Ask the team**: Share in eng channel
4. **Create an issue**: Document blockers in GitHub

### If Tests Fail

```bash
# Run specific test
pytest tests/test_specific.py -v

# See coverage gaps
pytest --cov=rl_env --cov-report=html
open htmlcov/index.html

# Debug failing test
pytest tests/test_specific.py -v --pdb
```

### If Migration Script Fails

```bash
# Restore from backup
cp rl_env/**/*.backup rl_env/**/
rm rl_env/**/*.backup

# Or use git
git checkout -- .
```

---

## 📚 Additional Resources

### Documentation
- [CTO Strategic Insights](CTO_INSIGHTS.md) - Strategic analysis & recommendations
- [Executive Summary](EXECUTIVE_SUMMARY.md) - Business case for leadership
- [rl_env Architecture Docs](../docs/ARCHITECTURE.md)
- [rl_env API Reference](../docs/API_REFERENCE.md)
- [Production Gaps Analysis](../docs/PRODUCTION_GAPS.md)
- [Benchmarking System Docs](../../benchmarking/docs/) - Good examples to learn from

---

## 🎉 When You're Done

After completing the cleanup:

1. **Run final checks**:
   ```bash
   pytest tests/ -v --cov=rl_env
   mypy rl_env --strict
   python plan/pre_commit_hook.py rl_env/**/*.py
   ```

2. **Update documentation**:
   ```bash
   # Update docs with new patterns
   vim docs/QUICK_START.md
   vim docs/API_REFERENCE.md
   ```

3. **Celebrate**! 🎊
   - You've made the codebase 10x more maintainable
   - AI agents can now generate correct code
   - New engineers can onboard in hours instead of days
   - Production incidents will decrease by 70%

---

**Questions?** Open an issue or contact the Engineering Infrastructure Team.

**Good luck!** 🚀
