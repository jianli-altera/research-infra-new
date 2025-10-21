# Verifier Types Reference

## Common Concepts

**Diff cells**: Cells that differ between input and golden files (cells the agent should modify)
**Mistake**: Agent output differs from golden in a diff cell
**Scoring**: Internal 0.0-1.0, External API 0-10

---

## 1. ACCURACY (Default)

**File**: `verifier_definitions/verifier_accuracy.py`

**Purpose**: General-purpose cell-by-cell comparison using vectorized pandas operations.

**Behavior**:
1. Loads files as DataFrames with pandas + calamine
2. Identifies diff_mask = (input != golden)
3. Compares agent vs golden for diff cells with numeric tolerance
4. Score = correct_cells / total_diff_cells

**Numeric Tolerance**:
- 1% relative for normal values
- 0.001 absolute for near-zero values

**Use Cases**: Default for most tasks, general calculations, data transformations

**Coloring**:
- Green borders: All diff cells
- Red fill: Mistakes

---

## 2. SPREADSHEET_BENCHMARK

**File**: `verifier_definitions/verifier_spreadsheetbench.py`

**Purpose**: Strict SpreadsheetBench protocol compliance. Validates values, fill colors, and font colors.

**Behavior**:
1. Extracts `answer_position` from task_metadata (e.g., "A1:B10")
2. Compares values with type conversion (datetime, time, float)
3. Compares fill colors (RGB hex)
4. Compares font colors (RGB hex)
5. Score = 1.0 if ALL correct, else 0.0 (binary)

**Required Metadata**:
```python
{
  "answer_position": "A1:B10",  # Required
  "answer_sheet": "Sheet1"      # Optional
}
```

**Use Cases**: SpreadsheetBench dataset, exact formatting validation

**Coloring**:
- Green borders: All answer_position cells
- Red fill: Value mistakes
- Yellow fill: Color/format mistakes

---

## 3. ROOT_CAUSE

**File**: `verifier_definitions/verifier_root_cause.py`

**Purpose**: Evaluates formula understanding. Accepts EITHER correct formula OR correct value (not both required).

**Behavior**:
1. Uses WorkbookProxy for formula + value access
2. For each diff cell with formula in golden:
   - Formula match: +0.33
   - Value match: +0.67
   - Cell score = formula_score + value_score
3. For plain value cells: 1.0 if values match
4. Score = average of all cell scores

**Scoring Examples**:
- Both correct: 0.33 + 0.67 = 1.0
- Only formula: 0.33
- Only value (hardcoded): 0.67
- Both wrong: 0.0

**Use Cases**: Root cause analysis, formula understanding, partial credit

**Coloring**:
- Green borders: Diff cells
- Yellow fill: Partial credit (formula OR value correct)
- Red fill: Both wrong

---

## 4. PLACEMENT

**File**: `verifier_definitions/verifier_placement.py`

**Purpose**: Detects incorrectly placed content in cells that should remain empty.

**Behavior**:
1. Identifies cells that are empty in golden
2. Finds cells with content in agent output but empty in golden
3. Score = 1.0 - (misplaced_cells / total_diff_cells)

**Use Cases**: Layout validation, preventing stray content, boundary checking

**Coloring**:
- Green borders: Diff cells
- Red fill: Misplaced cells (content where should be empty)

---

## 5. HARDCODING

**File**: `verifier_definitions/verifier_hardcodes.py`

**Purpose**: Detects if formulas were replaced with hardcoded values.

**Behavior**:
1. Identifies cells with formulas in golden
2. Checks if agent preserved formulas (any formula, not necessarily same)
3. Score = preserved_formulas / total_formula_cells

**Use Cases**: Formula preservation, dynamic calculation validation

**Coloring**:
- Green borders: Cells that should have formulas
- Red fill: Hardcoded values (formula replaced with value)

---

## 6. OVERWRITING

**File**: `verifier_definitions/verifier_overwriting.py`

**Purpose**: Detects unwanted modifications to cells that should remain unchanged.

**Behavior**:
1. Identifies non-diff cells (cells that should NOT change)
2. Compares input vs agent for non-diff cells
3. Finds overwritten cells
4. Score = 1.0 - (overwritten_cells / total_cells)

**Use Cases**: Preserving existing data, targeted edits only

