# Introducing SpreadsheetBench Verified

As spreadsheet agents rapidly improve, the research community increasingly needs evaluation datasets that are both aligned with real-world complexity and fit for robust programmatic evaluation. SpreadsheetBench is the most popular public benchmark to assess spreadsheet agents, which have made significant progress over the last year as SOTA on the benchmark jumped from 20% to 68.9%.

In our testing on Shortcut.ai, we identified many areas where spreadsheet agents are systematically underestimated due to ambiguities in the task and brittleness in the evaluation process.

In order to correct this, we're releasing SpreadsheetBench Verified, a curated and human-validated subset of the public SpreadsheetBench benchmark.

Developed in close collaboration with the original benchmark authors, SpreadsheetBench Verified preserves the realism that makes SpreadsheetBench valuable, while ensuring the remaining tasks can be evaluated reliably and unambiguously. Our hope is that this version becomes a stable, trusted foundation for future research on spreadsheet agents.

## Background on SpreadsheetBench

SpreadsheetBench has become the standard public benchmark for spreadsheet-agent evaluation for good reason: its tasks originate from real user questions on public Excel forums, and the spreadsheets themselves capture some of the messiness of real-world work—irregular tables, mixed data types, inconsistent formatting, etc.

However, spreadsheet reasoning brings unique evaluation challenges that make automated judging difficult. In our review, we found that SpreadsheetBench contained several structural issues that routinely broke automated evaluation:

- Underspecified instructions (e.g., no rule for empty cells when averaging)
- Incorrect output (golden) files or mismatched expected outputs
- Ambiguous answer locations
- Volatile functions (RAND(), TODAY(), NOW()) that make deterministic scoring impossible
- Formatting requirements (colors, borders, fonts) that are extremely difficult to check programmatically with tools like openpyxl

## Our Process

To construct SpreadsheetBench Verified, we ran a four-layer review pipeline designed to maximize clarity and reproducibility without altering the benchmark's underlying character.

**L0 — Automated Annotation for Consistency & Ambiguity Detection**

We ran each task through Shortcut.ai multiple times to annotate mismatches, unclear instructions, and discrepancies between initial sheets and golden outputs.

**L1 — External Professional Spreadsheet Specialists**

We recruited dozens of spreadsheet professionals and assessed their ability to navigate real SpreadsheetBench tasks; only about 20% ultimately passed the hurdle and were hired as annotators. These specialists reviewed every task, recommending clarifications, targeted corrections, or removal when a task could not be made reliably evaluable.

**L2 — Internal Expert Review**

Our internal data team validated and refined the L1 proposals, tightening unclear edits and removing tasks that remained unverifiable even after revision.

**L3 — Final Review by SpreadsheetBench Authors**

The original benchmark creators reviewed the full curated set, ensuring that edits preserved the benchmark's realism, intent, and difficulty.

This process produced a version of SpreadsheetBench that remains true to the benchmark's spirit — but is now suitable for consistent, programmatic evaluation.

## What Changed

The final verified benchmark contains 696 tasks, with the following modification breakdown:

- Total tasks: 696
- Init sheet modified: 45
- Golden file modified: 93
- Query modified: 375
- Any part modified: 382
- All three modified: 30

**Key Outcomes**

- 48.3% of tasks were left entirely untouched
- 51.7% required clarification or correction
- 23.7% of original tasks were removed
- Most edits clarified instructions, corrected golden files, or aligned answer ranges
- Tasks involving volatile functions or formatting-heavy requirements were typically removed

## Results and Success Rates

Using the verified benchmark, we ran approximately four attempts per task across all 696 tasks on Shortcut.ai. The outcomes were:

- 91.9% average correctness across all runs
- 78.3% of tasks scored a perfect 4/4
- Only 1.0% failed all runs

**Success rate distribution across all tasks:**

- Success rate 1.00: 545 tasks (78.3%)
- Success rate 0.75: 81 tasks (11.6%)
- Success rate 0.50: 39 tasks (5.6%)
- Success rate 0.25: 11 tasks (1.6%)
- Success rate 0.00: 7 tasks (1.0%)
- No score: 12 tasks (1.7%)

The consistency of these results demonstrates that the remaining tasks are well-specified, reproducible, and genuinely solvable by capable agents.

## Discussion & Limitations

While SpreadsheetBench Verified is significantly more reliable and evaluable than the original benchmark, several important limitations remain.

Across thousands of real-world Shortcut user interactions, we've seen that practical spreadsheet work is often far more complex, long-term autonomous, and open-ended than what any existing benchmark captures.

These limitations point toward the need for a next-generation benchmark ecosystem—a much more difficult one capable of evaluating the richer, more demanding workflows that define real-world spreadsheet usage.

## Conclusion

Spreadsheet agents are solving tasks that were frontier challenges only a year ago, but still have a meaningful way to go before solving the complicated needs of the real business world.

SpreadsheetBench Verified is a contribution back to the research ecosystem — a cleaner, clearer, and more evaluable version of a benchmark we rely on ourselves. We're excited to share it, collaborate on what comes next, and help support the next generation of spreadsheet-agent research.
