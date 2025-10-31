# Codebase Evaluation Rubrics

## ⚠️ CRITICAL: These Are Strict Standards

**Be ruthlessly critical.** These rubrics set the HIGHEST industry standards:

- **5.0 = World-Class** (Django, React, Kubernetes) - Reserved for top 1% projects that set industry benchmarks
- **4.0 = Excellent** (Flask, FastAPI) - Top 5%, production-grade open source
- **3.0 = Good** - Top 30%, functional professional codebase
- **2.0 = Adequate** - **DEFAULT STARTING POINT** - Bare minimum, needs work
- **1.0 = Poor** - Prototype quality, major issues
- **0.0 = Missing** - Absent or unusable

**Reality check:** Most codebases score 2.0-3.0. Internal tools average 2.5. Don't be generous.

## How to Use This Document

This document provides **detailed scoring criteria** for each of the 8 evaluation areas defined in `EVALUATION_METHODOLOGY.md`.

For each area, we define:
- **What to Look For** - Specific artifacts and patterns to assess
- **AI Agent Criteria** - How AI agents (like Claude Code) interact with this area
- **Human Onboarding Criteria** - How new team members experience this area
- **Scoring Guidelines** - Specific criteria for scores 0-5

**When scoring:** Start at 2.0 (adequate), then prove why it's higher or lower based on evidence.

---

## Area 1: Documentation Quality (Weight: 20%)

### What to Look For
- README.md (root and component-level)
- Architecture documentation
- API references
- Inline code comments
- Developer guides (setup, contributing, deployment)
- Troubleshooting guides
- Decision records (ADRs)

### AI Agent Criteria

**5.0 - World-Class (Django/Kubernetes level):**
- README is comprehensive, accurate, and recently updated (verify git timestamps)
- API docs are complete, auto-generated, AND manually reviewed for accuracy
- 100% docstring coverage on public APIs with real examples, not just type signatures
- Architecture docs have diagrams AND explain tradeoffs/decisions
- Code comments explain "why" and complex algorithms, not just "what"
- Documentation verified to match code (spot check 5+ examples)
- Search functionality, cross-references, version-specific docs
- **Red flags that disqualify 5.0:** Any outdated docs, missing APIs, contradictions

**4.0 - Excellent (Flask/FastAPI level):**
- README is thorough and mostly up-to-date (check last 3 months)
- API docs cover 90%+ with minor gaps
- 85%+ docstrings on public APIs with examples
- Architecture documented with diagrams
- Important code commented appropriately
- **Red flags:** Docs older than 6 months, multiple broken examples, missing key components

**3.0 - Good (Mature startup):**
- README covers essentials but some outdated sections (verify)
- Core APIs documented (70%+), gaps in edge cases
- 60-70% docstring coverage, some just type signatures
- Architecture explained in text, diagrams basic or missing
- Some comments present
- **Red flags:** Contradictions between code and docs, major features undocumented

**2.0 - Adequate (Early startup):**
- README exists, covers basics, but missing details or outdated
- API docs sparse (40-60%), inconsistent quality
- 40-50% docstrings, many trivial or wrong
- Architecture poorly documented
- Few meaningful comments
- **This is the default starting score - prove it's higher or lower**

**1.0 - Poor (Prototype):**
- README outdated, misleading, or contradicts code
- <40% API docs, low quality
- Rare meaningful docstrings
- No architecture docs

**0.0 - Missing:**
- No useful documentation

### Human Onboarding Criteria

**5 - Excellent:**
- Compelling README that explains "why" this project exists
- Step-by-step getting started guide with estimated time
- Troubleshooting section with common issues
- Contributing guide with code review expectations
- Visual architecture diagrams (system context, components)
- Links to related resources and learning materials
- Glossary of domain terms

**4 - Good:**
- Clear README with motivation and overview
- Getting started guide present
- Some troubleshooting help
- Basic contributing guidelines
- At least one architecture diagram
- Most domain terms explained

**3 - Adequate:**
- README covers basics but lacks depth
- Setup instructions present but terse
- No dedicated troubleshooting
- Minimal contributing guidance
- Architecture described in text only
- Some domain knowledge assumed

**2 - Poor:**
- README is incomplete or confusing
- Setup instructions are unclear
- No troubleshooting help
- No contributing guide
- Architecture poorly explained
- Heavy jargon without explanation

