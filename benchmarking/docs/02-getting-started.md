# Getting Started Guide

**Last Updated:** 2025-01-20
**Target Audience:** Product Engineers, New Team Members

---

## Quick Start (5 Minutes)

### Prerequisites

- Python 3.11+
- Modal CLI account
- Access to Altera GCP project
- Node.js 18+ (for frontend)

### Backend Setup

```bash
# 1. Navigate to benchmarking directory
cd /path/to/research-infra/benchmarking

# 2. Install dependencies
uv pip install -e .

# 3. Authenticate with Modal
modal token set --token-id <your-token-id> --token-secret <your-token-secret>

# 4. Verify setup
modal app list

# 5. Deploy the service (optional, for testing)
modal deploy service/app.py
```

### Frontend Setup

```bash
# 1. Navigate to benchmark_ui directory
cd /path/to/research-infra/benchmark_ui

# 2. Install dependencies
pnpm install

# 3. Authenticate with Vercel
vercel login

# 4. Link to project
vercel link
# Select: fundamental (org) → fundamental-ocean (project)

# 5. Pull environment variables
vercel env pull .env.local

# 6. Start development server
pnpm run dev

# 7. Open browser
open http://localhost:3000
```

---

## Detailed Setup

### 1. Environment Configuration

#### Backend Environment Variables

Create `.env` in `benchmarking/` directory:

```bash
# Shortcut Configuration
SHORTCUT_URL=https://dev.tryshortcut.ai
EVENT_SERVER_URL=https://event-server-url.example.com

# API Keys
ANTHROPIC_API_KEY=sk-ant-...
LANGCHAIN_API_KEY=lsv2_...
LANGSMITH_API_KEY=lsv2_...

# Database
POSTGRES_PASSWORD=your-password-here

# Google Cloud
GCP_CREDENTIALS_JSON='{"type":"service_account",...}'

# AWS (for Longcut)
AWS_ROLE_ARN=arn:aws:iam::...

# Vercel
VERCEL_BYPASS_HEADER=your-bypass-token

# Authentication
BETTER_AUTH_EMAIL=your-email@altera.al
BETTER_AUTH_PASSWORD=your-password
```

#### Frontend Environment Variables

Create `.env.local` in `benchmark_ui/` directory:

```bash
# Public (client-side)
NEXT_PUBLIC_MODAL_API_BASE_URL=https://shortcut-longdev--benchmark-service-benchmark-api.modal.run
NEXT_PUBLIC_SHORTCUT_AUTH_URL=https://your-shortcut-auth-url.example.com

# Private (server-side)
GCP_DB_HOST=your-db-host.cloud.sql.google.com
GCP_DB_PASSWORD=your-db-password
JWT_SECRET_BACKEND_AUTH=your-jwt-secret
```

### 2. Modal Secrets Setup

```bash
# Navigate to Modal dashboard: https://modal.com/secrets

# Create the following secrets:

# 1. shortcut_secret
SHORTCUT_URL=https://dev.tryshortcut.ai
EVENT_SERVER_URL=https://event-server-url.example.com

# 2. anthropic_secret
ANTHROPIC_API_KEY=sk-ant-...

# 3. vercel_secret
VERCEL_BYPASS_HEADER=your-bypass-token

# 4. better_auth_secret
BETTER_AUTH_EMAIL=your-email@altera.al
BETTER_AUTH_PASSWORD=your-password

# 5. gcs_secret
# Upload GCP service account JSON file
# Add POSTGRES_PASSWORD=...

# 6. langsmith_secret (optional)
LANGCHAIN_API_KEY=lsv2_...
LANGSMITH_API_KEY=lsv2_...
```

### 3. Initialize Playwright Queue (One-Time)

```bash
# Run this once to create the queue with 300 tokens
modal run service.app::initialize_playwright_queue
```

**Output:**
```
Initialized Playwright Queue with 300 tokens
Queue is ready for use
```

### 4. Deploy to Modal

```bash
# Deploy main service
modal deploy service/app.py

# Expected output:
✓ Created function benchmark-service-benchmark_api.
✓ Created function benchmark-service-run_shortcut.
✓ Created function benchmark-service-run_longcut.
✓ Created function benchmark-service-run_unified_verification.
✓ Created function benchmark-service-run_programmatic_verification.
✓ Created class benchmark-service-DatabaseService.

✓ App deployed! 🎉

View at: https://modal.com/apps/...
```

