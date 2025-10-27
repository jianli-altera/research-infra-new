# Execution Plan: Sheet Environment SDK Refactor

## Assessment Summary

After reviewing the codebase (`sheet_env_client.py`, README, design docs, examples), here's my critical assessment:

### Current State
- ✅ **Good**: Well-documented (README is excellent), functional code
- ✅ **Good**: Clear architecture with 4 service clients + main environment
- ✅ **Good**: Async/await properly implemented throughout
- ❌ **Issue**: 1,184 lines in single file - hard to test and maintain
- ❌ **Issue**: Not pip-installable - researchers must copy files
- ❌ **Issue**: No retry logic - network failures are unhandled
- ❌ **Issue**: No tests - risky to refactor without test coverage
- ❌ **Issue**: Inconsistent error handling (mix of exceptions, None returns)

### Design Documents Review
The design docs (`DESIGN.md`, `PRAGMATIC_REDESIGN.md`) show excellent pragmatic thinking:
- **Leverage existing libraries** (pydantic-settings, tenacity, respx)
- **Keep scope realistic** (2-3 weeks, not 6)
- **Maintain backward compatibility** (keep old file working)
- **Focus on critical paths** (15 tests, not 100+)

## Execution Plan

### Phase 1: Critical Code Review & Risk Analysis (Day 1)
**Goal**: Identify potential bugs, security issues, and refactoring risks

#### 1.1 Code Quality Review ✓
- [x] Review `sheet_env_client.py` architecture
  - **Finding**: BaseHTTPClient properly uses httpx async patterns
  - **Finding**: Polling logic in `_get_tool_result` is solid but lacks exponential backoff
  - **Finding**: Session wait logic is verbose (140 lines) but functional

- [x] Review error handling patterns
  - **Issue**: Inconsistent - some methods return `None` on error, others raise `Exception`
  - **Issue**: Generic `Exception` used instead of specific types
  - **Fix**: Need consistent exception hierarchy

- [x] Review async patterns
  - **Good**: Proper use of `async with`, context managers
  - **Good**: Clients properly implement `__aenter__` and `__aexit__`
  - **Issue**: No connection pooling limits configured

#### 1.2 Security Review ✓
- [x] Credential handling
  - **Good**: Bearer token passed via headers, not in URLs
  - **Minor**: Token has default value `ALLOWED_BEARER_TOKEN = "iloveshortcutai"` - should require explicit setting

- [x] Input validation
  - **Issue**: No validation on `session_id` - could inject path traversal
  - **Issue**: `file_path` parameter not validated before use
  - **Fix**: Add Pydantic validation for all inputs

- [x] Dependencies
  - **Good**: Core deps are solid (httpx, pydantic, aiofiles)
  - **Missing**: No pinned versions - add version constraints

#### 1.3 API Design Review ✓
- [x] SpreadsheetEnv interface
  - **Good**: Clean high-level API (`setup()`, `execute_code()`, `teardown()`)
  - **Good**: Context manager support
  - **Issue**: `tool_call_sequence` is public list - should be private with accessor

- [x] Individual client interfaces
  - **Good**: Each client has focused responsibilities
  - **Issue**: Methods return different types on error (None vs Exception)
  - **Fix**: Standardize return types and error handling

- [x] Data models
  - **Good**: TypedDict and Pydantic models are clear
  - **Issue**: Mix of TypedDict and Pydantic - should be consistent
  - **Fix**: Convert all to Pydantic for validation

### Phase 2: Package Structure & Setup (Days 2-3)
**Goal**: Create pip-installable package with proper structure

#### 2.1 Create Package Structure
```
rl_env/envs/sheet_env/
├── pyproject.toml               # NEW - Package config
├── README.md                    # EXISTS - Update with new imports
├── sheet_env_client.py          # EXISTS - Deprecate, re-export from SDK
├── sheet_env_sdk/               # NEW - Main package
│   ├── __init__.py              # Public API exports
│   ├── config.py                # pydantic-settings configuration
│   ├── exceptions.py            # Exception hierarchy
│   ├── models.py                # Pydantic models (TaskDefinition, etc.)
│   ├── clients/                 # NEW - Client modules
│   │   ├── __init__.py
│   │   ├── base.py              # BaseHTTPClient with retry
│   │   ├── benchmark.py         # BenchmarkClient
│   │   ├── verification.py      # VerificationClient
│   │   ├── agent.py             # AgentClient
│   │   └── session.py           # SheetSessionClient
│   └── env.py                   # SpreadsheetEnv
├── tests/                       # NEW - Test suite
│   ├── __init__.py
│   ├── conftest.py              # Pytest fixtures
│   ├── unit/
│   │   ├── test_config.py
│   │   ├── test_models.py
│   │   ├── test_clients.py
│   │   └── test_env.py
│   └── integration/
│       └── test_examples.py
└── examples/                    # EXISTS - Update imports
    ├── example_basic.py
    ├── example_from_task.py
    └── example_verification.py
```