**1 - Minimal:**
- README exists but unhelpful
- Setup instructions missing or wrong
- No onboarding support

**0 - Missing:**
- No useful documentation

---

## Area 2: Code Organization & Architecture (Weight: 15%)

### What to Look For
- Directory structure clarity
- Module/package organization
- Separation of concerns
- Dependency management
- Coupling between components
- Naming conventions
- Design patterns

### AI Agent Criteria

**5 - Excellent:**
- Flat, intuitive directory hierarchy (max 3-4 levels deep)
- Consistent naming conventions across all files
- Single Responsibility Principle evident
- Clear module boundaries with minimal cross-dependencies
- Related functionality grouped logically
- No circular dependencies
- Registry patterns or dependency injection for extensibility

**4 - Good:**
- Logical directory structure with minor inconsistencies
- Generally consistent naming
- Most modules well-bounded
- Few cross-dependencies
- Related code mostly together

**3 - Adequate:**
- Directory structure is navigable but not optimal
- Some naming inconsistencies
- Module boundaries exist but occasionally blurred
- Some tangled dependencies
- Occasional misplaced code

**2 - Poor:**
- Confusing directory structure
- Inconsistent naming conventions
- Poorly defined module boundaries
- Significant coupling issues
- Related code scattered

**1 - Minimal:**
- Disorganized directory structure
- No clear naming conventions
- Little separation of concerns
- High coupling throughout

**0 - Missing:**
- No discernible organization

### Human Onboarding Criteria

**5 - Excellent:**
- Directory structure matches mental model (follows industry conventions)
- ARCHITECTURE.md or similar explains design decisions
- Diagram showing component relationships
- Clear explanation of layering/tiers
- Design patterns documented
- Examples of where to add new features

**4 - Good:**
- Structure is conventional and familiar
- Architecture explained in docs
- Some design patterns documented
- General guidance on where things go

**3 - Adequate:**
- Structure is understandable with exploration
- Basic architecture described
- Few documented patterns
- Limited guidance on additions

**2 - Poor:**
- Structure is unintuitive
- Architecture not well explained
- No pattern documentation
- Unclear where new code should go

**1 - Minimal:**
- Structure is confusing
- No architecture documentation
- No guidance provided

**0 - Missing:**
- Chaotic structure

---

## Area 3: Entry Points & Navigation (Weight: 10%)

### What to Look For
- Main entry files (main.py, index.ts, etc.)
- CLI interfaces
- API endpoints
- Registry patterns
- Import paths
- Component indexes
- "Where do I start?" clarity

### AI Agent Criteria

**5 - Excellent:**
- Clear main entry points named conventionally (main.py, cli.py, app.py)
- Registry decorators or factory patterns for discoverability
- Public API explicitly defined (__all__, index exports)
- Consistent import paths
- Top-level __init__.py files guide navigation
- Searchable patterns (e.g., all tests in test_*.py)

**4 - Good:**
- Entry points identifiable with minor searching
- Some registry patterns
- Public API mostly clear
- Generally consistent imports
- Some navigation aids

**3 - Adequate:**
- Entry points exist but not obvious
- Limited discoverability patterns
- Public API not explicitly defined
- Some import inconsistencies
- Minimal navigation guidance

**2 - Poor:**
- Entry points hard to find
- No discoverability patterns
- Unclear what's public API
- Inconsistent imports
- No navigation help

**1 - Minimal:**
- No clear entry points
- Very difficult to navigate

**0 - Missing:**
- Cannot determine how to use the code

### Human Onboarding Criteria

**5 - Excellent:**
- README has "Quick Start" showing exact entry point
- CLI with --help provides comprehensive guidance
- Component map or index in docs
- "Architecture Overview" section explains system flow
- Annotated examples showing common paths through code
- Links from docs to relevant source files

**4 - Good:**
- README shows basic entry point
- CLI help is adequate
- Some navigation aids in docs
- Basic flow explanation
- Some examples present

**3 - Adequate:**
- Entry point mentioned in README
- Basic CLI help
- Limited navigation aids
- Flow not well explained
- Few examples

**2 - Poor:**
- Entry point unclear in README
- Poor CLI help
- No navigation aids
- Flow not documented
- No examples

**1 - Minimal:**
- Must guess entry point
- No CLI help
- No guidance

