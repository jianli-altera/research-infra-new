# Documentation Fixes - Quick Reference Card

**Print this or keep it open while working!**

---

## 📊 Overall Status

| Priority | Prompts | Files | Status |
|----------|---------|-------|--------|
| 🔴 **Critical** | 1-4 | 01-critical-fixes.md | ⬜ |
| 🟡 **High** | 5-7 | 02-high-priority-fixes.md | ⬜ |
| 🟢 **Medium** | 8-10 | 03-medium-priority-fixes.md | ⬜ |

**Progress:** ☐☐☐☐☐☐☐☐☐☐ 0/10 prompts complete

---

## 🔴 Week 1: Critical (Must Do)

### ✅ Prompt 1: Incident Response Runbook
- **File:** 05-troubleshooting.md
- **What:** Add production incident response section
- **Why:** Engineers blocked at 2am with no escalation path
- **Done when:** On-call engineer can follow runbook during incident

### ✅ Prompt 2: Cost Model
- **File:** 01-architecture-overview.md
- **What:** Document costs and optimization strategies
- **Why:** No visibility into Modal auto-scaling costs
- **Done when:** Engineers know cost of 100 vs 500 runs/day

### ✅ Prompt 3: Architectural Decisions
- **File:** 00-decision-log.md (NEW)
- **What:** Create ADR document with 5 key decisions
- **Why:** Future engineers don't know why we chose Modal/PostgreSQL
- **Done when:** New engineer understands rationale for all major choices

### ✅ Prompt 4: Fix URLs
- **File:** All docs
- **What:** Replace hardcoded URLs with env vars
- **Why:** Examples break in different environments
- **Done when:** `grep -r "https://.*modal.run" docs/` returns 0 results

---

## 🟡 Week 2: High Priority (Should Do)

### ✅ Prompt 5: Performance Benchmarks
- **File:** 05-troubleshooting.md
- **What:** Add P50/P95/P99 latency expectations
- **Why:** Engineers ask "is this slow?" constantly
- **Done when:** Engineers know when to investigate performance

### ✅ Prompt 6: Verification Examples
- **File:** 07-verification-system.md
- **What:** Add hands-on examples and sample files
- **Why:** Hard to test verification logic locally
- **Done when:** ML engineer can develop new verifier using examples

### ✅ Prompt 7: Validation Checklist
- **File:** 02-getting-started.md
- **What:** 12-step checklist to verify setup
- **Why:** Engineers don't know if setup is complete
- **Done when:** New engineer validates setup in <20 minutes

---

## 🟢 Week 3: Medium Priority (Nice to Have)

### ✅ Prompt 8: Glossary
- **File:** 09-glossary.md (NEW)
- **What:** Define 50+ terms (Shortcut, Longcut, Stage 1/2, etc.)
- **Why:** Repetitive "what does X mean?" questions
- **Done when:** All key terms defined with cross-references

### ✅ Prompt 9: Testing Philosophy
- **File:** 04-development-guide.md
- **What:** Add section on what/when/how to test
- **Why:** Inconsistent testing practices across team
- **Done when:** Engineers reference philosophy in code reviews

### ✅ Prompt 10: Mermaid ERD
- **File:** 06-database-schema.md
- **What:** Replace ASCII with Mermaid diagram
- **Why:** ASCII hard to read, Mermaid renders beautifully
- **Done when:** Diagram renders in GitHub with all relationships

---

## 🎯 Success Checklist

After completing all prompts, verify:

- [ ] **No hardcoded URLs** - `grep -r "https://.*modal.run" docs/`
- [ ] **All cross-links work** - Click every [link](./file.md)
- [ ] **All code examples run** - Copy-paste and test
- [ ] **Junior engineer review** - Can they follow the docs?
- [ ] **Slack questions drop** - Monitor #benchmarking-help
- [ ] **Setup time <30min** - Time a new engineer setup
- [ ] **Metrics tracked** - Update execution-tracker.md
- [ ] **Team announcement** - Share completion in #engineering

---

## 🚨 Red Flags

**Stop and escalate if:**
- ❌ 3+ prompts blocked for >2 days
- ❌ Engineer feedback consistently negative
- ❌ Code examples don't work
- ❌ Timeline slipping by >1 week
- ❌ Scope creeping beyond 10 prompts

**Escalate to:** CTO + Infrastructure lead

---

## 📋 Daily Workflow

