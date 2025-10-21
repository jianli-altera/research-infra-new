# Medium Priority Fixes (Week 3)

**Priority:** 🟢 P2 - Nice to Have
**Estimated Effort:** 2-3 days
**Owner:** Doc writer agent
**Deadline:** End of Week 3

---

## Overview

These fixes improve quality of life, reduce repetitive questions, and make documentation more accessible. While not critical, they significantly improve the developer experience.

**Impact if not fixed:**
- Engineers repeatedly ask "what does Longcut mean?"
- Unclear when/what to test leads to inconsistent test coverage
- Database schema harder to understand without visual ERD

---

## Prompt 8: Create Glossary Document

### Context
Terms like "Shortcut", "Longcut", "Stage 1/2", "WorkbookProxy" appear throughout documentation without clear definitions. New engineers and even experienced team members sometimes get confused about terminology.

### Target File
Create new: `benchmarking/docs/09-glossary.md`

### Prompt for Doc Writer Agent

```
Create a new file: benchmarking/docs/09-glossary.md

Structure it as a comprehensive glossary of all domain-specific terms used in the benchmarking system.

Format:

# Glossary

**Last Updated:** 2025-01-20

---

## Quick Reference

Most commonly confused terms:
- **Shortcut vs Longcut:** Execution paths (browser automation vs AWS queue)
- **Stage 1 vs Stage 2:** Phases of benchmarking (execution vs verification)
- **Task vs Test Case vs Benchmark Run:** Hierarchy (test case → task → run)

---

## Terms (Alphabetical)

### A

**Accuracy Verifier**
The default verification strategy that performs cell-by-cell comparison between golden and agent output.
- Related: [Verification Types](./07-verification-system.md#verification-types)

**Agent Output**
The Excel file produced by the AI agent after completing a task.
- Synonyms: Agent workbook, output file
- File location: `/data/task/{request_id}/task_{task_id}/outputs/`

**Annotated Output**
Excel file with color-coded cells showing differences between golden and agent output.
- Green: Correct, Red: Incorrect, Yellow: Partial match
- Stored in: GCS after verification completes

### B

**Benchmark Run**
A single execution of one or more test cases.
- Identified by: `benchmark_id` (e.g., "benchmark_2025_01_20_001")
- Contains: Multiple tasks (one per test case × num_runs)

**Browserbase**
Third-party service providing browser instances for Playwright.
- Used for: Headless browser automation
- Alternative to: Running browsers directly on Modal

### C

**Calamine**
Fast, read-only Excel file parser written in Rust.
- Advantage: 10x faster than OpenPyXL for large files
- Limitation: Cannot write files or read all formatting

**Cloud SQL**
Google Cloud's managed PostgreSQL database service.
- Used for: Operational data (benchmark_runs, scores, grading)
- Not used for: Long-term archival (use Ocean instead)

### D

**DatabaseService**
Centralized Modal class for managing database connections.
- Purpose: Connection pooling to prevent exhaustion
- Max connections: 20 concurrent

### F

**Fire-and-Forget**
Async pattern where a function is spawned without waiting for result.
- Used for: Programmatic verification (non-blocking)
- Modal syntax: `function.spawn()` vs `function.remote()`

### G

**Golden File**
The expected output Excel file for a test case (ground truth).
- File naming: `{test_id}_golden.xlsx`
- Required for: Automated verification

**Golden Diff**
Human-readable description of expected changes from input to golden file.
- Format: Free text
- Example: "Expected: Revenue in B2, expenses in B3-B5, net income in B6"
- Used by: AI summary generation

**GCS (Google Cloud Storage)**
Object storage service for files.
- Used for: Excel files (input, golden, agent output)
- Bucket: `gs://shortcut_bg_task/`

### I

**Input File**
The initial Excel file before the agent makes any changes.
- File naming: `{test_id}_init.xlsx`
- Purpose: Baseline for comparison

### L

**Longcut**
AWS-based execution path using SQS queues and Lambda functions.
- vs Shortcut: More scalable but slower to start
- Use case: Batch processing, production workloads

### M

**Modal**
Serverless Python platform for running distributed compute.
- Used for: All backend functions (execution, verification, API)
- Scaling: 1-700 containers per function

### O

**Ocean**
Fundamental's internal data lake for long-term storage.
- Used for: Archiving old benchmark runs (>90 days)
- Schema: Immutable append-only logs

**OpenPyXL**
Full-featured Python library for reading/writing Excel files.
- Advantage: Can read formulas, formatting, write files
- Limitation: Slower than Calamine for large files

