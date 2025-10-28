# Sheet Environment SDK - Design

## Problem

Current `sheet_env_client.py`:
- ❌ Not pip-installable
- ❌ 1,184 lines in one file
- ❌ No retry logic
- ❌ No tests

## Solution

Split into 5 files, make pip-installable, leverage libraries.

```
rl_env/envs/sheet_env/
├── pyproject.toml           # Package config
├── sheet_env_sdk/           # NEW
│   ├── config.py            # pydantic-settings
│   ├── exceptions.py        # 4 types
│   ├── models.py            # Pydantic models
│   ├── clients.py           # All 4 HTTP clients
│   └── env.py               # SpreadsheetEnv
├── tests/
│   ├── unit/                # Mocked with respx
│   └── integration/         # Real services
└── sheet_env_client.py      # OLD - backward compat
```

---

## Key Decisions

### 1. Config: pydantic-settings
```python
class Config(BaseSettings):
    session_url: HttpUrl
    bearer_token: str
    class Config:
        env_prefix = "SHEET_ENV_"
```
Auto env var loading, ~100 lines saved

### 2. Retries: tenacity
```python
@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
async def _request(self, method, url, **kwargs):
    ...
```
Declarative, battle-tested, ~50 lines saved

### 3. Exceptions: 4 Types
```python
SheetEnvError (base)
├── ConfigError
├── SessionError
└── ExecutionError
```

### 4. Testing: respx + pytest
See [TESTING.md](./TESTING.md)

### 5. Backward Compatibility
Keep old file working with deprecation warning.

---

## Dependencies

```toml
[project]
name = "sheet-env-sdk"
version = "0.1.0"
dependencies = [
    "httpx>=0.27.0",
    "pydantic>=2.0.0",
    "pydantic-settings>=2.0.0",
    "aiofiles>=23.0.0",
    "tenacity>=8.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "respx>=0.20.0",
    "ruff>=0.1.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

---

## What We're NOT Doing

- ❌ Custom config system
- ❌ Custom retry logic
- ❌ Metrics/observability
- ❌ 100+ tests
- ❌ Documentation site

---

## Timeline

- **Week 1:** Split code, make installable
- **Week 2:** Add libraries, write tests
- **Week 3:** Update docs, help users migrate

**Total: 2-3 weeks**

See [PLAN.md](./PLAN.md) for details.

---

## Success Criteria

✅ Pip-installable from GitHub
✅ Existing examples work
✅ 15+ tests pass
✅ 1-2 users migrated

---

## Why This Approach

Use existing libraries instead of building from scratch:
- pydantic-settings: ~100 lines saved
- tenacity: ~50 lines saved
- respx: ~40 lines saved per test

See [PRAGMATIC_REDESIGN.md](./PRAGMATIC_REDESIGN.md) for rationale.
