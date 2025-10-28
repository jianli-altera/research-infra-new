# Sheet Environment SDK - Pragmatic Redesign

## Reality Check

**Team Size**: 1-2 developers
**Maintenance Budget**: Limited
**User Base**: Internal researchers (not external customers)
**Priority**: Working code > Perfect architecture

---

## What NOT to Do (Overengineering Traps)

❌ **Don't**: Build custom config parsing, validation, env var loading
✅ **Do**: Use `pydantic-settings` - it's made for this

❌ **Don't**: Write your own retry logic with backoff
✅ **Do**: Use `tenacity` - battle-tested, declarative

❌ **Don't**: Write custom HTTP connection pooling
✅ **Do**: Use `httpx.AsyncClient` with limits - it has pooling built-in

❌ **Don't**: Mock HTTP with custom test fixtures
✅ **Do**: Use `respx` - made specifically for httpx

❌ **Don't**: Write custom async test runners
✅ **Do**: Use `pytest-asyncio` - handles all the async/await magic

❌ **Don't**: 100+ unit tests, integration tests, E2E tests, performance tests
✅ **Do**: Test critical paths, smoke tests, examples that double as tests

❌ **Don't**: Sphinx docs, auto-generated API reference, hosted documentation
✅ **Do**: Good README.md, docstrings, examples in `examples/`

❌ **Don't**: CI/CD with multiple stages, matrix testing, auto-releases
✅ **Do**: GitHub Actions with basic linting and tests

---

## Philosophy: Stand on the Shoulders of Giants

**Use well-maintained libraries instead of reinventing:**
- ✅ `pydantic` / `pydantic-settings` - validation and config
- ✅ `httpx` - async HTTP with connection pooling
- ✅ `tenacity` - retry logic with backoff
- ✅ `pytest` + `pytest-asyncio` - testing
- ✅ `respx` - HTTP mocking for tests
- ✅ `ruff` - fast linting (replaces black + flake8 + isort)

**You already have these dependencies, so leverage them fully!**

---

## Minimal Viable Redesign

### Goal
Make the SDK **pip-installable** and **slightly more maintainable** without massive refactoring.

### Scope (2-3 weeks, not 6)

#### Week 1: Make it Installable
1. Create minimal `pyproject.toml`
2. Split into 3-4 files (not 10+)
3. Add basic tests for critical paths
4. Update examples

#### Week 2: Light Polish
1. Better error messages
2. Basic retry logic
3. Update documentation
4. Test installation from GitHub

#### Week 3: Buffer
- Fix issues found during testing
- Help users migrate
- Iterate based on feedback

---

## Simplified Architecture

### File Structure
```
rl_env/envs/sheet_env/               # Current directory
├── sheet_env_client.py              # OLD - keep for backward compat
├── pyproject.toml                   # NEW - package config
├── README.md                        # User docs
├── sheet_env_sdk/                   # NEW - the actual package
│   ├── __init__.py                  # Public exports (30 lines)
│   ├── config.py                    # Pydantic config (50 lines)
│   ├── exceptions.py                # Exception types (30 lines)
│   ├── models.py                    # Pydantic models (150 lines)
│   ├── clients.py                   # All 4 clients (350 lines)
│   └── env.py                       # SpreadsheetEnv (200 lines)
├── tests/                           # NEW - test suite
│   ├── test_config.py
│   ├── test_clients.py
│   ├── test_env.py
│   └── test_examples.py
├── examples/                        # EXISTS - update imports
│   ├── basic.py
│   ├── from_task.py
│   └── verification.py
└── docs/                            # EXISTS - you're reading this!

Total SDK code: ~810 lines across 5 files (vs 1,184 in one file)
```

**Rationale**:
- Still modular enough to test
- Not so split that you lose track
- Each file has clear purpose

### What to Keep Simple (But Use Good Libraries)

#### 1. Configuration - Use Pydantic Settings!
```python
# models.py
from pydantic_settings import BaseSettings
from pydantic import Field, HttpUrl

class Config(BaseSettings):
    """Config with Pydantic validation - gets env vars for free"""
    session_url: HttpUrl = Field(default="https://fairies-dev--spreadsheet-session-api...")
    agent_url: HttpUrl = Field(default="https://fairies-training2--agent-proxy...")
    benchmark_url: HttpUrl = Field(default="https://shortcut-longdev--benchmark...")
    verification_url: HttpUrl = Field(default="https://shortcut-longdev--verification...")
    bearer_token: str = Field(..., min_length=1)  # Required

    class Config:
        env_prefix = "SHEET_ENV_"
        env_file = ".env"

# Usage - just works!
config = Config()  # Loads from env vars automatically
# Or override: config = Config(bearer_token="custom")
```