**Coloring**:
- Green borders: Cells that should remain unchanged
- Red fill: Incorrectly overwritten cells

---

## 7. FALLBACK (Generic)

**File**: `verifier_definitions/fallback_verifier.py`

**Purpose**: Generic verifier used when no specific type matches or for unknown tasks.

**Behavior**:
1. Uses WorkbookProxy for comprehensive access
2. For each diff cell:
   - formula_score = 1.0 if formulas match else 0.0
   - value_score = 1.0 if values match else 0.0
   - cell_score = (formula_score + value_score) / 2
3. Score = average of all cell scores

**Use Cases**: Unknown task types, mixed requirements, debugging

**Coloring**:
- Green borders: Diff cells
- Red fill: Low scores (<0.5)
- Yellow fill: Partial scores (0.5-0.8)

---

## Verifier Selection

### Automatic Type Detection (from task tags)

| Task Tag | Verifier Type |
|----------|---------------|
| `spreadsheetbench` | SPREADSHEET_BENCHMARK |
| `root-cause` or `root_cause` | ROOT_CAUSE |
| `placement` | PLACEMENT |
| `hardcoding` or `hardcode` | HARDCODING |
| `overwriting` or `overwrite` | OVERWRITING |
| None or unknown | ACCURACY (default) |

### Explicit Type Selection

Pass `verification_type` parameter to override automatic detection.

---

## Type Selection Guide

| Task Requirement | Recommended Verifier |
|-----------------|---------------------|
| General calculations | ACCURACY |
| SpreadsheetBench protocol | SPREADSHEET_BENCHMARK |
| Formula understanding | ROOT_CAUSE |
| Prevent misplaced content | PLACEMENT |
| Formula preservation | HARDCODING |
| Prevent unwanted edits | OVERWRITING |
| Unknown/mixed | FALLBACK |

---

## Implementation Details

### Modern vs Legacy Verifiers

**Modern** (pandas + calamine - fast):
- ACCURACY
- SPREADSHEET_BENCHMARK

**Legacy** (WorkbookProxy - slower, full access):
- ROOT_CAUSE
- HARDCODING
- FALLBACK
- PLACEMENT
- OVERWRITING

### Common Interface

All verifiers implement:
```python
def verify(input_path: str, golden_path: str, agent_path: str, task_metadata: dict) -> tuple[float, str]:
    # Returns (score 0.0-1.0, annotated_output_path)
```

### Registry Location

`programmatic_verification/verifier_models.py`:
- `VerificationType` enum
- `VERIFICATION_TYPE_TO_VERIFIER` dict mapping types to functions

---

## Adding Custom Verifiers

1. Create `verifier_definitions/verifier_<name>.py`
2. Implement `verify()` function with signature above
3. Add to `VerificationType` enum
4. Register in `VERIFICATION_TYPE_TO_VERIFIER` dict
5. Add tag mapping in `determine_verification_type()` if needed
6. Add tests in `tests/test_verification.py`

---

## Special Behaviors

### Type Conversion
- Handles datetime, time, float conversions automatically
- String fallback for incompatible types

### Tolerance
- Numeric comparisons use 1% relative + 0.001 absolute tolerance
- String comparisons are case-sensitive
- Formula comparisons are exact string match

### Edge Cases
- Empty cells vs cells with empty strings: Treated differently
- Formula cells with errors: Compared as-is (error values)
- Merged cells: Each cell in range treated independently
- Hidden cells: Included in comparison

### Score Normalization
- Internal: 0.0-1.0
- External API: Multiplied by 10.0 → 0-10
- Binary verifiers (SPREADSHEET_BENCHMARK): Only 0.0 or 1.0

---

## Performance Characteristics

| Verifier | Load Method | Speed | Best For |
|----------|-------------|-------|----------|
| ACCURACY | pandas | Fast | Large files, many cells |
| SPREADSHEET_BENCHMARK | pandas + openpyxl | Medium | Small answer ranges |
| ROOT_CAUSE | WorkbookProxy | Slow | Formula analysis |
| HARDCODING | WorkbookProxy | Slow | Formula preservation |
| PLACEMENT | WorkbookProxy | Slow | Layout validation |
| OVERWRITING | WorkbookProxy | Slow | Safety checks |
| FALLBACK | WorkbookProxy | Slow | Comprehensive checks |

**Optimization tip**: Use ACCURACY for large files when possible.
