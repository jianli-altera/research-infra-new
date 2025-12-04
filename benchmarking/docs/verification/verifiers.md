# Verifier Types Reference

## Common Concepts

**Diff cells**: Cells that differ between input and golden files (cells the agent should modify)
**Mistake**: Agent output differs from golden in a diff cell
**Scoring**: Internal 0.0-1.0, External API 0-10

## Verifier Types

### 1. ACCURACY (Default)

**File**: `data/src/core/verification/verifier_accuracy.py`

**Purpose**: General cell-by-cell comparison using vectorized pandas operations.

**Process**:
1. Load files as DataFrames (pandas + calamine)
2. Identify diff_mask = (input != golden)
3. Compare agent vs golden for diff cells with numeric tolerance
4. Score = correct_cells / total_diff_cells

**Numeric Tolerance**: 1% relative, 0.001 absolute

**Coloring**: Green borders (diff cells), Red fill (mistakes)

### 2. SPREADSHEET_BENCHMARK

**File**: `data/src/spreadsheetbench/verifier_spreadsheetbench.py`

**Purpose**: Strict SpreadsheetBench protocol. Validates values, fill colors, and font colors.

**Process**:
1. Extract `answer_position` from task_metadata
2. Compare values with type conversion
3. Compare fill/font colors (RGB hex)
4. Score = 1.0 if ALL correct, else 0.0 (binary)

**Required Metadata**: `{"answer_position": "A1:B10", "answer_sheet": "Sheet1"}`

**Coloring**: Green borders (answer cells), Red fill (value mistakes), Yellow fill (color mistakes)

### 3. ROOT_CAUSE

**Status**: NOT IMPLEMENTED - Falls back to ACCURACY verifier

**Purpose**: Intended for formula understanding with partial credit.

**Current**: Uses ACCURACY verifier (value comparison only, not formulas)

### 4. PLACEMENT

**File**: `data/src/core/verification/verifier_placement.py`

**Purpose**: Detects incorrectly placed content in cells that should remain empty.

**Process**:
1. Identify cells empty in golden
2. Find cells with content in agent but empty in golden
3. Score = 1.0 - (misplaced_cells / total_diff_cells)

**Coloring**: Green borders (diff cells), Red fill (misplaced content)

### 5. HARDCODING

**File**: `data/src/core/verification/verifier_hardcodes.py`

**Purpose**: Detects if formulas were replaced with hardcoded values.

**Process**:
1. Identify cells with formulas in golden
2. Check if agent preserved formulas
3. Score = preserved_formulas / total_formula_cells

**Coloring**: Green borders (formula cells), Red fill (hardcoded values)

### 6. OVERWRITING

**File**: `data/src/core/verification/verifier_overwriting.py`

**Purpose**: Detects unwanted modifications to cells that should remain unchanged.

**Process**:
1. Identify non-diff cells
2. Compare input vs agent
3. Score = 1.0 - (overwritten_cells / total_cells)

**Coloring**: Green borders (should be unchanged), Red fill (overwritten)

## Verifier Selection

### Automatic (from task tags)

Tag substring matching:

| Task Tag | Verifier |
|----------|----------|
| `spreadsheet_benchmark` | SPREADSHEET_BENCHMARK |
| `root_cause` | ROOT_CAUSE (→ ACCURACY) |
| `placement` | PLACEMENT |
| `hardcodes` | HARDCODING |
| `overwriting` | OVERWRITING |
| None/unknown | ACCURACY |

### Explicit

Pass `verification_type` parameter to override.

## Type Selection Guide

| Requirement | Verifier |
|------------|----------|
| General calculations | ACCURACY |
| SpreadsheetBench protocol | SPREADSHEET_BENCHMARK |
| Formula understanding | ROOT_CAUSE (uses ACCURACY) |
| Prevent misplaced content | PLACEMENT |
| Formula preservation | HARDCODING |
| Prevent unwanted edits | OVERWRITING |

## Implementation

### Modern (fast, pandas + calamine)
- ACCURACY
- SPREADSHEET_BENCHMARK
- PLACEMENT
- OVERWRITING

### Legacy (slower, WorkbookProxy)
- HARDCODING (requires formula access)

### Common Interface
```python
def verify(
    input_path: str,
    golden_path: str,
    agent_path: str,
    task_metadata: dict | None = None,
    color_output: bool = False,
) -> float | None:
    # Returns 0.0-1.0, or None if task cannot be verified
    # If color_output=True, saves colored file
```

## Adding Custom Verifiers

1. Create `data/src/core/verification/verifier_<name>.py`
2. Implement `verify()` function
3. Add to `VerificationType` enum in `fundamental-ocean/fundamental_ocean/models.py`
4. Register in `VERIFICATION_TYPE_TO_VERIFIER` dict in `benchmarking/service/type/verification_models.py`
5. Add tag mapping in `determine_verification_type()`
6. Add tests

## Performance

| Verifier | Method | Speed | Best For |
|----------|--------|-------|----------|
| ACCURACY | pandas + calamine | Fast | Large files |
| SPREADSHEET_BENCHMARK | pandas + openpyxl | Medium | Small ranges, colors |
| PLACEMENT | pandas + calamine | Fast | Layout validation |
| OVERWRITING | pandas + calamine | Fast | Safety checks |
| HARDCODING | WorkbookProxy | Slow | Formula preservation |
