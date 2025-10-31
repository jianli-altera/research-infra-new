# Quick Start Guide

## Run Evaluation (This Repo)

```bash
cd codehealth/framework
./run-evaluation.sh
```

Then start Claude Code and paste the prompt.

## Copy to Another Repo

```bash
# Copy framework
cp -r codehealth/framework /path/to/other/repo/codehealth/

# Run evaluation
cd /path/to/other/repo/codehealth/framework
./run-evaluation.sh
```

## Results

- **Latest:** `evaluations/2025-01-27/`
- **History:** `evaluations/history.md`
- **Score:** 4.15/5 (Excellent)

## Structure

```
codehealth/
├── README.md              # Overview
├── QUICKSTART.md          # This file
├── framework/             # Copy this to other repos
│   ├── README.md
│   ├── methodology.md
│   ├── rubrics.md
│   ├── howto.md
│   ├── prompt.md
│   └── run-evaluation.sh
└── evaluations/           # Historical results
    ├── history.md         # Score trends
    └── YYYY-MM-DD/        # Dated evaluation
        ├── README.md
        ├── summary.md
        ├── score.md
        └── recommendations.md
```

Done!