#### 2.2 Write pyproject.toml
```toml
[project]
name = "sheet-env-sdk"
version = "0.1.0"
description = "Python SDK for Spreadsheet Environment Services"
requires-python = ">=3.9"
dependencies = [
    "httpx>=0.27.0,<1.0.0",
    "pydantic>=2.0.0,<3.0.0",
    "pydantic-settings>=2.0.0,<3.0.0",
    "aiofiles>=23.0.0,<24.0.0",
    "tenacity>=8.0.0,<9.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "pytest-cov>=4.0.0",
    "respx>=0.20.0",
    "ruff>=0.1.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

**Rationale**:
- Pin major versions to prevent breaking changes
- Use hatchling (modern, fast, recommended by PyPA)
- Include dev dependencies for testing

### Phase 3: Code Refactoring (Days 4-7)
**Goal**: Split monolithic file into maintainable modules with proper error handling

#### 3.1 Extract Configuration (config.py)
```python
from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

class Config(BaseSettings):
    """SDK configuration with environment variable support."""

    session_url: HttpUrl = Field(
        default="https://fairies-dev--spreadsheet-session-api-session-api.modal.run",
        description="Session service base URL"
    )
    agent_url: HttpUrl = Field(
        default="https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents",
        description="Agent service base URL"
    )
    benchmark_url: HttpUrl = Field(
        default="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
        description="Benchmark service base URL"
    )
    verification_url: HttpUrl = Field(
        default="https://shortcut-longdev--verification-api-verification-api.modal.run",
        description="Verification service base URL"
    )
    bearer_token: str = Field(
        ...,  # Required, no default
        description="Authentication bearer token"
    )
    default_timeout: float = Field(default=60.0, ge=1.0, description="Default request timeout")

    model_config = SettingsConfigDict(
        env_prefix="SHEET_ENV_",
        env_file=".env",
        case_sensitive=False
    )
```

**Improvements**:
- Automatic env var loading (`SHEET_ENV_SESSION_URL`, etc.)
- URL validation via Pydantic
- No default token - force explicit configuration
- Type-safe configuration

#### 3.2 Define Exception Hierarchy (exceptions.py)
```python
class SheetEnvError(Exception):
    """Base exception for all SDK errors."""
    pass

class ConfigError(SheetEnvError):
    """Configuration or validation errors."""
    pass

class SessionError(SheetEnvError):
    """Session creation, management, or state errors."""
    pass

class ExecutionError(SheetEnvError):
    """Code execution or tool call errors."""
    pass

class VerificationError(SheetEnvError):
    """Output verification errors."""
    pass

class NetworkError(SheetEnvError):
    """Network connectivity or timeout errors."""
    pass
```

**Improvements**:
- Clear error categories for better handling
- Allows targeted except clauses
- Easier debugging with specific exceptions

#### 3.3 Extract and Validate Models (models.py)
```python
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

class TaskDefinition(BaseModel):
    """Task definition from benchmark service."""
    user_query: str = Field(..., min_length=1)
    initial_file: str = Field(..., min_length=1)
    file_uploads: List[str] = Field(default_factory=list)

class ToolCallContent(BaseModel):
    """Content returned from tool execution."""
    status: str = Field(..., pattern="^(SUCCESS|ERROR)$")
    detail: str = Field(default="")
    logs: List[str] = Field(default_factory=list)
    details: Optional[str] = None

class ClientToolResult(BaseModel):
    """Result container for tool execution."""
    content: ToolCallContent
    artifact: Optional[Dict[str, Any]] = None

class VerificationResponse(BaseModel):
    """Response from verification service."""
    score: float = Field(..., ge=0.0, le=1.0)
    verification_type: str
    success: bool
    error: Optional[str] = None
```

**Improvements**:
- Convert TypedDict to Pydantic models for validation
- Runtime validation of status codes, score ranges
- Better type hints and IDE support

#### 3.4 Refactor HTTP Client with Retry (clients/base.py)
```python
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)
import httpx

