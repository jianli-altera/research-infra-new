# Monitoring Implementation Plan

**Goal:** Set up production monitoring for research-infra services with Better Stack + Modal
**Timeline:** 5 days (1 week)
**Team Size:** 3 engineers working in parallel
**Cost:** $18/month Better Stack + ~$2-5 Modal compute

---

## Team Structure & Responsibilities

### **Engineer A: "Infrastructure Lead"** (Python Configuration)
**Focus:** Better Stack API integration, monitor definitions, status page setup
**Skills:** Python, REST APIs, configuration management
**Workstream:** `monitoring/betterstack/`

### **Engineer B: "Synthetic Checks Lead"** (Modal Monitoring Logic)
**Focus:** Modal cron jobs, health checks, heartbeat pinging
**Skills:** Python, Modal, async programming
**Workstream:** `monitoring/checks/`

### **Engineer C: "Integration Lead"** (Testing, CI/CD, Documentation)
**Focus:** End-to-end testing, GitHub Actions, runbooks
**Skills:** DevOps, testing, documentation
**Workstream:** `monitoring/integration/`

---

## Folder Structure (Parallel Workstreams)

```
monitoring/
├── betterstack/                    # Engineer A's workspace
│   ├── config.py                   # Idempotent Better Stack API client
│   ├── endpoints.py                # Service endpoint definitions
│   ├── monitors.py                 # Monitor sync logic
│   ├── status_page.py              # Status page configuration
│   ├── requirements.txt            # requests>=2.31.0
│   ├── .env.example                # BETTERSTACK_API_KEY template
│   └── README.md                   # Setup instructions
│
├── checks/                         # Engineer B's workspace
│   ├── health_checks.py            # HTTP health check logic
│   ├── e2e_benchmark.py            # End-to-end benchmark test
│   ├── verification_test.py        # Verification pipeline test
│   ├── heartbeat_pinger.py         # Ping Better Stack on success
│   ├── canary_task.json            # Minimal test task definition
│   ├── requirements.txt            # modal>=0.63.0
│   └── README.md                   # Check implementation guide
│
├── integration/                    # Engineer C's workspace
│   ├── tests/
│   │   ├── test_betterstack.py     # Test Better Stack config
│   │   ├── test_checks.py          # Test Modal checks
│   │   └── test_e2e.py             # End-to-end integration test
│   ├── .github/
│   │   └── workflows/
│   │       ├── sync_monitors.yml   # Auto-sync monitors on merge
│   │       └── deploy_checks.yml   # Deploy Modal checks
│   ├── runbooks/
│   │   ├── incident_response.md    # What to do when alerts fire
│   │   ├── false_positives.md      # How to tune thresholds
│   │   └── adding_monitors.md      # How to add new monitors
│   └── README.md                   # Integration testing guide
│
├── shared/                         # Shared configuration
│   ├── endpoints.json              # Central endpoint definitions
│   └── heartbeat_urls.json         # Output from Better Stack (shared)
│
├── docs/
│   ├── proposal.md                 # (existing) Original proposal
│   ├── proposal_updates.md         # (existing) Update summary
│   └── plan.md                     # (this file) Implementation plan
│
└── README.md                       # Top-level orchestration guide
```

---

## Services to Monitor (Actual URLs Confirmed)

### **Production Environment: `longdev`**

**Critical HTTP Endpoints (Better Stack Direct):**

1. **Benchmark API Health**
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/health`
   - Check: Every 60 seconds
   - Success: HTTP 200 + `{"status": "ok"}`
   - SLO: 99.5% uptime

2. **Benchmark API - Test List** (smoke test)
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests?limit=1`
   - Check: Every 300 seconds
   - Success: HTTP 200 + JSON array
   - SLO: 99% uptime

