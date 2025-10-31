# Monitoring Infrastructure

Production monitoring for research-infra services using Better Stack + Modal.

## Quick Links

- **[Implementation Plan](docs/plan.md)** ← Start here for team execution
- **[Proposal](docs/proposal.md)** - Original proposal with rationale
- **[Proposal Updates](docs/proposal_updates.md)** - Python vs Terraform decision

## Architecture

```
Better Stack (Status Page + Alerts)
    ↑
    │ HTTP checks (direct)
    │ Heartbeat pings (from Modal)
    │
Modal Synthetic Checks
    → Health checks every 1-5 min
    → E2E benchmark tests every 15 min
    → Verification tests every 30 min
```

## Team Structure (3 Engineers)

| Engineer | Focus Area | Workspace | Day 1-2 Priority |
|----------|------------|-----------|------------------|
| **A** | Better Stack API, Monitor Config | `betterstack/` | API client + monitor sync |
| **B** | Modal Checks, Synthetic Tests | `checks/` | Canary task + health checks |
| **C** | CI/CD, Testing, Docs | `integration/` | Test framework + runbooks |

See [plan.md](docs/plan.md) for detailed day-by-day breakdown.

## Repository Structure

```
monitoring/
├── betterstack/           # Engineer A: Better Stack configuration
│   ├── config.py          # API client
│   ├── monitors.py        # Monitor sync logic
│   ├── endpoints.py       # Endpoint definitions
│   └── status_page.py     # Status page config
│
├── checks/                # Engineer B: Modal synthetic checks
│   ├── health_checks.py   # HTTP health checks
│   ├── e2e_benchmark.py   # Benchmark execution test
│   ├── verification_test.py # Verification test
│   ├── heartbeat_pinger.py  # Ping Better Stack
│   └── canary_task.json   # Minimal test task
│
├── integration/           # Engineer C: Testing & CI/CD
│   ├── tests/             # Integration tests
│   ├── .github/workflows/ # CI/CD pipelines
│   └── runbooks/          # Operational docs
│
├── shared/                # Shared configuration
│   ├── endpoints.json     # Central endpoint definitions
│   └── heartbeat_urls.json # Better Stack heartbeat URLs
│
└── docs/                  # Documentation
    ├── plan.md            # Implementation plan
    ├── proposal.md        # Original proposal
    └── proposal_updates.md # Updates summary
```

## Getting Started (Day 0 - All Engineers)

### 1. Prerequisites

```bash
# Clone and branch
git checkout -b feat/monitoring-setup

# Install dependencies
pip install requests modal pytest

# Set up Better Stack account (Engineer A)
# Visit: https://betteruptime.com
# Sign up, get API key

# Store API key in Modal
modal secret create betterstack-api-key BETTERSTACK_API_KEY=<your-key>
```

### 2. Initialize Folder Structure

```bash
cd monitoring

# Create workspaces
mkdir -p betterstack checks integration/tests integration/.github/workflows integration/runbooks shared

# Create shared config
cat > shared/endpoints.json <<EOF
{
  "environment": "longdev",
  "base_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
  "endpoints": {
    "health": "/health",
    "tests": "/tests?limit=1"
  }
}
EOF
```

### 3. Daily Workflow

**Morning Standup (10am, 15 min):**
- What did you complete yesterday?
- What are you working on today?
- Any blockers?

**Development:**
- Work in your subfolder (`betterstack/`, `checks/`, or `integration/`)
- Commit frequently to `feat/monitoring-setup`
- Pull before pushing to avoid conflicts

**End of Day (5pm, 15 min):**
- Demo progress
- Share outputs (e.g., `shared/heartbeat_urls.json`)
- Identify next day's blockers

## Engineer-Specific Quick Start

### Engineer A: Better Stack Configuration

**Day 1 Goal:** Working API client that can create monitors

```bash
cd betterstack

# Create files
touch config.py monitors.py endpoints.py requirements.txt README.md

# Install dependencies
echo "requests>=2.31.0" > requirements.txt
pip install -r requirements.txt

# Test API connection
python -c "import os; print(os.getenv('BETTERSTACK_API_KEY'))"
```

See `betterstack/README.md` for detailed implementation guide.

### Engineer B: Modal Synthetic Checks

**Day 1 Goal:** Runnable canary task for testing

```bash
cd checks

# Create files
touch health_checks.py e2e_benchmark.py verification_test.py heartbeat_pinger.py canary_task.json requirements.txt README.md

# Install dependencies
echo "modal>=0.63.0" > requirements.txt
pip install -r requirements.txt

# Test Modal connection
modal token set --token-id <your-id> --token-secret <your-secret>
```

See `checks/README.md` for detailed implementation guide.

### Engineer C: Integration & CI/CD

**Day 1 Goal:** Test framework ready for integration tests

```bash
cd integration

# Create structure
mkdir -p tests .github/workflows runbooks
touch tests/test_betterstack.py tests/test_checks.py tests/test_e2e.py
touch tests/conftest.py requirements.txt README.md

# Install dependencies
echo "pytest>=7.0.0
requests-mock>=1.10.0" > requirements.txt
pip install -r requirements.txt

# Run tests
pytest tests/
```

See `integration/README.md` for detailed implementation guide.

