# Verification System Guide

**Last Updated:** 2025-01-20
**Target Audience:** Product Engineers, ML Researchers

---

## Table of Contents

1. [Overview](#overview)
2. [Verification Architecture](#verification-architecture)
3. [Verification Types](#verification-types)
4. [WorkbookProxy](#workbookproxy)
5. [Core Verification Pipeline](#core-verification-pipeline)
6. [AI Summary Generation](#ai-summary-generation)
7. [Creating Custom Verifiers](#creating-custom-verifiers)
8. [Testing Verifiers](#testing-verifiers)

---

## Overview

The verification system is the heart of the benchmarking platform, responsible for automatically scoring how well the AI agent completed a task. It compares three Excel workbooks:

1. **Input Workbook** - Initial state before agent ran
2. **Golden Workbook** - Expected output (ground truth)
3. **Agent Workbook** - Actual output from agent

### Key Features

- **Multiple Verification Strategies** - 7 specialized verifiers for different task types
- **Unified Interface** - All verifiers follow same contract
- **AI-Enhanced** - Claude generates human-readable explanations
- **Fast** - Optimized for large Excel files with 1000+ cells
- **Extensible** - Easy to add new verification strategies

### Scoring Scale

All verifiers return a score between **0.0 and 10.0**:

| Score Range | Meaning |
|-------------|---------|
| 9.0 - 10.0 | Excellent - Nearly perfect match |
| 7.0 - 8.9 | Good - Minor differences |
| 5.0 - 6.9 | Acceptable - Some errors |
| 3.0 - 4.9 | Poor - Major errors |
| 0.0 - 2.9 | Failed - Incorrect or incomplete |

---

## Verification Architecture

```
┌────────────────────────────────────────────────────────────┐
│  run_programmatic_verification_impl()                      │
│  (Entry point from Modal)                                  │
└────────────────────┬───────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────┐
│  core_verification()                                       │
│  (Pure function - no side effects)                         │
│  ┌──────────────────────────────────────────────────┐     │
│  │ 1. Load workbooks via WorkbookProxy             │     │
│  │ 2. Determine verification type from tags        │     │
│  │ 3. Load verifier function                       │     │
│  │ 4. Run verification                             │     │
│  │ 5. Return VerificationResult                    │     │
│  └──────────────────────────────────────────────────┘     │
└────────────────────┬───────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────┐
│  add_ai_summary_to_result()                               │
│  (Generate human-readable explanation via Claude)          │
└────────────────────┬───────────────────────────────────────┘
                     │
                     ▼
┌────────────────────────────────────────────────────────────┐
│  save_programmatic_verification()                          │
│  (Persist to PostgreSQL + Ocean)                          │
└────────────────────────────────────────────────────────────┘
```

### Data Flow

```
Input Files (GCS paths)
        ↓
WorkbookProxy (unified interface)
        ↓
Verifier Selection (by tags)
        ↓
Verification Logic (compare cells, formulas, etc.)
        ↓
Raw Score + Reason
        ↓
AI Enhancement (Claude summary)
        ↓
VerificationResult (with annotated output)
        ↓
Database + Ocean Storage
```

---

## Verification Types

### 1. Accuracy Verifier (Default)

**File:** `verifier_definitions/verifier_accuracy.py`

**When to Use:** General-purpose verification for most tasks

**Logic:**
- Cell-by-cell comparison between golden and agent output
- Numeric tolerance (0.01 for float comparison)
- Formula equivalence checking
- Handles merged cells
- Ignores styling differences

**Score Calculation:**
```python
score = (matching_cells / total_cells) * 10
```

**Example:**
```python
# Golden: A1=100, A2=200, A3=300
# Agent:  A1=100, A2=201, A3=300
# Score: 2/3 * 10 = 6.67 (one cell differs by 1)
```

**Tags:** Default (no specific tag needed)

---

### 2. SpreadsheetBench Verifier

**File:** `verifier_definitions/verifier_spreadsheetbench.py`

**When to Use:** Benchmarks from SpreadsheetBench dataset

**Logic:**
- Loads expected ranges from `spreadsheetbench_dataset.json`
- Only compares cells specified in benchmark definition
- Supports partial range matching
- Handles edge cases (empty cells, formulas)

**Score Calculation:**
```python
# From benchmark definition: check specific ranges
# Example: Sheet1!A1:C10, Sheet2!B5:D8
score = (matching_ranges / total_ranges) * 10
```

**Example:**
```json
// spreadsheetbench_dataset.json
{
  "test_ssb_001": {
    "ranges": ["Sheet1!A1:C10"],
    "golden_cells": ["Sheet1!A1", "Sheet1!B5"],
    "tolerance": 0.01
  }
}
```

**Tags:** `spreadsheet_benchmark`

---

### 3. Root Cause Verifier

**File:** `verifier_definitions/verifier_root_cause.py`

**When to Use:** Testing error handling and debugging

**Logic:**
- Checks for specific error patterns
- Validates error messages
- Confirms agent identified root cause
- Verifies corrective actions

**Score Calculation:**
```python
if error_correctly_identified:
    score = 10.0
elif partial_identification:
    score = 5.0
else:
    score = 0.0
```

**Tags:** `root_cause`

---

### 4. Placement Verifier

**File:** `verifier_definitions/verifier_placement.py`

**When to Use:** Testing data placement accuracy

**Logic:**
- Checks if data is in correct location
- Allows flexibility in exact cell position within range
- Validates table structure

**Score Calculation:**
```python
# Data in correct general area = full score
# Data exists but wrong location = partial score
# Data missing = zero score
```

**Tags:** `placement`

---

### 5. Overwriting Verifier

**File:** `verifier_definitions/verifier_overwriting.py`

**When to Use:** Ensuring agent doesn't overwrite existing data

**Logic:**
- Compares input vs agent output
- Identifies cells that changed
- Checks if changes were intentional (vs overwriting)

**Score Calculation:**
```python
unintended_overwrites = count_overwrites(input_wb, agent_wb, allowed_cells)
score = max(0, 10 - unintended_overwrites)
```

**Tags:** `overwriting`

---

### 6. Hardcodes Verifier

**File:** `verifier_definitions/verifier_hardcodes.py`

**When to Use:** Detecting hardcoded values vs formulas

**Logic:**
- Checks if agent used formulas vs literal values
- Compares with golden file's formula usage
- Penalizes hardcoding when formulas expected

**Score Calculation:**
```python
hardcoded_cells = count_hardcodes(agent_wb, golden_wb)
score = max(0, 10 - hardcoded_cells)
```

**Tags:** `hardcodes`

---

### 7. Fallback Verifier

**File:** `verifier_definitions/fallback_verifier.py`

**When to Use:** When no specific verifier matches

**Logic:**
- Vectorized pandas-based comparison
- Fast but less accurate than specialized verifiers
- Generic cell-by-cell matching

**Score Calculation:**
```python
# Fast comparison using pandas
score = (matching_cells / total_cells) * 10
```

**Tags:** Used automatically if no other verifier matches

---

## WorkbookProxy

**File:** `programmatic_verification/workbook_proxy.py`

### Purpose

Unified interface for reading Excel files from multiple sources:
- Local files
- GCS (Google Cloud Storage)
- In-memory file objects

Supports multiple backends:
- **OpenPyXL** - Full feature support, slower
- **Calamine** - Fast read-only, limited features

### API

```python
from programmatic_verification.workbook_proxy import WorkbookProxy

# Load from GCS
wb = WorkbookProxy("gs://bucket/file.xlsx")

# Load from local file
wb = WorkbookProxy("/path/to/file.xlsx")

# Get cell value
value = wb.get_cell("Sheet1", "A1")  # Returns "100" or 100

# Get cell formula
formula = wb.get_formula("Sheet1", "A1")  # Returns "=B1+C1"

# Get all cells in sheet
cells = wb.get_all_cells("Sheet1")  # Returns list of (row, col, value)

# Get specific range
range_data = wb.get_range("Sheet1", "A1:C10")

# Get sheet names
sheets = wb.get_sheet_names()  # Returns ["Sheet1", "Sheet2"]

# Check if cell exists
exists = wb.has_cell("Sheet1", "A1")

# Close workbook
wb.close()
```

### Implementation Details

```python
class WorkbookProxy:
    def __init__(self, file_path: str, backend: str = "openpyxl"):
        """
        Args:
            file_path: Path to Excel file (local or GCS)
            backend: "openpyxl" or "calamine"
        """
        if file_path.startswith("gs://"):
            self.file_path = self._download_from_gcs(file_path)
        else:
            self.file_path = file_path

        if backend == "openpyxl":
            self.workbook = openpyxl.load_workbook(self.file_path, data_only=False)
        elif backend == "calamine":
            self.workbook = CalamineWorkbook(self.file_path)

    def get_cell(self, sheet_name: str, cell_address: str) -> Any:
        """Get cell value (evaluated)."""
        sheet = self.workbook[sheet_name]
        cell = sheet[cell_address]
        return cell.value

    def get_formula(self, sheet_name: str, cell_address: str) -> str | None:
        """Get cell formula (if any)."""
        sheet = self.workbook[sheet_name]
        cell = sheet[cell_address]
        return getattr(cell, 'formula', None)
```

### Performance Optimization

```python
# Bad - repeated calls
for i in range(1000):
    value = wb.get_cell("Sheet1", f"A{i}")

# Good - bulk read
all_cells = wb.get_all_cells("Sheet1")
values = {f"A{row}": value for row, col, value in all_cells if col == 1}
```

---

## Core Verification Pipeline

**File:** `programmatic_verification/verification_core.py`

### Main Function

```python
def core_verification(input_data: VerificationInput) -> VerificationResult:
    """
    Run programmatic verification (pure function).

    Args:
        input_data: Contains file paths, tags, golden_diff

    Returns:
        VerificationResult with score and metadata
    """
    # 1. Load workbooks
    input_wb = WorkbookProxy(input_data.input_file)
    golden_wb = WorkbookProxy(input_data.golden_file)
    agent_wb = WorkbookProxy(input_data.agent_output_file)

    # 2. Determine verification type from tags
    verification_type = determine_verification_type(input_data.tags)

    # 3. Load verifier function
    verify_func = load_verifier_by_id(verification_type)

    # 4. Run verification
    score, reason = verify_func(
        input_wb,
        golden_wb,
        agent_wb,
        input_data.golden_diff
    )

    # 5. Build result
    return VerificationResult(
        score=score,
        reason=reason,
        verification_type=verification_type,
        execution_time_ms=elapsed_time,
        ...
    )
```

### Verification Type Selection

```python
def determine_verification_type(tags: list[str]) -> str:
    """
    Determine which verifier to use based on tags.

    Priority order:
    1. spreadsheet_benchmark → verifier_spreadsheetbench
    2. root_cause → verifier_root_cause
    3. placement → verifier_placement
    4. overwriting → verifier_overwriting
    5. hardcodes → verifier_hardcodes
    6. default → verifier_accuracy
    """
    if "spreadsheet_benchmark" in tags:
        return "spreadsheetbench"
    elif "root_cause" in tags:
        return "root_cause"
    elif "placement" in tags:
        return "placement"
    elif "overwriting" in tags:
        return "overwriting"
    elif "hardcodes" in tags:
        return "hardcodes"
    else:
        return "accuracy"  # Default
```

---

## AI Summary Generation

**File:** `programmatic_verification/verification_core.py::add_ai_summary_to_result()`

### Purpose

Generate human-readable explanations of verification scores using Claude API.

### Process

```
1. Collect verification context:
   - Task description
   - Golden diff (expected changes)
   - Score and reason from verifier
   - Sample cell differences

2. Build prompt for Claude:
   - Task: "Create income statement"
   - Expected: "Revenue in B2, expenses in B3-B5"
   - Score: 7.5
   - Issues: "B4 has hardcoded value instead of formula"

3. Call Claude API:
   - Model: claude-3-5-sonnet
   - Temperature: 0.0 (deterministic)
   - Max tokens: 500

4. Parse response:
   - Extract summary (2-3 sentences)
   - Add to VerificationResult.golden_reason
```

### Example Output

**Input:**
```python
score = 7.5
reason = "Agent output has correct structure but 2 cells have incorrect formulas"
golden_diff = "Expected: Income statement with revenue in B2, expenses in B3-B5"
```

**AI Summary:**
```
The agent successfully created the income statement structure with revenue
and expenses in the correct locations. However, two expense cells (B4, B5)
use hardcoded values instead of formulas, resulting in a 7.5/10 score.
The overall accuracy is good but formula usage needs improvement.
```

---

## Creating Custom Verifiers

### Step-by-Step Guide

#### 1. Create Verifier File

```bash
cd benchmarking/programmatic_verification/verifier_definitions/
touch verifier_my_custom.py
```

#### 2. Implement Verification Function

```python
from programmatic_verification.workbook_proxy import WorkbookProxy

def verify_my_custom(
    input_wb: WorkbookProxy,
    golden_wb: WorkbookProxy,
    agent_wb: WorkbookProxy,
    golden_diff: str
) -> tuple[float, str]:
    """
    Custom verification logic.

    Args:
        input_wb: Initial workbook state
        golden_wb: Expected output
        agent_wb: Agent-generated output
        golden_diff: Description of expected changes

    Returns:
        (score, reason) where score is 0.0-10.0
    """
    score = 0.0
    reasons = []

    try:
        # Your verification logic here

        # Example: Check specific cell
        golden_value = golden_wb.get_cell("Sheet1", "A1")
        agent_value = agent_wb.get_cell("Sheet1", "A1")

        if golden_value == agent_value:
            score += 5.0
            reasons.append("A1 matches")
        else:
            reasons.append(f"A1 mismatch: expected {golden_value}, got {agent_value}")

        # Example: Check formula
        golden_formula = golden_wb.get_formula("Sheet1", "B1")
        agent_formula = agent_wb.get_formula("Sheet1", "B1")

        if golden_formula == agent_formula:
            score += 5.0
            reasons.append("B1 formula matches")
        else:
            reasons.append(f"B1 formula differs")

    except Exception as e:
        score = 0.0
        reasons.append(f"Verification error: {str(e)}")

    reason = "; ".join(reasons)
    return score, reason
```

#### 3. Register Verifier

```python
# In verifier_definitions/__init__.py
from .verifier_my_custom import verify_my_custom

VERIFIERS = {
    "accuracy": verify_accuracy,
    "spreadsheetbench": verify_spreadsheet_benchmark,
    "root_cause": verify_root_cause,
    "placement": verify_placement,
    "overwriting": verify_overwriting,
    "hardcodes": verify_hardcodes,
    "my_custom": verify_my_custom,  # Add this
    "fallback": verify_fallback,
}
```

#### 4. Update Tag Mapping

```python
# In verification_core.py::determine_verification_type()
def determine_verification_type(tags: list[str]) -> str:
    if "my_custom" in tags:
        return "my_custom"
    # ... rest of logic
```

#### 5. Create Test Cases

```python
# In programmatic_verification/tests/test_my_custom.py
import pytest
from programmatic_verification.verifier_definitions.verifier_my_custom import verify_my_custom
from programmatic_verification.workbook_proxy import WorkbookProxy

def test_verify_my_custom_perfect_match():
    """Test perfect match scenario."""
    input_wb = WorkbookProxy("test_data/input.xlsx")
    golden_wb = WorkbookProxy("test_data/golden.xlsx")
    agent_wb = WorkbookProxy("test_data/golden.xlsx")  # Same as golden

    score, reason = verify_my_custom(input_wb, golden_wb, agent_wb, "")

    assert score == 10.0
    assert "matches" in reason

def test_verify_my_custom_partial_match():
    """Test partial match scenario."""
    input_wb = WorkbookProxy("test_data/input.xlsx")
    golden_wb = WorkbookProxy("test_data/golden.xlsx")
    agent_wb = WorkbookProxy("test_data/partial.xlsx")

    score, reason = verify_my_custom(input_wb, golden_wb, agent_wb, "")

    assert 0.0 < score < 10.0
    assert "mismatch" in reason or "differs" in reason

def test_verify_my_custom_no_match():
    """Test no match scenario."""
    input_wb = WorkbookProxy("test_data/input.xlsx")
    golden_wb = WorkbookProxy("test_data/golden.xlsx")
    agent_wb = WorkbookProxy("test_data/wrong.xlsx")

    score, reason = verify_my_custom(input_wb, golden_wb, agent_wb, "")

    assert score == 0.0
```

---

## Testing Verifiers

### Unit Testing

```bash
# Run all verification tests
python -m pytest programmatic_verification/tests/ -v

# Run specific verifier tests
python -m pytest programmatic_verification/tests/test_my_custom.py -v

# Run with coverage
python -m pytest programmatic_verification/tests/ --cov=programmatic_verification
```

### Integration Testing

```python
# Test end-to-end verification
from programmatic_verification.verification_core import core_verification
from programmatic_verification.verification_core import VerificationInput

input_data = VerificationInput(
    input_file="gs://test-bucket/input.xlsx",
    golden_file="gs://test-bucket/golden.xlsx",
    agent_output_file="gs://test-bucket/output.xlsx",
    tags=["my_custom"],
    golden_diff="Expected changes description"
)

result = core_verification(input_data)

assert result.score >= 0.0
assert result.score <= 10.0
assert result.verification_type == "my_custom"
assert result.reason != ""
```

### Manual Testing via API

```bash
# Upload test files to GCS
gsutil cp input.xlsx gs://benchmark-data/test/
gsutil cp golden.xlsx gs://benchmark-data/test/
gsutil cp output.xlsx gs://benchmark-data/test/

# Create test case with your custom tag
curl -X POST $API_URL/tests -d '{
  "test_id": "test_my_custom_001",
  "task_description": "Test my custom verifier",
  "spreadsheet_template_file": "gs://benchmark-data/test/input.xlsx",
  "golden_file": "gs://benchmark-data/test/golden.xlsx",
  "tags": ["my_custom"]
}'

# Run benchmark
curl -X POST $API_URL/start-benchmark -d '{
  "request_id": "test_my_custom_run",
  "test_ids": ["test_my_custom_001"]
}'

# Check score
curl $API_URL/scores/test_my_custom_run
```

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [04-development-guide.md](./04-development-guide.md) - Development best practices
- [06-database-schema.md](./06-database-schema.md) - Database schema

---

**Questions?** Contact the ML team or file an issue.