class BaseHTTPClient:
    """Base HTTP client with connection pooling and retry logic."""

    def __init__(
        self,
        base_url: str,
        bearer_token: str,
        timeout: float = 60.0,
        max_connections: int = 10,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"Authorization": f"Bearer {bearer_token}"}

        # Configure connection pooling
        limits = httpx.Limits(
            max_keepalive_connections=max_connections,
            max_connections=max_connections,
        )

        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=10.0),
            headers=self.headers,
            limits=limits,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((
            httpx.TimeoutException,
            httpx.ConnectError,
        )),
    )
    async def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> httpx.Response:
        """Make HTTP request with automatic retry."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        try:
            response = await self.client.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as e:
            # Wrap HTTP errors with context
            raise NetworkError(
                f"{method} {endpoint} failed: {e.response.status_code}"
            ) from e
        except httpx.TimeoutException as e:
            raise NetworkError(f"{method} {endpoint} timed out") from e

    async def _get(self, endpoint: str, **kwargs) -> httpx.Response:
        return await self._request("GET", endpoint, **kwargs)

    async def _post(self, endpoint: str, **kwargs) -> httpx.Response:
        return await self._request("POST", endpoint, **kwargs)

    async def _delete(self, endpoint: str, **kwargs) -> httpx.Response:
        return await self._request("DELETE", endpoint, **kwargs)

    async def close(self):
        await self.client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
```

**Improvements**:
- **Automatic retry** with exponential backoff (2s, 4s, 8s)
- **Connection pooling** for better performance
- **Timeout configuration** (60s read, 10s connect)
- **Better error messages** with context
- **Retries only on transient errors** (timeouts, connection errors)

#### 3.5 Split Client Implementations
- `clients/benchmark.py` - Extract BenchmarkClient (~80 lines)
- `clients/verification.py` - Extract VerificationClient (~120 lines)
- `clients/agent.py` - Extract AgentClient (~150 lines)
- `clients/session.py` - Extract SheetSessionClient (~120 lines)

**Key improvements for each**:
1. Consistent exception handling (raise specific exceptions, no None returns)
2. Input validation using Pydantic models
3. Better docstrings with examples
4. Leverage base client's retry logic

#### 3.6 Refactor SpreadsheetEnv (env.py)
**Improvements**:
- Use Config class for configuration
- Make `tool_call_sequence` private (`_tool_call_sequence`)
- Add property for read-only access: `@property def tool_calls(self) -> List[str]`
- Simplify session waiting logic using tenacity
- Better error propagation

### Phase 4: Testing (Days 8-10)
**Goal**: Write focused tests covering critical paths

#### 4.1 Unit Tests with Mocking (tests/unit/)

**test_config.py** (~50 lines)
```python
import pytest
from sheet_env_sdk.config import Config
from pydantic import ValidationError

def test_config_requires_token():
    """Config must require bearer_token."""
    with pytest.raises(ValidationError, match="bearer_token"):
        Config()

def test_config_validates_urls():
    """Config should validate URL formats."""
    with pytest.raises(ValidationError):
        Config(
            bearer_token="test",
            session_url="not-a-url"
        )

def test_config_from_env(monkeypatch):
    """Config should load from environment variables."""
    monkeypatch.setenv("SHEET_ENV_BEARER_TOKEN", "test-token")
    config = Config()
    assert config.bearer_token == "test-token"
```

**test_models.py** (~80 lines)
```python
import pytest
from sheet_env_sdk.models import (
    TaskDefinition,
    ToolCallContent,
    VerificationResponse
)
from pydantic import ValidationError

def test_task_definition_validation():
    """TaskDefinition should validate required fields."""
    with pytest.raises(ValidationError):
        TaskDefinition(user_query="", initial_file="file.xlsx")

def test_tool_call_content_validates_status():
    """ToolCallContent should only accept SUCCESS or ERROR."""
    with pytest.raises(ValidationError):
        ToolCallContent(status="INVALID", detail="test")

def test_verification_response_score_range():
    """VerificationResponse score must be 0.0-1.0."""
    with pytest.raises(ValidationError):
        VerificationResponse(
            score=1.5,
            verification_type="test",
            success=True
        )
```

**test_clients.py** (~200 lines)
```python
import pytest
import respx
from httpx import Response
from sheet_env_sdk.clients import BenchmarkClient, AgentClient
from sheet_env_sdk.exceptions import NetworkError

@pytest.mark.asyncio
@respx.mock
async def test_benchmark_get_task_success():
    """BenchmarkClient should fetch task definition."""
    respx.get("https://api/tests/task-1").mock(
        return_value=Response(200, json={
            "user_query": "Test query",
            "initial_file": "test.xlsx",
            "file_uploads": []
        })
    )

    client = BenchmarkClient(
        base_url="https://api",
        bearer_token="test"
    )
    task = await client.get_task_definition("task-1")

    assert task.user_query == "Test query"
    assert task.initial_file == "test.xlsx"

@pytest.mark.asyncio
@respx.mock
async def test_client_retries_on_timeout():
    """Client should retry on timeout errors."""
    route = respx.get("https://api/tests/task-1")

    # First two attempts timeout, third succeeds
    route.mock(side_effect=[
        httpx.TimeoutException("Timeout"),
        httpx.TimeoutException("Timeout"),
        Response(200, json={"user_query": "Test", "initial_file": "test.xlsx"})
    ])

    client = BenchmarkClient(base_url="https://api", bearer_token="test")
    task = await client.get_task_definition("task-1")

    assert task.user_query == "Test"
    assert route.call_count == 3  # Verify retry happened

@pytest.mark.asyncio
@respx.mock
async def test_client_raises_on_404():
    """Client should raise NetworkError on 404."""
    respx.get("https://api/tests/missing").mock(
        return_value=Response(404, json={"error": "Not found"})
    )

    client = BenchmarkClient(base_url="https://api", bearer_token="test")

    with pytest.raises(NetworkError, match="404"):
        await client.get_task_definition("missing")
```

**test_env.py** (~150 lines)
```python
import pytest
from sheet_env_sdk import SpreadsheetEnv
from sheet_env_sdk.config import Config

@pytest.mark.asyncio
async def test_env_context_manager():
    """SpreadsheetEnv should work as async context manager."""
    config = Config(bearer_token="test")

    async with SpreadsheetEnv(config=config) as env:
        assert env.session_id
        assert env.tool_calls == []

    # Clients should be closed after exiting context

@pytest.mark.asyncio
async def test_env_tracks_tool_calls():
    """SpreadsheetEnv should track tool call sequence."""
    config = Config(bearer_token="test")
    env = SpreadsheetEnv(config=config)

    # Simulate tool calls
    env._tool_call_sequence.append("call_1")
    env._tool_call_sequence.append("call_2")

    assert len(env.tool_calls) == 2
    assert env.tool_calls == ["call_1", "call_2"]
```

#### 4.2 Integration Tests (tests/integration/)

**test_examples.py** (~100 lines)
```python
import pytest
import subprocess
import sys
from pathlib import Path

EXAMPLES_DIR = Path(__file__).parent.parent.parent / "examples"

@pytest.mark.integration
def test_example_basic_syntax():
    """Example scripts should have valid syntax."""
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", EXAMPLES_DIR / "example_basic.py"],
        capture_output=True
    )
    assert result.returncode == 0

@pytest.mark.integration
@pytest.mark.slow
async def test_from_task_integration():
    """Integration test with real services (manual run only)."""
    # This test would actually call services
    # Mark as slow and run manually, not in CI
    pass
```

#### 4.3 Test Configuration (conftest.py)
```python
import pytest
from sheet_env_sdk.config import Config

@pytest.fixture
def test_config():
    """Test configuration with safe defaults."""
    return Config(
        bearer_token="test-token",
        session_url="https://test-session.example.com",
        agent_url="https://test-agent.example.com",
        benchmark_url="https://test-benchmark.example.com",
        verification_url="https://test-verification.example.com",
    )

@pytest.fixture
def mock_task_response():
    """Mock task definition response."""
    return {
        "user_query": "Test task",
        "initial_file": "test.xlsx",
        "file_uploads": []
    }
```

**Test Coverage Goal**: 60-70% (focus on critical paths, not 100%)

### Phase 5: Documentation & Migration (Days 11-12)
**Goal**: Update docs and ensure smooth migration path

#### 5.1 Update README.md
**New sections**:
1. **Installation** (pip install from GitHub)
2. **Migration Guide** (old import → new import)
3. **Configuration** (environment variables)
4. **Error Handling** (exception types and handling)

#### 5.2 Update Examples
- Update all imports: `from sheet_env_sdk import SpreadsheetEnv`
- Add error handling examples
- Add configuration examples

#### 5.3 Backward Compatibility
**Update sheet_env_client.py**:
```python
"""
DEPRECATED: This module will be removed in v1.0.0