3. **File Serving Endpoint**
   - URL: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/health`
   - Check: Every 180 seconds
   - Success: HTTP 200
   - SLO: 99% uptime

**Complex Synthetic Checks (Modal Heartbeats):**

4. **End-to-End Benchmark Execution**
   - Trigger: Modal function `run_shortcut` with canary task
   - Check: Every 15 minutes
   - Success: Task completes, output file exists
   - Heartbeat: Ping Better Stack on success
   - SLO: 90% success rate (allows transient failures)

5. **Verification Pipeline Health**
   - Trigger: Modal function `run_verification` with test file
   - Check: Every 30 minutes
   - Success: Verification completes with score
   - Heartbeat: Ping Better Stack on success
   - SLO: 90% success rate

**Note:** Using `longdev` environment URLs. No staging/production split for now.

---

## Day-by-Day Timeline (Parallel Work)

### **Day 0: Setup & Planning (All Engineers - 2 hours)**

**Kickoff Meeting:**
- Review this plan together
- Confirm folder structure
- Set up shared configuration
- Create Modal secrets for Better Stack API keys

**Deliverables:**
- [ ] Better Stack account created (free trial)
- [ ] Modal secret created: `betterstack-api-key`
- [ ] GitHub branch: `feat/monitoring-setup`
- [ ] Folder structure initialized
- [ ] `shared/endpoints.json` created with confirmed URLs

**Coordination:**
- Create shared Slack channel: `#monitoring-setup`
- Daily 15-min standup at 10am

---

### **Day 1: Foundation (Independent Work)**

#### **Engineer A: Better Stack API Client**
- [ ] Write `betterstack/config.py` - API client wrapper
- [ ] Write `betterstack/monitors.py` - Idempotent sync logic
- [ ] Implement create/update/unchanged detection
- [ ] Test manually: create 1 test monitor via API
- [ ] Document API authentication in README

**Output:** Working API client that can create monitors

#### **Engineer B: Canary Task & Health Checks**
- [ ] Design minimal canary task (< 5s execution)
- [ ] Write `checks/canary_task.json` - test task definition
- [ ] Write `checks/health_checks.py` - HTTP check runner
- [ ] Test manually: run canary task via Modal CLI
- [ ] Document check execution in README

**Output:** Runnable canary task for testing

#### **Engineer C: Testing Framework Setup**
- [ ] Set up pytest configuration
- [ ] Write `integration/tests/test_betterstack.py` skeleton
- [ ] Write `integration/tests/test_checks.py` skeleton
- [ ] Create mock Better Stack API responses
- [ ] Document testing approach in README

**Output:** Test framework ready for integration tests

**End of Day Sync (15 min):**
- Engineer A demos API client
- Engineer B demos canary task
- Engineer C demos test framework

---

### **Day 2: Core Implementation (Some Dependencies)**

#### **Engineer A: Monitor Definitions & Sync**
- [ ] Write `betterstack/endpoints.py` - endpoint definitions (use `shared/endpoints.json`)
- [ ] Implement HTTP monitor sync (3 endpoints)
- [ ] Implement heartbeat monitor creation (2 heartbeats)
- [ ] Test full sync: `python betterstack/monitors.py --dry-run`
- [ ] Export heartbeat URLs to `shared/heartbeat_urls.json`

**Output:** Complete monitor sync script (idempotent)

**Blocker:** None (uses shared config)

#### **Engineer B: Modal Synthetic Checks** (depends on Engineer A completing heartbeat URLs)
- [ ] Write `checks/e2e_benchmark.py` - run canary via Modal
- [ ] Write `checks/verification_test.py` - verification check
- [ ] Write `checks/heartbeat_pinger.py` - ping Better Stack
- [ ] Integrate heartbeat URLs from `shared/heartbeat_urls.json`
- [ ] Test locally with dummy heartbeat URL

**Output:** Modal functions ready to deploy

**Blocker:** Needs Engineer A to finish Day 1 (can start with dummy URLs)

#### **Engineer C: Runbooks & CI/CD**
- [ ] Write `runbooks/incident_response.md`
- [ ] Write `runbooks/false_positives.md`
- [ ] Write `runbooks/adding_monitors.md`
- [ ] Design GitHub Actions workflow for monitor sync
- [ ] Design GitHub Actions workflow for Modal deploy

**Output:** Documentation and CI/CD design

**Blocker:** None (independent work)

**End of Day Sync (15 min):**
- Engineer A shares `shared/heartbeat_urls.json`
- Engineer B demonstrates Modal check execution
- Engineer C shares runbook drafts

---

### **Day 3: Integration & Testing**