### Morning (15 min)
1. Check execution-tracker.md for blockers
2. Review any overnight feedback
3. Plan today's work (which prompt?)

### During Work (4-6 hours per prompt)
1. Read prompt carefully
2. Create/update documentation
3. Self-review against acceptance criteria
4. Test all examples and commands
5. Get peer review
6. Iterate based on feedback

### End of Day (10 min)
1. Update execution-tracker.md
2. Note any blockers or issues
3. Share progress in #engineering-docs
4. Plan tomorrow

---

## 🎨 Documentation Quality Checklist

For every section you write:

- [ ] **Clear heading** - Descriptive, scannable
- [ ] **TL;DR** - 2-3 sentence summary at top
- [ ] **Examples** - Show, don't just tell
- [ ] **Commands tested** - Every bash/curl command works
- [ ] **Code tested** - Every Python/TypeScript snippet runs
- [ ] **Links work** - All cross-references valid
- [ ] **Formatting consistent** - Same style throughout
- [ ] **Callouts used** - 💡 TIP, ⚠️ WARNING, 🚨 CRITICAL
- [ ] **No typos** - Run spell check
- [ ] **Updated date** - Change "Last Updated" field

---

## 🔗 Quick Links

### Files
- [Summary](./00-documentation-review-summary.md) - Big picture
- [Critical](./01-critical-fixes.md) - Week 1 prompts
- [High](./02-high-priority-fixes.md) - Week 2 prompts
- [Medium](./03-medium-priority-fixes.md) - Week 3 prompts
- [Tracker](./execution-tracker.md) - Progress tracking

### Documentation
- `benchmarking/docs/` - Target directory
- `benchmarking/docs/README.md` - Main entry point

### Tools
- Modal Dashboard: https://modal.com
- GitHub: Review PRs for doc changes
- VS Code: Edit markdown locally

---

## 💬 Communication Templates

### When Starting a Prompt
```
📝 Starting work on Prompt [X]: [Name]
Target: [file]
ETA: [X hours/days]
Will request review from: [names]
```

### When Blocked
```
🚧 Blocked on Prompt [X]: [Name]
Issue: [description]
Need: [what's needed to unblock]
Impact: [can continue with other prompts? Y/N]
Escalating to: [name]
```

### When Complete
```
✅ Completed Prompt [X]: [Name]
Changes: [brief description]
Reviewers: [who reviewed]
Location: [file path]
Next: Moving to Prompt [X+1]
```

---

## 📞 Emergency Contacts

| Issue | Contact | How |
|-------|---------|-----|
| Technical questions | Infrastructure lead | @infra-lead in Slack |
| Content questions | CTO | @cto in Slack |
| Blocked >2 days | CTO | DM or mention in #engineering-docs |
| Scope questions | Product lead | @product-lead in Slack |

---

## 🎯 Remember

**Core Principle:**
> "Documentation should reduce Slack questions and unblock engineers at 2am."

**Quality > Speed:**
> Better to do 10 prompts excellently than 20 prompts poorly.

**Test Everything:**
> If you haven't run the command yourself, it doesn't work.

**Get Feedback:**
> Your audience is engineers. Ask them if it's useful.

**Celebrate Progress:**
> Each completed prompt makes everyone's life better!

---

## ⏱️ Time Estimates

| Task | Estimated Time |
|------|---------------|
| Read prompt | 5 min |
| Draft content | 1-2 hours |
| Test examples | 30-60 min |
| Self-review | 15-30 min |
| Peer review | 30-60 min |
| Iterate | 30-60 min |
| Update tracker | 5 min |
| **Total per prompt** | **4-6 hours** |

**Weekly capacity:**
- If full-time on docs: ~8 prompts/week
- If 50% time on docs: ~4 prompts/week
- If 25% time on docs: ~2 prompts/week

---

## 📈 Progress Tracking

Track your progress visually:

```
Week 1: ☐ ☐ ☐ ☐     (Prompts 1-4)
Week 2: ☐ ☐ ☐       (Prompts 5-7)
Week 3: ☐ ☐ ☐       (Prompts 8-10)
```

As you complete prompts, replace ☐ with ✅:

```
Week 1: ✅ ✅ ☐ ☐     (2/4 complete)
Week 2: ☐ ☐ ☐       (0/3 complete)
Week 3: ☐ ☐ ☐       (0/3 complete)
```

---

**Keep this reference card open while working!**

**Good luck! You've got this! 🚀**
