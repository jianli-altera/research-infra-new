# Codebase Health Evaluation

**Current Score: 4.15/5 (Excellent)** | Last Updated: 2025-01-27

Systematic framework for evaluating codebase quality across AI agent effectiveness and human onboarding.

---

## Quick Start

### Run Evaluation on This Repo

```bash
cd codehealth/framework
./run-evaluation.sh
# Follow prompts to start Claude Code
```

### Apply to Different Repo

```bash
# Copy framework directory
cp -r codehealth/framework /path/to/other/repo/codehealth

# Run evaluation
cd /path/to/other/repo/codehealth
./run-evaluation.sh
```

---

## Structure

```
codehealth/
├── framework/              # Reusable evaluation framework (COPY THIS)
│   ├── methodology.md      # Evaluation approach (8 areas, scoring)
│   ├── rubrics.md          # Detailed 0-5 scoring criteria
│   ├── howto.md            # Complete usage guide
│   ├── prompt.md           # Claude Code prompt
│   └── run-evaluation.sh   # Automation script
│
└── evaluations/            # Historical evaluation results
    └── 2025-01-27/         # Dated evaluation
        ├── summary.md      # Executive summary
        ├── score.md        # Detailed scores
        └── recommendations.md  # Action items
```

---

## What It Measures

**8 Areas (0-5 scale):**
1. Documentation (20%) - README, guides, API docs
2. Architecture (15%) - Structure, coupling, patterns
3. Navigation (10%) - Entry points, discoverability
4. Type Safety (10%) - Type hints, interfaces
5. Examples (15%) - Code examples, tutorials
6. Setup (10%) - Installation, configuration
7. Testing (10%) - Coverage, CI/CD
8. Contribution (10%) - Guidelines, templates

**Dual Dimensions:**
- AI Agent Effectiveness (Can Claude Code contribute?)
- Human Onboarding (Can new devs get started?)

---

## Re-evaluation Schedule

**Recommended:** Every 2-4 weeks

```bash
# Create new dated evaluation
cd codehealth/framework
./run-evaluation.sh  # Creates evaluations/YYYY-MM-DD/
```

Track progress in `evaluations/history.md`

---

## Documentation

- **[framework/](framework/)** - Reusable evaluation framework
- **[evaluations/](evaluations/)** - Historical evaluations
- **[evaluations/history.md](evaluations/history.md)** - Score trends
