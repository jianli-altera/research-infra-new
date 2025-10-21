# Benchmarking System Documentation

**Last Updated:** 2025-01-20
**Version:** 1.1

---

## Welcome

This documentation covers the complete Benchmarking System - a distributed platform for automated testing of Excel AI agents. Whether you're a new engineer joining the team or an experienced developer adding features, these guides will help you understand and work with the system effectively.

---

## Quick Links

### For New Engineers
1. Start with [Architecture Overview](./01-architecture-overview.md)
2. Follow [Getting Started](./02-getting-started.md) to set up your environment
3. Review [Development Guide](./04-development-guide.md) before making changes

### For Product Engineers
- [API Reference](./03-api-reference.md) - All endpoints and examples
- [Verification System](./07-verification-system.md) - How scoring works
- [Troubleshooting](./05-troubleshooting.md) - Common issues and solutions

### For Frontend Developers
- [Frontend Integration](./08-frontend-integration.md) - UI architecture and patterns
- [API Reference](./03-api-reference.md) - Backend endpoints

### For System Administrators
- [Architecture Overview](./01-architecture-overview.md) - System design
- [Database Schema](./06-database-schema.md) - Data models and queries
- [Troubleshooting](./05-troubleshooting.md) - Debugging guide

### For CTO / Executive Team
- [Executive Summary](./09-cto-executive-summary.md) - Strategic overview and ROI
- [Technical Debt Assessment](./10-cto-technical-debt-assessment.md) - Risks and mitigation
- [Cost Analysis](./11-cto-cost-analysis.md) - Infrastructure costs and optimization
- [Capability Matrix](./12-cto-capability-matrix.md) - What the system can/cannot do
- [Decision Log](./13-cto-decision-log.md) - Architectural decisions and rationale

---

## Documentation Index

### 1. [Architecture Overview](./01-architecture-overview.md)
**Read this first to understand the system**

Learn about:
- High-level system architecture
- Core design principles (reliability, scalability, speed)
- Component interactions and data flow
- Technology stack
- Scaling characteristics

**Time to read:** 20 minutes

---

### 2. [Getting Started Guide](./02-getting-started.md)
**Set up your development environment**

Covers:
- Prerequisites and installation
- Backend and frontend setup
- Your first benchmark run
- Common development tasks
- Troubleshooting setup issues

**Time to complete:** 30 minutes

---

### 3. [API Reference](./03-api-reference.md)
**Complete API documentation**

Includes:
- Authentication
- All REST endpoints with examples
- Request/response formats
- Error handling
- Rate limits
- Python and TypeScript SDK examples

**Reference document** - Keep this open while developing

---

### 4. [Development Guide](./04-development-guide.md)
**Best practices and patterns**

Topics:
- Development principles
- Code organization
- DO's and DON'Ts
- Adding new features (API endpoints, verifiers, components)
- Testing strategy
- Deployment process
- Performance optimization
- Security guidelines

**Time to read:** 45 minutes

---

### 5. [Troubleshooting Guide](./05-troubleshooting.md)
**Solutions to common problems**

Contains:
- Common issues with step-by-step solutions
- Backend, frontend, and database troubleshooting
- Performance debugging
- Debugging techniques
- Getting help

**Reference document** - Consult when you encounter issues

---

### 6. [Database Schema](./06-database-schema.md)
**Data models and queries**

Documents:
- Complete schema with relationships
- Table definitions and column descriptions
- Indexes and performance considerations
- Common queries with examples
- Migration strategy
- Data retention policy

**Time to read:** 30 minutes

---

### 7. [Verification System Guide](./07-verification-system.md)
**How automated scoring works**

Explains:
- Verification architecture
- All 7 verification types with examples
- WorkbookProxy API
- Core verification pipeline
- AI summary generation
- Creating custom verifiers
- Testing verifiers

**Time to read:** 40 minutes

---

### 8. [Frontend Integration Guide](./08-frontend-integration.md)
**UI architecture and patterns**

Covers:
- Frontend architecture
- Authentication flow
- API integration patterns
- State management (URL params, React hooks)
- Component patterns
- Adding new features
- Best practices

**Time to read:** 35 minutes

---

### 9. [CTO: Executive Summary](./09-cto-executive-summary.md)
**Strategic overview for leadership**

Includes:
- Business impact and value proposition
- System capabilities at a glance
- Current state assessment (strengths, growth areas)
- Strategic recommendations (0-12 months)
- Risk assessment
- Investment requirements and ROI analysis

**Time to read:** 20 minutes
**Target Audience:** CTO, Executive Team

---

### 10. [CTO: Technical Debt & Risk Assessment](./10-cto-technical-debt-assessment.md)
**Comprehensive analysis of technical risks**

Documents:
- Technical debt inventory (high, medium, low priority)
- Architectural risks and mitigation strategies
- Code quality assessment with metrics
- Infrastructure concerns and scaling bottlenecks
- Security vulnerabilities
- Maintenance burden analysis
- Mitigation roadmap with timelines

**Time to read:** 45 minutes
**Target Audience:** CTO, Engineering Leads

---

### 11. [CTO: Cost Analysis](./11-cto-cost-analysis.md)
**Detailed infrastructure cost breakdown**

Contains:
- Current monthly costs by service
- Usage metrics and cost per unit
- Scaling economics and growth projections
- Cost optimization opportunities (short, medium, long-term)
- ROI analysis vs. manual testing
- FY2025 budget recommendations
- Cost tracking framework

**Time to read:** 35 minutes
**Target Audience:** CTO, CFO, Finance Team

---

### 12. [CTO: Capability Matrix](./12-cto-capability-matrix.md)
**What the system can and cannot do**