## Coordination Points

### Shared Dependencies

1. **`shared/endpoints.json`** (Created Day 0)
   - Source of truth for all endpoint URLs
   - Both Engineer A and B read this
   - Update here, not in individual scripts

2. **`shared/heartbeat_urls.json`** (Created Day 2 by Engineer A)
   - Output from Better Stack monitor creation
   - Engineer B needs this to ping heartbeats
   - Format:
     ```json
     {
       "e2e_benchmark": "https://betteruptime.com/api/v1/heartbeat/xxx",
       "verification": "https://betteruptime.com/api/v1/heartbeat/yyy"
     }
     ```

### Critical Handoffs

| From | To | Artifact | When |
|------|-----|----------|------|
| Engineer A | Engineer B | `shared/heartbeat_urls.json` | End of Day 2 |
| Engineer A | Engineer C | Monitor IDs for testing | End of Day 2 |
| Engineer B | Engineer C | Modal function names | End of Day 2 |

## Testing

### Unit Tests (Each Engineer)

```bash
# In your workspace (betterstack/, checks/, or integration/)
pytest tests/ -v
```

### Integration Tests (Engineer C, Day 3)

```bash
cd integration
pytest tests/test_e2e.py -v
```

### Manual Testing (All, Day 5)

1. Trigger monitor by stopping service: `modal app stop benchmark-service`
2. Verify alert fires (email/Slack)
3. Check status page updates
4. Restart service: `modal deploy benchmarking/service/app.py`
5. Verify monitor recovers

## Deployment

### Manual Deployment (Day 2-3)

```bash
# Engineer A: Sync monitors to Better Stack
cd betterstack
python monitors.py --apply

# Engineer B: Deploy Modal checks
cd checks
modal deploy health_checks.py
modal deploy e2e_benchmark.py
modal deploy verification_test.py
```

### CI/CD Deployment (Day 4+)

```bash
# Push to branch
git add .
git commit -m "feat: add monitoring configuration"
git push origin feat/monitoring-setup

# GitHub Actions will:
# 1. Run tests
# 2. Sync monitors (if betterstack/ changed)
# 3. Deploy Modal checks (if checks/ changed)
```

## Monitoring the Monitors

Once live, check:

1. **Better Stack Dashboard:** https://betteruptime.com/team/monitors
2. **Status Page:** (URL from `betterstack/status_page.py` output)
3. **Modal Logs:** `modal app logs benchmark-service`

## Troubleshooting

### "API key invalid"
- Check Modal secret: `modal secret list`
- Verify Better Stack API key in dashboard: Settings → API

### "Monitor not updating"
- Check Better Stack logs in dashboard
- Verify endpoint is accessible: `curl <url>`
- Check Modal function logs: `modal app logs`

### "Heartbeat not receiving pings"
- Verify heartbeat URL in `shared/heartbeat_urls.json`
- Check Modal function is running: `modal app list`
- Look for errors in Modal logs

### "Too many alerts / Alert fatigue"
- Increase grace periods in monitor config
- Add retry logic in checks
- Tune thresholds (see `integration/runbooks/false_positives.md`)

## Status

| Component | Status | Owner | Last Updated |
|-----------|--------|-------|--------------|
| Better Stack API Client | 🟡 In Progress | Engineer A | 2025-10-22 |
| Monitor Sync Logic | 🔴 Not Started | Engineer A | - |
| Status Page Setup | 🔴 Not Started | Engineer A | - |
| Canary Task | 🔴 Not Started | Engineer B | - |
| Health Checks | 🔴 Not Started | Engineer B | - |
| E2E Benchmark Check | 🔴 Not Started | Engineer B | - |
| Verification Check | 🔴 Not Started | Engineer B | - |
| Test Framework | 🔴 Not Started | Engineer C | - |
| CI/CD Pipeline | 🔴 Not Started | Engineer C | - |
| Runbooks | 🔴 Not Started | Engineer C | - |

Legend: 🔴 Not Started | 🟡 In Progress | 🟢 Complete | ⚠️ Blocked

## Success Metrics

**By End of Week:**
- [ ] 3 HTTP monitors checking health endpoints (1-5 min frequency)
- [ ] 2 synthetic checks running via Modal (15-30 min frequency)
- [ ] Status page live with custom URL
- [ ] Alert routing to email configured
- [ ] All code in git with PR merged to main
- [ ] Runbook for incident response completed

**By End of Month:**
- [ ] Zero false positives (or < 1% of alerts)
- [ ] Mean time to detection (MTTD) < 5 minutes
- [ ] Team trained on incident response
- [ ] Status page shared with enterprise prospects

## Cost Tracking

| Month | Better Stack | Modal Compute | Total |
|-------|--------------|---------------|-------|
| Oct 2025 | $0 (trial) | ~$1 | ~$1 |
| Nov 2025 | $18 | ~$3 | ~$21 |
| Dec 2025 | $18 | ~$3 | ~$21 |

Budget approved: $25/month

## Support

- **Slack:** `#monitoring-setup` (during implementation)
- **Slack:** `#alerts` (post-launch, for actual alerts)
- **On-call:** TBD (set up in Week 2)
- **Docs:** This README + `docs/plan.md`

## License

Internal use only. Not for public distribution.
