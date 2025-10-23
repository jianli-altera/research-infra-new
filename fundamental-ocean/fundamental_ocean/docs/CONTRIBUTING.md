# Contributing to Fundamental Ocean

**⚠️ This is an active research codebase.** Please coordinate with maintainers before making significant changes.

---

## Critical Security Issues

### Never Commit Secrets

- The `.env` file contains sensitive credentials and is in `.gitignore`
- **NEVER commit the `.env` file to git**
- Create your own `.env` file locally using environment variables

### Environment Setup

Create a `.env` file in the project root:

```bash
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/ocean_db

# Ocean Profile Configuration
OCEAN__DEFAULT_PROFILE=local
OCEAN__PROFILES__LOCAL__REGISTRY__DSN=postgresql://user:password@localhost:5432/ocean_db
```

---

## Active Migrations & Deprecated Code

**Before starting work, check if you're in a deprecated or migration area.**

> **📖 For authoritative component status, see [AGENT_GUIDE.md](../../../AGENT_GUIDE.md#module-boundaries)**

### Key Migration Areas
- **Training Code**: Both `training/` and `sft/` folders need unification
- **VM Control**: Use `multicut/` (current), not `longcut_proxy/` (deprecated)
- **Benchmarking**: Use Ocean SDK for new database queries

---

## Configuration & Setup

### Prerequisites
- Python 3.9+ (CI runs on 3.11)
- `uv` package manager (required)
- PostgreSQL 14+ for local development

### Installation

```bash
git clone https://github.com/lyfegame/research-infra.git
cd research-infra
uv venv
source .venv/bin/activate
uv sync
cd fundamental-ocean
uv pip install -e .
```

### Database Setup

```bash
createdb ocean_test
cd fundamental-ocean
alembic upgrade head
```

---

## Documentation

### Structure
- `README.md` - Project overview
- `AGENT_GUIDE.md` - Complete codebase navigation
- `fundamental-ocean/fundamental_ocean/docs/` - Ocean SDK documentation
- `benchmarking/docs/` - Benchmarking system
- `multicut/docs/` - VM control plane

---

## Development Workflow

### Making Changes

1. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes**
   - Follow existing code style (Black, isort configured)
   - Add type hints for all functions
   - Use logging instead of print statements

3. **Write tests**
   ```bash
   uv run pytest
   ```

4. **Format and lint**
   ```bash
   black .
   isort .
   mypy fundamental_ocean/
   ```

---

## Testing

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=fundamental_ocean --cov-report=html

# Run specific test
uv run pytest fundamental-ocean/fundamental_ocean/tests/test_sdk.py
```

### Test Database Setup

```bash
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ocean_test
export OCEAN__DEFAULT_PROFILE=test
export OCEAN__PROFILES__TEST__REGISTRY__DSN=postgresql://postgres:postgres@localhost:5432/ocean_test
```

---

## Pull Request Guidelines

### PR Checklist

- [ ] Code follows project style (Black, isort)
- [ ] All functions have type hints
- [ ] Tests pass locally
- [ ] New tests added for new functionality
- [ ] Documentation updated if needed
- [ ] No secrets or credentials committed
- [ ] Checked for deprecated areas

---

## Summary

**Before contributing:**

1. ✅ Read `AGENT_GUIDE.md` for project status
2. ✅ Set up `.env` file (never commit it)
3. ✅ Check for deprecated areas
4. ✅ Install dependencies with `uv sync`
5. ✅ Set up PostgreSQL for testing
6. ✅ Run tests to verify setup
7. ✅ Write tests for new code

Thank you for contributing to Fundamental Ocean!
