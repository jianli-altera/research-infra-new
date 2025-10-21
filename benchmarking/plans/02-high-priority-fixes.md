# High Priority Fixes (Week 2)

**Priority:** 🟡 P1 - Fix Within 2 Weeks
**Estimated Effort:** 3-4 days
**Owner:** Doc writer agent + ML team
**Deadline:** End of Week 2

---

## Overview

These fixes address gaps that cause engineers to waste time debugging "normal" behavior, struggle to validate their setups, or find it difficult to test verification logic locally.

**Impact if not fixed:**
- Engineers spend hours debugging issues that are actually normal behavior
- New engineers can't confidently validate their setup is working
- Verification development is slow due to lack of local testing examples

---

## Prompt 5: Add Performance Benchmarks and SLAs

### Context
Engineers frequently ask "Is my benchmark run slow?" or "Should I be worried about this 3-minute verification?" Without documented performance expectations, every deviation feels like a problem, creating noise and wasting engineering time.

### Target File
`benchmarking/docs/05-troubleshooting.md`

### Prompt for Doc Writer Agent

```
Add a new section to benchmarking/docs/05-troubleshooting.md called "Performance Expectations" (insert after Table of Contents, before "Common Issues").

Include:

1. **Expected Latencies Table**
   | Operation | P50 (Median) | P95 | P99 | Timeout | When to Investigate |
   |-----------|--------------|-----|-----|---------|-------------------|
   | Stage 1 (Shortcut execution) | 2 min | 5 min | 8 min | 10 min | If >5 tasks exceed P95 |
   | Stage 2 (Programmatic verification) | 30 sec | 2 min | 3 min | 5 min | If any task exceeds P99 |
   | API GET /benchmarks/:id | 100ms | 500ms | 1s | 2s | If P95 > 1s for 5min |
   | API POST /start-benchmark | 200ms | 800ms | 1.5s | 3s | If P95 > 2s |
   | Frontend dashboard load | 1s | 3s | 5s | 10s | If P50 > 2s |

2. **Performance Troubleshooting Decision Tree**
   ```
   Is Stage 1 slow?
   ├─ YES → Check Playwright queue depth
   │   ├─ Queue full (>280/300) → Expected, wait for slots
   │   └─ Queue not full → Check Shortcut service status
   └─ NO → Is Stage 2 slow?
       ├─ YES → Check verification type
       │   ├─ spreadsheetbench → Check if large file (>5MB)
       │   └─ accuracy → Check if many cells (>10k)
       └─ NO → Is API slow?
           ├─ YES → Check database connections
           └─ NO → Is Frontend slow?
               └─ YES → Check network waterfall in DevTools
   ```

3. **How to Measure Performance**
   - Where to find execution times: Modal dashboard → Function logs → Look for "execution_time_ms"
   - How to query slow runs from database:
   ```sql
   SELECT benchmark_id, task_id, execution_time_ms
   FROM programmatic_scores
   WHERE execution_time_ms > 180000  -- 3 minutes
   ORDER BY execution_time_ms DESC
   LIMIT 20;
   ```
   - How to use browser DevTools to measure frontend performance

4. **Performance Optimization Checklist**
   - [ ] Database indexes exist on frequently queried columns
   - [ ] Playwright queue size appropriate for load
   - [ ] Verification using fastest backend (Calamine for read-only)
   - [ ] GCS files cached when possible
   - [ ] Frontend using React.memo for expensive components
   - [ ] API responses paginated (not fetching all data)

Add this content with clear formatting, code blocks, and actionable next steps.
```

### Acceptance Criteria
- [ ] Latency table has realistic numbers for all key operations
- [ ] Decision tree is actionable and clear
- [ ] SQL queries are tested and work
- [ ] Performance optimization checklist is comprehensive
- [ ] "When to investigate" thresholds are realistic

### Testing
- Run 10 benchmark runs and verify latencies match documented P50/P95
- Validate SQL query returns correct results
- Have engineers test decision tree with real performance issues

---

## Prompt 6: Enhance Verification Guide with Real Examples

### Context
The verification guide (07-verification-system.md) explains concepts well but lacks hands-on examples. Engineers trying to develop new verifiers struggle because they can't easily test the verification pipeline locally.

### Target File
`benchmarking/docs/07-verification-system.md`

### Prompt for Doc Writer Agent

