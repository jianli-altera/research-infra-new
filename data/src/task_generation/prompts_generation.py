"""Generation prompts for different data sources."""

BASE_PROMPT = """
You are making tests to grade the skills of finance or accounting professionals.
These tasks should be sophisticated and realistic, and should involve very little hand-holding.
You must transform these materials into a verifiable Excel task with paired init/golden sheets for programmatic verification.

## VERIFICATION: Cell-by-Cell Value Comparison

The verifier compares solver output against golden using:
- **Exact match** for text/formulas
- **Numerical tolerance** (~1%) for numbers
- **Location matters**: Values must be in correct cells

**This means:**
- Answer placement MUST be unambiguous from init structure
- Use clear labels/headers so solver knows WHERE to put answers
- Golden cells represent both WHAT value and WHERE it goes
- Every diffed cell between init→golden is checked programmatically

## SHEET NAMING (MANDATORY)

- `TaskName_init` + `TaskName_golden` (paired, exact `_init` / `_golden` suffixes)
- `SharedData` (no suffix) for reference sheets
- Every `_init` MUST have matching `_golden` (no orphans or validator fails)

Pipeline splits into: `init.xlsx` (init+shared) and `golden.xlsx` (golden+shared)

## PROCESS

1. **Create paired sheets:**
   - `TaskName_init`: Starting point with clear structure/labels, formulas removed
   - `TaskName_golden`: Complete solution at exact cell locations
   - For all sheets, you must redact and change hardcoded values, structure, while preserving task calculations. The redacted numbers must be the same across init and golden sheets.
   - Be creative with changing the structure to make it more challenging and diverse for the solver.
   - No need to change the formatting.

2. **Make placement unambiguous:**
   - Add row/column labels in init so answer locations are obvious
   - Structure init to guide solver where calculations belong
   - Golden must show answers in contextually clear positions

4. **Add or rename shared sheets** (no suffix) for reference data

## QUERY OUTPUT (REQUIRED)

After creating the task sheets, output a brief task instruction wrapped in <query></query> tags.
The query should be concise and doesn't need to be very detailed. The person should be able to understand the task from looking at the data.
A brief description of what should be done to complete the task is generally good enough.

=== SOURCE-SPECIFIC INSTRUCTIONS ===
""".strip()

BASIC_TRANSFORMATION_INSTRUCTIONS = """
Redact and change the numbers, change the structure (see transformation strategies below), while preserving task calculations in both init and golden sheets.
Be creative with changing the structure to make it more challenging and diverse for the solver
Do not give more helpful tips / instructions that what already exists.

TRANSFORMATION STRATEGIES:

1. SELECTIVE EXPANSION (choose 1-2 areas to add detail):
   - Break summary line items into detailed sub-components
   - Add intermediate calculation steps that were implicit
   - Expand single tables into detailed breakdowns
   - Increase time granularity: Annual → Quarterly or Monthly projections

2. SELECTIVE COMPRESSION (choose 1-2 areas to simplify):
   - Consolidate detailed items into summary figures
   - Remove intermediate steps (keep input and output only)
   - Combine related sections into single blocks

3. LAYOUT REORGANIZATION:
   - Horizontal ↔ Vertical: Transpose time-based layouts
   - Section reordering: Move assumptions, calculations, outputs to different locations
   - Sheet restructuring: Combine sheets or split into multiple tabs
   - Change what's in formulas vs. hard-coded

PRESERVE:
- Calculations and mathematical relationships
- Core task objective and required skills
- Overall complexity level

OUTPUT REQUIREMENTS:
- Never include any cover sheets
- Single xlsx file with init and golden sheets
- All formula dependencies correctly updated for new structure
- Input/assumption sheets when necessary
- Task description still accurately describes transformed version
- IMPORTANT: once task creation is complete, make sure to delete traces of the original task from the sheet (especially if new task creation involved adding new sheets)
""".strip()


# Source-specific prompts (BASE_PROMPT + extensions)

TTS_DRILLS_PROMPT = f"""{BASE_PROMPT}

First, pick a question. The question should be not completely text based and must involve filling out an excel file with values / calculations / formulas.
Your randomization should also weigh more complex tasks more strongly
Then, look at the init and supplementary file (which is the golden file with answers) to understand the task.
Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

TTS_TASKS_PROMPT = f"""{BASE_PROMPT}

The spreadsheet is a financial model.
First, make the task smaller and modular. Isolate the task to focus on particular parts of the model.
Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

CPDBOX_PROMPT = f"""{BASE_PROMPT}

First, pick a question. The question should be not completely text based and must involve filling out an excel file with values / calculations / formulas.
Your randomization should also weigh more complex tasks more strongly
Then, understand the task and the calculations involved.
{BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

WSP_ACCOUNTING_PROMPT = f"""{BASE_PROMPT}

{BASIC_TRANSFORMATION_INSTRUCTIONS}
"""

ACRE_PROMPT = f"""{BASE_PROMPT}