### P

**Playwright**
Browser automation library for controlling Chrome/Firefox.
- Used for: Shortcut execution path
- Queue size: 300 concurrent instances

**Programmatic Verification**
Automated scoring of agent output by comparing with golden file.
- Returns: Score (0-10) and reason
- Types: 7 different strategies (accuracy, spreadsheetbench, etc.)

### S

**Shortcut**
Browser automation execution path using Playwright.
- vs Longcut: Faster start but less scalable
- Use case: Development, quick tests

**Stage 1**
Execution phase where the agent runs the task.
- Output: Excel file with agent's work
- Success metric: `stage1_complete` counter

**Stage 2**
Verification phase where output is scored.
- Output: VerificationResult with score
- Success metric: `stage2_complete` counter

### T

**Task**
A single instance of running a test case.
- Identifier: `{test_id}_run_{run_number}`
- Example: "test_001_run_0", "test_001_run_1"

**Test Case**
A reusable benchmark definition with input/golden files and description.
- Stored in: `test_cases` table
- Identifier: `test_id` (e.g., "test_001")

### V

**Verification Type**
The algorithm used to score agent output.
- Determined by: Test case tags
- Types: accuracy, spreadsheetbench, root_cause, placement, overwriting, hardcodes, fallback

**VerificationResult**
Data structure containing verification outcome.
- Fields: score, reason, verification_type, execution_time_ms
- Stored in: `programmatic_scores` table

### W

**WorkbookProxy**
Unified Python interface for reading Excel files.
- Supports: OpenPyXL and Calamine backends
- Methods: get_cell(), get_formula(), get_all_cells()

---

## Acronyms

- **ADR:** Architectural Decision Record
- **API:** Application Programming Interface
- **AWS:** Amazon Web Services
- **CDN:** Content Delivery Network
- **CPU:** Central Processing Unit
- **CRUD:** Create, Read, Update, Delete
- **CSV:** Comma-Separated Values
- **E2E:** End-to-End
- **ERD:** Entity Relationship Diagram
- **GCP:** Google Cloud Platform
- **GCS:** Google Cloud Storage
- **JWT:** JSON Web Token
- **OOM:** Out Of Memory
- **P50/P95/P99:** Percentile metrics (50th, 95th, 99th)
- **SDK:** Software Development Kit
- **SLA:** Service Level Agreement
- **SQL:** Structured Query Language
- **SQS:** Simple Queue Service (AWS)
- **UI:** User Interface
- **URL:** Uniform Resource Locator
- **UUID:** Universally Unique Identifier

---

Update the main README.md to link to this glossary from the "Quick Links" section.
```

### Acceptance Criteria
- [ ] All key terms from documentation are defined
- [ ] Commonly confused terms highlighted in Quick Reference
- [ ] Each term has clear, concise definition
- [ ] Cross-references link to relevant documentation sections
- [ ] Acronyms section is comprehensive
- [ ] README.md updated with glossary link

### Testing
- Search all docs for domain-specific terms and verify they're in glossary
- Have new engineer review and suggest missing terms
- Check that all cross-reference links work

---

## Prompt 9: Add Testing Philosophy Section

### Context
The development guide shows how to write tests but doesn't explain when to test, what to test, or how much coverage is enough. This leads to inconsistent testing practices across the team.

### Target File
`benchmarking/docs/04-development-guide.md`

### Prompt for Doc Writer Agent

```
Add a new major section to benchmarking/docs/04-development-guide.md called "Testing Philosophy" immediately before the existing "Testing Strategy" section.

Content to add:

## Testing Philosophy

### Why We Test

In a fast-moving 30-person startup, tests are not bureaucracy—they're velocity multipliers:

1. **Confidence to Deploy** - Deploy to production on Friday without fear
2. **Refactor Safely** - Change code knowing tests catch regressions
3. **Document Behavior** - Tests serve as executable specifications
4. **Onboard Faster** - New engineers learn system through tests

**Our testing mantra:** "If it's not tested, it's broken in production."

### Test Pyramid

We follow the classic test pyramid to balance speed and coverage:

```
        /\
       /E2E\          10% - Full system tests (slow, brittle, high value)
      /------\
     /  INT   \       20% - Integration tests (medium speed, medium value)
    /----------\
   /   UNIT     \     70% - Unit tests (fast, stable, foundational)
  /--------------\
```

**Why this ratio?**
- Unit tests are fast (milliseconds) → tight feedback loop
- Integration tests verify contracts between modules
- E2E tests catch issues only visible in production-like environments

