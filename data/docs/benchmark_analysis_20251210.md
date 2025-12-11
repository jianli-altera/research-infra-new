# Benchmark Task Analysis Report
**Date**: December 10, 2025
**Benchmark IDs Analyzed**:
- v21: `benchmark_20251210_156d09da`
- v23: `benchmark_20251210_d6086d8c`
- Deterministic Analysis: `benchmark_20251211_ca2a2fcf`

---

## Executive Summary

Analysis of 65+ benchmark tasks for the shortcut.ai Excel agent revealed:

| Category | Count | Action |
|----------|-------|--------|
| Deterministic (Good for Benchmark) | 56 | Keep |
| Partially Deterministic | 7 | Review prompts |
| Unknown/Need Investigation | 3 | Manual review |
| Consistently Failing (0-5% accuracy) | 5 | Investigate agent, not task |
| High Cross-Version Variance | 11 | Monitor |

**Key Finding**: Many low-scoring tasks are actually DETERMINISTIC - the agent is failing to execute correctly, not because the task is ambiguous. These are valuable benchmark tasks.

---

## Methodology: Determining Task Determinism

### The Problem

Benchmark tasks may have low or variable scores for two reasons:
1. **Task is ambiguous** - multiple valid interpretations lead to different outputs
2. **Agent is failing** - task is clear but agent makes execution errors

We need to distinguish between these to know whether to fix the task or fix the agent.

### The Approach: Agent Self-Evaluation

To systematically assess whether benchmark tasks are deterministic and programmatically verifiable:

**Step 1: Modify task prompts**

Prepend this instruction to each task prompt:
> "First, complete this task according to the below prompt. Then, confirm whether or not this task is deterministic and programmatically verifiable given the init state, the attached golden file, and the attached prompt."

**Step 2: Run a benchmark with modified prompts**

Run the benchmark as usual. The agent will:
1. Complete the task normally
2. Create a new sheet called "Deterministic-Analysis" in its output
3. Write an analysis including:
   - ANSWER: DETERMINISTIC / PARTIALLY DETERMINISTIC / NOT DETERMINISTIC
   - DETERMINISTIC ELEMENTS: list of clear, verifiable aspects
   - NON-DETERMINISTIC / AMBIGUOUS ELEMENTS: list of unclear aspects
   - VERIFIABILITY ASSESSMENT: overall evaluation

**Step 3: Extract verdicts from metadata**

After the benchmark completes, the analysis is stored in the run metadata JSON files:
- Location: `_run_metadata_v23_<task_name>_vrichardtesting.json`
- The agent's setCell commands contain the analysis text
- Search for patterns like "ANSWER: DETERMINISTIC" or "PARTIALLY DETERMINISTIC" in the raw file content

**Step 4: Classify tasks**

Parse each metadata file and extract the verdict:
- Look for "ANSWER:" followed by DETERMINISTIC, PARTIALLY DETERMINISTIC, or NOT DETERMINISTIC
- Also check for phrases like "task is NOT fully deterministic" or "task is DETERMINISTIC"
- Tasks where no verdict can be extracted are marked UNKNOWN

### Why This Works

- The agent has access to init file, golden file, and prompt during evaluation
- It can identify ambiguities that humans might miss (e.g., multiple valid formula approaches)
- Self-evaluation happens AFTER task completion, so agent understands the full context
- Verdicts are generally consistent across similar task types

### Limitations

- Agent may be overly optimistic about determinism (tends to say DETERMINISTIC when unsure)
- Some analysis is embedded in non-standard formats and may not be extracted
- Does not capture all edge cases in verification logic
- Requires one additional benchmark run with modified prompts

---

## Part 1: Score-Based Analysis (v21 vs v23)

This analysis compares verification scores across two benchmark runs to identify problematic tasks.

### 1.1 Consistently Failing Tasks (accuracy < 10% both versions)

| Task | v21 | v23 | Deterministic? | Recommendation |
|------|-----|-----|----------------|----------------|
| `ipo_valuation_full_task2` | 0.0% | 0.0% | YES | Investigate agent failure |
| `bonds_callsputs_simple` | 2.2% | 3.1% | YES | Investigate agent failure |
| `revenues_cohort_analysis` | 4.9% | 4.9% | YES | Investigate agent failure |
| `privateco_turn9_creation` | 0.0% | 7.1% | YES | Investigate agent failure |
| `privateco_turn7_creation` | 4.2% | 3.1% | UNKNOWN | Manual review needed |

**Analysis**: These tasks have 0% placement scores, meaning the agent puts output in wrong locations. The tasks themselves are deterministic - the agent is failing at basic execution.

### 1.2 High Cross-Version Variance (|delta| > 25%)

