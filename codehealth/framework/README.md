# Codebase Evaluation Framework

Reusable framework for evaluating codebase quality. Copy this entire directory to use elsewhere.

## Files

- **methodology.md** - Framework definition (8 areas, weights, scoring)
- **rubrics.md** - Detailed 0-5 scoring criteria with examples
- **howto.md** - Complete usage guide
- **prompt.md** - Ready-to-paste Claude Code prompt
- **run-evaluation.sh** - Automation script

## Quick Start

```bash
# 1. Run setup
./run-evaluation.sh

# 2. Start Claude Code
claude-code

# 3. Paste prompt from prompt.md

# 4. Wait ~30-60 min

# 5. Review results in ../evaluations/YYYY-MM-DD/
```

## Customize

Edit paths in `run-evaluation.sh`:
- `FRAMEWORK_SOURCE` - Where to copy framework from
- `EVALUATION_DIR` - Where to put results (default: ../evaluations/)

## What Gets Generated

```
../evaluations/YYYY-MM-DD/
├── summary.md           # Executive summary
├── score.md             # Detailed scores with evidence
└── recommendations.md   # Prioritized action items
```

## Reuse in Other Repos

```bash
# Copy framework
cp -r codehealth/framework /path/to/other/repo/codehealth/

# Run evaluation
cd /path/to/other/repo/codehealth/framework
./run-evaluation.sh
```

That's it!