**Anti-pattern to avoid:** Inverted pyramid (too many E2E tests, too few unit tests)

### What to Test

**Unit Tests** (Fast, Isolated)

✅ **DO test:**
- Pure functions (verification logic, parsers, calculators)
- Utility functions (cell comparison, formula parsing)
- Data transformations (adapters, serializers)
- Edge cases (empty files, malformed data, null values)
- Error handling (exceptions, timeouts)

❌ **DON'T test:**
- External APIs (mock them instead)
- Third-party libraries (trust Playwright, OpenPyXL, etc.)
- Configuration (test behavior, not settings)

**Example:**
```python
# GOOD - Tests pure function
def test_compare_cells_with_tolerance():
    assert compare_cells("100.001", "100.002", tolerance=0.01) == (True, "")

# BAD - Tests external dependency
def test_playwright_can_click_button():
    browser = playwright.chromium.launch()  # Don't test Playwright!
```

**Integration Tests** (Medium Speed, Cross-Module)

✅ **DO test:**
- API endpoints (request → response)
- Database operations (CRUD, transactions)
- File I/O (reading Excel from GCS)
- Modal function invocations
- Authentication flows

❌ **DON'T test:**
- UI interactions (use E2E tests)
- Multi-service orchestration (use E2E tests)

**Example:**
```python
# GOOD - Tests API endpoint with database
def test_get_benchmark_returns_correct_data():
    # Create test data in DB
    db.create_benchmark("test_001")

    # Call API
    response = client.get("/benchmarks/test_001")

    # Verify response
    assert response.status_code == 200
    assert response.json()["benchmark_id"] == "test_001"

# BAD - Tests too much at once
def test_entire_benchmark_workflow():
    # Don't test 10 steps in one test!
```

**End-to-End Tests** (Slow, Full System)

✅ **DO test:**
- Critical user journeys (start benchmark → view results)
- Cross-service interactions (Frontend → API → Modal → DB)
- Production-like scenarios (with real files, real browser)

❌ **DON'T test:**
- Every edge case (use unit tests)
- Non-critical paths (focus on happy path + 1-2 error cases)

**Example:**
```python
# GOOD - Tests critical path
def test_benchmark_end_to_end():
    # 1. Create test case
    test_id = create_test_case(...)

    # 2. Start benchmark
    benchmark_id = start_benchmark([test_id])

    # 3. Wait for completion
    wait_for_stage1_complete(benchmark_id)

    # 4. Verify score exists
    scores = get_scores(benchmark_id)
    assert len(scores) > 0
    assert 0 <= scores[0]["score"] <= 10
```

### Coverage Goals

**Coverage is a tool, not a target.**

| Layer | Goal | Minimum | Rationale |
|-------|------|---------|-----------|
| Core verification logic | 90% | 80% | Critical path, many edge cases |
| API routes | 80% | 70% | High value, relatively easy to test |
| Utilities | 75% | 60% | Nice to have, often simple |
| Frontend components | 50% | 30% | Expensive to maintain, visual testing better |

**Coverage != Quality**
- 100% coverage doesn't mean zero bugs
- Focus on testing behavior, not lines of code
- Untested code is a liability, but bad tests are worse

### Test Naming Convention

**Pattern:** `test_[unit_under_test]_[scenario]_[expected_outcome]`

**Good examples:**
```python
def test_verify_accuracy_perfect_match_returns_10():
    ...

def test_verify_accuracy_missing_cells_returns_partial_score():
    ...

def test_verify_accuracy_empty_golden_raises_error():
    ...
```

**Bad examples:**
```python
def test_accuracy():  # Too vague
def test_1():  # Meaningless
def test_it_works():  # Not specific
```

### Test Organization

**Directory structure:**
```
programmatic_verification/
├── verifier_definitions/
│   ├── verifier_accuracy.py
│   └── verifier_spreadsheetbench.py
└── tests/
    ├── test_verifier_accuracy.py        # Unit tests for accuracy verifier
    ├── test_verifier_spreadsheetbench.py
    ├── test_verification_core.py         # Integration tests
    └── test_e2e_benchmark.py             # E2E tests
```

**Naming:**
- Test files: `test_[module_name].py`
- Test classes (if used): `Test[FeatureName]`
- Test functions: `test_[scenario]`

### Mocking Strategy

**When to mock:**
- External APIs (Anthropic, OpenAI)
- Slow operations (GCS downloads, browser automation)
- Non-deterministic behavior (timestamps, random IDs)