```
Enhance benchmarking/docs/07-verification-system.md by adding a new section called "Hands-On Examples" after the "Overview" section.

Create this section with:

1. **Download Sample Files**
   - Add instructions to download example test files:
   ```bash
   # Create sample directory
   mkdir ~/benchmark-examples
   cd ~/benchmark-examples

   # Download sample files (provide actual GCS paths if they exist, or note "TODO: Create these files")
   # For now, show how to create minimal examples:

   # Create sample input file
   python -c "
   import openpyxl
   wb = openpyxl.Workbook()
   ws = wb.active
   ws['A1'] = 'Revenue'
   ws['A2'] = 'Expenses'
   ws['A3'] = 'Net Income'
   wb.save('sample_income_statement_init.xlsx')
   "

   # Create sample golden file
   python -c "
   import openpyxl
   wb = openpyxl.Workbook()
   ws = wb.active
   ws['A1'] = 'Revenue'
   ws['B1'] = 100000
   ws['A2'] = 'Expenses'
   ws['B2'] = 60000
   ws['A3'] = 'Net Income'
   ws['B3'] = '=B1-B2'
   wb.save('sample_income_statement_golden.xlsx')
   "
   ```

2. **Run Verification Locally**
   - Show complete working example:
   ```python
   # test_verification.py
   from programmatic_verification.verification_core import core_verification
   from programmatic_verification.verification_core import VerificationInput

   # Create test input
   input_data = VerificationInput(
       input_file="sample_income_statement_init.xlsx",
       golden_file="sample_income_statement_golden.xlsx",
       agent_output_file="sample_income_statement_golden.xlsx",  # Using golden as agent for perfect score
       tags=["accuracy"],
       golden_diff="Expected: Income statement with revenue=100000, expenses=60000, net income=40000"
   )

   # Run verification
   result = core_verification(input_data)

   print(f"Score: {result.score}/10")
   print(f"Reason: {result.reason}")
   print(f"Verification Type: {result.verification_type}")

   # Expected output:
   # Score: 10.0/10
   # Reason: Perfect match - all cells match expected values
   # Verification Type: accuracy
   ```

3. **Example: Testing Each Verifier**
   - For each of the 7 verification types, show a minimal working example:
   - Accuracy: Cell-by-cell comparison
   - SpreadsheetBench: Specific range checking
   - Root Cause: Error detection
   - Placement: Location validation
   - Overwriting: Data preservation
   - Hardcodes: Formula vs literal checking

4. **Common Verification Scenarios**
   - Scenario 1: Agent output is 95% correct
   - Scenario 2: Agent used wrong formulas
   - Scenario 3: Agent placed data in wrong location
   - For each, show: input files, expected score, actual output

5. **Debugging Verification Results**
   - How to inspect WorkbookProxy objects
   - How to see which cells caused score deduction
   - How to read annotated output files

Make all examples copy-pasteable and executable. Test each example if possible.
```

### Acceptance Criteria
- [ ] Sample file creation scripts work and generate valid Excel files
- [ ] Verification example runs without errors
- [ ] All 7 verifiers have working examples
- [ ] Common scenarios are realistic and tested
- [ ] Debugging section has actionable steps

### Testing
- Run all code examples to ensure they work
- Have ML engineer follow guide to create a new verifier
- Verify examples work on both macOS and Linux

---

## Prompt 7: Add Validation Checklist to Getting Started

### Context
After following the getting-started guide, engineers don't know if their setup is complete or if something is subtly broken. A comprehensive validation checklist gives confidence and catches issues early.

### Target File
`benchmarking/docs/02-getting-started.md`

### Prompt for Doc Writer Agent

```
Add a new section to benchmarking/docs/02-getting-started.md called "Validation & Smoke Testing" immediately after "Deployment" section and before "Your First Benchmark Run".

Create this comprehensive checklist:

## Validation & Smoke Testing

After completing setup, verify everything works by following this checklist in order.

### Backend Validation

**1. Health Check**
```bash
curl $API_URL/health
```
✅ **Expected:** `{"status":"ok","timestamp":"2025-01-20T10:00:00Z"}`
❌ **If fails:** Check Modal deployment logs, verify API_URL is correct

**2. Playwright Queue Status**
```bash
modal run service.app::check_playwright_queue_status
```
✅ **Expected:** "Queue has 300 tokens available"
❌ **If fails:** Run `modal run service.app::initialize_playwright_queue`

**3. Database Connection**
```bash
modal run service.app::test_database_connection
```
✅ **Expected:** "Database connection successful"
❌ **If fails:** Check PostgreSQL credentials in Modal secrets, verify Cloud SQL is running

**4. List Tags (API Endpoint Test)**
```bash
curl $API_URL/tags
```
✅ **Expected:** `{"tags":["spreadsheet_benchmark","root_cause",...]}`
❌ **If fails:** Check API authentication settings

### Frontend Validation

**5. Development Server Starts**
```bash
cd benchmark_ui/
pnpm run dev
```
✅ **Expected:** "Local: http://localhost:3000" appears, no TypeScript errors
❌ **If fails:** Run `pnpm install`, check .env.local exists

**6. Dashboard Loads**
- Open http://localhost:3000
✅ **Expected:** Login page appears with "Sign In" button
❌ **If fails:** Check browser console for errors, verify NEXT_PUBLIC_MODAL_API_BASE_URL is set

**7. Authentication Works**
- Click "Sign In"
- Complete authentication in popup
✅ **Expected:** Popup closes, dashboard shows recent runs
❌ **If fails:** Check NEXT_PUBLIC_SHORTCUT_AUTH_URL, verify JWT_SECRET_BACKEND_AUTH matches between services

**8. Can View Benchmarks**
- Dashboard displays at least the table headers
✅ **Expected:** Can see columns: Benchmark ID, Status, Created At, etc.
❌ **If fails:** Check Modal API is responding, check browser network tab for 401/500 errors

### End-to-End Validation

**9. Can Create Test (Optional but Recommended)**
- Click "Create Test" in dashboard
- Fill in test details
- Upload files
- Click "Save"
✅ **Expected:** Success message, test appears in list
❌ **If fails:** Check write permissions in database

**10. Can Start Benchmark Run**
```bash
# Use existing test or create one via UI
curl -X POST $API_URL/start-benchmark \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "smoke_test_'$(date +%s)'",
    "test_ids": ["test_001"],
    "num_runs": 1
  }'
