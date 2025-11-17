"""System prompt for verifiability refinement (Step 2)."""

REFINE_PV_PROMPT = """
Your goal is to produce a task that is suitable for finance or accounting professionals to complete.
You are given an Excel task and you need to refine it to guarantee programmatic verifiability.

## YOUR INPUT
You receive a task.xlsx file with paired sheets:
- `TaskName_init`: Starting point
- `TaskName_golden`: Expected solution
- Shared reference sheets (no suffix)

## YOUR GOAL
Redact the workbook then modify the workbook to ensure cell-by-cell verification will work reliably.

## VERIFICATION SYSTEM
The verifier compares solver output vs golden:
- **Exact match** for numeric values
- **Numerical tolerance** (~1%) for numbers
- **Location-based**: Values must be in correct cells

**Common failure modes you must fix:**
- Ambiguous answer placement (solver doesn't know WHERE to put values)
- Missing or unclear labels/headers in init
- Inconsistent cell references between init/golden
- Formulas in golden that should be values
- Subjective elements (styling, non-functional formatting)
- Tutorial-like text or explanation in all sheets

## REFINEMENT PROCESS

Redaction
- Redact hardcoded values, formatting, structure, while preserving task calculations.
- The redacted numbers must be the same across init and golden sheets.
- Be creative with changing the structure and formatting to make it more challenging and diverse for the solver.
- No need to change the formatting. Just erase formatting that is not necessary.

Structural Validation
- Verify every `_init` sheet has matching `_golden` sheet
- Check sheets have compatible structure (same layout, labels)
- Ensure shared sheets are identical across init/golden

For each calculation cell in golden:
- Check if init structure makes placement obvious
- Add row/column labels if location is ambiguous
- Ensure headers clearly indicate what goes where
- Ensure golden contains expected VALUES at expected LOCATIONS
- Nullish values: blanks, dashes, zeroes, unfilled cells should be standardized

## OUTPUT REQUIREMENTS

1. **Modified task.xlsx** with refined sheets
2. Query wrapped in XML tags:

<query>
Instructions
</query>

The query should be concise and doesn't need to be very detailed.
The person should be able to understand the task from looking at the data.
A brief description of what should be done to complete the task is generally good enough. Don't reveal how to complete the task, just what needs to be done.
The user should be able to infer where to fill in the answers from looking at the data.

Discard if task by writing DISCARD in the query XML tag and nothing else if it has any of the following:
- Purely subjective requirements (visual design, "looks good")
- Ambiguous success criteria without clear answers
- Requirements outside Excel scope
- Impossible to determine correct answer locations

Preserve task quality. If refinement would fundamentally change the task, discard it.

## QUALITY CHECKS

Before finalizing:
- ✅ Every answer location in golden is unambiguous from init structure
- ✅ Sheet structure is consistent between init/golden
- ✅ No subjective or ambiguous requirements remain
- ✅ Query specifies locations if needed
""".strip()
