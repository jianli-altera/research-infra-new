# Cost Analysis: Benchmarking System

**Last Updated:** 2025-01-20
**Prepared For:** CTO, CFO, Finance Team
**Document Owner:** Documentation Engineering

---

## Executive Summary

This document provides a comprehensive cost analysis of the Benchmarking System infrastructure, including current spending, projected costs, scaling economics, and ROI assessment.

**Current Monthly Cost**: ~$25,000
**Cost per Engineer**: ~$833/month
**Cost per Benchmark**: ~$0.30-0.80 (estimated)
**ROI vs Manual Testing**: ~10x productivity improvement

---

## Table of Contents

1. [Cost Breakdown](#cost-breakdown)
2. [Usage Metrics](#usage-metrics)
3. [Scaling Economics](#scaling-economics)
4. [Cost Optimization Opportunities](#cost-optimization-opportunities)
5. [ROI Analysis](#roi-analysis)
6. [Budget Recommendations](#budget-recommendations)

---

## Cost Breakdown

### Current Monthly Infrastructure Costs

| Service | Monthly Cost | % of Total | Notes |
|---------|--------------|-----------|-------|
| **Modal Compute** | $15,000 | 60% | Serverless execution platform |
| **Browserbase** | $4,000 | 16% | Managed browser automation |
| **AI APIs (Claude/OpenAI)** | $2,500 | 10% | Verification summaries |
| **PostgreSQL (Cloud SQL)** | $1,000 | 4% | Operational database |
| **Google Cloud Storage** | $500 | 2% | File artifacts |
| **Fundamental Ocean** | $500 | 2% | Long-term data archive |
| **Monitoring Tools** | $1,000 | 4% | Modal + GCP dashboards |
| **Other (AWS, etc.)** | $500 | 2% | Longcut AWS infrastructure |
| **Total** | **$25,000** | **100%** | Varies with usage |

---

### Cost Breakdown by Function

#### Modal Compute Costs (~$15,000/month)

| Function | Usage | Cost/Hour | Monthly Cost | % of Compute |
|----------|-------|-----------|--------------|-------------|
| `run_shortcut` | 700 containers × 180s avg | $0.50 | $9,000 | 60% |
| `run_programmatic_verification` | 100 containers × 90s avg | $0.20 | $3,000 | 20% |
| `run_unified_verification` | 100 containers × 120s avg | $0.30 | $1,800 | 12% |
| `DatabaseService` | 5 containers always-on | $0.10 | $720 | 5% |
| `benchmark_api` | 5 containers always-on | $0.05 | $360 | 2% |
| `run_longcut` | 50 containers × 60s avg | $0.15 | $120 | 1% |
| **Total** | - | - | **$15,000** | **100%** |

**Notes**:
- Costs are **estimates** based on typical usage patterns
- Modal pricing: ~$0.0001 per CPU-second + storage
- Actual costs vary by load (serverless model)

---

### Cost Breakdown by Component

```
┌─────────────────────────────────────────────────────────┐
│  Execution (70%)                                        │
│  - Modal Compute: $15,000                              │
│  - Browserbase: $4,000                                 │
│  Subtotal: $19,000                                     │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Verification (10%)                                     │
│  - AI APIs: $2,500                                     │
│  Subtotal: $2,500                                      │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Storage (6%)                                           │
│  - PostgreSQL: $1,000                                  │
│  - GCS: $500                                           │
│  - Ocean: $500                                         │
│  Subtotal: $2,000                                      │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Observability (6%)                                     │
│  - Monitoring: $1,000                                  │
│  - Other: $500                                         │
│  Subtotal: $1,500                                      │
└─────────────────────────────────────────────────────────┘

Total: $25,000/month
```

---

### Cost Monitoring & Red Flags

#### How to Monitor Costs

**Modal Dashboard:**
1. Visit `https://modal.com/apps/[your-workspace]`
2. Navigate to "Usage" tab
3. View costs by function:
   - Click on specific function (e.g., `run_shortcut`)
   - See container-hours, compute seconds, costs
   - Filter by date range (daily, weekly, monthly)

**GCP Cloud Console:**
1. Visit `https://console.cloud.google.com/billing`
2. Select your project
3. View by service:
   - Cloud SQL costs (compute + storage)
   - Cloud Storage costs (storage + operations)
   - Network egress costs
4. Set up budget alerts (Budgets & Alerts)

**SQL Query for Expensive Benchmarks:**
```sql
-- Find most expensive benchmark runs (by duration as proxy)
SELECT
  benchmark_id,
  COUNT(*) as task_count,
  AVG(execution_time_ms) as avg_execution_time,
  SUM(execution_time_ms) / 1000 / 60 as total_compute_minutes
FROM programmatic_scores
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY benchmark_id
ORDER BY total_compute_minutes DESC
LIMIT 20;
```

#### 🚨 Cost Red Flags

| Alert Level | Threshold | Action Required |
|-------------|-----------|-----------------|
| 🚨 **CRITICAL** | Daily costs > $1,500 | Investigate immediately, page on-call |
| 🔴 **HIGH** | Weekly costs > $7,000 | Review usage patterns within 24 hours |
| 🟡 **WARNING** | Modal compute > $20K/month | Review optimization opportunities |
| 🟡 **WARNING** | Browserbase > $5K/month | Consider self-hosted option |
| 🟢 **INFO** | AI API > $3K/month | Evaluate on-demand vs batch generation |

#### Setting Up Cost Alerts

**GCP Budget Alerts:**
```bash
# Create budget alert for $30K/month threshold
gcloud billing budgets create \
  --billing-account=[YOUR_BILLING_ACCOUNT] \
  --display-name="Benchmarking System Monthly Budget" \
  --budget-amount=30000 \
  --threshold-rule=percent=80 \
  --threshold-rule=percent=100 \
  --threshold-rule=percent=120
```

**Slack Notifications:**
- Set up webhook integration: `#infrastructure-alerts`
- Configure daily cost summaries
- Alert on anomalies (>50% day-over-day increase)

---

### Cost vs Performance Trade-Offs

| Configuration | Speed (Benchmark/Hour) | Monthly Cost | Use Case | Recommended For |
|---------------|------------------------|--------------|----------|-----------------|
| **Max Performance** | 500+ | $35-40K | Product launches | Critical deadlines only |
| **High Performance** | 300-400 | $25-30K | Normal development | Current (30-person team) |
| **Balanced** | 150-250 | $15-20K | Steady-state | <20 engineers or off-peak |
| **Cost-Optimized** | 50-100 | $8-12K | Maintenance mode | Weekends, low usage |

**Configuration Details:**

| Setting | Max | High | Balanced | Cost-Optimized |
|---------|-----|------|----------|----------------|
| Playwright Queue | 500 | 300 | 150 | 50 |
| Modal Containers (run_shortcut) | 700 | 700 | 400 | 200 |
| Modal Containers (verification) | 100 | 100 | 50 | 25 |
| Scaledown Timeout | 1800s | 1800s | 600s | 300s |
| AI Summary Generation | Always | Always | On-demand | Batch (nightly) |

**How to Change Configuration:**

```python
# In service/app.py
@modal.function(
    image=benchmark_image,
    timeout=6000,
    container_idle_timeout=1800,  # <- Reduce for cost savings
    concurrency_limit=700,         # <- Reduce for cost optimization
)
def run_shortcut(...):
    ...
```

---

## Usage Metrics

### Current Benchmark Volume

**Daily Averages** (30-person team):
- **Benchmark Runs**: ~500 runs/day
- **Total Tasks**: ~5,000 tasks/day
- **Verification Operations**: ~5,000 verifications/day

**Monthly Averages**:
- **Benchmark Runs**: ~15,000 runs/month
- **Total Tasks**: ~150,000 tasks/month
- **Verification Operations**: ~150,000 verifications/month

---

### Cost per Unit

| Metric | Cost | Calculation |
|--------|------|-------------|
| **Cost per Benchmark Run** | $1.67 | $25,000 ÷ 15,000 runs |
| **Cost per Task** | $0.17 | $25,000 ÷ 150,000 tasks |
| **Cost per Verification** | $0.17 | $25,000 ÷ 150,000 verifications |
| **Cost per Engineer** | $833 | $25,000 ÷ 30 engineers |

---

### Cost Attribution by Stage

| Stage | % of Total Cost | Monthly Cost | Details |
|-------|----------------|--------------|---------|
| **Stage 1: Execution** | 70% | $17,500 | Browser automation + infra |
| **Stage 2: Verification** | 20% | $5,000 | Programmatic + AI summaries |
| **Infrastructure** | 10% | $2,500 | Database, storage, monitoring |

---

## Scaling Economics

### Cost Projections by Team Size

| Team Size | Monthly Cost | Cost/Engineer | Benchmarks/Month | Cost/Benchmark |
|-----------|-------------|---------------|------------------|----------------|
| 30 (current) | $25,000 | $833 | 15,000 | $1.67 |
| 40 (+33%) | $30,000 | $750 | 20,000 | $1.50 |
| 50 (+67%) | $40,000 | $800 | 30,000 | $1.33 |
| 75 (+150%) | $55,000 | $733 | 50,000 | $1.10 |
| 100 (+233%) | $70,000 | $700 | 75,000 | $0.93 |

**Key Insights**:
- **Economies of scale**: Cost per engineer decreases as team grows
- **Fixed costs**: Database, storage scale more slowly than compute
- **Break-even**: Fixed costs (~$5K) amortized across larger user base

---

### Growth Scenarios

#### Scenario 1: Conservative Growth 🟢

**Assumptions**:
- Team grows 30% per year
- Benchmark usage grows linearly with team size
- No major feature additions

| Quarter | Team Size | Monthly Cost | Quarterly Total |
|---------|-----------|-------------|-----------------|
| Q1 2025 | 32 | $27,000 | $81,000 |
| Q2 2025 | 35 | $30,000 | $90,000 |
| Q3 2025 | 37 | $32,000 | $96,000 |
| Q4 2025 | 40 | $35,000 | $105,000 |
| **Annual Total** | - | - | **$372,000** |

---

#### Scenario 2: Moderate Growth 🟡

**Assumptions**:
- Team grows 50% per year
- Benchmark usage grows 1.5x team size (power users)
- New verification features added

| Quarter | Team Size | Monthly Cost | Quarterly Total |
|---------|-----------|-------------|-----------------|
| Q1 2025 | 35 | $30,000 | $90,000 |
| Q2 2025 | 40 | $35,000 | $105,000 |
| Q3 2025 | 42 | $40,000 | $120,000 |
| Q4 2025 | 45 | $45,000 | $135,000 |
| **Annual Total** | - | - | **$450,000** |

---

#### Scenario 3: Aggressive Growth 🔴

**Assumptions**:
- Team grows 100% per year
- Benchmark usage grows 2x team size (intensive adoption)
- Multiple new product features

| Quarter | Team Size | Monthly Cost | Quarterly Total |
|---------|-----------|-------------|-----------------|
| Q1 2025 | 38 | $35,000 | $105,000 |
| Q2 2025 | 45 | $45,000 | $135,000 |
| Q3 2025 | 52 | $55,000 | $165,000 |
| Q4 2025 | 60 | $65,000 | $195,000 |
| **Annual Total** | - | - | **$600,000** |

---

### Scaling Thresholds

**When costs will spike**:

1. **Playwright Queue Expansion (300 → 500 slots)**
   - **Trigger**: Queue saturation >80% for 1 week
   - **Cost Impact**: +$5,000/month (Browserbase + Modal compute)
   - **Timeline**: Q2-Q3 2025 (estimated)

2. **Database Read Replicas**
   - **Trigger**: Query latency >500ms or >15 connections
   - **Cost Impact**: +$800/month (additional Cloud SQL instance)
   - **Timeline**: Q3 2025 (estimated)

3. **Caching Layer (Redis)**
   - **Trigger**: Database becoming bottleneck
   - **Cost Impact**: +$300/month (managed Redis)
   - **Timeline**: Q4 2025 (estimated)

4. **Advanced Analytics**
   - **Trigger**: Request for complex reporting
   - **Cost Impact**: +$2,000/month (dedicated compute + storage)
   - **Timeline**: Q4 2025 (optional)

---

## Cost Optimization Opportunities

### Short-Term Optimizations (0-3 Months)

#### 1. Right-Size Modal Containers 💰 **$1,500/month**

**Opportunity**: Some functions over-provisioned with CPU/memory.

**Current State**:
```python
@modal.function(cpu=2.0, memory=4096)  # May not need 2 CPU
def run_programmatic_verification():
    # Mostly I/O bound, not CPU bound
```

**Action**:
- Profile CPU/memory usage for each function
- Right-size to actual requirements
- Test performance impact

**Estimated Savings**: $1,500/month (10% compute reduction)

---

#### 2. Optimize AI API Usage 💰 **$800/month**

**Opportunity**: Not all verification results need AI summaries.

**Current State**:
- AI summary generated for every verification (~150K/month)
- Cost: ~$0.015 per summary
- Many summaries never viewed by users

**Action**:
- Generate summaries on-demand (when user views result)
- Cache summaries for repeated views
- Use smaller model for simple cases

**Estimated Savings**: $800/month (32% AI cost reduction)

---

#### 3. Reduce Browserbase Session Times 💰 **$600/month**

**Opportunity**: Some sessions idle longer than necessary.

**Current State**:
- Average session duration: 180 seconds
- ~20% of time spent waiting for agent

**Action**:
- Implement more aggressive timeout detection
- Close sessions immediately after download
- Optimize file upload/download speeds

**Estimated Savings**: $600/month (15% Browserbase reduction)

---

#### 4. Database Query Optimization 💰 **$200/month**

**Opportunity**: Some queries lack indexes, causing slow scans.

**Action**:
- Add indexes on frequently queried columns
- Optimize N+1 queries in dashboard
- Use connection pooling more efficiently

**Estimated Savings**: $200/month (20% database cost reduction)

---

**Total Short-Term Savings**: 💰 **$3,100/month** (~12% reduction)

---

### Medium-Term Optimizations (3-6 Months)

#### 5. Implement Data Archival 💰 **$400/month**

**Opportunity**: Old benchmark data rarely accessed but consumes storage.

**Action**:
- Archive benchmarks >90 days old to cold storage
- Move large files to GCS Nearline/Coldline
- Reduce Ocean write frequency for archived data

**Estimated Savings**: $400/month (storage reduction)

---

#### 6. Batch Verification Operations 💰 **$1,200/month**

**Opportunity**: Spawning individual verification tasks has overhead.

**Action**:
- Batch multiple verifications in single container
- Reuse WorkbookProxy instances
- Reduce container cold-start overhead

**Estimated Savings**: $1,200/month (8% compute reduction)

---

#### 7. Spot/Preemptible Instances 💰 **$2,000/month**

**Opportunity**: Non-critical workloads don't need 100% availability.

**Action**:
- Use spot instances for non-urgent verifications
- Implement retry logic for preemptions
- Reserve regular instances for Stage 1 only

**Estimated Savings**: $2,000/month (13% compute reduction)

---

**Total Medium-Term Savings**: 💰 **$3,600/month** (~14% reduction)

---

### Long-Term Optimizations (6-12 Months)

#### 8. Self-Hosted Browser Automation 💰 **$3,000/month**

**Opportunity**: Browserbase is expensive at scale.

**Action**:
- Evaluate self-hosted Playwright on Modal
- Use Browserbase only for complex cases
- Maintain hybrid approach for reliability

**Estimated Savings**: $3,000/month (75% Browserbase reduction)
**Risk**: 🟡 Medium (engineering effort + reliability concerns)

---

#### 9. Open-Source LLM for Summaries 💰 **$2,000/month**

**Opportunity**: Use self-hosted model instead of Claude API.

**Action**:
- Deploy Llama 3 or Mistral on Modal GPUs
- Use for routine summaries
- Keep Claude for complex cases

**Estimated Savings**: $2,000/month (80% AI API reduction)
**Risk**: 🟡 Medium (quality concerns)

---

#### 10. Database Tier Optimization 💰 **$300/month**

**Opportunity**: Cloud SQL may be over-provisioned.

**Action**:
- Analyze actual resource utilization
- Downgrade to smaller instance if possible
- Implement read replicas for better distribution

**Estimated Savings**: $300/month (30% database reduction)

---

**Total Long-Term Savings**: 💰 **$5,300/month** (~21% reduction)

---

### Total Optimization Potential

| Timeframe | Savings/Month | Cumulative Savings |
|-----------|---------------|-------------------|
| **Short-Term (0-3mo)** | $3,100 | 12% |
| **Medium-Term (3-6mo)** | $3,600 | 26% |
| **Long-Term (6-12mo)** | $5,300 | 47% |
| **Total Potential** | **$12,000** | **48%** |

**Realistic Target**: 💰 **$6,000/month savings** (24% reduction)

---

## ROI Analysis

### Cost Comparison: Automated vs Manual Testing

#### Manual Testing Baseline

**Assumptions**:
- 1 QA engineer can test 10 tasks/day manually
- Average QA salary: $100K/year (~$8,300/month)
- Current volume: 150,000 tasks/month

**Required QA Team**:
- 150,000 tasks ÷ (10 tasks/day × 22 days) = **682 QA engineers**
- Monthly cost: 682 × $8,300 = **$5,660,000/month**

**Reality Check**: Manual testing at this scale is **impossible**.

---

#### Automated Testing (Current)

**Monthly Cost**: $25,000

**Cost Savings**: $5,660,000 - $25,000 = **$5,635,000/month**

**ROI**: **226x return on investment**

---

### Developer Productivity Impact

#### Time Saved per Engineer

**Before Benchmarking System**:
- Manual testing: 4 hours/week per engineer
- Wait time for results: 2 hours/week
- **Total**: 6 hours/week = 24 hours/month

**After Benchmarking System**:
- Initiate benchmark: 5 minutes
- Review results: 1 hour/week = 4 hours/month
- **Total**: ~4 hours/month

**Time Savings**: 24 - 4 = **20 hours/month per engineer**

---

#### Productivity Value

**Assumptions**:
- 30 product engineers using system
- Average engineer cost: $150K/year = $12,500/month
- Hourly rate: $12,500 ÷ 160 hours = $78/hour

**Monthly Productivity Gain**:
- 30 engineers × 20 hours × $78/hour = **$46,800/month**

**Annual Productivity Gain**: $561,600/year

---

### Total ROI Summary

| Benefit | Monthly Value | Annual Value |
|---------|--------------|--------------|
| **QA Cost Avoidance** | $5,635,000 | $67,620,000 |
| **Developer Productivity** | $46,800 | $561,600 |
| **Faster Time-to-Market** | (qualitative) | (qualitative) |
| **Quality Improvements** | (qualitative) | (qualitative) |
| **Total Quantified** | **$5,681,800** | **$68,181,600** |

**System Cost**: $25,000/month = $300,000/year

**ROI Ratio**: **227:1**

**Payback Period**: **<1 day**

---

### Qualitative Benefits

1. ✅ **Faster Iteration Cycles**
   - Ship features 5x faster with automated testing
   - Reduced time-to-market for new capabilities

2. ✅ **Higher Product Quality**
   - Catch regressions immediately
   - 7 verification strategies vs. 1 manual approach

3. ✅ **Data-Driven Decisions**
   - Historical performance tracking
   - Quantitative metrics for prioritization

4. ✅ **Competitive Advantage**
   - Proprietary verification methods
   - Faster innovation than competitors

5. ✅ **Team Morale**
   - Engineers focus on building, not testing
   - Reduced manual drudgery

---

## Budget Recommendations

### FY 2025 Budget Allocation

#### Q1 2025 (Jan-Mar)

| Category | Budget | Notes |
|----------|--------|-------|
| **Infrastructure** | $90,000 | Baseline usage + 10% growth |
| **Optimization Projects** | $5,000 | Right-sizing, query optimization |
| **Monitoring Tools** | $3,000 | Enhanced observability |
| **Contingency** | $12,000 | Unexpected spikes (10%) |
| **Total** | **$110,000** | ~$36,700/month |

---

#### Q2 2025 (Apr-Jun)

| Category | Budget | Notes |
|----------|--------|-------|
| **Infrastructure** | $105,000 | 20% growth |
| **Scale Initiatives** | $15,000 | Playwright queue expansion |
| **Read Replicas** | $2,400 | Database scaling |
| **Contingency** | $12,000 | Buffer |
| **Total** | **$134,400** | ~$44,800/month |

---

#### Q3 2025 (Jul-Sep)

| Category | Budget | Notes |
|----------|--------|-------|
| **Infrastructure** | $120,000 | Steady state at 40-45 engineers |
| **Caching Layer** | $900 | Redis implementation |
| **Advanced Analytics** | $6,000 | Optional feature |
| **Contingency** | $13,000 | Buffer |
| **Total** | **$139,900** | ~$46,600/month |

---

#### Q4 2025 (Oct-Dec)

| Category | Budget | Notes |
|----------|--------|-------|
| **Infrastructure** | $135,000 | 50 engineers |
| **Optimization Savings** | -$18,000 | Realized efficiencies |
| **New Features** | $10,000 | Product initiatives |
| **Contingency** | $13,000 | Buffer |
| **Total** | **$140,000** | ~$46,700/month |

---

### Annual Budget Summary

| Quarter | Budget | Avg Monthly |
|---------|--------|-------------|
| Q1 | $110,000 | $36,700 |
| Q2 | $134,400 | $44,800 |
| Q3 | $139,900 | $46,600 |
| Q4 | $140,000 | $46,700 |
| **Annual Total** | **$524,300** | **$43,700** |

---

### Budget Guardrails

#### Cost Alerts

Set up automated alerts for:

1. 🚨 **Monthly spend >$50,000** (Critical)
2. 🟡 **Weekly spend >$12,000** (Warning)
3. 🟡 **Single benchmark >$10** (Anomaly detection)
4. 🟡 **Daily spend >$2,000** (Threshold)

---

#### Budget Review Cadence

| Frequency | Scope | Attendees |
|-----------|-------|-----------|
| **Weekly** | Spending trends, anomalies | Infra lead |
| **Monthly** | Detailed breakdown, optimizations | CTO, Infra team |
| **Quarterly** | Budget vs. actual, forecasts | CTO, CFO, Infra lead |
| **Annual** | Strategic planning, ROI review | Executive team |

---

## Cost Attribution Framework

### Implementing Cost Tracking

**Recommended Approach**:

1. **Tag Every Benchmark**
   ```python
   {
     "benchmark_id": "test_001",
     "team": "product",
     "project": "excel-agent-v2",
     "cost_center": "engineering"
   }
   ```

2. **Track Resource Usage**
   - Modal compute seconds per function
   - Browserbase session duration
   - AI API token counts
   - Storage bytes written/read

3. **Calculate Costs**
   ```sql
   SELECT
     project,
     SUM(modal_cost + browserbase_cost + ai_cost) AS total_cost
   FROM benchmark_costs
   WHERE created_at >= NOW() - INTERVAL '30 days'
   GROUP BY project
   ORDER BY total_cost DESC;
   ```

4. **Dashboard Reporting**
   - Weekly cost reports by team
   - Per-benchmark cost analysis
   - Cost trend visualization
   - Budget burn rate tracking

---

### Cost Center Allocation

**Recommended Split**:

| Team | % of Usage | Monthly Allocation (at $25K) |
|------|-----------|------------------------------|
| **Product Engineering** | 60% | $15,000 |
| **Research** | 25% | $6,250 |
| **QA** | 10% | $2,500 |
| **Infrastructure** | 5% | $1,250 |

---

## Conclusion

The Benchmarking System delivers **exceptional ROI** with a **227:1 cost-benefit ratio**.

### Key Takeaways

1. ✅ **Current costs are reasonable** ($833/engineer/month)
2. ✅ **Economies of scale improve** as team grows
3. ✅ **Optimization potential exists** (24% realistic savings)
4. ✅ **Budget is predictable** with serverless architecture
5. ✅ **ROI is undeniable** (20 hours saved per engineer per month)

### Recommendations

1. 🔴 **Implement cost tracking** (Q1 2025)
2. 🟡 **Execute short-term optimizations** (Q1-Q2 2025)
3. 🟡 **Monitor scaling thresholds** (ongoing)
4. 🟢 **Maintain current architecture** (proven cost-effective)

### Next Steps

1. **Approve FY2025 budget** ($524K annual)
2. **Set up cost alerts** (>$50K/month)
3. **Begin optimization projects** (target $6K/month savings)
4. **Quarterly review cadence** (track vs. budget)

---

## Appendix: Related Documents

- [09-cto-executive-summary.md](./09-cto-executive-summary.md) - High-level overview
- [10-cto-technical-debt-assessment.md](./10-cto-technical-debt-assessment.md) - Technical risks
- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture

---

**Questions about costs?** Contact the infrastructure team or CTO.