Use the new package instead:
    from sheet_env_sdk import SpreadsheetEnv

Old import path (sheet_env_client) will work but will show deprecation warning.
"""
import warnings

warnings.warn(
    "Importing from sheet_env_client is deprecated. "
    "Use 'from sheet_env_sdk import SpreadsheetEnv' instead. "
    "This compatibility layer will be removed in v1.0.0.",
    DeprecationWarning,
    stacklevel=2
)

# Re-export everything from new package
from sheet_env_sdk import *  # noqa: F401, F403
```

### Phase 6: Quality Assurance (Days 13-14)
**Goal**: Ensure reliability and code quality

#### 6.1 Code Quality Checks
- [ ] Run ruff linter and fix issues
- [ ] Run mypy type checker (strict mode)
- [ ] Check test coverage (target: 60-70%)
- [ ] Review all docstrings

#### 6.2 Manual Testing
- [ ] Test installation: `pip install -e .`
- [ ] Run all examples with new imports
- [ ] Test with old imports (verify deprecation warning)
- [ ] Test error scenarios (network errors, invalid tokens)

#### 6.3 Performance Check
- [ ] Verify connection pooling works
- [ ] Verify retry logic doesn't cause excessive delays
- [ ] Check memory usage with long-running sessions

### Phase 7: Deployment & Rollout (Day 15)
**Goal**: Release and support users

#### 7.1 Pre-Release Checklist
- [ ] All tests passing
- [ ] Documentation complete
- [ ] Examples working
- [ ] Version tagged as v0.1.0
- [ ] CHANGELOG.md created

#### 7.2 Release
- [ ] Create GitHub release
- [ ] Update installation instructions
- [ ] Announce in team Slack/communication channel

#### 7.3 User Support
- [ ] Monitor for issues
- [ ] Help 1-2 users migrate
- [ ] Collect feedback
- [ ] Plan v0.2.0 improvements

## Risk Mitigation

### High Risks
1. **Breaking existing code**
   - Mitigation: Keep old import working with deprecation
   - Mitigation: Extensive testing with existing examples

2. **Performance regression**
   - Mitigation: Test connection pooling and retry logic
   - Mitigation: Benchmark key operations before/after

3. **Network retry logic causing delays**
   - Mitigation: Configure reasonable retry attempts (3) and timeouts
   - Mitigation: Only retry on transient errors

### Medium Risks
1. **Incomplete test coverage**
   - Mitigation: Focus on critical paths (session, execution, verification)
   - Mitigation: Manual integration testing

2. **Configuration complexity**
   - Mitigation: Good defaults, clear error messages
   - Mitigation: Examples showing configuration

### Low Risks
1. **Installation issues**
   - Mitigation: Test on clean environment
   - Mitigation: Pin dependency versions

## Success Metrics

### Must Achieve
- [ ] Pip-installable from GitHub
- [ ] All existing examples work with new imports
- [ ] 15+ tests passing
- [ ] No breaking changes (old import works)
- [ ] 1-2 users successfully migrated

### Nice to Have
- [ ] 60%+ test coverage
- [ ] CI/CD running on PRs
- [ ] Better error messages than before
- [ ] Performance equal or better

### Don't Worry About
- ❌ 100% test coverage
- ❌ Documentation website
- ❌ Supporting Python < 3.9
- ❌ Performance optimization

## Timeline Summary

| Phase | Days | Goal |
|-------|------|------|
| 1. Code Review | 1 | Identify risks and issues |
| 2. Package Setup | 2 | Create structure and pyproject.toml |
| 3. Refactoring | 4 | Split code, add retry, improve errors |
| 4. Testing | 3 | Write unit and integration tests |
| 5. Documentation | 2 | Update docs and examples |
| 6. QA | 2 | Quality checks and manual testing |
| 7. Release | 1 | Deploy and support users |
| **Total** | **15 days** | **Pragmatic, production-ready SDK** |

## Key Principles

1. **Pragmatic over perfect** - Ship working code in 2-3 weeks
2. **Leverage libraries** - Don't reinvent (tenacity, pydantic-settings, respx)
3. **Backward compatible** - Zero breaking changes
4. **Test critical paths** - 15 quality tests > 100 mediocre tests
5. **Clear errors** - Better exceptions and messages
6. **Maintainable** - Code you can understand in 6 months

## Next Steps

Once plan is approved:
1. **Day 1**: Start with Phase 1 (Code Review completion) and Phase 2 (Package Setup)
2. **Daily standups**: Report progress and blockers
3. **Weekly demos**: Show working examples
4. **Continuous feedback**: Adjust plan based on findings

## Questions to Address Before Starting

1. **Token security**: Should we remove the default bearer token value?
2. **Breaking changes**: Any APIs we want to change while refactoring?
3. **Python version**: Confirm minimum version (3.9+)?
4. **CI/CD**: What CI system to use (GitHub Actions)?
5. **Users**: Who are the 1-2 users for migration testing?