Covers:
- Current capabilities (fully supported features)
- Limitations and constraints (critical, moderate, minor)
- Competitive analysis vs. alternatives
- Expansion opportunities with priorities
- Feature roadmap (Q1-Q4 2025 and beyond)
- Decision framework for prioritization

**Time to read:** 40 minutes
**Target Audience:** CTO, Product Team, Engineering Leads

---

### 13. [CTO: Architectural Decision Log](./13-cto-decision-log.md)
**Historical record of key decisions**

Documents:
- 10 major architectural decisions (ADRs)
- Context, alternatives, and rationale for each
- Consequences (positive, negative, mitigation)
- Review dates for reassessment
- Decision-making process
- Template for future decisions

**Time to read:** 50 minutes
**Target Audience:** CTO, Engineering Leads, Future Engineers

---

## System Overview

### What is the Benchmarking System?

The benchmarking system is a **distributed, scalable platform** that:

1. **Executes** AI agent tasks in Excel via browser automation (Shortcut) or AWS queues (Longcut)
2. **Verifies** outputs automatically using 7 specialized verification strategies
3. **Scores** results from 0-10 with AI-generated explanations
4. **Displays** results in a web dashboard with manual grading capability
5. **Tracks** progress with atomic database operations and dual persistence

### Key Features

- ✅ **300 concurrent browser automation instances** (via Modal Queue)
- ✅ **7 verification strategies** (accuracy, SpreadsheetBench, root cause, etc.)
- ✅ **Dual persistence** (PostgreSQL for speed, Ocean for archive)
- ✅ **Fire-and-forget verification** (non-blocking async spawns)
- ✅ **Manual grading** with multi-metric scoring
- ✅ **AI-enhanced summaries** via Claude API
- ✅ **Real-time dashboard** with search, filters, pagination
- ✅ **Horizontal auto-scaling** (1-700 containers via Modal)

### Technology Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | Next.js 15, React 19, TypeScript, Radix UI, Tailwind CSS |
| **Backend** | Modal, FastAPI, Python 3.11+ |
| **Browser Automation** | Playwright, Browserbase |
| **Database** | PostgreSQL (Cloud SQL) |
| **File Storage** | Google Cloud Storage |
| **Archive** | Fundamental Ocean |
| **AI** | Anthropic Claude (summaries), OpenAI (diff agents) |
| **AWS (Longcut)** | SQS, DynamoDB, Lambda |

---

## Quick Reference

### Environment Variables

**Backend (.env):**
```bash
SHORTCUT_URL=https://dev.tryshortcut.ai
ANTHROPIC_API_KEY=sk-ant-...
POSTGRES_PASSWORD=...
GCP_CREDENTIALS_JSON=...
```

**Frontend (.env.local):**
```bash
NEXT_PUBLIC_MODAL_API_BASE_URL=https://your-modal-url.modal.run
NEXT_PUBLIC_SHORTCUT_AUTH_URL=https://your-auth-url
GCP_DB_PASSWORD=...
JWT_SECRET_BACKEND_AUTH=...
```

### Deployment

**Backend:**
```bash
modal deploy service/app.py
```

**Frontend:**
```bash
cd benchmark_ui/
vercel --prod
```

### Key Files

| File | Purpose |
|------|---------|
| `service/main.py` | Core orchestration (1500+ lines) |
| `service/app.py` | Modal function definitions |
| `runners/playwright_runner.py` | Browser automation |
| `programmatic_verification/verification_core.py` | Verification pipeline |
| `benchmark_ui/app/page.tsx` | Dashboard entry point |
| `benchmark_ui/components/devtools/BenchmarkDashboard.tsx` | Main UI component |

---

## Common Tasks

### Start a Benchmark
```bash
curl -X POST $API_URL/start-benchmark -d '{
  "request_id": "test_run_001",
  "test_ids": ["test_001"],
  "num_runs": 1
}'
```

### Check Status
```bash
curl $API_URL/benchmarks/test_run_001
```

### View Results
Navigate to: `https://your-ui.vercel.app/?hours=24`

### Add a New Verifier
1. Create `verifier_definitions/verifier_my_new.py`
2. Implement `verify_my_new(input_wb, golden_wb, agent_wb, golden_diff)`
3. Register in `verifier_definitions/__init__.py`
4. Update tag mapping in `verification_core.py`
5. Test with `pytest`

---

## Getting Help

### Where to Ask

| Issue Type | Channel |
|------------|---------|
| Urgent production issue | #incidents Slack |
| Bug report | GitHub Issues |
| Feature request | #product-ideas Slack |
| Question | #benchmarking-help Slack |
| Security issue | DM @security-team |

### Before Asking

1. Check this documentation
2. Search existing GitHub issues
3. Check Modal dashboard for errors
4. Try to reproduce the issue
5. Gather logs and error messages

### Creating a Bug Report

Include:
- Clear description
- Steps to reproduce
- Expected vs actual behavior
- Environment (dev/staging/prod)
- Logs and error messages
- Screenshots if relevant

---

## Contributing

### Documentation Updates

To update documentation:

1. Edit relevant `.md` file in `benchmarking/docs/`
2. Update "Last Updated" date
3. Create PR with clear description
4. Request review from team lead

### Code Changes

Follow the [Development Guide](./04-development-guide.md) for:
- Code organization conventions
- Testing requirements
- Review process
- Deployment checklist

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.1 | 2025-01-20 | Added executive documents (09-13) for CTO decision-making |
| 1.0 | 2025-01-20 | Initial comprehensive documentation |

---

## Feedback

Found an error or have suggestions? Please:
1. File an issue in GitHub
2. Post in #benchmarking-help Slack
3. Contact the documentation team

---

**Welcome to the team! 🎉**

Start with the [Architecture Overview](./01-architecture-overview.md) and follow the [Getting Started Guide](./02-getting-started.md) to begin contributing.