#### **Engineer A: Status Page Setup**
- [ ] Write `betterstack/status_page.py` - status page config
- [ ] Create status page via API
- [ ] Configure: Custom URL (not status.tryshortcut.ai)
- [ ] Suggested: `status-internal.tryshortcut.ai` or `monitoring.shortcut-dev.com`
- [ ] Test: Verify status page shows all monitors
- [ ] Add monitor grouping (HTTP checks vs Synthetic checks)

**Output:** Live status page with custom URL

#### **Engineer B: Modal Deployment** (depends on Engineer A Day 2)
- [ ] Deploy Modal checks to `longdev` environment
- [ ] Set up Modal cron schedules (15 min, 30 min)
- [ ] Test: Verify cron jobs execute on schedule
- [ ] Test: Verify heartbeat pings reach Better Stack
- [ ] Monitor logs for errors

**Output:** Modal checks running in production

**Blocker:** Needs real heartbeat URLs from Engineer A

#### **Engineer C: Integration Testing**
- [ ] Write integration tests for full flow
- [ ] Test: Monitor sync creates correct monitors
- [ ] Test: Modal checks ping heartbeats
- [ ] Test: Status page updates on failures
- [ ] Test: Alert routing (if configured)

**Output:** Passing integration test suite

**End of Day Sync (30 min):**
- Full team demo: end-to-end monitoring flow
- Review status page together
- Identify any issues or gaps

---

### **Day 4: Refinement & Alerting**

#### **Engineer A: Alert Configuration**
- [ ] Configure Slack integration (if required)
- [ ] Configure email alerts
- [ ] Set alert thresholds (avoid alert fatigue)
- [ ] Test: Manually trigger alert by stopping service
- [ ] Document alert escalation in runbook

**Output:** Working alert routing to Slack/email

#### **Engineer B: Check Improvements**
- [ ] Add retry logic to synthetic checks
- [ ] Add detailed logging for debugging
- [ ] Add error categorization (transient vs real failure)
- [ ] Optimize check execution time
- [ ] Add metrics export (optional)

**Output:** Production-ready synthetic checks

#### **Engineer C: CI/CD Implementation**
- [ ] Implement `.github/workflows/sync_monitors.yml`
- [ ] Implement `.github/workflows/deploy_checks.yml`
- [ ] Test: Push to branch, verify CI runs
- [ ] Add PR checks for monitoring config changes
- [ ] Document CI/CD workflow

**Output:** Automated deployment pipeline

**End of Day Sync (15 min):**
- Test alert flow together
- Review CI/CD pipelines
- Plan Day 5 final testing

---

### **Day 5: Production Validation & Handoff**

#### **All Engineers: Production Validation (Morning)**
- [ ] Monitor dashboard for 2 hours (watch for false positives)
- [ ] Trigger test failures to verify alerts
- [ ] Verify heartbeat timing is correct
- [ ] Check status page updates in real-time
- [ ] Review logs for any errors

#### **Engineer A: Documentation Polish**
- [ ] Update top-level README with quick start
- [ ] Add troubleshooting section
- [ ] Document Better Stack API key rotation
- [ ] Create architecture diagram

#### **Engineer B: Modal Monitoring Docs**
- [ ] Document how to add new synthetic checks
- [ ] Document Modal function debugging
- [ ] Add examples of common check patterns
- [ ] Document cost estimation

#### **Engineer C: Operational Readiness**
- [ ] Create monitoring dashboard (if needed)
- [ ] Document on-call rotation setup
- [ ] Write incident response playbook
- [ ] Schedule team training session

#### **All Engineers: Team Handoff (Afternoon - 1 hour)**
- [ ] Demo to rest of team
- [ ] Walk through incident response
- [ ] Answer questions
- [ ] Assign on-call rotation
- [ ] Celebrate 🎉

**Output:** Production monitoring system live and documented

---

## Coordination & Communication

### **Daily Standups (15 min @ 10am)**
1. What did you complete yesterday?
2. What are you working on today?
3. Any blockers?
4. Any help needed from other engineers?

### **Shared Resources**
- **Slack:** `#monitoring-setup` channel
- **Docs:** This plan + folder READMEs
- **Config:** `shared/endpoints.json` (source of truth)
- **Output:** `shared/heartbeat_urls.json` (A → B dependency)

### **Merge Strategy**
- Each engineer works in their own subfolder
- Minimal merge conflicts expected
- Daily merges to `feat/monitoring-setup` branch
- Final PR to `main` after Day 5 validation