### 5. Verify Deployment

#### Test Backend API

```bash
# Get API URL from Modal dashboard or deployment output
export API_URL="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"

# Health check
curl $API_URL/health

# Expected output:
{"status":"ok"}

# List tags
curl $API_URL/tags

# Expected output:
["spreadsheet_benchmark","root_cause","placement",...]
```

#### Test Frontend

```bash
# In benchmark_ui/ directory
pnpm run dev

# Navigate to http://localhost:3000
# You should see the login page
```

---

## Your First Benchmark Run

### Using the UI (Recommended)

1. **Navigate to dashboard**
   ```
   http://localhost:3000
   ```

2. **Sign in**
   - Click "Sign In" button
   - Authenticate via Shortcut OAuth popup
   - Close popup after authentication

3. **Create a test**
   - Click "Create Test" button
   - Fill in test details:
     - Task ID: `test_001`
     - Prompt: `Create a simple income statement`
   - Upload files:
     - `test_001_init.xlsx` - Blank Excel file
     - `test_001_golden.xlsx` - Expected output
     - `test_001_prompt.txt` - User query
   - Add tags: `spreadsheet_benchmark`
   - Click "Save"

4. **Run benchmark**
   - Click "New Run" button
   - Select test case: `test_001`
   - Set number of runs: `1`
   - Click "Start Benchmark"

5. **View results**
   - Wait for execution to complete (2-5 minutes)
   - Click on benchmark run to expand
   - View task details and verification scores

### Using the API

```bash
# Set API URL
export API_URL="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"

# Start a benchmark
curl -X POST "$API_URL/start-benchmark" \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "test-run-001",
    "test_ids": ["test_001"],
    "num_runs": 1,
    "num_verification_runs": 1
  }'

# Expected output:
{
  "benchmark_id": "test-run-001",
  "status": "started",
  "total_tasks": 1
}

# Check status
curl "$API_URL/benchmarks/test-run-001"

# Expected output:
{
  "benchmark_id": "test-run-001",
  "status": "running",
  "stage1_complete": 0,
  "stage1_failed": 0,
  "stage2_complete": 0,
  "total_tasks": 1,
  "created_at": "2025-01-20T10:00:00Z"
}

# Get scores (after completion)
curl "$API_URL/scores/test-run-001"

# Expected output:
{
  "benchmark_id": "test-run-001",
  "programmatic_scores": [
    {
      "task_id": "test_001",
      "score": 8.5,
      "verification_type": "accuracy",
      "golden_reason": "Output matches expected format..."
    }
  ]
}
```

### Using Python Client

```python
import requests

API_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"

# Start benchmark
response = requests.post(
    f"{API_URL}/start-benchmark",
    json={
        "request_id": "test-run-001",
        "test_ids": ["test_001"],
        "num_runs": 1,
        "num_verification_runs": 1,
    }
)
print(response.json())

# Poll for completion
import time
while True:
    response = requests.get(f"{API_URL}/benchmarks/test-run-001")
    status = response.json()

    if status["stage1_complete"] == status["total_tasks"]:
        print("Benchmark complete!")
        break

    print(f"Progress: {status['stage1_complete']}/{status['total_tasks']}")
    time.sleep(10)

# Get scores
response = requests.get(f"{API_URL}/scores/test-run-001")
scores = response.json()
print(f"Scores: {scores}")
```

---

## Common Development Tasks

### Running Tests Locally

```bash
# Backend tests
cd benchmarking/
python -m pytest programmatic_verification/tests/ -v

# Frontend tests (if available)
cd benchmark_ui/
pnpm run test
```

### Local Development (Backend)

```bash
# Run Modal app locally
modal serve service/app.py

# This starts a local development server
# API available at: http://localhost:8000
```

### Local Development (Frontend)

```bash
# Start dev server with hot reload
cd benchmark_ui/
pnpm run dev

# Format code
pnpm run format

# Check formatting
pnpm run format:check

# Lint code
pnpm run lint
```

### Adding a New Test Case

#### Option 1: Via UI
1. Navigate to dashboard
2. Click "Create Test"
3. Fill form and upload files
4. Click "Save"

#### Option 2: Via API
```bash
curl -X POST "$API_URL/tests" \
  -H "Content-Type: application/json" \
  -d '{
    "test_id": "new_test_001",
    "task_description": "Your task description",
    "tags": ["spreadsheet_benchmark"],
    "golden_diff": "Expected changes description"
  }'
```