**0 - Missing:**
- No way to determine how to start

---

## Area 4: Type Safety & Interfaces (Weight: 10%)

### What to Look For
- Type hints (Python) or TypeScript usage
- Interface definitions (Protocol, ABC, interface)
- Pydantic models or Zod schemas
- Contract-based design
- Type checking in CI
- Generic types and constraints

### AI Agent Criteria

**5 - Excellent:**
- 100% type hint coverage on public APIs
- Abstract base classes or Protocols define interfaces
- Pydantic models for all data structures
- Type checking enforced in CI (mypy strict, tsc)
- Generic types used appropriately
- Type aliases for complex types
- Literal types for enums/constants

**4 - Good:**
- 80%+ type hint coverage
- Most interfaces explicitly defined
- Pydantic/validation for key models
- Type checking in CI (standard mode)
- Some generic types
- Some type aliases

**3 - Adequate:**
- 50-70% type hints
- Some interface definitions
- Validation on critical paths
- Type checking optional or loose
- Limited generics
- Few type aliases

**2 - Poor:**
- <50% type hints
- Few explicit interfaces
- Minimal validation
- No type checking enforcement
- No generics
- No type aliases

**1 - Minimal:**
- Rare type hints
- No interface definitions
- No validation
- No type checking

**0 - Missing:**
- No type information
- Duck typing throughout

### Human Onboarding Criteria

**5 - Excellent:**
- Types serve as inline documentation
- Interface documentation with examples
- Pydantic models have clear field descriptions
- Type errors are caught early with clear messages
- Generic types explained in docs
- Type-driven development encouraged

**4 - Good:**
- Types are helpful for understanding
- Interfaces mostly documented
- Most models have descriptions
- Type errors are reasonably clear
- Some generic type docs

**3 - Adequate:**
- Types present but not always helpful
- Some interface docs
- Models lack descriptions
- Type errors can be cryptic
- Limited generic docs

**2 - Poor:**
- Types add little clarity
- Interface docs sparse
- No model documentation
- Type errors confusing
- No generic explanation

**1 - Minimal:**
- Types are confusing
- No interface docs
- No help with types

**0 - Missing:**
- No type system

---

## Area 5: Examples & Learning Resources (Weight: 15%)

### What to Look For
- Examples directory
- Example scripts
- Tutorial documentation
- Test files as examples
- Jupyter notebooks
- Video tutorials
- Interactive guides

### AI Agent Criteria

**5 - Excellent:**
- Comprehensive examples/ directory covering all major use cases
- Examples are self-contained and runnable
- Test files demonstrate proper API usage
- Examples cover both simple and advanced scenarios
- Examples use realistic data
- Code examples in documentation are tested (doctest)
- Examples follow best practices

**4 - Good:**
- Examples directory with good coverage
- Most examples are runnable
- Tests are helpful examples
- Mix of simple and advanced examples
- Examples use reasonable data
- Most doc examples work

**3 - Adequate:**
- Some examples present
- Examples mostly work
- Tests exist but not as examples
- Primarily simple examples
- Examples use toy data
- Some doc examples work

**2 - Poor:**
- Few examples
- Examples may not work
- Tests don't help learning
- Only trivial examples
- Unrealistic data
- Doc examples often broken

**1 - Minimal:**
- Rare examples
- Examples likely broken
- No useful tests
- No doc examples

**0 - Missing:**
- No examples provided

### Human Onboarding Criteria

**5 - Excellent:**
- Step-by-step tutorial from basics to advanced
- Examples include explanatory comments
- Quickstart guide (5-10 minutes to first success)
- "Cookbook" of common recipes
- Video walkthroughs for complex features
- Interactive notebooks (Jupyter, Observable)
- Examples organized by difficulty and use case

**4 - Good:**
- Tutorial covering main features
- Examples have some comments
- Quickstart guide present
- Some common recipes
- No video but good written guides
- Examples are organized

**3 - Adequate:**
- Basic tutorial exists
- Examples minimally commented
- Brief quickstart
- Few recipes
- No multimedia
- Examples somewhat organized

**2 - Poor:**
- No real tutorial
- Examples lack comments
- No quickstart
- No recipes
- No multimedia
- Examples disorganized

**1 - Minimal:**
- No tutorial
- Uncommented examples
- No learning path

