# Critical Priority Fixes (Week 1)

**Priority:** 🔴 P0 - Fix Immediately
**Estimated Effort:** 2-3 days
**Owner:** Doc writer agent + Infrastructure lead
**Deadline:** End of Week 1

---

## Overview

These fixes address critical gaps that could block engineers during production incidents, cause cost overruns, or lead to confusion due to broken examples.

**Impact if not fixed:**
- Engineers blocked during 2am incidents with no clear escalation path
- Surprise cloud bills due to auto-scaling with no cost visibility
- New engineers confused by hardcoded URLs that don't match their environment
- Future engineers making decisions without understanding historical context

---

## Prompt 1: Add Production Incident Response Runbook

### Context
Currently, if the benchmarking system fails in production (e.g., all benchmarks timing out, database connection failures), there's no clear runbook for on-call engineers. This creates chaos during incidents.

### Target File
`benchmarking/docs/05-troubleshooting.md`

### Prompt for Doc Writer Agent

```
Create a new section in benchmarking/docs/05-troubleshooting.md called "Production Incident Response" at the top of the document (after Table of Contents).

Include the following subsections:

1. **Severity Levels** - Define P0, P1, P2, P3 with response times
   - P0: System completely down, no workarounds available
   - P1: Major feature broken, affecting all users
   - P2: Minor feature degraded, workaround exists
   - P3: Cosmetic issue, no functional impact

2. **Escalation Matrix** - Who to contact for each severity
   - Create a table with columns: Severity | First Contact | Escalate After | Final Escalation
   - Include Slack channels: #incidents, #oncall, specific team channels

3. **Common Production Issues** - Top 5 production problems with immediate fixes
   - Modal containers OOM killed
   - Database connection pool exhausted
   - Playwright queue deadlock
   - GCS rate limiting
   - PostgreSQL locks

4. **Rollback Procedures** - Step-by-step commands to rollback bad deploys
   - Backend rollback: exact modal commands with example
   - Frontend rollback: exact vercel commands
   - Database rollback: how to restore from backup
   - Verification steps after rollback

5. **Post-Incident Template** - What to document after resolving
   - Timeline of events
   - Root cause analysis
   - Action items to prevent recurrence

Format with clear code blocks for all commands. Use warning callouts for dangerous operations.
```

### Acceptance Criteria
- [ ] Severity levels clearly defined with examples
- [ ] Escalation matrix has real Slack channels
- [ ] Rollback commands are copy-pasteable
- [ ] Each production issue has immediate fix steps
- [ ] Post-incident template is actionable

### Testing
Have an engineer unfamiliar with the system read the runbook and verify they could follow it during a simulated incident.

---

## Prompt 2: Document Cost Model and Optimization

### Context
Modal can auto-scale to 700 containers. Engineers need to understand what this costs and how to optimize. Without cost visibility, teams may accidentally run expensive benchmarks or over-provision resources.

### Target File
`benchmarking/docs/01-architecture-overview.md`

### Prompt for Doc Writer Agent

```
Add a new section to benchmarking/docs/01-architecture-overview.md called "Cost Analysis" after the "Technology Stack Summary" section.

Include:

1. **Cost Breakdown Table**
   - Create a table with columns: Service | Unit Cost | Monthly Cost @ Low Load | Monthly Cost @ High Load | Cost Driver
   - Include: Modal compute (container-hours), Cloud SQL (instance + storage), GCS (storage + operations), Ocean archival, Browserbase
   - Use realistic numbers based on: 100 runs/day (low), 500 runs/day (high)
   - Add note: "Costs as of January 2025, subject to change"

2. **Cost Optimization Strategies**
   - List 5-7 actionable optimizations with expected savings:
     * Reduce Playwright queue size during off-hours (save 30%)
     * Use Calamine backend instead of OpenPyXL for verification (save 15%)
     * Archive runs >90 days to Ocean instead of keeping in Cloud SQL (save 20%)
     * Batch verification runs instead of spawning individually
     * Set aggressive scaledown times for non-peak hours
   - For each strategy, include: what to change, expected savings, trade-offs

3. **Cost Monitoring**
   - Where to view Modal costs: exact URL and dashboard location
   - How to set up cost alerts in GCP
   - Query to find most expensive benchmark runs
   - Red flags: "If daily costs exceed $X, investigate immediately"

4. **Cost vs Performance Trade-offs**
   - Table showing: Configuration | Speed | Cost | Recommended For
   - Example rows: Max performance (700 containers), Balanced (300 containers), Cost-optimized (100 containers)

Use callout boxes to highlight cost-saving tips.
```

### Acceptance Criteria
- [ ] Cost breakdown table has realistic numbers
- [ ] At least 5 optimization strategies documented
- [ ] Cost monitoring instructions are step-by-step
- [ ] Trade-off matrix helps decision-making
- [ ] Red flags clearly defined

### Testing
Finance team reviews cost numbers for accuracy. Engineers verify they can access Modal cost dashboard using the instructions.

---

## Prompt 3: Create Architectural Decision Records (ADR) Document

### Context
Why Modal over AWS Lambda? Why PostgreSQL over DynamoDB? Why dual persistence? Future engineers need context about these decisions to maintain and evolve the system intelligently.

### Target File
Create new: `benchmarking/docs/00-decision-log.md`

### Prompt for Doc Writer Agent

