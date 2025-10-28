# Team Execution Guide - Visual Workflow

## Quick Overview

**Goal:** Set up production monitoring in 5 days with 3 engineers working in parallel
**Strategy:** Minimize dependencies, maximize parallel work, clear handoffs

---

## Visual Timeline

```
Day 0: SETUP (All Engineers - 2 hours)
═══════════════════════════════════════════════════════════════
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   │             │             │             │
   │  Create     │  Set up     │  Create     │
   │  Better     │  Modal      │  test       │
   │  Stack      │  workspace  │  structure  │
   │  account    │             │             │
   └─────────────┴─────────────┴─────────────┘
                       ↓
              shared/endpoints.json
              (Source of truth)

Day 1: FOUNDATION (Independent - No blockers)
═══════════════════════════════════════════════════════════════
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   ├─────────────┼─────────────┼─────────────┤
   │ API client  │ Canary task │ Test        │
   │ wrapper     │ design      │ framework   │
   │             │             │             │
   │ Test: can   │ Test: can   │ Test:       │
   │ create 1    │ run task    │ mocks work  │
   │ monitor     │ manually    │             │
   └─────────────┴─────────────┴─────────────┘

Day 2: CORE IMPLEMENTATION (One dependency: A→B)
═══════════════════════════════════════════════════════════════
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   ├─────────────┼─────────────┼─────────────┤
   │ Monitor     │ Modal       │ Runbooks    │
   │ sync logic  │ checks      │ writing     │
   │             │             │             │
   │ Create      │ Heartbeat   │ CI/CD       │
   │ heartbeats  │ pinger      │ design      │
   │             │             │             │
   │ OUTPUT:     │ INPUT:      │             │
   │ heartbeat_  │ heartbeat_  │             │
   │ urls.json ──┼→ urls.json  │             │
   └─────────────┴─────────────┴─────────────┘
        │
        └─────► CRITICAL HANDOFF
                (End of Day 2)

Day 3: INTEGRATION (B depends on A's Day 2 output)
═══════════════════════════════════════════════════════════════
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   ├─────────────┼─────────────┼─────────────┤
   │ Status page │ Deploy      │ Integration │
   │ setup       │ Modal       │ tests       │
   │             │ checks      │             │
   │ Configure   │ Test cron   │ E2E test    │
   │ groups      │ schedules   │ suite       │
   └─────────────┴─────────────┴─────────────┘
                       ↓
              DEMO: Full flow working

Day 4: REFINEMENT (Independent - Parallel polish)
═══════════════════════════════════════════════════════════════
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   ├─────────────┼─────────────┼─────────────┤
   │ Alert       │ Add retry   │ GitHub      │
   │ config      │ logic       │ Actions     │
   │             │             │             │
   │ Tune        │ Add logging │ PR checks   │
   │ thresholds  │             │             │
   └─────────────┴─────────────┴─────────────┘

Day 5: VALIDATION (All engineers together)
═══════════════════════════════════════════════════════════════
   ┌───────────────────────────────────────────┐
   │  Morning: Production Validation (2 hours) │
   │  - Monitor dashboard                      │
   │  - Trigger test failures                  │
   │  - Verify alerts                          │
   └───────────────────────────────────────────┘
                       ↓
   ┌─────────────┬─────────────┬─────────────┐
   │ Engineer A  │ Engineer B  │ Engineer C  │
   ├─────────────┼─────────────┼─────────────┤
   │ Polish      │ Modal       │ Ops         │
   │ docs        │ docs        │ readiness   │
   └─────────────┴─────────────┴─────────────┘
                       ↓
              Team Handoff & Demo
              🎉 LAUNCH 🎉
```

---

## Dependency Graph

```
                  ┌──────────────┐
                  │   Day 0      │
                  │   Setup      │
                  └──────┬───────┘
                         │
         ┌───────────────┼───────────────┐
         │               │               │
    ┌────▼────┐    ┌────▼────┐    ┌────▼────┐
    │ Eng A   │    │ Eng B   │    │ Eng C   │
    │ Day 1   │    │ Day 1   │    │ Day 1   │
    └────┬────┘    └────┬────┘    └────┬────┘
         │               │               │
    ┌────▼────┐    ┌────▼────┐    ┌────▼────┐
    │ Eng A   │    │ Eng B   │    │ Eng C   │
    │ Day 2   │    │ Day 2   │    │ Day 2   │
    └────┬────┘    └────┬────┘    └─────────┘
         │               │
         │    heartbeat_ │
         │    urls.json  │
         └──────────────►│
                         │
                    ┌────▼────┐
                    │ Eng B   │
                    │ Day 3   │
                    │ Deploy  │
                    └────┬────┘
                         │
              ┌──────────┼──────────┐
              │          │          │
         ┌────▼────┐┌────▼────┐┌───▼─────┐
         │ Eng A   ││ Eng B   ││ Eng C   │
         │ Day 3-4 ││ Day 3-4 ││ Day 3-4 │
         └────┬────┘└────┬────┘└────┬────┘
              │          │          │
              └──────────┼──────────┘
                         │
                  ┌──────▼───────┐
                  │   Day 5      │
                  │  Validation  │
                  └──────────────┘
```