**When NOT to mock:**
- Database (use test database instead)
- Internal functions (test the real thing)
- Simple utilities (faster to run than mock)

**Example:**
```python
from unittest.mock import patch, MagicMock

def test_ai_summary_generation_calls_claude():
    with patch('anthropic.Anthropic') as mock_client:
        mock_client.return_value.messages.create.return_value = MagicMock(
            content=[MagicMock(text="Summary here")]
        )

        result = generate_ai_summary("task", 8.5, "reason")

        assert "Summary here" in result
        mock_client.return_value.messages.create.assert_called_once()
```

### Test Data Management

**Use factories for test data:**
```python
# tests/factories.py
def create_test_workbook(cells: dict[str, Any]) -> WorkbookProxy:
    """Create test Excel file with specified cells."""
    wb = openpyxl.Workbook()
    ws = wb.active
    for cell_addr, value in cells.items():
        ws[cell_addr] = value

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
        wb.save(f.name)
        return WorkbookProxy(f.name)

# Usage
def test_my_feature():
    golden = create_test_workbook({"A1": 100, "A2": 200})
    agent = create_test_workbook({"A1": 100, "A2": 200})
    score, reason = verify_accuracy(golden, agent)
    assert score == 10.0
```

### Continuous Testing

**Pre-commit:** Run fast unit tests (<5s)
```bash
# .git/hooks/pre-commit
python -m pytest programmatic_verification/tests/unit/ -x --ff
```

**CI Pipeline:** Run all tests on every PR
```yaml
# .github/workflows/test.yml
- name: Run tests
  run: |
    python -m pytest programmatic_verification/tests/ -v --cov
    pnpm run test  # Frontend tests
```

**Nightly:** Run slow E2E tests
```yaml
# .github/workflows/nightly.yml
- name: Run E2E tests
  run: modal run cli/test_e2e.py
```

### When to Write Tests

**Test-First (TDD) for:**
- New verification strategies (define expected behavior first)
- Bug fixes (write failing test, then fix)
- Complex algorithms (verification scoring logic)

**Test-After for:**
- Rapid prototyping (when exploring solutions)
- Simple CRUD operations (straightforward behavior)
- Refactoring (tests already exist)

**Don't write tests for:**
- Spike code (temporary exploration)
- Configuration files (test behavior, not config)
- Generated code (trust the generator)

### Test Maintenance

**Red flags for test debt:**
- Tests disabled with `@skip` or `@pytest.mark.skip`
- Tests with `time.sleep()` (flaky, use proper waits)
- Tests that fail intermittently (flaky tests are worse than no tests)
- Tests that take >10s (should be unit tests, not integration)

**Quarterly test review:**
- Delete unused/obsolete tests
- Update tests for deprecated features
- Improve flaky tests or delete them
- Measure and improve test speed

---

Add this content with clear formatting and examples. Place it before the existing "Testing Strategy" section.
```

### Acceptance Criteria
- [ ] Test pyramid clearly explained with visual
- [ ] DO's and DON'Ts for each test type
- [ ] Coverage goals realistic and justified
- [ ] Test naming convention with examples
- [ ] Mocking strategy clear
- [ ] When to write tests guidance practical

### Testing
- Have engineers review and provide feedback
- Check if examples compile and run
- Verify coverage goals match team practices

---

## Prompt 10: Add Mermaid ERD to Database Schema

### Context
The current ASCII art schema diagram is functional but hard to read. A Mermaid ERD would render beautifully in GitHub and most doc viewers, making relationships clearer.

### Target File
`benchmarking/docs/06-database-schema.md`

### Prompt for Doc Writer Agent

```
Enhance benchmarking/docs/06-database-schema.md by replacing the ASCII schema diagram with a Mermaid Entity Relationship Diagram.

Find the "Schema Diagram" section (currently has ASCII art) and replace with:

## Schema Diagram

