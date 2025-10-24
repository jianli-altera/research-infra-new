# WebEnv Tests for PR #282

This directory contains comprehensive tests for the flat session directory structure and metadata tracking functionality introduced in PR #282.

## Test Coverage

### 1. `test_metadata_write.py` - Metadata Writing Unit Tests

Tests for the `write_session_metadata()` function and `/write_metadata` endpoint:

- **Date-based metadata directory creation** (`/data/YYYY/MM/DD/`)
- **Metadata file format** (JSON structure, required fields)
- **File collection** from flat session directories
- **Error handling** (empty dirs, missing dirs, missing fields)
- **Metadata overwrites** for session updates
- **Endpoint validation** and error responses

**Key Test Classes:**
- `TestWriteSessionMetadata` - Core function behavior
- `TestWriteMetadataEndpoint` - HTTP endpoint functionality
- `TestFlatDirectoryStructure` - Verifies flat vs. date-based structure
- `TestMetadataLifecycle` - Session creation/deletion metadata writes

### 2. `test_session_api_integration.py` - Session API Integration Tests

Tests for session_api's integration with metadata writing:

- **HTTP client lifecycle** management (shared client, lifespan)
- **Tunnel health checking** with shared client
- **Metadata writes during session creation** (after session becomes active)
- **Metadata writes during session deletion** (before VM termination)
- **Error handling** (metadata failures are non-blocking)
- **Timeout configuration** (30s for metadata writes)

**Key Test Classes:**
- `TestHTTPClientLifecycle` - Shared HTTP client management
- `TestCheckTunnelHealth` - Health check functionality
- `TestSessionCreationMetadataWrite` - Creation flow integration
- `TestSessionDeletionMetadataWrite` - Deletion flow integration
- `TestMetadataContent` - Verifies correct data passed
- `TestHTTPClientTimeout` - Timeout configuration


## Running Tests

### Prerequisites

Install test dependencies: use `uv`

### Run All Tests

```bash
# From the webenv directory
uv run pytest tests/ -v

# From the repository root
uv run pytest multicut/webenv/tests/ -v
```

### Run Specific Test Files

```bash
# Test metadata writing
uv run pytest tests/test_metadata_write.py -v

# Test session API integration
uv run pytest tests/test_session_api_integration.py -v
```

### Run Specific Test Classes

```bash
# Test only metadata function behavior
uv run pytest tests/test_metadata_write.py::TestWriteSessionMetadata -v

# Test only endpoint behavior
uv run pytest tests/test_metadata_write.py::TestWriteMetadataEndpoint -v

# Test only HTTP client lifecycle
uv run pytest tests/test_session_api_integration.py::TestHTTPClientLifecycle -v
```

### Run with Coverage

```bash
# Install coverage
pip install uv run pytest-cov

# Run with coverage report
uv run pytest tests/ --cov=multicut.webenv.server --cov-report=html

# View coverage report
open htmlcov/index.html
```

## Test Structure

```
multicut/webenv/tests/
├── __init__.py
├── conftest.py                          # Shared fixtures
├── test_metadata_write.py               # Unit tests for metadata writing
├── test_session_api_integration.py      # Integration tests for session_api
└── README.md                            # This file
```

## PR #282 Test Verification Checklist

These tests verify all requirements from PR #282:

- ✅ **Flat session directory structure** (`/data/{session_id}/`)
- ✅ **Date-based metadata files** (`/data/YYYY/MM/DD/{session_id}.txt`)
- ✅ **Metadata written on session creation** (status="active")
- ✅ **Metadata written on session deletion** (status="deleted")
- ✅ **Metadata includes all session fields** (vm_id, tunnel_url, api_url, etc.)
- ✅ **Metadata lists files in session directory**
- ✅ **Metadata write failures are non-blocking** (warnings logged)
- ✅ **HTTP client lifecycle management** (shared client, proper cleanup)

## Architecture Alignment

These tests align with the architectural decisions documented in `metadata_write_architecture_comparison.md`:

1. **Approach A (Current Implementation)**: Session API calls sandbox `/write_metadata` endpoint
   - Tests verify correct HTTP calls are made
   - Tests verify timeout configuration (30s for metadata)
   - Tests verify non-blocking error handling

2. **Separation of Concerns**:
   - Session API owns session lifecycle (tests verify metadata writes at correct lifecycle points)
   - Sandbox executes operations (tests verify endpoint functionality)

3. **Metadata Content**:
   - Tests verify complete session_data is passed (orchestration + execution details)
   - Tests verify file lists are collected from flat structure

## Future Work

Additional tests that could be added:

1. **End-to-end tests** with real Modal sandboxes (require Modal environment)
2. **Performance tests** for metadata write latency
3. **Concurrency tests** for multiple simultaneous sessions
4. **Volume persistence tests** (require Modal volume access)
5. **Cleanup script tests** (when cleanup script is implemented)
6. **Download script tests** (when download script is implemented)

## Notes

- These tests use mocking extensively to avoid requiring Modal infrastructure
- Async tests use `uv run pytest-asyncio` for proper async/await support
- Tests are designed to run quickly (<1s per test) for fast feedback
- Tests follow existing patterns from `benchmarking/tests/` directory