**Legend:**
- `→` : Hard dependency (blocks next step)
- `│` : Can work in parallel

---

## Workspace Isolation (Zero Merge Conflicts)

```
monitoring/
│
├── betterstack/          ← Engineer A works here ONLY
│   ├── config.py
│   ├── monitors.py
│   ├── endpoints.py
│   └── status_page.py
│
├── checks/               ← Engineer B works here ONLY
│   ├── health_checks.py
│   ├── e2e_benchmark.py
│   ├── verification_test.py
│   └── heartbeat_pinger.py
│
├── integration/          ← Engineer C works here ONLY
│   ├── tests/
│   ├── .github/workflows/
│   └── runbooks/
│
└── shared/               ← Read-only for everyone
    ├── endpoints.json        (created Day 0)
    └── heartbeat_urls.json   (created Day 2 by A)
```

**Strategy:** Each engineer owns their folder, no cross-contamination

---

## Daily Standup Format (15 min @ 10am)

```
┌─────────────────────────────────────────────────────────┐
│ Standup Template                                        │
├─────────────────────────────────────────────────────────┤
│                                                         │
│ Engineer A:                                             │
│   ✅ Yesterday: [what you completed]                    │
│   🔨 Today: [what you're working on]                    │
│   🚧 Blockers: [any blockers]                           │
│                                                         │
│ Engineer B:                                             │
│   ✅ Yesterday: [what you completed]                    │
│   🔨 Today: [what you're working on]                    │
│   🚧 Blockers: [any blockers]                           │
│   ⏳ Waiting on: [dependencies from A]                  │
│                                                         │
│ Engineer C:                                             │
│   ✅ Yesterday: [what you completed]                    │
│   🔨 Today: [what you're working on]                    │
│   🚧 Blockers: [any blockers]                           │
│                                                         │
│ Actions:                                                │
│   □ [Any immediate unblocking needed]                   │
│   □ [Handoffs scheduled]                                │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## Critical Handoff: End of Day 2

**From:** Engineer A
**To:** Engineer B
**Artifact:** `shared/heartbeat_urls.json`

### Handoff Checklist:

Engineer A (giver):
- [ ] Run `python betterstack/monitors.py --apply`
- [ ] Verify 2 heartbeat monitors created in Better Stack dashboard
- [ ] Copy heartbeat URLs to `shared/heartbeat_urls.json`
- [ ] Git commit and push
- [ ] Notify Engineer B in Slack: "Heartbeat URLs ready in shared/heartbeat_urls.json"

Engineer B (receiver):
- [ ] Git pull latest
- [ ] Verify `shared/heartbeat_urls.json` exists
- [ ] Update `checks/heartbeat_pinger.py` to load from JSON
- [ ] Test locally with curl: `curl <heartbeat_url>`
- [ ] Confirm receipt in Slack

**If blocked:** Engineer B can proceed with dummy URLs, swap in real ones when ready.

---

## Unblocking Strategies

### Scenario 1: Engineer B Blocked Waiting for Heartbeat URLs

**Problem:** Engineer A is behind schedule, Engineer B needs URLs to continue.

**Solution:**
```python
# checks/heartbeat_pinger.py
HEARTBEAT_URLS = {
    "e2e_benchmark": os.getenv(
        "E2E_HEARTBEAT_URL",
        "https://httpbin.org/status/200"  # Dummy URL for testing
    ),
    "verification": os.getenv(
        "VERIFICATION_HEARTBEAT_URL",
        "https://httpbin.org/status/200"  # Dummy URL for testing
    )
}
```

Engineer B can:
1. Continue development with dummy URLs
2. Test ping logic works
3. Swap in real URLs from `shared/heartbeat_urls.json` when available

### Scenario 2: Better Stack API Key Issues

**Problem:** API key not working, Engineer A can't create monitors.

**Solution:**
1. **Immediate:** Use Better Stack UI to create monitors manually
2. **Day 2:** Debug API key issue with Better Stack support
3. **Day 3:** Migrate to API-managed monitors

This unblocks Engineer B who can get heartbeat URLs from UI.

### Scenario 3: Modal Check Won't Run

**Problem:** Engineer B's Modal function errors out.

**Solution:**
1. Test with minimal Modal function first:
   ```python
   @app.function()
   def test_hello():
       return {"status": "success"}
   ```
2. If that works, incrementally add complexity
3. Check Modal logs: `modal app logs`
4. Ask Engineer C to help debug

---

## Success Signals (What Good Looks Like)

### End of Day 1:
- ✅ Engineer A can create a test monitor via API
- ✅ Engineer B can run canary task manually
- ✅ Engineer C has passing test mocks

### End of Day 2:
- ✅ `shared/heartbeat_urls.json` exists and has 2 URLs
- ✅ Engineer A's monitor sync is idempotent (run twice, same result)
- ✅ Engineer B's Modal checks can ping a test URL
- ✅ Engineer C has 3 runbook drafts

### End of Day 3:
- ✅ Status page is live and shows all monitors
- ✅ Modal checks are deployed and running on schedule
- ✅ Integration tests pass

### End of Day 4:
- ✅ Alerts fire when manually triggered
- ✅ Retry logic handles transient failures
- ✅ GitHub Actions pipelines are working

### End of Day 5:
- ✅ Full team can view status page
- ✅ Incident response runbook is complete
- ✅ Monitoring is merged to main
- 🎉 **Monitoring is live!**

---

## Communication Channels

### Slack: `#monitoring-setup`

