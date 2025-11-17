# Building SpreadsheetBench Verified: How We Created a Rigorous Excel Benchmark

We built SpreadsheetBench Verified—696 high-quality, programmatically verifiable Excel tasks—by combining agent analysis with human verification. Starting from the original SpreadsheetBench corpus of 913 tasks, we identified and corrected 360 tasks (51.7%) and removed 217 tasks (23.7%) that couldn't meet strict verification standards.

**Key Result:** 91.9% average correctness across all runs, with 78.3% of tasks achieving perfect 4/4 agent performance.

## Background: SpreadsheetBench

SpreadsheetBench is a benchmark of 912 Excel tasks covering diverse spreadsheet operations—formulas, data manipulation, formatting, and analysis. It has been used by multiple companies including Microsoft and OpenAI for evaluating spreadsheet AI agents.

However, as we ran our agents against SpreadsheetBench, we discovered systematic issues that undermined reliable programmatic evaluation.

## The Challenge: Programmatic Verification Needs Perfect Clarity

Programmatic verification is unforgiving: answers must be exactly correct in both value and placement. No partial credit, no approximations. This makes evaluation deterministic and scalable, but it requires tasks to be completely unambiguous.

We found that SpreadsheetBench had issues that broke automated evaluation:

- Underspecified instructions (e.g., "calculate average" without saying how to handle empty cells)
- Incorrect golden files (reference solutions with errors)
- Ambiguous answer placements (where should the output go?)
- Volatile functions (RAND(), TODAY(), NOW() give different results each time)
- Formatting requirements (cell colors, borders, fonts—very hard to verify programmatically, especially with libraries like openpyxl that don't handle formatting in a standardized way)

We needed a way to systematically find and fix these problems at scale.

## Our Solution: Agentic Analysis + Two-Tier Human Verification

### Agentic Analysis

**Step 1: Run Each Task 3-4 Times**

We run each task through the agent 3-4 times independently. After each run, we verify the output against the golden file using the original SpreadsheetBench verifier—a strict binary comparison where cells must match exactly at specified answer positions. Each task gets a score per run (1.0 = perfect, 0.0 = any error) and an average across all runs.

**Key change:** We removed formatting comparison from verification. The verifier only checks cell values, not colors, borders, or fonts. This made verification more reliable and led us to discard tasks that required formatting checks.

**Step 2: Aggregate and Visualize Differences**

For tasks that didn't achieve 4/4 perfect runs, we create an analysis workbook combining:

- **Init sheets**: Original starting state
- **Golden sheets**: Expected correct solution
- **Agent run sheets**: All agent attempts (run1, run2, run3, run4)

Crucially, the verification system visually annotates this workbook:

- **Green borders**: Cells that were checked for correctness
- **Red highlights**: Cells that were checked and found incorrect

This visual diff makes it immediately obvious where and how the agent failed.

**Step 3: Agent Analysis of Failures**

We feed the annotated aggregation workbook to an analysis agent with this simplified, paraphrased prompt:

```
Analyze why the agent failed across multiple runs. The workbook contains init sheets,
golden sheets, and agent run sheets with visual annotations (green borders for checked
cells, red highlights for incorrect cells).

Identify the root cause: underspecified query, incorrect golden file, wrong answer
positions, or agent capability limits.

Propose the minimal fix to make the task programmatically verifiable and output a
corrected query if needed.
```

The analysis agent examines all runs side-by-side and proposes fixes: clarify the query, fix the golden file, update answer positions, or discard the task.

### Two-Tier Human Verification

After agentic analysis, human annotators review and validate the proposed fixes using the agentic analysis from Step 3 as a guide. We use a two-tier system:

- **L1 annotators**: Initial screening layer contractors who review tasks
- **L2 annotators**: Senior reviewers who passed a qualification screening (80% success rate on fixing tasks). They have final say and validate L1 work.

Both L1 and L2 contractors use the Step 3 agentic analysis to guide their review and follow the same 4-step annotation procedure:

**1. Task Definition Check**

- Is the query fully specified, or are there ambiguities?
- Fix: Add details to query based on golden file, or discard if nonsensical

**2. Special Function Check**

- Does verification require checking AutoFilter, Conditional Formatting, Data Validation, etc.?
- Action: Discard (these can't be programmatically verified by value comparison)

**3. Answer Location Verification**

- Do sheet names in query match the actual files?
- Is the answer range logical and clearly specified?
- Fix: Rename sheets or clarify query about placement

**4. Golden Answer Correctness**

- Is the golden file actually correct?
- Fix: Correct if obvious, discard if ambiguous

Most L2 annotators found the agentic analysis from Step 3 extremely helpful in understanding and fixing task issues.

We iterated through this full agentic analysis and L1/L2 verification loop two times to thoroughly clean the dataset.

## Results

**Success rate distribution across 696 verified tasks:**

| Success Rate   | Task Count | Percentage |
| -------------- | ---------- | ---------- |
| 1.00 (perfect) | 545        | 78.3%      |
| 0.75           | 81         | 11.6%      |
| 0.50           | 39         | 5.6%       |
| 0.25           | 11         | 1.6%       |
| 0.00           | 7          | 1.0%       |
| No score       | 12         | 1.7%       |

**Average correctness: 91.9%** across all 2,726 individual runs (696 tasks × ~4 runs each). 78.3% of tasks achieve perfect 4/4 agent performance—a strong signal that ambiguities have been resolved and tasks are consistently solvable.

---

**Dataset composition:**

Starting corpus: **913 tasks** (SpreadsheetBench)
Final verified: **696 tasks**

**Task modifications:**

- Identical to original: 336 (48.3%)
- Modified for clarity: 360 (51.7%)
- Removed entirely: 217 (23.7% of original)

## What We Learned

**51.7% of tasks needed modifications** to be programmatically verifiable. The most common fix was task ambiguity—either query underspecification or incorrect specifications. Specific examples:

- Clarifying where outputs should be placed
- Specifying how to handle edge cases (empty cells, ties, etc.)
- Fixing incorrect golden files

**23.7% of tasks were removed** because they fundamentally couldn't work with programmatic verification or were too hard to fix:

- Formatting requirements (tasks where success depends on cell colors, borders, or fonts)
- Special functions (AutoFilter, Conditional Formatting, Data Validation)
- Volatile functions (RAND, TODAY, NOW)
- Irreconcilable ambiguities or tasks requiring excessive effort to fix

## Conclusion

SpreadsheetBench Verified demonstrates that hybrid human-AI verification can efficiently produce high-quality benchmarks. By combining multi-run analysis, visual diff tools, agentic screening, and two-tier human validation, we transformed an existing dataset into 696 rigorously verified tasks suitable for programmatic evaluation.

The key insight: let agents do systematic analysis at scale, let humans make the final call.

**Future work:** The 21.7% of tasks where agents don't achieve perfect performance can be used to understand how our agent can still be improved. Tasks with accuracies between 0.25 and 0.75 are likely the most instructive—they're challenging but not impossible, revealing specific capability gaps we can address.

---

**Data:** SpreadsheetBench Verified dataset (`data/sources/ssb_verified/`) • Verification scores (`_ssb_verified_scores.csv`) • Source code (`src/spreadsheetbench/`)

**Process:** Multi-run screening (3-4 runs) → Visual diff aggregation (green borders, red highlights) → Agentic analysis → L1/L2 human verification → 696 verified tasks
