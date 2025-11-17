# SpreadsheetBench Module

**Benchmark evaluation pipeline separate from training data generation.**

Location: `src/spreadsheetbench/`

---

## Purpose

Evaluate agent against SpreadsheetBench standard benchmark using strict criteria.

---

## Structure

```
src/spreadsheetbench/
├── main.py                      # Workflow orchestrator
├── extraction.py                # Load 917 SSB tasks
├── verification.py              # Verification coordination
├── verifier_spreadsheetbench.py # Strict binary checker
├── aggregation.py               # Results collection
└── scripts/
    └── check_ssb_missing_sheets.py
```

---

## Why Separate from Main Pipeline

**Different goals**:

**Training Pipeline**:
- Generate training data
- 1% numeric tolerance OK
- 90% pass rate threshold
- Volume matters

**SpreadsheetBench**:
- Evaluate against standard
- Exact match required (0% tolerance)
- 100% per task needed
- Accuracy matters

**Conclusion**: Separate module prevents confusion, allows different verification logic.

---

## What It Does

1. **Load** - Extract 917 tasks from `data/sources/ssb/`
2. **Upload** - Send to benchmark platform
3. **Execute** - Run agents on all tasks (300+ parallel)
4. **Verify** - Compare outputs with strict binary correctness
5. **Aggregate** - Collect pass/fail rates, analyze failures
6. **Report** - Generate benchmark metrics

---

## SSB Task Format

```
data/sources/ssb/{task_id}/
├── 1_{task_id}_init.xlsx       # Starting file
├── 1_{task_id}_golden.xlsx     # Expected output
├── prompt.txt                  # Task description
└── diff/                       # Change metadata
```

Fixed set of 917 tasks for reproducible benchmarking.

---

## Why Binary Verification

Training pipeline uses 1% tolerance because small numeric differences don't affect training quality.

Benchmark needs exact match to:
- Compare with other systems objectively
- Reproduce published results
- Identify precise failure points

---

## Outputs

Results saved to `results/ssb/run_{timestamp}/`:
- `summary.json` - Aggregate pass rate, timing
- `per_task_results.csv` - Individual task outcomes
- `failures/` - Diffs for failed tasks

---

**See:** [task_generation.md](task_generation.md) for contrast with training pipeline.