**Why Pydantic is good here**:
- URL validation for free
- Env var loading built-in
- Type coercion (strings to HttpUrl)
- Clear error messages
- You're already using Pydantic, so zero new dependencies

#### 2. Exceptions
```python
# utils.py
class SheetEnvError(Exception):
    """Base exception"""
    pass

class SessionError(SheetEnvError):
    """Session-related errors"""
    pass

class ExecutionError(SheetEnvError):
    """Code execution errors"""
    pass

class VerificationError(SheetEnvError):
    """Verification errors"""
    pass
```

**Why simple**:
- Just need to distinguish major categories
- Can still add context in message
- Don't need fancy __str__ overrides

#### 3. HTTP Client - Use tenacity for retries!
```python
# client.py
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import httpx

class BaseClient:
    """Shared HTTP logic - leverage httpx + tenacity"""
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=10.0),  # Read 60s, connect 10s
            headers={"Authorization": f"Bearer {token}"},
            limits=httpx.Limits(max_connections=10),  # Connection pooling
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
    )
    async def _request(self, method: str, path: str, **kwargs):
        response = await self.client.request(method, f"{self.base_url}{path}", **kwargs)
        response.raise_for_status()  # 4xx/5xx → httpx.HTTPStatusError
        return response

    async def close(self):
        await self.client.aclose()
```

**Why use these libraries**:
- `httpx`: Async, connection pooling, timeout control - you're already using it
- `tenacity`: Battle-tested retry logic, declarative - way better than rolling your own
- Let them handle edge cases, you focus on business logic

#### 4. Testing - Use pytest + respx!
Focus on:
- **Smoke tests**: Does it install? Do examples run?
- **Critical paths**: Session creation, code execution, verification
- **Mock the network**: Use `respx` - it's made for httpx

Skip:
- Property-based testing (hypothesis)
- Performance benchmarks
- Matrix testing across Python versions (just test 3.11)

```python
# tests/test_smoke.py
import pytest
import respx
from httpx import Response

async def test_can_create_env():
    """Most basic test - can we instantiate?"""
    env = SpreadsheetEnv(initial_file_path="test.xlsx")
    assert env.session_id

@pytest.mark.asyncio  # pytest-asyncio handles async tests
@respx.mock  # respx mocks httpx calls
async def test_benchmark_client():
    """Test one client with mocked HTTP"""
    respx.get("https://api/tasks/t1").mock(return_value=Response(200, json={
        "user_query": "Test task",
        "initial_file": "test.xlsx",
        "file_uploads": []
    }))

    client = BenchmarkClient(base_url="https://api", token="test")
    task = await client.get_task("t1")
    assert task.user_query == "Test task"
```

**Why use these libraries**:
- `pytest`: Industry standard, you probably already use it
- `pytest-asyncio`: Makes async tests trivial
- `respx`: Built specifically for mocking httpx - perfect fit