---

## Key Dependencies (Critical Path)

```
Day 0: Setup
  ↓
Day 1: [A: API Client] → [B: Canary Task] → [C: Test Framework]
  ↓
Day 2: [A: Monitor Sync + Heartbeat URLs] → [B: Modal Checks] → [C: Runbooks]
        ↓ (A must finish before B can complete)
Day 3: [A: Status Page] → [B: Modal Deploy] → [C: Integration Tests]
        ↓ (B depends on A's heartbeat URLs)
Day 4: [A: Alerts] → [B: Refinements] → [C: CI/CD]
  ↓
Day 5: All engineers: Production validation & handoff
```

**Critical Path:** Engineer A → Engineer B (heartbeat URLs dependency)
**Parallel Work:** Engineer C is mostly independent

---

## Risk Mitigation

### **Risk 1: Better Stack API Key Not Working**
- **Mitigation:** Test API key on Day 0 immediately
- **Fallback:** Use UI for Day 1-2, migrate to API later

### **Risk 2: Modal Checks Can't Ping Heartbeats**
- **Mitigation:** Test with curl/httpie first
- **Fallback:** Use Better Stack HTTP checks only initially

### **Risk 3: False Positive Alerts Flood Team**
- **Mitigation:** Start with email only, no Slack pings
- **Action:** Monitor for 24 hours, tune thresholds on Day 4

### **Risk 4: Engineers Blocked on Dependencies**
- **Mitigation:** Use dummy data to unblock (e.g., dummy heartbeat URLs)
- **Coordination:** Daily standups to surface blockers early

---

## Success Criteria (End of Week)

### **Must Have (P0):**
- [x] 3 HTTP monitors checking health endpoints
- [x] 2 synthetic checks running via Modal (15min, 30min)
- [x] Status page live with custom URL
- [x] Alert routing to email configured
- [x] All code in git with PR review workflow
- [x] Basic runbook for incident response

### **Should Have (P1):**
- [x] Slack alerts configured (optional)
- [x] CI/CD pipeline for auto-deployment
- [x] Integration tests passing
- [x] Comprehensive documentation

### **Nice to Have (P2):**
- [ ] PagerDuty integration (defer to future)
- [ ] Custom dashboard (defer to future)
- [ ] Advanced alerting rules (defer to future)

---

## Budget Confirmation

| Item | Cost | Notes |
|------|------|-------|
| Better Stack | $18/month | Startup plan, paid annually |
| Modal compute | ~$2-5/month | Synthetic checks (15min, 30min cron) |
| Engineering time | 15 person-days | 3 engineers × 5 days |
| **Total Monthly** | **~$20-25** | Ongoing cost |

**Approved by:** _(CTO signature here)_

---

## Post-Launch (Week 2+)

### **Week 2: Observation & Tuning**
- Monitor false positive rate
- Adjust check frequencies if needed
- Add more endpoints if critical ones identified

### **Month 2: Expansion**
- Add authentication flow checks
- Add database health checks (if separate)
- Consider adding staging environment monitoring

### **Month 3: Enterprise Readiness**
- Make status page public (if approved)
- Generate uptime SLA reports
- Document for sales team

---

## Appendix A: Actual Endpoint URLs

```json
{
  "environment": "longdev",
  "base_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
  "endpoints": {
    "health": "/health",
    "tests": "/tests",
    "runs": "/runs-light",
    "files": "/files/{path}"
  },
  "critical_routes": [
    "GET /health",
    "GET /tests",
    "POST /start-benchmark",
    "GET /runs/{run_id}/status"
  ]
}
```

---

## Appendix B: Status Page URL Options

**Option 1:** Subdomain on existing domain
- `monitoring.tryshortcut.ai` (if DNS controlled)
- `status-dev.tryshortcut.ai`

**Option 2:** Better Stack default
- `shortcut-dev.betteruptime.com` (free)
- Custom domain requires DNS setup

**Option 3:** Internal only (password protected)
- Any URL, but require password
- Share with enterprise prospects via direct link

**Recommendation:** Use Better Stack default for now, migrate to custom domain later.

---

**Questions? Blockers? Reach out in `#monitoring-setup` Slack channel.**
