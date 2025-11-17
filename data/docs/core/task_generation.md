# Task Generation Pipeline

**Transforms raw materials into verified training tasks.**

Location: `src/task_generation/`

---

## Purpose

Generate high-quality training data at scale through automated 6-step workflow.

---

## Structure

```
src/task_generation/
├── pipeline.py            # Orchestrator
├── sources_config.py      # Data source definitions
├── prompts_*.py           # Claude prompts
└── steps/
    ├── preprocess.py      # Standardize raw materials
    ├── generate.py        # Create task descriptions
    ├── refine.py          # Improve verifiability
    ├── split.py           # Create init/golden pairs
    ├── screen.py          # Multi-run verification
    └── filter.py          # Keep tasks >90% pass rate
```

---

## Pipeline Flow

```
Raw Materials → Preprocess → Generate → Refine → Split → Screen → Filter → Training Data
```

---

## Why Each Step

### Step 0: Preprocess
**Function**: Convert diverse source formats to standard structure
**Why**: Pipeline needs consistent input format

### Step 1: Generate
**Function**: Use Claude to create task descriptions from Excel files
**Why**: Scale task creation beyond manual writing

### Step 2: Refine
**Function**: Improve task descriptions for objective verification
**Why**: Initial descriptions may have ambiguous requirements

### Step 3: Split
**Function**: Separate single file into init (template) and golden (solution)
**Why**: Agent needs starting point separate from target

### Step 4: Screen
**Function**: Run each task 5 times through agents
**Why**: Measure consistency - good tasks pass reliably

### Step 5: Filter
**Function**: Keep only tasks with ≥90% pass rate
**Why**: Only ship high-quality, reliable training data

---

## Why This Pipeline

**Automation** - Generate tasks at scale without manual creation
**Quality** - Multi-run screening ensures reliability
**Velocity** - 90% threshold ships fast, learns from real usage
**Verification** - Objective pass/fail, not subjective quality

---

## Data Sources

Defined in `sources_config.py`:
- **cpdbox** - Accounting courses (~28 tasks)
- **wsp_accounting** - Accounting exercises (~16 tasks)
- **tts_tasks/drills/bonus** - General spreadsheet tasks
- **ssb** - SpreadsheetBench (917 tasks)

---

**See:** [preprocessors.md](preprocessors.md) for source-specific processing.