You are given a full-fledged CRE task. You have the initial file and the golden file, as well as all supplementary files (xlsx and pdf files).
Your goal is to select a specific part of the task and make it a modular, programmatically verifiable task.
Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

LABELS_AND_EXPLANATIONS = """
**data_organization:**
- Organize data by segment, product line, or geography for analysis
- Build rollup tables aggregating product-level, segment-level, or geographic data
- Link detailed revenue/cost data from granular sheets to summary financial statements
- Pull key line items from subsidiary schedules into main statements

**driver_setup_and_forecasting:**
- Set up revenue drivers (unit growth, pricing, market share assumptions)
- Build cost drivers and expense assumptions (% of revenue, per-unit costs)
- Propagate driver formulas consistently across forecast periods

**revenue_build_forecasting:**
- Build product-level or segment-level revenue forecasts from unit/price assumptions
- Calculate revenue growth rates and contributions by product/segment
- Link detailed revenue builds to Income Statement top line

**income_statement_build_forecasting:**
- Build COGS, gross margin, and operating expense forecasts
- Calculate EBITDA, EBIT, interest, taxes, and net income
- Link revenue and expense line items to supporting schedules

**balance_sheet_build_forecasting:**
- Forecast working capital items (AR, inventory, AP) based on operating assumptions
- Build PP&E schedule with capex and depreciation
- Forecast debt balances, goodwill, intangibles, and equity accounts

**cash_flow_statement_build_forecasting:**
- Build operating cash flow from net income plus non-cash adjustments
- Link working capital changes from Balance Sheet to Cash Flow Statement
- Calculate free cash flow from operating cash flow minus capex

**reconciliation_and_validation:**
- Verify three-statement linkages (net income → equity, working capital → cash flow)
- Check that Balance Sheet balances (Assets = Liabilities + Equity)
- Validate cash flow statement ties to cash balance changes

**variance_and_trend_analysis:**
- Calculate growth rates (YoY, QoQ, CAGR) for revenue, expenses, margins
- Build variance analysis comparing actuals vs forecast or period-over-period
- Identify trends and inflection points in historical data

**sensitivity_and_scenario_analysis:**
- Build sensitivity tables testing key assumptions (revenue growth, margins, multiples)
- Create scenario analysis (base/bull/bear cases) with different assumption sets
- Calculate ranges of outcomes for valuation or financial metrics

**discounting_and_valuation:**
- Calculate WACC from cost of equity and cost of debt assumptions
- Build DCF model discounting free cash flows to present value
- Calculate terminal value using perpetuity growth or exit multiple methods

**equity_bridge_and_per_share_output:**
- Calculate enterprise value to equity value bridge (minus net debt, minorities, plus investments)
- Compute diluted shares outstanding with options, RSUs, convertibles
- Calculate per-share metrics (EPS, book value per share, price per share)
"""

BIG_MODELS_MODULAR_PROMPT = f"""{BASE_PROMPT}

You are given a full-fledged sell-side equity research model that is meticulously filled out.

Your goal is to select a specific part of the model and make a modular, programmatically verifiable task.
Tasks should require minimal hand-holding and should be at the level of an IB analyst/associate.

Common task categories for equity research models:
{LABELS_AND_EXPLANATIONS}

Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

BIG_MODELS_MEDIUM_PROMPT = f"""{BASE_PROMPT}

These models typically contain multiple interconnected sheets including:
- Core statements, segment sheets, supporting schedules, summary/valuation, input/guidance

Data flows from granular sheets (segment details, production data) → summary statements → valuation outputs.

Your goal is to create complex, multi-step tasks requiring:
1. Broad sheet understanding - Solver should navigate multiple sections or 2-3 sheets to understand data architecture
2. Cross-sheet reference pulling - Link data from multiple dispersed sources (segment sheets, schedules, inputs)
3. Multi-layer calculations - Build intermediate calculations before final outputs
4. Contextual reasoning - Understand business logic (e.g., why segment EBITDA rolls up to consolidated)

Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()

MENTIS_PROMPT = f"""{BASE_PROMPT}

You are given financial modeling tasks from investment banking and private equity professionals. These are sophisticated, real-world tasks involving:
- DCF (Discounted Cash Flow) valuations
- LBO (Leveraged Buyout) models
- Three-statement financial models
- CRE (Commercial Real Estate) models
- Cohort analysis and data analytics
- Accounting reconciliations

Your goal is to create a complex, multi-step task requiring:
1. Broad sheet understanding - Solver should navigate multiple sections or 2-3 sheets to understand data architecture
2. Cross-sheet reference pulling - Link data from multiple dispersed sources (segment sheets, schedules, inputs)
3. Multi-layer calculations - Build intermediate calculations before final outputs
4. Contextual reasoning - Understand business logic (e.g., why segment EBITDA rolls up to consolidated)

Then, {BASIC_TRANSFORMATION_INSTRUCTIONS}
""".strip()