```mermaid
erDiagram
    benchmark_runs ||--o{ programmatic_scores : "has scores"
    benchmark_runs ||--o{ benchmark_grading : "has gradings"
    test_cases ||--o{ programmatic_scores : "used in"
    test_cases ||--o{ benchmark_grading : "graded for"

    benchmark_runs {
        text benchmark_id PK "Unique run identifier"
        text status "running|completed|failed|partial"
        integer total_tasks "Total test cases in run"
        integer stage1_complete "Execution completed"
        integer stage1_failed "Execution failed"
        integer stage2_complete "Verification completed"
        timestamp created_at
        timestamp updated_at
    }

    test_cases {
        text test_id PK "Unique test identifier"
        text task_description "Human-readable task"
        text spreadsheet_template_file "GCS path to input"
        text golden_file "GCS path to expected output"
        text golden_diff "Description of expected changes"
        jsonb reference_data_files "Array of supplementary files"
        jsonb tags "Array of categorization tags"
        timestamp created_at
        timestamp updated_at
    }

    programmatic_scores {
        serial score_id PK
        text benchmark_id FK "References benchmark_runs"
        text task_id "Task identifier"
        integer run_number "Run number (0-indexed)"
        numeric score "Score 0.00-10.00"
        text verification_type "Verifier used"
        text golden_reason "AI explanation"
        text annotated_output_file "GCS path to diff"
        integer execution_time_ms
        timestamp created_at
    }

    benchmark_grading {
        serial item_id PK
        text benchmark_id FK "References benchmark_runs"
        text task_id "Task identifier"
        integer run_number "Run number (0-indexed)"
        text tester_name "Email of grader"
        jsonb tags "Tags from test case"
        integer tabs_graded "Number of sheets graded"
        numeric accuracy_completeness_score "0-10"
        numeric accuracy_cell_contents_score "0-10"
        numeric accuracy_cell_placement_score "0-10"
        text accuracy_comments
        numeric format_column_widths_score "0-10"
        numeric format_alignment_score "0-10"
        numeric format_decimal_places_score "0-10"
        numeric format_colors_score "0-10"
        numeric format_negative_numbers_score "0-10"
        numeric format_thousands_separator_score "0-10"
        text format_comments
        timestamp created_at
        timestamp updated_at
    }
```

**Diagram Explanation:**

- **||--o{** : One-to-many relationship (one run has many scores)
- **PK** : Primary key
- **FK** : Foreign key
- **jsonb** : PostgreSQL JSON type for flexible data

**Key relationships:**
1. One `benchmark_run` can have many `programmatic_scores` (one per task × verification)
2. One `benchmark_run` can have many `benchmark_grading` records (one per task × grader)
3. One `test_case` can appear in many `programmatic_scores` (reused across runs)
4. One `test_case` can have many `benchmark_grading` records (graded multiple times)

**Note:** Mermaid diagrams render automatically in GitHub and many documentation viewers. If your viewer doesn't support Mermaid, the ASCII diagram is still available below as a fallback.

Also update the Table of Contents to mention "Mermaid ERD" instead of just "Schema Diagram".
```

### Acceptance Criteria
- [ ] Mermaid ERD syntax is valid
- [ ] All 4 tables included with correct fields
- [ ] Relationships clearly show cardinality
- [ ] Diagram explanation added
- [ ] ASCII diagram kept as fallback
- [ ] Table of Contents updated

### Testing
- Verify Mermaid renders correctly in GitHub
- Check rendering in VS Code with Mermaid extension
- Validate all relationships match actual database schema

---

## Execution Checklist

### Day 1: Planning
- [ ] Review prompts for any missing terms
- [ ] Identify engineers to provide feedback
- [ ] Set up Mermaid preview environment

### Day 2: Glossary & Philosophy
- [ ] Run Prompt 8 (Glossary)
- [ ] Review with team for missing terms
- [ ] Run Prompt 9 (Testing Philosophy)
- [ ] Senior engineer review

### Day 3: ERD & Integration
- [ ] Run Prompt 10 (Mermaid ERD)
- [ ] Verify rendering in multiple viewers
- [ ] Update README.md links
- [ ] Update execution-tracker.md

### End of Week 3: Final Review
- [ ] All 3 prompts completed
- [ ] Links verified throughout docs
- [ ] Engineer feedback incorporated
- [ ] Documentation version bumped to 1.1

---

## Success Metrics

**Immediate (Week 3):**
- All 3 prompts completed
- Glossary has 50+ terms defined
- Mermaid ERD renders correctly

**30 Days:**
- 75% reduction in "what does X mean?" questions
- Engineers reference testing philosophy in code reviews
- Database schema easier to understand per feedback

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Glossary becomes outdated | Low | Quarterly review process |
| Testing philosophy conflicts with current practices | Medium | Review with senior engineers first |
| Mermaid not supported in all viewers | Low | Keep ASCII diagram as fallback |

---

## Next Steps After Completion

1. Documentation v1.1 complete
2. Gather metrics on Slack question reduction
3. Plan quarterly documentation review
4. Consider adding video walkthroughs for key workflows

---

**Questions? Contact #engineering-docs**
