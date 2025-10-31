# Monitoring & Status Page Proposal

**Author:** Feitong
**Date:** October 22, 2025
**Status:** Pending CTO Review

---

## Problem Statement

We currently lack systematic monitoring and uptime visibility for our production services. This creates several issues:

1. **Customer Trust Gap**: Users are asking about uptime, but we have no public status page or historical uptime data to share
2. **Reactive Incident Response**: We learn about outages from customer reports rather than proactive monitoring
3. **No Service Health Visibility**: We can't quickly answer "is everything working?" across our distributed Modal services
4. **Enterprise Sales Blocker**: Potential enterprise clients (e.g., Citadel) expect uptime SLAs and transparency that we can't currently provide

**Key Services Requiring Monitoring:**
- Benchmark API (Modal: shortcut-runner-app)
- Verification API (Modal: verification-app)
- File serving endpoints
- End-to-end benchmark execution
- Verification pipeline health

---

## Assumptions

1. **Small Team Constraint**: We're a small team that needs to move fast. We should buy rather than build monitoring infrastructure where possible.

2. **AI-First Development**: Our codebase should be Claude Code-friendly. Monitoring configuration should be readable and modifiable by AI agents, living in our git repository.

3. **Modal-Centric Architecture**: Most of our services run on Modal. Any monitoring solution should work well with this architecture.

4. **Budget Conscious**: We need cost-effective solutions appropriate for our stage (~$20-50/month is reasonable for monitoring).

5. **Customer Expectation**: Users asking about uptime indicates we need a professional status page to build trust.

---

## Recommendation: Better Stack + Modal (Python-Managed Infrastructure)

### Architecture Overview

```
┌─────────────────────────────────────────────────────┐
│                  Modal Cron Jobs                     │
│  (Complex synthetic checks - our custom logic)      │
│                                                      │
│  • Test LLM response quality                        │
│  • Validate auth flows end-to-end                   │
│  • Check agent task processing                      │
│  • Monitor internal service health                  │
└──────────────────┬──────────────────────────────────┘
                   │ Ping on success
                   ↓
┌─────────────────────────────────────────────────────┐
│         Better Stack (Python Script Config)         │
│                                                      │
│  • Heartbeat monitors receive pings                 │
│  • Alert routing (Slack, email, PagerDuty)         │
│  • Public status page (status.tryshortcut.ai)      │
│  • Uptime tracking & SLA reports                   │
└─────────────────────────────────────────────────────┘
```

### Why This Approach?

**1. Python-First (Team Alignment)**
- All configuration in Python (our primary language)
- No HCL/Terraform learning curve needed
- Modal monitoring logic also in Python
- Claude Code can read, understand, and modify Python easily
- Consistent with our Modal-first architecture

**2. Infrastructure as Code (Without Terraform)**
- Idempotent Python scripts manage Better Stack via API
- Version controlled in git with PR review workflow
- Reproducible setup (run script = configured monitoring)
- No Terraform state management complexity

**3. Best of Both Worlds**
- **Better Stack**: Professional status page, alerting infrastructure, incident management ($18/month)
- **Modal**: Complex business logic checks that Better Stack can't do (free, just compute costs)

**4. Fast Time to Value**
- Initial setup: ~1 day
- Python script deployment: simple `python monitoring/setup.py`
- Status page live immediately for customer-facing transparency

**5. Appropriate for Our Scale**
- Low maintenance overhead
- Scales with us (can add PagerDuty, on-call rotation later)
- Cost-effective: ~$20-25/month total
- No additional tooling (Terraform CLI, state backends, etc.)

### Service Endpoints & SLOs

**Critical Endpoints (P0 - Must Monitor):**

1. **Benchmark API Health Check**
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/health`
   - Method: GET
   - Success: HTTP 200 + JSON `{"status": "ok"}`
   - Check Frequency: Every 1 minute
   - Timeout: 10s
   - SLO: 99.5% uptime

2. **Benchmark API - Test List (Smoke Test)**
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests?limit=1`
   - Method: GET
   - Success: HTTP 200 + JSON array
   - Check Frequency: Every 5 minutes
   - Timeout: 15s
   - SLO: 99% uptime

