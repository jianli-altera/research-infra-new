# RL_ENV Test Strategy

> **Version**: 1.0
> **Last Updated**: 2025-10-20
> **Owner**: Test Engineering / Infrastructure Team
> **Status**: 🔴 In Development (Current Coverage: ~4%)

---

## Executive Summary

This document defines the comprehensive testing strategy for the rl_env reinforcement learning infrastructure, designed to support a **30-person AI startup building an Excel AI agent**. The environment must be **extremely usable, consistently reliable, and never break** to enable rapid iteration on AI models, benchmarks, and reinforcement learning experiments.

### Current State

- **Test Coverage**: ~3.7% (1 test file, 72 lines)
- **Production Readiness**: ❌ NOT READY (9 critical issues identified)
- **Target Coverage**: 60%+ within 3 weeks
- **Target Reliability**: >99.5% uptime, <1% error rate

### Strategic Goals

1. **Prevent Regressions**: Ensure code changes don't break existing functionality
2. **Enable Fast Iteration**: Allow engineers to ship features confidently
3. **Catch Issues Early**: Detect bugs before they reach production
4. **Document Behavior**: Tests serve as living documentation
5. **Support Refactoring**: Enable safe code improvements without fear

---

## Table of Contents

1. [Testing Philosophy](#testing-philosophy)
2. [Test Pyramid](#test-pyramid)
3. [Test Categories](#test-categories)
4. [Coverage Targets](#coverage-targets)
5. [Test Infrastructure](#test-infrastructure)
6. [Critical Test Scenarios](#critical-test-scenarios)
7. [Implementation Roadmap](#implementation-roadmap)
8. [Running Tests](#running-tests)
9. [Success Metrics](#success-metrics)

---

## Testing Philosophy

### Core Principles

1. **Test Behavior, Not Implementation**
   - Focus on what the system does, not how it does it
   - Enable refactoring without breaking tests
   - Test public APIs, not internal details

2. **Fast Feedback Loops**
   - Unit tests run in <30 seconds
   - Integration tests run in <5 minutes
   - E2E tests run in <15 minutes
   - Developers get feedback quickly

3. **Reliable Tests**
   - Tests must be deterministic (no flaky tests)
   - Use proper mocking/stubbing for external dependencies
   - Isolate tests from each other (no shared state)

4. **Realistic Testing**
   - Test real failure scenarios (network timeouts, service outages)
   - Use production-like data and configurations
   - Validate error handling paths

5. **Living Documentation**
   - Test names describe expected behavior
   - Tests serve as usage examples
   - Keep tests clean and readable

---

## Test Pyramid

We follow the standard test pyramid with emphasis on reliability and integration testing:

```
           /\
          /  \
         / E2E \       10% - End-to-End Tests
        /--------\     - Full system workflows
       /          \    - Real Modal services
      / Integration\   30% - Integration Tests
     /--------------\  - Service interactions
    /                \ - Database/API calls
   /   Unit Tests     \ 60% - Unit Tests
  /____________________\ - Pure logic
                          - Fast, isolated
```

### Distribution Targets

| Test Type | Coverage Target | Count Target | Avg Duration |
|-----------|----------------|--------------|--------------|
| Unit | 60% | 200+ tests | <100ms each |
| Integration | 30% | 50+ tests | <5s each |
| E2E | 10% | 15+ tests | <60s each |
| Performance | N/A | 10+ tests | Varies |

---

## Test Categories

### 1. Unit Tests (`tests/unit/`)

**Purpose**: Test individual functions/methods in isolation

**Coverage**:
- HTTP client methods (BaseHTTPClient, AgentClient, etc.)
- Configuration parsing and validation
- Data model serialization/deserialization
- Helper functions and utilities
- Error handling logic

**Characteristics**:
- No external dependencies
- Use mocks/stubs for I/O
- Run in <100ms each
- Deterministic

---

### 2. Integration Tests (`tests/integration/`)

**Purpose**: Test interactions between components

**Coverage**:
- Sheet environment + real Modal services
- Orchestrator environment + Modal sandboxes
- Benchmark service integration
- Verification service integration
- Database operations

**Characteristics**:
- Test real service interactions
- May use test/staging environments
- Run in <5s each
- May require cleanup

---

### 3. End-to-End Tests (`tests/e2e/`)

**Purpose**: Test complete user workflows

**Coverage**:
- Task-based evaluation workflow
- Multi-step solution with checkpoints
- LangGraph agent integration
- Batch task evaluation
- Error recovery scenarios

**Characteristics**:
- Full system integration
- Production-like data
- Run in <60s each
- Comprehensive assertions

---

### 4. Performance Tests (`tests/performance/`)

**Purpose**: Validate performance characteristics

**Coverage**:
- Session setup latency (P95 <60s)
- Code execution throughput
- Concurrent session handling
- Memory usage profiling
- Connection pool efficiency

**Characteristics**:
- Benchmark-style tests
- Track metrics over time
- Detect regressions
- Load testing scenarios

---

### 5. Chaos Tests (`tests/chaos/`)

**Purpose**: Test system resilience under failure conditions

**Coverage**:
- Network timeouts and retries
- Service dependency failures
- Resource exhaustion
- Concurrent operation conflicts
- Graceful degradation

**Characteristics**:
- Inject failures deliberately
- Validate recovery mechanisms
- Test circuit breakers
- Verify error messages

---

## Coverage Targets

### Overall Target: 60%+

Breaking down by module:

| Module | Current | Target | Priority |
|--------|---------|--------|----------|
| `sheet_env/sheet_env_client.py` | 0% | 70% | 🔴 CRITICAL |
| `orchestrator_env/incremental_leader_agent_modal.py` | 0% | 65% | 🔴 CRITICAL |
| `orchestrator_env/kernel_manager.py` | 0% | 65% | 🔴 CRITICAL |
| `orchestrator_env/helpers.py` | 0% | 80% | 🟡 HIGH |
| `agent_tool_patch/execute_code.py` | 0% | 90% | 🟡 HIGH |
| `spreadsheet_env/spreadsheet_env.py` | 5% | 50% | 🟢 MEDIUM (legacy) |

### Critical Paths (Must have 90%+ coverage)

1. **Session Setup Flow**
   - `SpreadsheetEnv.setup()`
   - `SheetSessionClient.create_session()`
   - `SheetSessionClient.wait_for_session()`

2. **Code Execution Flow**
   - `SpreadsheetEnv.execute_code()`
   - `AgentClient.execute_code()`
   - Checkpoint tracking

3. **Verification Flow**
   - `SpreadsheetEnv.verify_with_bytes()`
   - `VerificationClient.verify_with_bytes()`
   - Score validation

4. **Error Handling**
   - HTTP retry logic
   - Timeout handling
   - Exception propagation

---

## Test Infrastructure

### Testing Framework: pytest + pytest-asyncio

```bash
pip install pytest pytest-asyncio pytest-cov pytest-timeout pytest-mock httpx-mock
```

### Directory Structure

```
rl_env/tests/
├── __init__.py
├── conftest.py                    # Shared fixtures
├── TEST_STRATEGY.md               # This document
├── README.md                      # Quick start for running tests
│
├── unit/                          # Unit tests (60% of tests)
│   ├── __init__.py
│   ├── test_sheet_env_client.py
│   ├── test_agent_client.py
│   ├── test_session_client.py
│   ├── test_benchmark_client.py
│   ├── test_verification_client.py
│   ├── test_kernel_manager.py
│   ├── test_orchestrator_helpers.py
│   ├── test_agent_tool_patch.py
│   └── test_config.py
│
├── integration/                   # Integration tests (30% of tests)
│   ├── __init__.py
│   ├── test_sheet_env_integration.py
│   ├── test_orchestrator_integration.py
│   ├── test_benchmark_service.py
│   ├── test_verification_service.py
│   └── test_modal_services.py
│
├── e2e/                          # End-to-end tests (10% of tests)
│   ├── __init__.py
│   ├── test_task_evaluation.py
│   ├── test_multi_step_workflow.py
│   ├── test_checkpoint_recovery.py
│   ├── test_langgraph_integration.py
│   └── test_batch_evaluation.py
│
├── performance/                   # Performance benchmarks
│   ├── __init__.py
│   ├── test_session_setup_latency.py
│   ├── test_execution_throughput.py
│   ├── test_concurrent_sessions.py
│   └── test_memory_profiling.py
│
├── chaos/                        # Chaos/failure tests
│   ├── __init__.py
│   ├── test_network_failures.py
│   ├── test_service_outages.py
│   ├── test_resource_exhaustion.py
│   └── test_concurrent_conflicts.py
│
└── fixtures/                     # Test data and fixtures
    ├── __init__.py
    ├── mock_responses.py
    ├── sample_tasks.py
    ├── sample_code.py
    └── test_files/
        ├── test_input.xlsx
        └── test_golden.xlsx
```

---

## Critical Test Scenarios

Based on the documentation review, here are the **CRITICAL** test scenarios that MUST be covered:

### 1. Security Testing (HIGHEST PRIORITY)

**Scenario**: Validate no hardcoded credentials exist
```python
def test_no_hardcoded_modal_credentials():
    """Verify Modal credentials are not hardcoded"""
    # Should raise error if env vars not set
    with pytest.raises(ValueError):
        config.MODAL_TOKEN_ID
```

**Scenario**: Validate bearer token security
```python
def test_bearer_token_not_default():
    """Verify default bearer token is rejected"""
    assert ALLOWED_BEARER_TOKEN != "iloveshortcutai"
```

### 2. Error Handling Testing

**Scenario**: No bare exception handlers
```python
def test_no_bare_exception_handlers():
    """Scan codebase for bare 'except:' statements"""
    # Use AST to verify all exception handlers specify type
```

**Scenario**: Exceptions are logged
```python
@pytest.mark.asyncio
async def test_exceptions_logged(caplog):
    """Verify exceptions are properly logged with context"""
```

### 3. HTTP Retry Logic Testing

**Scenario**: Transient failures are retried
```python
@pytest.mark.asyncio
async def test_http_request_retries_on_timeout():
    """Verify HTTP requests retry on timeout with exponential backoff"""
```

**Scenario**: Permanent failures eventually raise
```python
@pytest.mark.asyncio
async def test_http_request_fails_after_max_retries():
    """Verify requests fail after maximum retries"""
```

### 4. Connection Pooling Testing

**Scenario**: HTTP clients use connection pooling
```python
def test_http_client_uses_connection_pool():
    """Verify HTTP clients reuse connections"""
```

**Scenario**: Connection pool handles concurrent requests
```python
@pytest.mark.asyncio
async def test_connection_pool_concurrent_requests():
    """Verify connection pool handles 50+ concurrent requests"""
```

### 5. Session Lifecycle Testing

**Scenario**: Setup completes within SLA
```python
@pytest.mark.asyncio
async def test_session_setup_within_60_seconds():
    """Verify P95 session setup < 60s"""
```

**Scenario**: Session polls with exponential backoff
```python
@pytest.mark.asyncio
async def test_session_polling_exponential_backoff():
    """Verify polling intervals increase exponentially"""
```

### 6. Checkpoint System Testing

**Scenario**: Checkpoints are tracked correctly
```python
@pytest.mark.asyncio
async def test_checkpoint_tracking():
    """Verify tool_call_sequence tracks all executions"""
```

**Scenario**: Checkpoint restore works
```python
@pytest.mark.asyncio
async def test_checkpoint_restore():
    """Verify restoring to earlier checkpoint"""
```

### 7. Verification Testing

**Scenario**: Verification scores are validated
```python
@pytest.mark.asyncio
async def test_verification_score_range():
    """Verify scores are between 0.0 and 10.0"""
```

**Scenario**: Verification handles file bytes correctly
```python
@pytest.mark.asyncio
async def test_verification_with_valid_excel_file():
    """Verify verification accepts valid Excel files"""
```

### 8. Orchestrator Testing

**Scenario**: Sandbox initialization succeeds
```python
@pytest.mark.asyncio
async def test_sandbox_init_creates_kernel():
    """Verify sandbox init creates Jupyter kernel"""
```

**Scenario**: Cell execution captures output
```python
@pytest.mark.asyncio
async def test_cell_execution_captures_stdout():
    """Verify stdout/stderr captured correctly"""
```

### 9. Configuration Testing

**Scenario**: Environment variables are validated
```python
def test_config_validates_required_env_vars():
    """Verify required env vars raise errors if missing"""
```

**Scenario**: URLs are environment-aware
```python
def test_urls_respect_environment():
    """Verify staging/prod URLs based on environment"""
```

### 10. Logging Testing

**Scenario**: No print statements in production code
```python
def test_no_print_statements_in_production_code():
    """Verify all print() replaced with logger calls"""
```

**Scenario**: Structured logging is used
```python
def test_logging_is_structured_json():
    """Verify logs output structured JSON"""
```

---

## Implementation Roadmap

### Phase 1: Foundation (Week 1 - Days 1-7)

**Goal**: Establish test infrastructure and critical path coverage

#### Day 1-2: Infrastructure Setup
- [ ] Create test directory structure
- [ ] Set up pytest framework with plugins
- [ ] Create `conftest.py` with shared fixtures
- [ ] Set up GitHub Actions CI pipeline
- [ ] Configure coverage reporting (Codecov)

#### Day 3-4: Critical Path Unit Tests (50 tests)
- [ ] `test_session_client.py` - 15 tests
  - create_session success/failure
  - get_session polling
  - delete_session cleanup
  - timeout handling
  - exponential backoff
- [ ] `test_agent_client.py` - 20 tests
  - execute_code success/failure
  - checkpoint operations
  - timeout/retry logic
  - error response handling
- [ ] `test_config.py` - 15 tests
  - Security: no hardcoded credentials
  - Bearer token validation
  - Environment variable validation
  - URL configuration

#### Day 5-6: Integration Tests (10 tests)
- [ ] `test_sheet_env_integration.py` - 10 tests
  - Full setup → execute → teardown
  - Multi-step execution
  - Checkpoint tracking
  - Error recovery

#### Day 7: CI/CD and Review
- [ ] GitHub Actions workflow running
- [ ] Pre-commit hooks configured
- [ ] Code review and documentation
- [ ] **Target: 30% coverage, 60 tests passing**

---

### Phase 2: Expansion (Week 2 - Days 8-14)

**Goal**: Increase coverage and add comprehensive testing

#### Day 8-9: Additional Unit Tests (75 tests)
- [ ] `test_benchmark_client.py` - 15 tests
- [ ] `test_verification_client.py` - 15 tests
- [ ] `test_kernel_manager.py` - 25 tests
- [ ] `test_orchestrator_helpers.py` - 20 tests

#### Day 10-11: Integration Tests (20 tests)
- [ ] `test_orchestrator_integration.py` - 10 tests
- [ ] `test_service_dependencies.py` - 10 tests

#### Day 12-13: E2E Tests (7 tests)
- [ ] `test_task_evaluation.py` - 3 tests
- [ ] `test_multi_step_workflow.py` - 2 tests
- [ ] `test_checkpoint_recovery.py` - 2 tests

#### Day 14: Performance Testing
- [ ] `test_session_setup_latency.py` - 3 tests
- [ ] `test_execution_throughput.py` - 2 tests
- [ ] **Target: 50% coverage, 162 tests passing**

---

### Phase 3: Production Ready (Week 3 - Days 15-21)

**Goal**: Reach 60%+ coverage, chaos testing, production hardening

#### Day 15-16: Remaining Unit Tests (70 tests)
- [ ] `test_agent_tool_patch.py` - 15 tests
- [ ] Error handling edge cases - 30 tests
- [ ] Data model validation - 25 tests

#### Day 17-18: Chaos Testing (25 tests)
- [ ] `test_network_failures.py` - 10 tests
  - Timeout retries
  - Connection errors
  - HTTP 5xx errors
- [ ] `test_service_outages.py` - 10 tests
  - Benchmark service down
  - Verification service down
  - Modal infrastructure failures
- [ ] `test_resource_exhaustion.py` - 5 tests
  - Connection pool limits
  - Memory exhaustion
  - Concurrent sandbox limits

#### Day 19-20: Final E2E & Performance
- [ ] `test_langgraph_integration.py` - 3 tests
- [ ] `test_batch_evaluation.py` - 3 tests
- [ ] `test_concurrent_sessions.py` - 2 tests
- [ ] `test_memory_profiling.py` - 2 tests

#### Day 21: Production Hardening
- [ ] Fix all flaky tests
- [ ] Optimize slow tests
- [ ] Complete documentation
- [ ] Final code review
- [ ] **Target: 60%+ coverage, 265+ tests passing**

---

## Running Tests

### Quick Start

```bash
# Install test dependencies
pip install -e rl_env[test]

# Run all tests
pytest tests/

# Run with coverage
pytest tests/ --cov=rl_env --cov-report=html --cov-report=term

# Run specific test category
pytest tests/unit/
pytest tests/integration/ -m integration
pytest tests/e2e/ -m e2e

# Run fast tests only (skip slow integration/e2e)
pytest tests/ -m "not integration and not e2e"

# Run specific test file
pytest tests/unit/test_agent_client.py -v

# Run specific test
pytest tests/unit/test_agent_client.py::TestAgentClient::test_execute_code_success

# Run with verbose output and print statements
pytest tests/ -vv -s
```

### Test Markers

```python
# In test files, mark tests with decorators:
@pytest.mark.unit          # Fast unit tests
@pytest.mark.integration   # Requires external services
@pytest.mark.e2e           # Full system tests
@pytest.mark.slow          # Tests >10 seconds
@pytest.mark.chaos         # Failure injection tests
@pytest.mark.performance   # Performance benchmarks
```

```bash
# Run tests by marker
pytest -m unit
pytest -m "not slow"
pytest -m "integration or e2e"
```

### Environment Configuration

```bash
# For integration/e2e tests, set environment variables:
export ENVIRONMENT=test
export MODAL_TOKEN_ID=<test-token>
export MODAL_TOKEN_SECRET=<test-secret>
export SESSION_BASE_URL=https://staging--session-manager.modal.run
export AGENT_BASE_URL=https://staging--agent-proxy.modal.run
```

### Coverage Reports

```bash
# Generate HTML coverage report
pytest tests/ --cov=rl_env --cov-report=html
open htmlcov/index.html

# Check coverage threshold
pytest tests/ --cov=rl_env --cov-fail-under=60

# See uncovered lines
pytest tests/ --cov=rl_env --cov-report=term-missing
```

---

## Success Metrics

### Coverage Metrics

| Metric | Current | Week 1 | Week 2 | Week 3 | Target |
|--------|---------|--------|--------|--------|--------|
| Overall Coverage | 4% | 30% | 50% | 60% | 60%+ |
| Critical Path Coverage | 0% | 70% | 85% | 90% | 90%+ |
| Unit Tests | 1 | 60 | 162 | 265 | 265+ |
| Integration Tests | 0 | 10 | 30 | 30 | 30+ |
| E2E Tests | 0 | 0 | 7 | 15 | 15+ |
| Chaos Tests | 0 | 0 | 0 | 25 | 25+ |

### Quality Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Test Pass Rate | >99% | CI builds |
| Flaky Test Rate | <1% | Repeated runs |
| Test Execution Time | <20 min | Full suite |
| CI Build Success | >95% | GitHub Actions |
| Mean Time to Detect | <1 hour | Bug detection |

### Reliability Metrics (Validated by Tests)

| Metric | Target | Test Coverage |
|--------|--------|---------------|
| Session Setup Success | >95% | Integration tests |
| Code Execution Success | >95% | Integration tests |
| Error Detection Rate | >90% | Chaos tests |
| Recovery Time | <5 min | E2E tests |
| P95 Session Setup | <60s | Performance tests |
| P95 Code Execution | <30s | Performance tests |

---

## Appendix: Key Test Patterns

### Pattern 1: Async Test with Cleanup

```python
@pytest.mark.asyncio
async def test_with_cleanup():
    """Test with proper resource cleanup"""
    env = SpreadsheetEnv(initial_file_path="test.xlsx")

    try:
        await env.setup(timeout_seconds=120)
        result = await env.execute_code("...")
        assert result["content"]["status"] == "success"
    finally:
        await env.teardown()
```

### Pattern 2: Mock HTTP Responses

```python
@pytest.mark.asyncio
async def test_with_mock_http(httpx_mock):
    """Test with mocked HTTP responses"""
    httpx_mock.add_response(
        url="https://test.modal.run/sessions",
        method="POST",
        json={"session_id": "test-123", "status": "active"}
    )

    client = SheetSessionClient(base_url="https://test.modal.run")
    result = await client.create_session(...)
    assert result["session_id"] == "test-123"
```

### Pattern 3: Parametrized Tests

```python
@pytest.mark.parametrize("status,expected", [
    ("active", True),
    ("pending", False),
    ("error", False),
])
def test_session_status(status, expected):
    """Test session status validation"""
    result = is_session_ready({"status": status, "is_alive": True})
    assert result == expected
```

### Pattern 4: Fixture-based Setup

```python
@pytest.fixture
async def setup_env():
    """Fixture that provides setup environment"""
    env = SpreadsheetEnv(initial_file_path="test.xlsx")
    await env.setup(timeout_seconds=120)
    yield env
    await env.teardown()

@pytest.mark.asyncio
async def test_using_fixture(setup_env):
    """Test using fixture"""
    result = await setup_env.execute_code("...")
    assert result is not None
```

---

## Continuous Improvement

### Weekly Reviews

- Review test metrics every Monday
- Identify flaky tests and fix immediately
- Track coverage trends
- Update test strategy as needed

### Monthly Health Checks

- Run full test suite including chaos tests
- Review performance benchmarks
- Update test data and fixtures
- Validate CI/CD pipeline health

### Quarterly Audits

- Comprehensive test coverage audit
- Review and update test strategy document
- Identify gaps in test scenarios
- Plan improvements for next quarter

---

## Contact & Support

**Test Engineering Lead**: [Your Name]
**Infrastructure Team**: #rl-env-support on Slack
**CI/CD Issues**: GitHub Actions logs
**Documentation**: This file + README.md in tests/

---

**Last Updated**: 2025-10-20
**Next Review**: 2025-11-20
**Status**: 🔴 In Progress → Target: 🟢 Production Ready (3 weeks)
