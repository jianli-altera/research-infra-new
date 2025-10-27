# Implementation Plan

**Timeline:** 2-3 weeks

---

## ⚠️ BEFORE YOU START

```bash
cd rl_env/envs/sheet_env
cp sheet_env_client.py sheet_env_client.py.backup
```

✅ Backup created!

---

## Week 1: Make it Installable

### Day 1-2: Package Structure
- [ ] Create `sheet_env_sdk/` directory
- [ ] Create `pyproject.toml` (see [DESIGN.md](./DESIGN.md#dependencies))
- [ ] Create `tests/unit/` and `tests/integration/`
- [ ] Split code into 5 files
- [ ] Test that imports work

### Day 3: Config + Exceptions
- [ ] Move models to `models.py`
- [ ] Create `Config` class with pydantic-settings
- [ ] Create 4 exception types

### Day 4: Clients
- [ ] Move all 4 clients to `clients.py`
- [ ] Add `BaseClient` with retry decorator

### Day 5: Test Installation
- [ ] Run `pip install -e .`
- [ ] Update examples to use new import
- [ ] Make sure examples still work

---

## Week 2: Improve & Test

### Day 6-7: Add Libraries
- [ ] Implement pydantic-settings config
- [ ] Add tenacity retry to HTTP requests
- [ ] Replace `raise Exception` with specific exceptions

### Day 8-9: Write Tests
- [ ] Setup pytest + pytest-asyncio + respx
- [ ] Write 15-20 unit tests (mocked)
- [ ] Write 5-10 integration tests (real services)

See [TESTING.md](./TESTING.md) for details.

### Day 10: CI + Docs
- [ ] Basic GitHub Actions (ruff + pytest)
- [ ] Update README

---

## Week 3: Polish & Deploy

### Day 11-12: Backward Compatibility
- [ ] Update `sheet_env_client.py` as re-export
- [ ] Add deprecation warning
- [ ] Test old import still works

### Day 13-14: User Testing
- [ ] Have 1-2 researchers test install
- [ ] Fix blockers
- [ ] Update docs based on feedback

### Day 15: Ship It
- [ ] Tag v0.1.0
- [ ] Test `pip install git+https://github.com/...`
- [ ] Announce in Slack

---

## Troubleshooting

### Installation Issues
- Try fresh virtual env
- Check Python version (need 3.9+)

### Import Errors
- Check `__init__.py` exports
- Check circular imports

### Test Failures
- Check async tests have `@pytest.mark.asyncio`
- Run with `-v` for verbose

---

## Scope

### In Scope ✅
- Split into 5 files
- Make pip-installable
- Add pydantic-settings, tenacity, respx
- Write 15-20 tests

### Out of Scope ❌
- New features
- Performance optimization
- Metrics
- Documentation site