**0 - Missing:**
- No learning resources

---

## Area 6: Setup & Environment (Weight: 10%)

### What to Look For
- Installation instructions
- Dependency management (requirements.txt, package.json, etc.)
- Virtual environment setup
- Configuration management
- Development vs. production setup
- Database setup scripts
- Environment variables documentation

### AI Agent Criteria

**5 - Excellent:**
- Single command setup (./setup.sh, make install, npm install)
- Lockfiles for reproducible dependencies (poetry.lock, package-lock.json)
- Development containers (devcontainer.json) or Dockerfile
- Automated environment detection and setup
- Configuration via environment variables with .env.example
- Database migrations automated
- Pre-commit hooks auto-installed

**4 - Good:**
- Setup in 2-3 commands
- Lockfiles present
- Container option available
- Some automation
- .env.example provided
- Database setup documented
- Hooks available

**3 - Adequate:**
- Setup requires several manual steps
- Dependencies listed but no lockfile
- No container option
- Minimal automation
- Environment vars documented
- Database setup manual
- Hooks optional

**2 - Poor:**
- Setup instructions incomplete
- Dependency versions unspecified
- No containerization
- No automation
- Environment vars unclear
- Database setup unclear
- No hooks

**1 - Minimal:**
- Setup instructions missing steps
- Dependencies unclear
- No setup tooling

**0 - Missing:**
- No setup instructions

### Human Onboarding Criteria

**5 - Excellent:**
- Step-by-step setup guide with time estimates
- Prerequisites clearly listed with links
- Troubleshooting section for common setup issues
- Video walkthrough of setup process
- Verification steps ("How do I know it worked?")
- Platform-specific notes (Mac, Linux, Windows)
- Explanation of what each setup step does

**4 - Good:**
- Clear step-by-step guide
- Prerequisites listed
- Some troubleshooting
- No video but clear instructions
- Basic verification
- Some platform notes
- Some explanations

**3 - Adequate:**
- Basic setup steps
- Prerequisites mentioned
- Limited troubleshooting
- No multimedia
- Minimal verification
- Generic instructions
- Few explanations

**2 - Poor:**
- Unclear setup steps
- Prerequisites unclear
- No troubleshooting
- No verification
- No platform guidance
- No explanations

**1 - Minimal:**
- Incomplete setup guide
- Assumptions about environment

**0 - Missing:**
- No setup information

---

## Area 7: Testing & Verification (Weight: 10%)

### What to Look For
- Test coverage metrics
- Test organization (unit, integration, e2e)
- Test documentation
- CI/CD testing automation
- Test fixtures and mocking
- Performance tests
- Testing philosophy docs

### AI Agent Criteria

**5 - Excellent:**
- >80% test coverage
- Tests organized by type (unit/, integration/, e2e/)
- Tests named descriptively (test_should_raise_error_when_invalid_input)
- Fixtures and factories for test data
- Fast unit tests (<1s per test)
- CI runs tests on every PR
- Coverage reports in CI
- Property-based testing for critical logic

**4 - Good:**
- 60-80% coverage
- Tests organized reasonably
- Most tests well-named
- Some fixtures available
- Tests reasonably fast
- CI testing present
- Coverage tracked
- Some advanced testing

**3 - Adequate:**
- 40-60% coverage
- Basic test organization
- Tests adequately named
- Limited fixtures
- Some slow tests
- CI testing exists
- Coverage not enforced
- Mostly basic testing

**2 - Poor:**
- <40% coverage
- Tests disorganized
- Poor test names
- No fixtures
- Many slow tests
- CI testing incomplete
- No coverage tracking
- Only smoke tests

**1 - Minimal:**
- Minimal coverage
- Few tests
- No organization
- No CI testing

**0 - Missing:**
- No tests

### Human Onboarding Criteria

**5 - Excellent:**
- Testing philosophy documented (what/when/how to test)
- Guide for writing tests
- Examples of good tests
- Clear instructions for running tests locally
- Coverage expectations explained
- Mocking strategies documented
- Testing tools explained
- TDD/BDD practices described

**4 - Good:**
- Basic testing philosophy
- Some testing guidance
- Test examples present
- Clear run instructions
- Coverage expectations mentioned
- Some mocking guidance
- Tools documented