```
Create a new file: benchmarking/docs/00-decision-log.md

Structure:
1. **Introduction** - Explain what ADRs are and why they exist
   - "This document records major architectural decisions for the benchmarking system"
   - "Format inspired by Michael Nygard's ADR template"

2. **ADR Template** - Show the format used
   ```markdown
   ## ADR-XXX: [Title]
   **Date:** YYYY-MM-DD
   **Status:** Proposed | Accepted | Deprecated | Superseded
   **Deciders:** [Names]

   ### Context
   What is the issue we're trying to solve?

   ### Decision
   What did we decide to do?

   ### Rationale
   Why this decision over alternatives?

   ### Consequences
   Positive: [benefits]
   Negative: [trade-offs, limitations]

   ### Alternatives Considered
   - Option A: why rejected
   - Option B: why rejected
   ```

3. **Create these specific ADRs:**
   - ADR-001: Use Modal for Serverless Orchestration (vs AWS Lambda, GCP Cloud Run)
   - ADR-002: Use PostgreSQL for Operational Data (vs DynamoDB, MongoDB)
   - ADR-003: Use Dual Persistence (PostgreSQL + Ocean) (vs single source)
   - ADR-004: Use Queue-Based Throttling for Playwright (vs semaphore, rate limiter)
   - ADR-005: Use Fire-and-Forget for Verification (vs blocking calls)

For each ADR, research the codebase to infer realistic context, rationale, and consequences. Be specific about trade-offs.

4. **How to Add New ADRs** - Instructions for future engineers

Update the main README.md to link to this document in the documentation index.
```

### Acceptance Criteria
- [ ] Template is clear and follows Michael Nygard's format
- [ ] All 5 ADRs completed with realistic rationale
- [ ] Each ADR has at least 2 alternatives considered
- [ ] Consequences section lists both positives and negatives
- [ ] README.md updated with link to ADR document

### Testing
Senior engineers review ADRs for accuracy. Ask: "Would this help a new engineer understand why we made this choice?"

---

## Prompt 4: Fix All Hardcoded URLs

### Context
Documentation examples use hardcoded URLs like `https://shortcut-longdev--benchmark-service-benchmark-api.modal.run`. When engineers copy these examples in staging or production environments, they'll fail. This causes confusion and wasted time.

### Target Files
All files in `benchmarking/docs/`

### Prompt for Doc Writer Agent

```
Search through ALL documentation files in benchmarking/docs/ and replace hardcoded URLs with environment variable references.

Specifically find and fix:
1. "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
2. "https://dev.tryshortcut.ai"
3. Any other hardcoded production/staging URLs

Replacement strategy:
1. In 03-api-reference.md, add this section at the very top after the header:

## Environment URLs

| Environment | Shortcut URL | Modal API Base URL |
|-------------|--------------|-------------------|
| Development | https://dev.tryshortcut.ai | https://dev--benchmark-service.modal.run |
| Staging | https://staging.tryshortcut.ai | https://staging--benchmark-service.modal.run |
| Production | https://tryshortcut.ai | https://prod--benchmark-service.modal.run |

**All examples below use environment variables:**
- `$SHORTCUT_URL` - Your Shortcut environment URL
- `$API_URL` - Your Modal API base URL

**Set your environment:**
```bash
# Development
export SHORTCUT_URL="https://dev.tryshortcut.ai"
export API_URL="https://dev--benchmark-service.modal.run"
```

2. Replace all example commands:
   - Before: `curl https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/health`
   - After: `curl $API_URL/health`

3. In code examples, use environment variables:
   - Python: `os.environ["API_URL"]`
   - TypeScript: `process.env.NEXT_PUBLIC_MODAL_API_BASE_URL`

4. Add a note in 02-getting-started.md about setting up environment variables BEFORE running examples.

Verify: No hardcoded URLs should remain in any example commands or code blocks.
```

### Acceptance Criteria
- [ ] Environment URL table added to 03-api-reference.md
- [ ] All curl examples use $API_URL
- [ ] All Python examples use os.environ[]
- [ ] All TypeScript examples use process.env[]
- [ ] 02-getting-started.md has environment setup section
- [ ] No hardcoded URLs remain in any doc file

### Testing
- Use `grep -r "https://.*modal.run" benchmarking/docs/` to verify no hardcoded URLs remain
- Have engineer follow setup guide and verify examples work with their environment

---

## Execution Checklist

### Day 1: Planning
- [ ] Assign prompts to doc writer agent
- [ ] Set up review schedule with infrastructure lead
- [ ] Create draft timeline

### Day 2-3: Execution
- [ ] Run Prompt 1 (Incident Response)
- [ ] Review and test runbook
- [ ] Run Prompt 2 (Cost Model)
- [ ] Verify cost numbers with finance

### Day 4-5: Execution & Review
- [ ] Run Prompt 3 (ADR Document)
- [ ] Senior engineer review of ADRs
- [ ] Run Prompt 4 (Fix URLs)
- [ ] Automated grep check for hardcoded URLs

### End of Week 1: Validation
- [ ] Junior engineer reviews all changes
- [ ] Test rollback procedures in staging
- [ ] Verify environment variable examples work
- [ ] Update execution-tracker.md with completion status

---

## Success Metrics

**Immediate (Week 1):**
- All 4 prompts completed and reviewed
- Zero hardcoded URLs in documentation
- Incident runbook validated by on-call engineer

**30 Days:**
- Zero incidents where engineer says "I didn't know who to contact"
- No surprise cloud bills
- No Slack questions about "why did we choose X"

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Cost numbers become outdated | Medium | Add note "as of January 2025" and quarterly review |
| ADRs don't reflect actual decisions | High | Senior engineer review before merge |
| Rollback procedures don't work | Critical | Test in staging before documenting |
| Environment variables not set | Medium | Add validation script to getting started |

---

## Next Steps After Completion

1. Move to high priority fixes (Week 2)
2. Monitor #benchmarking-help for reduction in questions
3. Schedule quarterly doc review to keep fresh
4. Add new ADRs as major decisions are made

---

**Questions? Contact @cto or #engineering-docs**