#### 5. Documentation
- **README.md**: Quick start, installation, basic examples
- **Docstrings**: On public methods only, keep brief
- **examples/**: 3-4 key examples that also serve as integration tests

Skip:
- API reference generation
- Separate user guide
- Migration guide (just add note in README)

---

## Pragmatic Implementation Plan

### Week 1: Core Refactor (5 days)

#### Day 1: Setup Package
- [ ] Create `sheet_env_sdk/` directory
- [ ] Write minimal `pyproject.toml`
- [ ] Split code into 5 files (don't perfect it, just split)
- [ ] Make sure imports work

#### Day 2: Fix Imports & Models
- [ ] Update all imports
- [ ] Extract Pydantic models to `models.py`
- [ ] Keep existing model definitions, just organize them
- [ ] Test that code still runs

#### Day 3: Basic Error Handling
- [ ] Add 4 exception classes
- [ ] Replace `raise Exception(...)` with specific exceptions
- [ ] Replace `return None` with exceptions
- [ ] Add simple retry decorator to HTTP calls

#### Day 4: Simple Testing
- [ ] Setup pytest
- [ ] Write 5-10 smoke tests
- [ ] Test critical paths (session create, code execute)
- [ ] Make sure examples still work

#### Day 5: Installation
- [ ] Test `pip install -e .` locally
- [ ] Update README with pip install from GitHub
- [ ] Fix any installation issues
- [ ] Tag as v0.1.0

### Week 2: Polish (5 days)

#### Day 6-7: Documentation
- [ ] Update README with new import paths
- [ ] Add migration section (old import path still works)
- [ ] Update docstrings on main methods
- [ ] Update examples to use new package

#### Day 8: Better Errors
- [ ] Improve error messages (include request IDs)
- [ ] Add context to exceptions where helpful
- [ ] Don't overdo it - just make them debuggable

#### Day 9: CI Setup
- [ ] Basic GitHub Actions (lint + test)
- [ ] Don't need matrix, just Python 3.11
- [ ] Don't need integration tests in CI (run manually)

#### Day 10: Buffer
- [ ] Fix bugs found during testing
- [ ] Get feedback from one user
- [ ] Make small adjustments

### Week 3: Rollout (5 days)

#### Day 11-12: User Testing
- [ ] Have 1-2 researchers try new SDK
- [ ] Fix blockers immediately
- [ ] Collect feedback

#### Day 13-14: Migration Support
- [ ] Help users switch to new import
- [ ] Fix any compatibility issues
- [ ] Update any broken examples

#### Day 15: Done
- [ ] Tag v0.2.0
- [ ] Announce in Slack
- [ ] Move on to next priority

**Total: 15 days, not 42**

---

## What to Actually Build

### pyproject.toml (Minimal but Leveraging Libraries)
```toml
[project]
name = "sheet-env-sdk"
version = "0.1.0"
description = "Python SDK for Sheet Environment"
requires-python = ">=3.9"
dependencies = [
    "httpx>=0.27.0",           # Async HTTP with connection pooling
    "pydantic>=2.0.0",         # Data validation
    "pydantic-settings>=2.0.0", # Config from env vars
    "aiofiles>=23.0.0",        # Async file I/O
    "tenacity>=8.0.0",         # Retry logic with backoff
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",           # Testing framework
    "pytest-asyncio>=0.21.0",  # Async test support
    "pytest-cov>=4.0.0",       # Coverage reporting
    "respx>=0.20.0",           # Mock httpx in tests
    "ruff>=0.1.0",             # Fast linting (replaces black+flake8+isort)
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.ruff]
line-length = 100
target-version = "py39"

[tool.pytest.ini_options]
asyncio_mode = "auto"  # pytest-asyncio: no need for @pytest.mark.asyncio
testpaths = ["tests"]
```

**Note**: All these libraries are mature, well-maintained, and solve common problems. Don't reinvent wheels!

### Key Files (Simplified)

#### `sheet_env_sdk/__init__.py`
```python
"""Sheet Environment SDK - Simple, pip-installable"""
from .env import SpreadsheetEnv
from .client import BenchmarkClient, VerificationClient, AgentClient, SheetSessionClient
from .models import TaskDefinition, ToolResult, Config

__version__ = "0.1.0"
__all__ = [
    "SpreadsheetEnv",
    "BenchmarkClient",
    "VerificationClient",
    "AgentClient",
    "SheetSessionClient",
    "TaskDefinition",
    "ToolResult",
    "Config",
]
```

#### `sheet_env_sdk/models.py`
Just extract existing TypedDict/Pydantic models, keep them as-is.

#### `sheet_env_sdk/client.py`
Keep existing client logic, just split into 4 classes. Add simple retry.

#### `sheet_env_sdk/env.py`
Keep existing SpreadsheetEnv, just clean up imports.

#### `sheet_env_sdk/utils.py`
Exception classes + any helper functions.

---

## Backward Compatibility (Easy)

### Keep Old File Working
```python
# sheet_env_client.py (keep this file)
"""
DEPRECATED: Use 'from sheet_env_sdk import SpreadsheetEnv' instead.
This file will be removed in v1.0.0.
"""
import warnings
warnings.warn(
    "Importing from sheet_env_client.py is deprecated. "
    "Use 'from sheet_env_sdk import SpreadsheetEnv' instead.",
    DeprecationWarning,
    stacklevel=2
)

# Just re-export everything
from sheet_env_sdk import *  # noqa
```

**Benefits**:
- Old code works immediately
- Users see warning, can migrate at leisure
- Zero breaking changes

---

## Testing Strategy (Realistic)

### Must Have (15 tests, 2 hours to write)
```python
# tests/test_smoke.py - Can we instantiate things?
def test_import_package()
def test_create_config()
def test_create_env()
def test_create_clients()

# tests/test_clients.py - Do clients work with mocked HTTP?
@respx.mock
async def test_benchmark_get_task()
@respx.mock
async def test_verification_verify()
@respx.mock
async def test_session_create()
@respx.mock
async def test_agent_execute()

# tests/test_env.py - Does environment orchestrate correctly?
async def test_env_lifecycle()
async def test_env_context_manager()
async def test_env_tool_call_tracking()

# tests/test_examples.py - Do examples run?
async def test_example_basic_runs()  # Just run example_basic.py
async def test_example_from_task_runs()
```

### Nice to Have (run manually)
```python
# tests/manual/test_integration.py
# Run against real services, not in CI
async def test_real_task_fetch()
async def test_real_session_create()
```

### Don't Build
- ❌ Property tests
- ❌ Performance benchmarks
- ❌ 100+ test cases
- ❌ Complex fixtures
- ❌ Parametrized tests for every edge case

---

## Documentation (Minimal)

### README.md Structure
```markdown
# Sheet Environment SDK

One-line description.

## Installation
pip install git+https://github.com/...

## Quick Start
[3-line code example]

## Usage
[Link to examples/]

## Migration from sheet_env_client.py
Old: `from sheet_env_client import SpreadsheetEnv`
New: `from sheet_env_sdk import SpreadsheetEnv`

## API Reference
[Brief list of main classes/methods with docstrings]

## Development
How to run tests, contribute
```

### Keep examples/ as Documentation
- `examples/basic.py` - Most common use case
- `examples/from_task.py` - Task-based workflow
- `examples/verification.py` - Verification workflow
- Each example is ~30 lines, well-commented

---

## Success Criteria (Realistic)

### Must Achieve
- [ ] Can `pip install` from GitHub
- [ ] Existing examples work with new imports
- [ ] Tests pass (even if only 15 tests)
- [ ] README is clear
- [ ] 1-2 users successfully migrated

### Nice to Have
- [ ] 50%+ code coverage (not 80%+)
- [ ] CI runs on PRs
- [ ] Better error messages than before

### Don't Worry About
- ❌ Perfect test coverage
- ❌ Beautiful documentation site
- ❌ Metrics/observability
- ❌ Performance benchmarks
- ❌ Supporting old Python versions

---

## What's Different from "Proper" SDK

| Aspect | Enterprise SDK | Pragmatic SDK |
|--------|---------------|---------------|
| Files | 15+ files | 5 files |
| Lines | Split 1184 → 10 files of 120 | Split 1184 → 5 files of 200-300 |
| Config | Custom validation system | `pydantic-settings` (15 lines) |
| Retries | Custom retry logic | `tenacity` decorator (2 lines) |
| HTTP | Custom connection pooling | `httpx.Limits` (built-in) |
| Testing | Custom mock framework | `respx` (built for httpx) |
| Exceptions | 10-level hierarchy | 4 exception types |
| Tests | 100+ tests, 80% coverage | 15 tests, critical paths |
| Docs | Sphinx, hosted site | README + examples |
| CI/CD | Multi-stage, matrix | Basic lint + test |
| Timeline | 6 weeks | 2-3 weeks |
| Maintenance | High complexity | Low complexity |

---

## Key Principles

1. **Good enough > Perfect**: Ship something working in 2 weeks, not something perfect in 6
2. **Delete later > Build now**: Don't build what you might need, build what you need now
3. **Examples > Docs**: Running code is better than paragraphs
4. **User feedback > Assumptions**: Ship, get feedback, iterate
5. **Maintainable > Impressive**: Code you can understand in 6 months is better than clever code

---

## Migration Risk Mitigation

### Low Risk Approach
1. **Keep old file working** - Zero breaking changes
2. **Add new package** - Opt-in migration
3. **Update examples gradually** - No rush
4. **Support both for 6 months** - Long deprecation period
5. **Remove old file in v1.0.0** - Clear breaking change

### If Something Breaks
- Old file still works
- Users can stay on old import
- You have time to fix
- Not blocking anyone

---

## When to Add Complexity

**Add these ONLY when you have real problems**:

- **Complex retry logic**: When you see specific failure patterns
- **Better logging**: When debugging gets hard
- **More tests**: When bugs escape to production
- **Performance optimization**: When it's actually slow
- **Metrics**: When you need to track usage
- **Better docs**: When users ask same questions repeatedly

**Don't add preemptively** - solve real problems, not imagined ones.

---

## Bottom Line

**Goal**: Make the SDK pip-installable and 20% better organized.
**Timeline**: 2-3 weeks, not 6 weeks.
**Scope**: 5 files, 15 tests, updated README.
**Philosophy**: Ship it, learn, iterate.
**Strategy**: Use battle-tested libraries, don't reinvent wheels.

This is a **refactor**, not a **rewrite**.

---

## Library Choices Summary

| Need | Library | Why | Lines of Code You Save |
|------|---------|-----|------------------------|
| Config from env vars | `pydantic-settings` | Automatic env loading, validation | ~100 lines |
| HTTP retries | `tenacity` | Exponential backoff, declarative | ~50 lines |
| Connection pooling | `httpx.Limits` | Built-in, battle-tested | ~80 lines |
| HTTP mocking in tests | `respx` | Made for httpx, clean API | ~40 lines per test |
| Async testing | `pytest-asyncio` | Handles event loops for you | ~30 lines |
| Data validation | `pydantic` | Runtime validation, clear errors | ~150 lines |

**Total lines saved**: ~450 lines of boilerplate you don't have to write or maintain!

**Key insight**: These libraries are:
- Already dependencies (or should be)
- Well-maintained by experts
- Better than what you'd write in 2-3 weeks
- Standard in the Python ecosystem

**Don't build what you can `pip install`.**