#### Option 3: Direct Database Insert
```python
from benchmarking.service.database import BenchmarkDatabase

db = BenchmarkDatabase()

# Add test case
db.create_test_case(
    test_id="new_test_001",
    task_description="Your task description",
    spreadsheet_template_file="gs://path/to/init.xlsx",
    golden_file="gs://path/to/golden.xlsx",
    tags=["spreadsheet_benchmark"],
    golden_diff="Expected changes description"
)
```

### Adding a New Verification Strategy

1. **Create verifier file**
   ```bash
   cd benchmarking/programmatic_verification/verifier_definitions/
   touch verifier_my_new_strategy.py
   ```

2. **Implement verify function**
   ```python
   from benchmarking.programmatic_verification.workbook_proxy import WorkbookProxy

   def verify_my_new_strategy(
       input_wb: WorkbookProxy,
       golden_wb: WorkbookProxy,
       agent_wb: WorkbookProxy,
       golden_diff: str
   ) -> tuple[float, str]:
       """
       Your verification logic here.

       Returns:
           (score, reason) where score is 0-10
       """
       score = 0.0
       reason = "Verification failed"

       # Your logic here

       return score, reason
   ```

3. **Register in __init__.py**
   ```python
   # In verifier_definitions/__init__.py
   from .verifier_my_new_strategy import verify_my_new_strategy

   VERIFIERS = {
       # ... existing verifiers
       "my_new_strategy": verify_my_new_strategy,
   }
   ```

4. **Update tag mapping**
   ```python
   # In verification_core.py::determine_verification_type()
   if "my_new_strategy" in tags:
       return "my_new_strategy"
   ```

5. **Test locally**
   ```bash
   python -m pytest programmatic_verification/tests/test_my_new_strategy.py -v
   ```

---

## Troubleshooting

### "Modal Queue not initialized"

**Solution:**
```bash
modal run service.app::initialize_playwright_queue
```

### "Database connection failed"

**Check:**
1. PostgreSQL credentials in Modal secrets
2. Cloud SQL instance is running
3. IP allowlist includes Modal IP ranges

**Solution:**
```bash
# Test connection manually
python -c "
from benchmarking.service.database import BenchmarkDatabase
db = BenchmarkDatabase()
print('Connection successful!')
"
```

### "Playwright timeout after 300s"

**Cause:** All 300 queue slots are occupied

**Solution:** Wait for other runs to complete, or increase queue size

### "Frontend: NEXT_PUBLIC_MODAL_API_BASE_URL not set"

**Solution:**
```bash
# In benchmark_ui/.env.local
echo "NEXT_PUBLIC_MODAL_API_BASE_URL=https://your-modal-url.modal.run" >> .env.local

# Restart dev server
pnpm run dev
```

### "Authentication failed: Invalid JWT"

**Check:**
1. JWT_SECRET_BACKEND_AUTH matches between services
2. Token not expired
3. Audience claim is correct

**Solution:**
```bash
# Clear localStorage and re-authenticate
# In browser console:
localStorage.clear()
location.reload()
```

---

## Best Practices

### DO's ✅

- **Always use tags** to categorize tests
- **Write descriptive task descriptions** for better AI summaries
- **Include golden files** for automated verification
- **Use meaningful benchmark IDs** (e.g., `{feature}_{date}_{run_number}`)
- **Monitor queue depth** during high load
- **Check logs in Modal dashboard** for debugging
- **Save verifications to Ocean** for long-term analysis

### DON'Ts ❌

- **Don't create > 300 concurrent Playwright runs** (will timeout)
- **Don't forget to release queue slots** in finally blocks
- **Don't hardcode secrets** in code
- **Don't skip error handling** in verification logic
- **Don't modify production data** without backup
- **Don't deploy without testing** in dev environment first

---

## Next Steps

Now that you have the system running:

1. **Read [API Reference](./03-api-reference.md)** to understand endpoints
2. **Review [Development Guide](./04-development-guide.md)** for best practices
3. **Study [Verification System](./07-verification-system.md)** to understand scoring
4. **Check [Troubleshooting Guide](./05-troubleshooting.md)** for common issues

---

**Questions?** Ask in #benchmarking-help Slack channel or file an issue.
