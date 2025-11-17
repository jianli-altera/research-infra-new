# Data Directory

**Organized storage for all data assets.**

Location: `data/`

---

## Purpose

Centralize data so it's easy to find and manage.

---

## Structure

```
data/
├── sources/        # Raw materials (Git LFS tracked)
├── generated/      # Final training datasets
└── good_runs/      # Archived successful runs
```

---

## Why Each Directory

### sources/
**Function**: Store raw materials from various courses/datasets
**Why**: Need original unmodified data to regenerate tasks
**Size**: ~1-2 GB (Excel, PDFs tracked with Git LFS)

**Contains**:
- `cpdbox/` - Accounting courses (~28 tasks)
- `wsp_accounting/` - Exercises (~16 tasks)
- `tts_tasks/`, `tts_drills/`, `tts_bonus/` - TTS materials
- `ssb/` - SpreadsheetBench (917 tasks)
- `multi_run_sample_data/` - Test samples

### generated/
**Function**: High-quality tasks that passed 90% threshold
**Why**: These are the actual training datasets we ship
**Structure**: Organized by pipeline run with metadata

### good_runs/
**Function**: Archive successful pipeline executions
**Why**: Reference for reproducing results, baseline comparisons

---

## Data Flow Through Directories

```
sources/ (permanent)
    ↓ pipeline processes
generated/ (keep successful)
    ↓ archive
good_runs/ (permanent)
```

---

## File Organization

Standard task structure:
```
{source}/{task_id}/
├── init_{task_id}.xlsx         # Starting template
├── golden_{task_id}.xlsx       # Expected solution
├── query.txt                   # Task description
└── [attachments]               # PDFs, CSVs (optional)
```

---

## Storage Strategy

**Git LFS**: Large binary files (Excel, PDF, CSV, archives)
**Regular git**: Small text files (queries, JSON metadata)

**Why**: Keep repository fast, history clean, only track necessary files.

---

## Typical Sizes

- sources/: 500 MB - 2 GB
- generated/: 100-500 MB per run
- good_runs/: 1-5 GB accumulated

---

**See:** [core/task_generation.md](core/task_generation.md) for how data flows through pipeline.