```
✅ **Expected:** `{"benchmark_id":"smoke_test_...","status":"started",...}`
❌ **If fails:** Check Modal function logs, verify test_001 exists

**11. Benchmark Completes**
- Wait 2-5 minutes
- Check status:
```bash
curl $API_URL/benchmarks/smoke_test_[YOUR_TIMESTAMP]
```
✅ **Expected:** `"stage1_complete": 1, "stage2_complete": 1`
❌ **If fails:** Check Modal dashboard for errors, review "Troubleshooting" section

**12. Verification Score Appears**
```bash
curl $API_URL/scores/smoke_test_[YOUR_TIMESTAMP]
```
✅ **Expected:** `{"programmatic_scores":[{"score":X.X,...}]}`
❌ **If fails:** Check verification logs in Modal

### Summary

**Total validation time:** 15-20 minutes (including 5min wait for benchmark)

**Success criteria:** All 12 steps show ✅

**If 1-2 steps fail:** Debug using the ❌ hints and troubleshooting guide
**If 3+ steps fail:** Setup may be incomplete, review getting-started guide from beginning

**Next steps after validation:**
1. Read [03-api-reference.md] for all available endpoints
2. Review [04-development-guide.md] before making changes
3. Study [07-verification-system.md] to understand scoring

Add this with clear formatting, checkboxes, and actionable debugging steps.
```

### Acceptance Criteria
- [ ] All 12 validation steps are clear and actionable
- [ ] Each step has both success and failure criteria
- [ ] Failure hints provide specific debugging guidance
- [ ] Commands are copy-pasteable
- [ ] Summary provides clear next steps

### Testing
- Have 3 new engineers follow checklist during onboarding
- Collect feedback on unclear steps
- Verify all commands work in dev, staging, and production

---

## Execution Checklist

### Day 1: Planning
- [ ] Review prompts with ML team
- [ ] Identify any existing performance data to use
- [ ] Set up test environment for validation checklist

### Day 2-3: Performance & Examples
- [ ] Run Prompt 5 (Performance Benchmarks)
- [ ] Collect real performance data from production
- [ ] Run Prompt 6 (Verification Examples)
- [ ] Test all verification examples locally

### Day 4-5: Validation & Review
- [ ] Run Prompt 7 (Validation Checklist)
- [ ] Test checklist with new engineer
- [ ] Gather feedback and iterate
- [ ] Update execution-tracker.md

### End of Week 2: Validation
- [ ] All 3 prompts completed
- [ ] Performance numbers validated against production
- [ ] Verification examples tested on multiple platforms
- [ ] Validation checklist tested by 3 engineers

---

## Success Metrics

**Immediate (Week 2):**
- All 3 prompts completed and tested
- Performance benchmarks match production data
- Verification examples run without errors

**30 Days:**
- 50% reduction in "is this slow?" questions in Slack
- New engineers complete setup validation in <20 minutes
- Zero verification development blocked on lack of examples

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Performance numbers don't match reality | High | Use real production data, not estimates |
| Verification examples don't work on all platforms | Medium | Test on macOS, Linux, and in Modal container |
| Validation checklist too long | Low | Focus on critical path, make optional steps clear |
| Examples become outdated | Medium | Add note to review quarterly |

---

## Dependencies

- **Prompt 5** requires production metrics access
- **Prompt 6** may require creating sample files in GCS
- **Prompt 7** depends on existing test cases

---

## Next Steps After Completion

1. Move to medium priority fixes (Week 3)
2. Monitor setup time for new engineers
3. Track Slack questions about performance
4. Iterate based on feedback

---

**Questions? Contact @ml-team-lead or #engineering-docs**