| Task | v21 | v23 | Delta | Deterministic? |
|------|-----|-----|-------|----------------|
| `target_corporation_annual_report` | 99.2% | 8.5% | -90.7% | YES |
| `cre_waterfall_2` | 0.0% | 84.3% | +84.3% | YES |
| `cre_waterfall` | 96.3% | 14.0% | -82.3% | YES |
| `bond_refi` | 0.0% | 73.6% | +73.6% | PARTIAL |
| `debt_equity_model_task4` | 22.0% | 83.4% | +61.4% | YES |
| `ipo_valuation_full_alt_model_task6` | 100% | 55.0% | -45.0% | PARTIAL |
| `debt_equity_model_full_task5` | 54.4% | 14.1% | -40.3% | YES |
| `googlemeta_combination_turn9_creation` | 47.9% | 81.4% | +33.5% | UNKNOWN |
| `lbo_model_60min_is_revenue_cf_only` | 85.2% | 54.8% | -30.4% | YES |
| `extracting_historicals_pdf_deere` | 95.8% | 67.8% | -28.0% | YES |
| `googlemeta_combination_turn7_creation` | 58.5% | 32.0% | -26.5% | YES |

**Analysis**: Large variance doesn't necessarily mean bad tasks. Most are DETERMINISTIC - the variance comes from agent behavior differences, not task ambiguity.

### 1.3 Intra-Version Variance (v21 only - 2 runs available)

| Task | Run 0 | Run 1 | Delta |
|------|-------|-------|-------|
| `googlemeta_combination_turn9_creation` | 47.9% | 6.7% | **41.2%** |
| `privateco_turn6_creation` | 50.6% | 47.1% | 3.5% |

**`googlemeta_combination_turn9_creation`** shows concerning intra-run variance. This task needs investigation.

### 1.4 Structural Issues (Placement = 0%)

| Task | Accuracy | Placement | Issue |
|------|----------|-----------|-------|
| `googlemeta_combination_turn4_creation` | 35% | 0% | Agent doesn't know where to put output |
| `privateco_turn7_creation` | 3-4% | 0% | Agent doesn't know where to put output |
| `googlemeta_combination_turn7_correction` (v23) | 53% | 0% | Agent doesn't know what to correct |

---

## Part 2: Deterministic Analysis Results

The agent analyzed each task and assessed whether it's deterministic and programmatically verifiable.

### 2.1 Summary

| Verdict | Count |
|---------|-------|
| DETERMINISTIC | 56 |
| PARTIALLY DETERMINISTIC | 7 |
| UNKNOWN | 3 |

### 2.2 Deterministic Tasks (56) - KEEP IN BENCHMARK

These tasks have clear inputs, expected outputs, and verifiable formulas:

- bonds_callsputs_simple
- cashflow_breakeven_projections
- cre_analysis_cashflows
- cre_analysis_mf
- cre_waterfall
- cre_waterfall_2
- debt_equity_model_full_task5
- debt_equity_model_task1
- debt_equity_model_task3
- debt_equity_model_task4
- extracting_historicals_overwrite_all_pdf_deere
- extracting_historicals_overwrite_is_pdf_deere
- extracting_historicals_pdf_deere
- googlemeta_combination_turn1_creation
- googlemeta_combination_turn2_creation
- googlemeta_combination_turn3_correction
- googlemeta_combination_turn4_creation
- googlemeta_combination_turn7_correction
- googlemeta_combination_turn7_creation
- googlemeta_combination_turn8_creation
- googlemeta_combination_turn10_creation
- ipo_valuation_comps_only
- ipo_valuation_full_alt_model_task7
- ipo_valuation_full_fo_comps_task14
- ipo_valuation_full_fo_model_task12
- ipo_valuation_full_fo_model_task13
- ipo_valuation_full_task2
- is_only_30_min_3_statements_model
- knowbe4_precedent_transactions_valuation
- lbo_60min
- lbo_90min
- lbo_model_60min_is_revenue_cf_only
- liability_calculations
- lonepeak_medium2
- payout_structure_math
- pinterest_pdf_historicals
- pivot_table_simulations
- privateco_turn1_creation
- privateco_turn2_creation
- privateco_turn4_correction
- privateco_turn5_creation
- privateco_turn6_creation
- privateco_turn7_correction
- privateco_turn8_creation
- privateco_turn9_creation
- privateco_turn10_creation
- revenues_cohort_analysis
- roblox_quarterly_kpis
- simple_monthly_cohort_analysis
- target_corporation_annual_report
- templating_easy_peter
- tesla_ev_bridge
- uber_valuation_model
- valuation_dental_test_1
- valuation_dental_test_2
- working_capital_sn

### 2.3 Partially Deterministic Tasks (7) - REVIEW PROMPTS

| Task | Issues Identified |
|------|-------------------|
| `12_month_projection_only_advanced_financial_model_10_year` | Working capital changes impact opening balances, reconciliation gaps |
| `agios_fy22_fy29_cash_burn` | Sign conventions for expenses unclear, driver formula interpretation varies, historical average formulas |
| `bond_refi` | Day count conventions vary (30/360 vs Actual/365), multiple valid YTM approximations, N/A placement subjective |
| `bs_only_60min_3_statements_model` | PIK interest timing ambiguous, shareholder loan handling unclear |
| `ipo_valuation_full_alt_model_task6` | Pricing discount calculation has multiple valid approaches |
| `ipo_valuation_full_task5` | IPO mechanics require interpretation, price per share formula derivation varies |
| `real_estate_investment_different_analysis` | Some non-deterministic/ambiguous aspects in analysis |

