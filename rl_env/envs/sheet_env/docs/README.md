# Sheet Environment SDK - Documentation

## 📖 Documents

### [PRAGMATIC_REDESIGN.md](./PRAGMATIC_REDESIGN.md) ⭐
Why we're doing this redesign and which libraries to use.
**Read this first to understand the philosophy.**

### [DESIGN.md](./DESIGN.md)
What we're building: 5 files, dependencies, key decisions.

### [PLAN.md](./PLAN.md)
How to implement it: Week-by-week tasks with checklists.

### [TESTING.md](./TESTING.md)
How to test: Unit tests (mocked) and integration tests (real services).

---

## TL;DR

**Goal:** Make SDK pip-installable and maintainable

**How:**
- Split 1,184 lines into 5 files
- Use pydantic-settings, tenacity, respx
- Write 15+ tests
- Keep backward compatibility

**Timeline:** 2-3 weeks

**Key Principle:** Use existing libraries, don't reinvent