**Use for:**
- ✅ Daily standups (async or sync)
- ✅ Blocker notifications
- ✅ Handoff confirmations
- ✅ Questions and clarifications

**Don't use for:**
- ❌ Long technical discussions (use PRs/docs)
- ❌ Actual production alerts (use `#alerts` later)

### Git Commits

**Commit frequently:**
```bash
# Engineer A
git add betterstack/
git commit -m "feat(monitoring): add Better Stack API client"
git push origin feat/monitoring-setup

# Engineer B
git add checks/
git commit -m "feat(monitoring): add canary task definition"
git push origin feat/monitoring-setup

# Engineer C
git add integration/
git commit -m "feat(monitoring): add test framework"
git push origin feat/monitoring-setup
```

**Merge strategy:**
- Pull before pushing: `git pull --rebase`
- Minimal conflicts expected (isolated workspaces)
- Daily merges to keep branch fresh

---

## Emergency Escalation

### If Blocked > 2 Hours:

1. **Post in Slack:** "@here I'm blocked on [X], need help"
2. **Tag relevant person:** "@engineer-name can you help with [Y]?"
3. **Escalate to CTO:** If no response in 30 minutes

### If Falling Behind Schedule:

**Options:**
1. **Descope:** Drop nice-to-haves (Slack alerts, advanced features)
2. **Parallelize differently:** Swap tasks if one person is ahead
3. **Extend timeline:** Add 1-2 days if critical

**Must-haves by Day 5:**
- 3 HTTP monitors (Engineer A)
- Status page (Engineer A)
- Email alerts (Engineer A)
- 1 working synthetic check (Engineer B)
- Basic runbook (Engineer C)

---

## Post-Launch (Week 2)

### Week 2 Focus: Observation & Tuning

**All engineers:**
- Monitor false positive rate
- Tune thresholds if alerts are too noisy
- Add missing monitors if critical gaps identified

**Engineer A:**
- Monitor Better Stack for billing/usage
- Add more endpoints if requested

**Engineer B:**
- Monitor Modal compute costs
- Optimize check execution if expensive

**Engineer C:**
- Collect feedback from team
- Update runbooks based on real incidents
- Add on-call rotation (PagerDuty/Opsgenie)

---

## FAQ

### Q: What if we only have 2 engineers available?

**A:** Combine roles:
- Engineer A: Better Stack + Integration (A + C)
- Engineer B: Modal checks + Testing (B + C)
- Timeline: Extends to 7-10 days

### Q: What if Better Stack is too expensive?

**A:** Alternatives:
- UptimeRobot (cheaper, less features)
- Pingdom (similar price)
- Build custom (not recommended, takes 3-4 weeks)

### Q: Can we add more endpoints later?

**A:** Yes! Just:
1. Add to `shared/endpoints.json`
2. Run `python betterstack/monitors.py --apply`
3. Deploy updated config

### Q: What if Modal goes down?

**A:** You'll know because:
1. Better Stack HTTP checks will fail (external monitoring)
2. Heartbeats will stop (no pings received)
3. Both will trigger alerts

---

**Ready to start? Go to [plan.md](plan.md) for detailed day-by-day tasks!**