3. **Benchmark API - Runs List (Smoke Test)**
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/runs-light?limit=1`
   - Method: GET
   - Success: HTTP 200 + JSON array
   - Check Frequency: Every 5 minutes
   - Timeout: 15s
   - SLO: 99% uptime

**Complex Synthetic Checks (Modal Heartbeats):**

4. **End-to-End Benchmark Run**
   - Trigger: Modal function `run_shortcut` with minimal test task
   - Success: Returns `{"status": "success", "output_file": "..."}`
   - Check Frequency: Every 15 minutes
   - Timeout: 60s
   - SLO: 95% success rate

5. **Verification Pipeline Check**
   - Trigger: Modal function `run_verification` with test output file
   - Success: Returns `{"status": "completed", "score": number}`
   - Check Frequency: Every 30 minutes
   - Timeout: 120s
   - SLO: 95% success rate

**Note:** URLs confirmed from codebase. Using `longdev` environment for initial deployment.

### Redundancy Strategy (Addressing Single Point of Failure)

**Problem:** If Modal platform goes down, our Modal-based synthetic checks also go down, creating a blind spot.

**Solution:**
1. **Direct HTTP monitors from Better Stack** (external to Modal)
   - Better Stack pings health endpoints directly every 1-2 minutes
   - If Modal is down, we still know via failed HTTP checks
   - No dependency on our code running

2. **Modal synthetic checks** (for complex validation)
   - Tests actual business logic (benchmark execution, verification)
   - Uses heartbeat pattern (Modal pings Better Stack on success)
   - If Modal is down, heartbeat stops → Better Stack alerts

**Result:** Layered monitoring approach ensures we detect both:
- Modal platform outages (via failed Better Stack HTTP checks)
- Application-level issues (via failed synthetic checks)

### Implementation Plan

**Phase 1: Python Configuration Script (Day 1-2)**
```
monitoring/
├── betterstack_config.py   # Idempotent monitor management via API
├── endpoints.py            # Service endpoint definitions & SLOs
├── heartbeat_urls.json     # Output: heartbeat URLs for Modal
├── requirements.txt        # requests library
└── README.md               # Setup instructions
```

**Key Script Features:**
- Idempotent sync logic (create/update/unchanged detection)
- Version controlled monitor definitions
- Automatic drift detection and correction
- Optional orphan deletion (cleanup removed monitors)
- Summary statistics on each run

**Phase 2: Modal Synthetic Checks (Day 3-4)**
```
monitoring/
├── checks/
│   ├── e2e_benchmark.py    # End-to-end benchmark test
│   ├── verification.py     # Verification pipeline test
│   └── auth_flow.py        # Authentication flow test
├── ping_heartbeats.py      # Load heartbeat URLs and ping on success
└── test_canary.json        # Minimal test task for health checks
```

**Phase 3: CI/CD Integration (Week 2)**
- GitHub Action to run Python config script on merge to main
- Auto-deploy Modal monitoring cron jobs
- Slack notification on monitoring config changes

### What We Get

✅ **Status Page**: Password-protected page showing real-time uptime
✅ **Historical Data**: 90-day uptime percentages for each service
✅ **Proactive Alerts**: Slack notifications before customers notice issues
✅ **Complex Monitoring**: Test actual LLM quality, auth flows, agent health
✅ **Enterprise Ready**: Uptime SLAs and incident transparency for sales
✅ **Incident Management**: Track, acknowledge, and resolve incidents systematically
✅ **Everything as Code**: Git-tracked, reviewable, reproducible configuration

### Cost Breakdown

| Component | Monthly Cost |
|-----------|--------------|
| Better Stack (Startup plan) | $18 |
| Modal compute (monitoring cron jobs) | ~$2-5 |
| **Total** | **~$20-25** |

---

## Alternatives Considered

### Alternative 1: Pure Modal Solution (Build Everything)

**Pros:**
- Zero external dependencies
- Maximum flexibility
- Free (just Modal compute)
- Most AI-friendly (all Python in repo)

**Cons:**
- ❌ Must build status page from scratch
- ❌ Must build alerting infrastructure (deduplication, escalation, on-call)
- ❌ Must build incident tracking system
- ❌ Significant engineering time (~2-3 weeks initial, ongoing maintenance)
- ❌ Undifferentiated heavy lifting (not core to Shortcut)
- ❌ Single point of failure (can't monitor Modal if Modal is down)

**Verdict:** Not recommended. Building monitoring infrastructure is a distraction from product development.

---

### Alternative 2: Checkly (Full Synthetic Monitoring Platform)

**Pros:**
- Everything as code (TypeScript)
- Powerful Playwright-based browser testing
- Multi-region monitoring
- Built-in status page
- Screenshots/videos on failure

**Cons:**
- ❌ $89/month (5x more expensive)
- ❌ 1-2 day setup time (vs 1 day for Better Stack)
- ❌ TypeScript configuration (adds another language to maintain)
- ❌ Overkill for current needs (browser testing not critical yet)
- ❌ Steeper learning curve

**Verdict:** Too expensive and complex for our current stage. Consider later when we need sophisticated E2E browser testing.

---

### Alternative 3: Better Stack UI Configuration (No IaC)

**Pros:**
- Fastest initial setup (~2 hours)
- No scripting required
- Visual interface for quick iteration
- Same features as API/script approach

**Cons:**
- ❌ Not AI/Claude Code friendly (UI-only configuration)
- ❌ No version control for monitoring config
- ❌ Can't reproduce setup programmatically
- ❌ Manual changes prone to drift
- ❌ Harder to review changes (no PR workflow)

**Verdict:** Not recommended. Loses the "infrastructure as code" benefit that's critical for our AI-first development approach.

**Note:** We considered Terraform initially but chose Python scripts instead to:
- Avoid HCL learning curve (team is Python-first)
- Eliminate Terraform state management complexity
- Keep all tooling consistent with our Modal stack
- Make configuration more accessible to Claude Code

---

### Alternative 4: AWS CloudWatch + SNS

**Pros:**
- Already using AWS infrastructure
- Deep AWS integration
- Powerful for AWS-native services

**Cons:**
- ❌ Poor fit for Modal-based architecture
- ❌ Complex configuration (CloudFormation/CDK)
- ❌ No public status page built-in (must build custom)
- ❌ Alert fatigue without proper tuning
- ❌ Not designed for external HTTP monitoring

**Verdict:** Wrong tool for our architecture. CloudWatch excels at AWS-native monitoring, but we're Modal-first.

---

## Risk Analysis

### Technical Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Better Stack downtime | Low | Medium | Modal still functions; we just lose monitoring visibility temporarily |
| False positive alerts | Medium | Low | Tune grace periods, add retry logic in Modal checks |
| Heartbeat timing issues | Low | Low | Better Stack grace periods handle network blips |
| API configuration drift | Low | Medium | Python script detects and corrects drift on each run |

### Operational Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Alert fatigue | Medium | Medium | Start with critical alerts only; tune thresholds over time |
| Maintenance overhead | Low | Medium | Python + Modal are both low-maintenance once set up |
| Script API breaking changes | Low | Medium | Better Stack API is stable; version pin requests library |

---

## Success Metrics

**Week 1:**
- ✅ Status page live (password-protected Better Stack URL)
- ✅ All critical services monitored (Benchmark API + synthetic checks)
- ✅ Email alerts working

**Month 1:**
- ✅ Zero customer-reported outages we didn't detect first
- ✅ 99%+ uptime tracked and visible
- ✅ Mean time to detection (MTTD) < 5 minutes for any outage

**Month 3:**
- ✅ Status page access shared with enterprise prospects during sales calls
- ✅ Uptime SLA documentation ready for contracts
- ✅ Incident response playbook established
- ✅ Consider making status page public if uptime is consistently >99%

---

## Next Steps

**If Approved:**

1. **Day 1**: Set up Better Stack account, write Python config script
2. **Day 2**: Define service endpoints and SLOs, run initial sync
3. **Day 3-4**: Implement Modal synthetic checks
4. **Day 5**: Deploy to production, validate monitoring
5. **Week 2**: Set up CI/CD automation
6. **Week 3**: Add additional checks based on learnings

**Resource Requirements:**
- Engineering time: ~3-4 days initial setup (Feitong)
- Ongoing: ~1 hour/month maintenance (run script on changes)
- Budget: $18/month Better Stack + minimal Modal compute (~$2-5)

---

## Recommendation Summary

**Proceed with Better Stack (Python-managed) + Modal hybrid approach.**

This solution:
- ✅ Solves the immediate customer trust problem (status page)
- ✅ Enables proactive incident response
- ✅ Maintains our AI-first development philosophy (everything as code)
- ✅ Python-first approach aligns with team skills and Modal stack
- ✅ Idempotent configuration management without Terraform complexity
- ✅ Is cost-effective and appropriate for our stage
- ✅ Provides enterprise-ready monitoring for sales conversations
- ✅ Low maintenance burden on our small team

The alternatives either require too much build effort (pure Modal), are too expensive (Checkly), lose AI-friendliness (UI config), or add unnecessary tooling complexity (Terraform). This hybrid approach gives us professional monitoring infrastructure without becoming a distraction from building Shortcut.

---

**Questions for Review:**

1. Is $18-25/month for monitoring infrastructure acceptable at our current stage?
2. Should we prioritize any specific services for monitoring beyond the ones listed?
3. Any compliance or security requirements for the status page?
4. Should we add Slack alerts from Day 1, or start with email only?
5. Who should be on-call rotation for alerts?
