# Architectural Decision Log

**Last Updated:** 2025-01-20
**Prepared For:** CTO, Engineering Leads, Future Engineers
**Document Owner:** Documentation Engineering

---

## Purpose

This document captures **key architectural decisions** made during the development of the Benchmarking System. Each decision includes context, alternatives considered, rationale, and consequences. This serves as a historical record to help future engineers understand "why" the system is built the way it is.

**Format**: We follow the [Architecture Decision Record (ADR)](https://adr.github.io/) pattern.

---

## Table of Contents

1. [ADR-001: Modal as Serverless Platform](#adr-001-modal-as-serverless-platform)
2. [ADR-002: Dual Persistence Strategy](#adr-002-dual-persistence-strategy)
3. [ADR-003: Fire-and-Forget Verification](#adr-003-fire-and-forget-verification)
4. [ADR-004: Queue-Based Concurrency Control](#adr-004-queue-based-concurrency-control)
5. [ADR-005: PostgreSQL for Operational Data](#adr-005-postgresql-for-operational-data)
6. [ADR-006: Browserbase for Browser Automation](#adr-006-browserbase-for-browser-automation)
7. [ADR-007: Next.js for Frontend](#adr-007-nextjs-for-frontend)
8. [ADR-008: JWT Authentication](#adr-008-jwt-authentication)
9. [ADR-009: Tag-Based Verification Routing](#adr-009-tag-based-verification-routing)
10. [ADR-010: Pydantic for Type Safety](#adr-010-pydantic-for-type-safety)

---

## ADR-001: Modal as Serverless Platform

**Status**: ✅ Accepted (2023-Q4)

**Context**:

In late 2023, we needed a platform to orchestrate browser automation at scale for Excel AI agent testing. Key requirements:
- Run 100+ concurrent browser automation instances
- Auto-scale based on demand (0-1000 containers)
- Integrated queue management
- Fast cold starts (<5s)
- GPU support (for future AI tasks)
- Cost-effective (pay-per-use)

**Alternatives Considered**:

1. **AWS Lambda**
   - ✅ Mature, widely adopted
   - ✅ Deep AWS integration
   - ❌ 15-minute timeout limit (too short for some tasks)
   - ❌ No built-in queue management
   - ❌ Complex setup for browser automation
   - ❌ Cold start latency (10-30s)

2. **GCP Cloud Functions**
   - ✅ Good GCP integration
   - ✅ Generous free tier
   - ❌ 9-minute timeout limit (insufficient)
   - ❌ Limited concurrency per function
   - ❌ No GPU support
   - ❌ Complex networking for browser automation

3. **Kubernetes (Self-Managed)**
   - ✅ Full control, no vendor lock-in
   - ✅ Battle-tested at scale
   - ❌ Requires dedicated DevOps team
   - ❌ High operational overhead
   - ❌ Slow to iterate
   - ❌ Fixed costs (no pay-per-use)

4. **Modal** (Selected)
   - ✅ 100-minute timeout (sufficient for long tasks)
   - ✅ Built-in queue management
   - ✅ GPU support (for AI workloads)
   - ✅ Fast cold starts (<5s)
   - ✅ Python-native (matches our stack)
   - ✅ Auto-scaling (1-700 containers)
   - ✅ Simple deployment (`modal deploy`)
   - ❌ Vendor lock-in risk
   - ❌ Less mature than AWS/GCP

**Decision**:

We chose **Modal** as our serverless platform.

**Rationale**:

1. **Speed of iteration**: Modal's Python-native API and simple deployment (`modal deploy`) enable fast iteration critical for a 30-person startup.
2. **Built-in primitives**: Queue, Dict, Volume, and GPU support are first-class citizens, reducing infrastructure complexity.
3. **Generous timeouts**: 100-minute timeout supports long-running browser automation tasks.
4. **Auto-scaling**: Horizontal scaling (1-700 containers) handles unpredictable load patterns.
5. **Cost efficiency**: Pay-per-use model aligns with startup economics.

**Consequences**:

- ✅ **Positive**:
  - Deployed first working version in 2 weeks
  - Zero DevOps overhead (no Kubernetes management)
  - Auto-scaling handles growth without intervention
  - Built-in monitoring and observability
  - GPU support enables future AI features

- ❌ **Negative**:
  - Vendor lock-in (migration to AWS/GCP would require significant refactoring)
  - Modal is less mature than AWS Lambda (occasional bugs)
  - Smaller ecosystem (fewer third-party tools)
  - Cost at scale unknown (less pricing transparency than AWS)

- 🔧 **Mitigation**:
  - Created abstraction layer for orchestration logic
  - Documented exit strategy to AWS/GCP
  - Monitor Modal bills closely
  - Maintain relationship with Modal team for support

**Review Date**: 2025-Q4 (re-evaluate after 2 years)

---

## ADR-002: Dual Persistence Strategy

**Status**: ✅ Accepted (2024-Q1)

**Context**:

We needed a data persistence strategy that balances:
- **Speed**: Fast queries for operational dashboard
- **Durability**: No data loss for benchmark results
- **Cost**: Affordable at scale
- **Compliance**: Long-term data retention for audits

**Alternatives Considered**:

1. **PostgreSQL Only**
   - ✅ Fast queries, well-understood
   - ✅ ACID guarantees
   - ❌ Single point of failure
   - ❌ No long-term archive strategy
   - ❌ High costs for large datasets

2. **Fundamental Ocean Only**
   - ✅ Immutable, append-only (perfect for audits)
   - ✅ Long-term retention
   - ❌ Slow queries (not optimized for operational use)
   - ❌ No SQL interface
   - ❌ Limited aggregation capabilities

3. **PostgreSQL + S3/GCS**
   - ✅ Fast queries + cheap archive
   - ❌ Manual synchronization required
   - ❌ Data consistency issues
   - ❌ S3/GCS not purpose-built for structured data

4. **Dual Persistence (PostgreSQL + Ocean)** (Selected)
   - ✅ Fast operational queries (PostgreSQL)
   - ✅ Immutable long-term archive (Ocean)
   - ✅ Automatic synchronization
   - ✅ No data loss (two copies)
   - ❌ Higher complexity
   - ❌ Storage costs (two databases)

**Decision**:

We use **dual persistence**: PostgreSQL for operational data, Fundamental Ocean for long-term archive.

**Rationale**:

1. **Performance**: PostgreSQL enables fast dashboard queries (<100ms).
2. **Durability**: Ocean provides immutable append-only storage for compliance.
3. **Separation of concerns**: Operational vs. analytical workloads separated.
4. **Data safety**: Two independent copies prevent data loss.

**Implementation**:

```python
# Every benchmark write goes to both systems
def save_benchmark_result(result):
    # Fast operational database
    save_to_postgresql(result)

    # Immutable long-term archive
    save_to_ocean(result)
```

**Consequences**:

- ✅ **Positive**:
  - Zero data loss incidents (two independent copies)
  - Fast dashboard queries (<100ms)
  - Long-term data retention for compliance
  - Can rebuild PostgreSQL from Ocean if corrupted

- ❌ **Negative**:
  - Storage costs 2x (two databases)
  - Complexity of synchronization logic
  - Potential consistency issues (if one write fails)

- 🔧 **Mitigation**:
  - Writes are independent (one failure doesn't affect the other)
  - PostgreSQL is source of truth for operational queries
  - Ocean is source of truth for historical analysis
  - Regular reconciliation jobs verify consistency

**Review Date**: Ongoing (working well)

---

## ADR-003: Fire-and-Forget Verification

**Status**: ✅ Accepted (2024-Q1)

**Context**:

Stage 2 (verification) is slower than Stage 1 (execution). Original design had Stage 1 block until Stage 2 completed, causing long wait times.

**Alternatives Considered**:

1. **Synchronous Verification** (Original)
   - ✅ Simple: user waits for complete results
   - ❌ Slow: 60s execution + 90s verification = 150s total
   - ❌ Poor UX: users wait for verification

2. **Polling-Based Async**
   - ✅ Stage 1 completes quickly
   - ❌ Requires polling infrastructure
   - ❌ Eventual consistency complexity
   - ❌ Extra database queries

3. **Fire-and-Forget** (Selected)
   - ✅ Stage 1 completes in 60s (no waiting)
   - ✅ Stage 2 runs independently (async spawn)
   - ✅ Non-blocking for user
   - ❌ Eventual consistency (scores appear later)
   - ❌ Failed verifications may go unnoticed

**Decision**:

We use **fire-and-forget verification**: Stage 1 spawns Stage 2 and immediately returns. Verification results appear asynchronously in the dashboard.

**Rationale**:

1. **Speed**: Users get Stage 1 results in 60s (not 150s).
2. **Scalability**: Verification can scale independently of execution.
3. **UX**: Users see execution results immediately, verification later.
4. **Parallelization**: Multiple verifications can run concurrently.

**Implementation**:

```python
# Stage 1: Execution
result = run_shortcut(task)
save_to_database(result)  # Users see this immediately

# Stage 2: Verification (fire-and-forget)
modal.Function.spawn(run_verification, task, result)  # Non-blocking

return result  # Return without waiting for verification
```

**Consequences**:

- ✅ **Positive**:
  - 2.5x faster time-to-results (60s vs. 150s)
  - Better user experience (immediate feedback)
  - Independent scaling of execution vs. verification
  - Higher throughput (more benchmarks per hour)

- ❌ **Negative**:
  - Eventual consistency (scores appear later)
  - Failed verifications may go unnoticed
  - Users must refresh to see scores
  - Debugging is harder (async execution)

- 🔧 **Mitigation**:
  - UI shows "pending" status for in-progress verifications
  - Retry logic for failed verifications (3 attempts)
  - Monitoring dashboard tracks verification completion rates
  - Future: WebSocket push for score updates

**Review Date**: Ongoing (working well, but need real-time updates)

---

## ADR-004: Queue-Based Concurrency Control

**Status**: ✅ Accepted (2024-Q1)

**Context**:

Modal allows up to 700 containers per function. However, running 700 concurrent Playwright instances would exhaust browser resources (CPU, memory, network).

**Problem**: How to limit concurrent Playwright sessions while maintaining high throughput?

**Alternatives Considered**:

1. **No Throttling**
   - ❌ 700 concurrent Playwright instances crash system
   - ❌ Browser resource exhaustion
   - ❌ Browserbase rate limits hit

2. **Modal Concurrency Limits**
   ```python
   @modal.function(concurrency_limit=300)
   ```
   - ✅ Simple configuration
   - ❌ Hard rejection (tasks fail instead of queue)
   - ❌ No FIFO fairness
   - ❌ No visibility into queue depth

3. **External Queue (SQS, RabbitMQ)**
   - ✅ Battle-tested queue systems
   - ❌ Additional infrastructure
   - ❌ Higher latency (external service)
   - ❌ More complexity

4. **Modal Queue with Tokens** (Selected)
   - ✅ Built-in Modal primitive (no extra infrastructure)
   - ✅ FIFO fairness
   - ✅ Graceful queueing (no task failures)
   - ✅ Queue depth visibility
   - ✅ Timeout protection

**Decision**:

We use **Modal Queue with tokens** to limit concurrent Playwright sessions to 300.

**Implementation**:

```python
# Initialization (one-time)
queue = modal.Queue.from_name("playwright-queue")
for i in range(300):
    queue.put(i)  # 300 tokens

# Usage
def run_shortcut_impl(task):
    token = queue.get(timeout=300)  # Wait for token (max 5 min)
    try:
        runner.run(task)  # Execute with Playwright
    finally:
        queue.put(token)  # Always return token
```

**Rationale**:

1. **Resource protection**: Prevents browser resource exhaustion.
2. **Graceful degradation**: Tasks queue instead of failing.
3. **Fairness**: FIFO ensures fair processing.
4. **Simplicity**: No external dependencies.
5. **Visibility**: Can monitor queue depth.

**Consequences**:

- ✅ **Positive**:
  - Zero resource exhaustion incidents
  - Graceful handling of load spikes
  - Fair queueing for all users
  - Simple implementation (20 lines of code)
  - Can increase capacity by adding more tokens

- ❌ **Negative**:
  - Limit of 300 concurrent sessions (may need more)
  - Tasks wait 5-10 minutes during peak load
  - Queue is single point of contention

- 🔧 **Mitigation**:
  - Monitor queue saturation (alert at 80%)
  - Plan to scale to 500 slots in Q2 2025
  - Implement priority queuing for urgent tasks (future)

**Review Date**: Q2 2025 (before scaling to 500)

---

## ADR-005: PostgreSQL for Operational Data

**Status**: ✅ Accepted (2024-Q1)

**Context**:

We needed a relational database for operational data (benchmark runs, scores, test cases). Requirements:
- Fast queries (<100ms)
- ACID guarantees
- Complex joins and aggregations
- Mature ecosystem
- Managed service (no DBA required)

**Alternatives Considered**:

1. **MongoDB**
   - ✅ Flexible schema (JSONB)
   - ✅ Horizontal scaling
   - ❌ Eventual consistency (not suitable for scores)
   - ❌ Complex queries difficult
   - ❌ Team unfamiliar with MongoDB

2. **DynamoDB**
   - ✅ Serverless, auto-scaling
   - ✅ Low latency
   - ❌ Limited query flexibility
   - ❌ High costs for complex access patterns
   - ❌ No SQL interface (learning curve)

3. **MySQL**
   - ✅ Mature, widely used
   - ✅ Good performance
   - ❌ Less advanced features than PostgreSQL
   - ❌ JSON support less mature

4. **PostgreSQL** (Selected)
   - ✅ Rich feature set (JSONB, CTEs, window functions)
   - ✅ ACID guarantees
   - ✅ Excellent JSON support
   - ✅ Mature ecosystem
   - ✅ Team expertise
   - ✅ Cloud SQL (managed service)

**Decision**:

We chose **PostgreSQL (Cloud SQL)** as our operational database.

**Rationale**:

1. **Rich features**: JSONB, CTEs, window functions enable complex queries.
2. **Performance**: Query latency <100ms for dashboard.
3. **Reliability**: ACID guarantees for score consistency.
4. **Managed service**: Cloud SQL handles backups, upgrades, scaling.
5. **Team expertise**: Engineers familiar with PostgreSQL.

**Consequences**:

- ✅ **Positive**:
  - Fast dashboard queries (<100ms)
  - Complex aggregations easy (SQL)
  - Zero data consistency issues (ACID)
  - 30-day automated backups
  - Point-in-time recovery

- ❌ **Negative**:
  - Vertical scaling limits (max instance size)
  - Connection pool limits (~100 connections)
  - Costs scale with storage and IOPS
  - Read-heavy workloads may need replicas

- 🔧 **Mitigation**:
  - Connection pooling (max 20 connections)
  - Plan for read replicas (Q2 2025)
  - Indexes on all query columns
  - Regular query performance reviews

**Review Date**: Ongoing (working well)

---

## ADR-006: Browserbase for Browser Automation

**Status**: ✅ Accepted (2024-Q1)

**Context**:

Browser automation requires:
- Headless Chrome instances
- Session recording for debugging
- Network interception
- File upload/download
- Scalability (300 concurrent sessions)

**Alternatives Considered**:

1. **Self-Hosted Playwright on Modal**
   - ✅ Full control, lower costs
   - ❌ Complex setup (browser binaries, networking)
   - ❌ No session recording infrastructure
   - ❌ Resource management complexity
   - ❌ Engineering time to build

2. **Selenium Grid**
   - ✅ Battle-tested, widely used
   - ❌ Outdated (Playwright is superior)
   - ❌ Complex setup
   - ❌ Slow compared to Playwright

3. **BrowserStack / Sauce Labs**
   - ✅ Mature, reliable
   - ❌ Expensive at scale
   - ❌ Not optimized for Playwright
   - ❌ Limited customization

4. **Browserbase** (Selected)
   - ✅ Playwright-native (best integration)
   - ✅ Built-in session recording
   - ✅ Scalable (300+ concurrent)
   - ✅ Simple API (one line of code)
   - ❌ Costs $4K/month at scale
   - ❌ Vendor lock-in

**Decision**:

We chose **Browserbase** as our browser automation provider.

**Rationale**:

1. **Speed to market**: Browserbase eliminates infrastructure complexity, enabling fast iteration.
2. **Playwright-native**: Best-in-class integration (built for Playwright).
3. **Session recording**: Automatic recording for debugging (huge time saver).
4. **Scalability**: Handles 300 concurrent sessions without issues.
5. **Cost-effective for startup**: $4K/month is acceptable for 30-person team.

**Implementation**:

```python
# One line to get remote browser
browser = await playwright.chromium.connect_over_cdp(
    f"wss://connect.browserbase.com?apiKey={API_KEY}"
)
```

**Consequences**:

- ✅ **Positive**:
  - Deployed in 1 day (vs. 2-3 weeks self-hosted)
  - Session recording saves hours of debugging
  - Scales transparently (no resource management)
  - Stable and reliable (99.9% uptime)

- ❌ **Negative**:
  - Costs $4K/month (expensive at scale)
  - Vendor lock-in (migration to self-hosted is effort)
  - Limited control over browser environment

- 🔧 **Mitigation**:
  - Evaluate self-hosted Playwright annually
  - Monitor costs per session
  - Consider hybrid approach (self-hosted for bulk, Browserbase for complex)

**Review Date**: 2025-Q4 (evaluate self-hosted option)

---

## ADR-007: Next.js for Frontend

**Status**: ✅ Accepted (2024-Q2)

**Context**:

We needed a frontend framework for the benchmarking dashboard. Requirements:
- Fast time-to-first-byte (TTFB)
- SEO (for internal docs)
- Server-side rendering (SSR)
- API routes (for JWT verification)
- Modern React (hooks, concurrent features)

**Alternatives Considered**:

1. **Create React App (CRA)**
   - ✅ Simple, minimal setup
   - ❌ Client-side only (slow initial load)
   - ❌ No SSR
   - ❌ No built-in API routes
   - ❌ Deprecated (no longer maintained)

2. **Vite + React**
   - ✅ Fast dev server
   - ✅ Modern tooling
   - ❌ No SSR out of the box
   - ❌ No API routes
   - ❌ More manual setup

3. **Next.js 15 (App Router)** (Selected)
   - ✅ SSR + SSG built-in
   - ✅ API routes for JWT verification
   - ✅ React 19 support (latest)
   - ✅ Vercel deployment (zero config)
   - ✅ File-based routing
   - ✅ Built-in TypeScript support
   - ❌ Steeper learning curve (App Router)

**Decision**:

We chose **Next.js 15 with App Router** for the frontend.

**Rationale**:

1. **Performance**: SSR improves TTFB and perceived performance.
2. **API routes**: Built-in support for JWT verification endpoints.
3. **React 19**: Latest React features (concurrent rendering, transitions).
4. **Developer experience**: Fast refresh, TypeScript, file-based routing.
5. **Deployment**: One-click Vercel deployment.

**Consequences**:

- ✅ **Positive**:
  - Fast initial page load (<2s)
  - SEO-friendly (server-rendered)
  - API routes for JWT verification (no separate backend)
  - Modern React features (concurrent rendering)
  - Excellent developer experience

- ❌ **Negative**:
  - App Router learning curve (new paradigm)
  - Occasional framework bugs (Next.js 15 is new)
  - Vercel vendor lock-in (can deploy elsewhere, but harder)

- 🔧 **Mitigation**:
  - Document App Router patterns in dev guide
  - Stay updated with Next.js releases
  - Keep deployment config portable (Docker fallback)

**Review Date**: Ongoing (working well)

---

## ADR-008: JWT Authentication

**Status**: ✅ Accepted (2024-Q2)

**Context**:

We needed authentication for the benchmarking dashboard and API. Requirements:
- Integrate with existing Shortcut OAuth
- Stateless (no session storage)
- Secure (industry-standard)
- API-friendly (bearer tokens)

**Alternatives Considered**:

1. **Session Cookies**
   - ✅ Simple, well-understood
   - ❌ Stateful (requires session storage)
   - ❌ Difficult for API access
   - ❌ CSRF vulnerabilities

2. **OAuth 2.0 Flows (Full)**
   - ✅ Industry standard
   - ❌ Overkill for internal tool
   - ❌ Complex implementation
   - ❌ Requires OAuth server

3. **API Keys**
   - ✅ Simple for API access
   - ❌ No user identity
   - ❌ Rotation overhead
   - ❌ Not suitable for web UI

4. **JWT Tokens (HS256)** (Selected)
   - ✅ Stateless (no session storage)
   - ✅ API-friendly (bearer tokens)
   - ✅ Secure (signed tokens)
   - ✅ Integrates with Shortcut OAuth
   - ❌ Token revocation difficult
   - ❌ Must protect secret key

**Decision**:

We use **JWT tokens with HS256** for authentication.

**Implementation**:

```typescript
// Frontend: Verify token
const payload = await jwtVerify(token, secret);
const userEmail = payload.email;

// Backend: Require bearer token
Authorization: Bearer <jwt_token>
```

**Rationale**:

1. **Stateless**: No session storage required (scales horizontally).
2. **API-friendly**: Works for both web UI and API clients.
3. **Secure**: HS256 signing prevents token forgery.
4. **Simple**: One secret to manage.

**Consequences**:

- ✅ **Positive**:
  - Stateless authentication (scales easily)
  - Works for web + API
  - Secure (industry-standard)
  - Simple implementation

- ❌ **Negative**:
  - Token revocation requires expiration (24 hours)
  - Secret rotation requires all tokens to be reissued
  - JWT size larger than session cookies

- 🔧 **Mitigation**:
  - 24-hour token expiration (balance security vs. UX)
  - Secure secret storage (Modal Secrets)
  - Plan for secret rotation process
  - Document key rotation procedures

**Review Date**: Ongoing (working well)

---

## ADR-009: Tag-Based Verification Routing

**Status**: ✅ Accepted (2024-Q1)

**Context**:

Different benchmark types require different verification strategies:
- Accuracy tests: cell-by-cell comparison
- SpreadsheetBench: protocol-based scoring
- Root cause: error pattern detection
- Custom tests: specialized logic

How do we route tasks to the right verifier?

**Alternatives Considered**:

1. **Test ID Prefix**
   ```
   test_accuracy_001 → accuracy verifier
   test_spreadsheetbench_001 → SpreadsheetBench verifier
   ```
   - ✅ Simple
   - ❌ Inflexible (one test = one verifier)
   - ❌ Naming conventions fragile
   - ❌ No multi-verifier support

2. **Explicit Verifier Field**
   ```json
   {
     "test_id": "test_001",
     "verifier": "accuracy"
   }
   ```
   - ✅ Clear and explicit
   - ❌ Still one verifier per test
   - ❌ Difficult to run multiple verifiers

3. **Tags (Selected)**
   ```json
   {
     "test_id": "test_001",
     "tags": ["accuracy", "root_cause"]
   }
   ```
   - ✅ Flexible (multiple verifiers per test)
   - ✅ Easy to add new verifiers
   - ✅ Self-documenting (tags describe test)
   - ✅ Can filter tests by tags

**Decision**:

We use **tag-based routing**: tests have tags (e.g., `["accuracy"]`), and verifiers are selected based on tags.

**Implementation**:

```python
# Test definition
test = {
    "test_id": "test_001",
    "tags": ["accuracy", "root_cause"],
}

# Verification routing
if "accuracy" in test["tags"]:
    run_accuracy_verifier()
if "spreadsheetbench" in test["tags"]:
    run_spreadsheetbench_verifier()
if "root_cause" in test["tags"]:
    run_root_cause_verifier()
```

**Rationale**:

1. **Flexibility**: One test can use multiple verifiers.
2. **Extensibility**: Adding new verifiers is trivial (register tag).
3. **Clarity**: Tags document what verification strategies apply.
4. **Power**: Can filter/group tests by tags in UI.

**Consequences**:

- ✅ **Positive**:
  - Easy to add new verifiers (register tag)
  - One test can run multiple verifications
  - Tags are self-documenting
  - UI can filter by tags

- ❌ **Negative**:
  - Typos in tags cause silent failures (no verification)
  - No schema validation for tags (yet)
  - Tag semantics must be documented

- 🔧 **Mitigation**:
  - Document all valid tags in dev guide
  - Add tag validation (Pydantic enum)
  - UI autocomplete for tags (future)
  - Warn if unknown tag used

**Review Date**: Ongoing (working well)

---

## ADR-010: Pydantic for Type Safety

**Status**: ✅ Accepted (2024-Q1)

**Context**:

Python is dynamically typed, leading to runtime errors from type mismatches. We needed type safety for:
- API request/response models
- Configuration objects
- Database models
- Inter-function contracts

**Alternatives Considered**:

1. **No Type Checking**
   ```python
   def process(data):  # No types
       return data["field"]  # Runtime error if missing
   ```
   - ✅ Simple, fast to write
   - ❌ Runtime errors from type mismatches
   - ❌ No IDE autocomplete
   - ❌ Difficult to refactor

2. **Type Hints (typing module)**
   ```python
   def process(data: dict) -> str:
       return data["field"]
   ```
   - ✅ IDE autocomplete
   - ❌ No runtime validation
   - ❌ Requires mypy for checking
   - ❌ Doesn't validate data structures

3. **Dataclasses + Type Hints**
   ```python
   @dataclass
   class Request:
       field: str
   ```
   - ✅ Type hints + structure
   - ❌ No validation (missing fields = runtime error)
   - ❌ No coercion (int to str)

4. **Pydantic** (Selected)
   ```python
   class Request(BaseModel):
       field: str
   ```
   - ✅ Runtime validation
   - ✅ Automatic coercion (int → str)
   - ✅ IDE autocomplete
   - ✅ JSON serialization
   - ✅ OpenAPI schema generation

**Decision**:

We use **Pydantic** for all data models and configuration.

**Rationale**:

1. **Safety**: Runtime validation catches errors before they propagate.
2. **Developer experience**: IDE autocomplete + clear error messages.
3. **FastAPI integration**: Pydantic is FastAPI's native model system.
4. **Documentation**: Pydantic models generate OpenAPI schemas automatically.
5. **Ecosystem**: Wide adoption, mature library.

**Implementation**:

```python
# API request model
class StartBenchmarkRequest(BaseModel):
    request_id: str
    test_ids: list[str]
    num_runs: int = 1  # Default value

# Validation happens automatically
request = StartBenchmarkRequest(**json_data)
# Raises ValidationError if invalid
```

**Consequences**:

- ✅ **Positive**:
  - Zero type-related runtime errors in production
  - IDE autocomplete everywhere
  - Clear error messages (field X missing)
  - Automatic API documentation (OpenAPI)
  - Easy refactoring (type-checked)

- ❌ **Negative**:
  - Slight performance overhead (validation)
  - More verbose than raw dicts
  - Learning curve for new engineers

- 🔧 **Mitigation**:
  - Performance overhead negligible (<1ms per validation)
  - Verbosity improves code clarity (net positive)
  - Document Pydantic patterns in dev guide

**Review Date**: Ongoing (working extremely well)

---

## Decision-Making Process

### How We Make Architectural Decisions

1. **Identify Problem**: What pain point are we solving?
2. **Gather Requirements**: What are the constraints and goals?
3. **Research Alternatives**: List 3-5 options with pros/cons.
4. **Prototype (if needed)**: Build small proofs of concept.
5. **Evaluate**: Score each option on impact, cost, risk.
6. **Decide**: CTO + engineering leads make final call.
7. **Document**: Record decision in this ADR log.
8. **Review**: Periodically reassess decisions (quarterly or annually).

---

## Future Decisions to Document

As the system evolves, we should create ADRs for:

- **ADR-011**: Real-time updates (WebSockets vs. polling)
- **ADR-012**: Caching strategy (Redis vs. in-memory)
- **ADR-013**: Multi-region deployment (GCP regions)
- **ADR-014**: Monitoring platform (Datadog vs. New Relic vs. self-hosted)
- **ADR-015**: Cost tracking implementation (approach)

---

## Updating This Document

**Process**:
1. Create new ADR entry for each major decision
2. Follow the template:
   - Status (Proposed / Accepted / Deprecated)
   - Context (why we need to decide)
   - Alternatives (3-5 options with pros/cons)
   - Decision (what we chose)
   - Rationale (why we chose it)
   - Consequences (positive, negative, mitigation)
   - Review date (when to re-evaluate)

3. Update the table of contents
4. Commit to git with descriptive message

**Template**:

```markdown
## ADR-XXX: [Decision Title]

**Status**: [Proposed / Accepted / Deprecated]

**Context**: [Why do we need to make this decision?]

**Alternatives Considered**:
1. **Option A**
   - ✅ Pro
   - ❌ Con

**Decision**: [What we chose]

**Rationale**: [Why we chose it]

**Consequences**:
- ✅ **Positive**: [Benefits]
- ❌ **Negative**: [Drawbacks]
- 🔧 **Mitigation**: [How we address drawbacks]

**Review Date**: [When to reassess]
```

---

## Conclusion

This decision log captures the **"why"** behind our architectural choices. As the system evolves and new engineers join, this document serves as a historical record to understand trade-offs and context.

**Key Takeaways**:

1. ✅ **Modal** enables rapid iteration with auto-scaling serverless infrastructure
2. ✅ **Dual persistence** (PostgreSQL + Ocean) balances speed and durability
3. ✅ **Fire-and-forget** verification improves UX through eventual consistency
4. ✅ **Queue-based concurrency** prevents resource exhaustion gracefully
5. ✅ **Tag-based routing** provides flexible verification selection
6. ✅ **Pydantic** eliminates type-related runtime errors

**Review Cadence**:

- **Quarterly**: Review ADRs marked for near-term reassessment
- **Annually**: Comprehensive review of all decisions
- **As needed**: When pain points emerge or alternatives mature

---

## Appendix: Related Documents

- [09-cto-executive-summary.md](./09-cto-executive-summary.md) - High-level overview
- [01-architecture-overview.md](./01-architecture-overview.md) - Technical architecture
- [04-development-guide.md](./04-development-guide.md) - Development best practices
- [10-cto-technical-debt-assessment.md](./10-cto-technical-debt-assessment.md) - Technical risks

---

**Questions about decisions?** Contact the CTO or engineering leads.