**Recommended Actions**:
1. Add explicit day count convention to bond tasks
2. Clarify sign conventions for expenses in prompts
3. Specify exact formula approaches where multiple are valid
4. Define N/A placement rules explicitly

### 2.4 Unknown Tasks (3) - MANUAL REVIEW NEEDED

| Task | Notes |
|------|-------|
| `debt_equity_model_task2` | No analysis extracted from metadata |
| `googlemeta_combination_turn9_creation` | High variance (41% intra-run), no clear verdict |
| `privateco_turn7_creation` | 0% placement, no clear verdict |

---

## Part 3: Key Insights

### 3.1 Low Scores ≠ Bad Tasks

Critical finding: Many tasks with 0-5% accuracy are marked as DETERMINISTIC. This means:
- The task definition is clear
- The expected output is unambiguous
- The agent is failing at execution, not interpretation

**These are valuable benchmark tasks** - they reveal real agent weaknesses.

### 3.2 Cross-Version Variance Sources

Large score swings between v21 and v23 come from:
1. **Agent behavior changes** (not task changes)
2. **PDF parsing variance** (for PDF extraction tasks)
3. **Multi-turn compounding** (later turns accumulate earlier variance)

### 3.3 Placement = 0% is a Red Flag

Tasks where placement = 0% indicate the agent doesn't understand WHERE to put output. This could be:
- Missing output location in prompt
- Complex init file structure confusing the agent
- Multi-turn task where agent lost context

---

## Part 4: Recommendations

### Tier 1: Investigate Agent Failures (Not Task Issues)

These deterministic tasks have 0% or near-0% accuracy - investigate why the agent fails:

1. `ipo_valuation_full_task2` - 0% accuracy, DETERMINISTIC
2. `bonds_callsputs_simple` - 2-3% accuracy, DETERMINISTIC
3. `revenues_cohort_analysis` - 5% accuracy, DETERMINISTIC
4. `privateco_turn7_creation` - 0% placement
5. `googlemeta_combination_turn4_creation` - 0% placement

### Tier 2: Improve Prompts (Partially Deterministic)

Add clarity to these 7 tasks:
- Specify day count conventions
- Define sign conventions for expenses
- Clarify formula approaches
- Explicit N/A placement rules

### Tier 3: Monitor High Variance

Track these tasks across multiple runs:
- `googlemeta_combination_turn9_creation` (confirmed 41% variance)
- `target_corporation_annual_report` (90% cross-version swing)
- `cre_waterfall` / `cre_waterfall_2` (opposite trajectories)

### Tier 4: Remove Only If Confirmed Unreliable

After more benchmark runs with 3+ samples per task:
- Calculate per-task standard deviation
- Remove tasks with >20% std dev across runs
- Currently no tasks definitively meet removal criteria

---

## Part 5: Stable Tasks (High Signal, Keep)

These tasks show consistent scores across versions:

| Task | v21 | v23 | Delta |
|------|-----|-----|-------|
| `is_only_30_min_3_statements_model` | 100% | 100% | 0% |
| `ipo_valuation_full_alt_model_task7` | 100% | 100% | 0% |
| `ipo_valuation_full_fo_model_task13` | 100% | 100% | 0% |
| `liability_calculations` | 100% | 100% | 0% |
| `cashflow_breakeven_projections` | 100% | 100% | 0% |
| `lonepeak_medium2` | 99.4% | 99.4% | 0% |
| `pivot_table_simulations` | 98.1% | 98.1% | 0% |
| `debt_equity_model_task2` | 99.3% | 99.3% | 0% |
| `tesla_ev_bridge` | 91.7% | 91.7% | 0% |

These are your most reliable benchmark tasks.

---

## Appendix: Data Sources and Locations

### Verification Results
- v21 scores: `local_data/benchmark_20251210_156d09da/_verification.json` (67 results)
- v23 scores: `local_data/benchmark_20251210_d6086d8c/_verification.json` (65 results)

### Deterministic Analysis Metadata
- Location: `local_data/benchmark_20251211_ca2a2fcf/`
- Files: `_run_metadata_v23_<task_name>_vrichardtesting.json` (66 files)
- Analysis is embedded in agent trace data as setCell commands to column B of "Deterministic-Analysis" sheet

### Task Definitions
- v21 tasks: `local_data/pv_release_v21/`
- v23 tasks: `local_data/pv_v23_vlocal/`
- Each task folder contains: init file, golden file, prompt.txt, tags.txt

---

## Next Steps

1. **Get baseline scores** - Run benchmark suite on current agent to establish baseline performance metrics before integration
2. **Integrate into release process** - Add benchmark suite to the standard release pipeline
3. **Cull low-signal tasks** - After collecting baseline data, identify and remove tasks that don't provide meaningful signal (high variance, ambiguous prompts, etc.)
4. **Review prompts** for the 7 partially deterministic tasks
5. **Investigate agent failures** on deterministic tasks with 0% accuracy