**3 - Adequate:**
- Minimal testing docs
- Limited guidance
- Few examples
- Basic run instructions
- No coverage guidance
- Little mocking help
- Tools mentioned

**2 - Poor:**
- No testing philosophy
- No guidance
- No examples
- Unclear how to run tests
- No coverage info
- No mocking help
- Tools undocumented

**1 - Minimal:**
- No testing documentation
- Must figure out tests alone

**0 - Missing:**
- No testing support

---

## Area 8: Contribution Workflow (Weight: 10%)

### What to Look For
- CONTRIBUTING.md
- Code of Conduct
- PR templates
- Issue templates
- Git workflow documentation
- Code review guidelines
- Style guide
- Linting/formatting automation
- Pre-commit hooks

### AI Agent Criteria

**5 - Excellent:**
- Automated formatting (black, prettier) enforced by pre-commit
- Automated linting (ruff, eslint) with clear rules
- Git hooks prevent bad commits
- CI enforces all checks
- Clear branching strategy (main, dev, feature branches)
- Conventional commits or clear commit message format
- Automated changelog generation
- Merge/squash policies defined

**4 - Good:**
- Formatting and linting configured
- Pre-commit hooks available
- CI checks most things
- Branching strategy documented
- Commit format suggested
- Manual changelog
- Merge policies exist

**3 - Adequate:**
- Formatting/linting configured
- No pre-commit hooks
- Basic CI checks
- Branching strategy unclear
- No commit format
- No changelog automation
- Merge policies informal

**2 - Poor:**
- Inconsistent formatting/linting
- No hooks
- Minimal CI
- No branching strategy
- No commit conventions
- No changelog
- No merge policies

**1 - Minimal:**
- No automation
- No standards
- No CI

**0 - Missing:**
- No workflow defined

### Human Onboarding Criteria

**5 - Excellent:**
- Comprehensive CONTRIBUTING.md with:
  - How to set up for development
  - How to find issues to work on
  - Step-by-step contribution process
  - Code review expectations
  - Testing requirements
  - Documentation requirements
- Code of Conduct present
- PR and issue templates guide submissions
- Style guide explains conventions and rationale
- Examples of good PRs
- Recognition for contributors

**4 - Good:**
- Good CONTRIBUTING.md covering basics
- Code of Conduct present
- Templates provided
- Style guide exists
- Some PR examples
- Contributors acknowledged

**3 - Adequate:**
- Basic CONTRIBUTING.md
- No Code of Conduct
- Basic templates
- Minimal style guide
- No examples
- Limited recognition

**2 - Poor:**
- Minimal contributing guidance
- No Code of Conduct
- No templates
- No style guide
- No examples
- No recognition

**1 - Minimal:**
- No contributing docs
- No guidance

**0 - Missing:**
- No contribution support

---

## Scoring Summary Template

When evaluating a codebase, use this template:

```markdown
### Area: [Name] (Weight: X%)

**AI Agent Score: X/5**
- Evidence: [List specific findings]
- Strengths: [What works well]
- Gaps: [What's missing or weak]

**Human Onboarding Score: X/5**
- Evidence: [List specific findings]
- Strengths: [What works well]
- Gaps: [What's missing or weak]

**Weighted Score: X.XX**
**Key Recommendations:**
1. [Most impactful improvement]
2. [Second priority]
3. [Third priority]
```

---

## Calibration Examples

To ensure consistency, here are calibration examples:

### Excellent (5/5) Example: Django
- **Documentation:** Comprehensive tutorial, API reference, topic guides
- **Organization:** Clear separation (models, views, templates)
- **Type Safety:** Full type hint coverage in modern versions
- **Examples:** django-admin startproject generates working example
- **Testing:** Excellent test utilities, guide for writing tests

### Good (4/5) Example: Flask
- **Documentation:** Good docs, some gaps in advanced topics
- **Organization:** Simple, clear, but less opinionated
- **Type Safety:** Type hints added but not complete
- **Examples:** Strong examples, famous tutorial
- **Testing:** Good testing support, less comprehensive than Django

### Adequate (3/5) Example: Many Internal Tools
- **Documentation:** README and some API docs, but gaps
- **Organization:** Logical but not always intuitive
- **Type Safety:** Partial type hints
- **Examples:** Basic examples work
- **Testing:** Tests exist, coverage varies

---

*Use these rubrics consistently to ensure fair, objective evaluation.*
