# Development Guide

**Last Updated:** 2025-01-20
**Target Audience:** Product Engineers, Researchers

---

## Table of Contents

1. [Development Principles](#development-principles)
2. [Code Organization](#code-organization)
3. [Best Practices](#best-practices)
4. [Adding New Features](#adding-new-features)
5. [Testing Strategy](#testing-strategy)
6. [Deployment Process](#deployment-process)
7. [Performance Optimization](#performance-optimization)
8. [Security Guidelines](#security-guidelines)

---

## Development Principles

### Core Values

1. **Reliability First** - System must never break in production
2. **Fast Iteration** - Engineers should ship features quickly
3. **Clear Observability** - Easy to debug and monitor
4. **Type Safety** - Catch errors at development time
5. **Scalability** - System grows with company needs

### Architecture Patterns

- **Separation of Concerns** - Clear boundaries between layers
- **Fire-and-Forget** - Non-blocking operations for speed
- **Idempotency** - Operations can be safely retried
- **Eventual Consistency** - Accept temporary inconsistencies for speed
- **Queue-Based Throttling** - Graceful degradation under load

---

## Code Organization

### Backend Structure

```
benchmarking/
├── service/                  # Core application logic
│   ├── main.py              # Orchestration functions (DON'T modify lightly)
│   ├── app.py               # Modal definitions (ADD new functions here)
│   ├── database.py          # DB client (EXTEND for new queries)
│   ├── routes/              # API endpoints (ADD new routes here)
│   │   ├── benchmark_routes.py
│   │   └── learning_routes.py
│   └── utils.py             # Utilities (ADD helpers here)
│
├── runners/                  # Execution layer
│   ├── playwright_runner.py # Browser automation (MODIFY with care)
│   └── browser_utils.py     # Helpers (ADD utilities here)
│
├── programmatic_verification/ # Verification layer
│   ├── verification_core.py  # Core logic (DON'T modify lightly)
│   ├── verifier_definitions/ # Verifiers (ADD new ones here)
│   │   ├── verifier_*.py
│   │   └── __init__.py      # Register new verifiers
│   └── verifier_utils/      # Comparison utilities (ADD helpers)
│
├── deployment/               # Infrastructure
│   ├── image.py             # Docker images (MODIFY for dependencies)
│   ├── secret.py            # Secrets (ADD new secrets here)
│   └── volume.py            # Storage (RARELY modify)
│
├── type/                     # Data models
│   └── event.py             # Pydantic models (ADD new types here)
│
└── cli/                      # Scripts
    └── *.py                 # Utilities (ADD new scripts here)
```

### Frontend Structure

```
benchmark_ui/
├── app/                      # Next.js pages
│   ├── page.tsx             # Main dashboard (MODIFY with care)
│   ├── layout.tsx           # Root layout (RARELY modify)
│   └── api/                 # API routes (ADD new endpoints)
│
├── components/               # React components
│   ├── devtools/            # Feature components (ADD new ones)
│   │   ├── BenchmarkDashboard.tsx
│   │   └── *.tsx
│   └── ui/                  # Reusable UI (ADD new primitives)
│
├── lib/                      # Utilities
│   ├── auth/                # Authentication (DON'T modify)
│   ├── types/               # TypeScript types (ADD new types)
│   └── utils.ts             # Helpers (ADD utilities)
│
└── public/                   # Static assets
```

---

## Best Practices

### DO's ✅

#### Code Quality

- **Use type hints** everywhere in Python
  ```python
  def verify_accuracy(
      input_wb: WorkbookProxy,
      golden_wb: WorkbookProxy,
      agent_wb: WorkbookProxy
  ) -> tuple[float, str]:
      ...
  ```

- **Use Pydantic models** for data validation
  ```python
  from pydantic import BaseModel

  class TaskDefinition(BaseModel):
      request_id: str
      task_id: str
      task_description: str
  ```

- **Add docstrings** to all public functions
  ```python
  def core_verification(input_data: VerificationInput) -> VerificationResult:
      """
      Run programmatic verification on Excel files.

      Args:
          input_data: Verification input containing file paths

      Returns:
          VerificationResult with score and metadata
      """
  ```

- **Use TypeScript strict mode**
  ```typescript
  // tsconfig.json
  {
    "compilerOptions": {
      "strict": true,
      "noUncheckedIndexedAccess": true
    }
  }
  ```

#### Error Handling

- **Always use try-finally** for resource cleanup
  ```python
  token = acquire_playwright_slot()
  try:
      runner.run(task)
  finally:
      release_playwright_slot(token)
  ```

- **Catch specific exceptions**
  ```python
  try:
      score = verify_accuracy(...)
  except FileNotFoundError as e:
      logger.error(f"File not found: {e}")
      return 0.0, "Verification failed: missing file"
  except Exception as e:
      logger.error(f"Unexpected error: {e}")
      raise
  ```

- **Add error context**
  ```python
  raise ValueError(f"Invalid test_id: {test_id}. Expected format: test_XXX")
  ```

#### Async Operations

- **Use spawn for fire-and-forget**
  ```python
  # Good - non-blocking
  modal.Function.from_name(
      SHORTCUT_RUNNER_APP_NAME,
      "run_programmatic_verification"
  ).spawn(task_definition=task)

  # Bad - blocking
  modal.Function.from_name(...).remote(...)
  ```

- **Use async/await for I/O**
  ```python
  async def save_to_db(data: dict):
      async with pool.acquire() as conn:
          await conn.execute("INSERT INTO ...", data)
  ```

#### Database Operations

- **Use parameterized queries**
  ```python
  # Good
  await conn.execute(
      "SELECT * FROM tests WHERE test_id = $1",
      test_id
  )

  # Bad - SQL injection risk
  await conn.execute(f"SELECT * FROM tests WHERE test_id = '{test_id}'")
  ```

- **Use transactions**
  ```python
  async with conn.transaction():
      await conn.execute("INSERT INTO benchmark_runs ...")
      await conn.execute("INSERT INTO tasks ...")
  ```

### DON'Ts ❌

#### Anti-Patterns

- **Don't hardcode secrets**
  ```python
  # Bad
  API_KEY = "sk-ant-1234567890"

  # Good
  import os
  API_KEY = os.environ["ANTHROPIC_API_KEY"]
  ```

- **Don't use global state**
  ```python
  # Bad
  current_run_id = None

  def start_run(run_id: str):
      global current_run_id
      current_run_id = run_id

  # Good
  class BenchmarkRunner:
      def __init__(self, run_id: str):
          self.run_id = run_id
  ```

- **Don't block the event loop**
  ```python
  # Bad - blocks other operations
  time.sleep(60)

  # Good - allows concurrency
  await asyncio.sleep(60)
  ```

- **Don't ignore errors silently**
  ```python
  # Bad
  try:
      result = risky_operation()
  except:
      pass

  # Good
  try:
      result = risky_operation()
  except Exception as e:
      logger.error(f"Operation failed: {e}")
      # Handle or re-raise
  ```

#### Performance

- **Don't read entire files unnecessarily**
  ```python
  # Bad - loads entire file
  with open("large_file.txt") as f:
      content = f.read()
      first_line = content.split("\n")[0]

  # Good - reads only what's needed
  with open("large_file.txt") as f:
      first_line = f.readline()
  ```

- **Don't make N+1 queries**
  ```python
  # Bad
  for test_id in test_ids:
      test = await conn.fetchrow("SELECT * FROM tests WHERE test_id = $1", test_id)

  # Good
  tests = await conn.fetch("SELECT * FROM tests WHERE test_id = ANY($1)", test_ids)
  ```

---

## Adding New Features

### Adding a New API Endpoint

1. **Create route file** (if new category)
   ```bash
   touch service/routes/new_feature_routes.py
   ```

2. **Define FastAPI route**
   ```python
   from fastapi import APIRouter, HTTPException
   from pydantic import BaseModel

   router = APIRouter()

   class NewFeatureRequest(BaseModel):
       param1: str
       param2: int

   @router.post("/new-feature")
   async def new_feature_endpoint(request: NewFeatureRequest):
       """
       Description of what this endpoint does.
       """
       try:
           # Your logic here
           result = process_feature(request)
           return {"status": "success", "result": result}
       except Exception as e:
           raise HTTPException(status_code=500, detail=str(e))
   ```

3. **Register route in app.py**
   ```python
   from service.routes import new_feature_routes

   @app.function(...)
   @asgi_app()
   def benchmark_api():
       api = FastAPI()
       api.include_router(new_feature_routes.router)
       return api
   ```

4. **Test locally**
   ```bash
   modal serve service/app.py
   curl -X POST http://localhost:8000/new-feature -d '{"param1":"test","param2":123}'
   ```

5. **Deploy**
   ```bash
   modal deploy service/app.py
   ```

### Adding a New Modal Function

1. **Define function in app.py**
   ```python
   @app.function(
       image=base_image,
       secrets=[modal.Secret.from_name("shortcut_secret")],
       timeout=3600,
       concurrency_limit=100,
   )
   def new_modal_function(param1: str, param2: int) -> dict:
       """
       Description of what this function does.
       """
       # Your logic here
       return {"result": "success"}
   ```

2. **Call from other functions**
   ```python
   # Blocking call
   result = new_modal_function.remote(param1="test", param2=123)

   # Non-blocking spawn
   new_modal_function.spawn(param1="test", param2=123)
   ```

3. **Test locally**
   ```bash
   modal run service.app::new_modal_function --param1 test --param2 123
   ```

### Adding a New Verification Strategy

1. **Create verifier file**
   ```bash
   touch programmatic_verification/verifier_definitions/verifier_my_strategy.py
   ```

2. **Implement verification logic**
   ```python
   from programmatic_verification.workbook_proxy import WorkbookProxy

   def verify_my_strategy(
       input_wb: WorkbookProxy,
       golden_wb: WorkbookProxy,
       agent_wb: WorkbookProxy,
       golden_diff: str
   ) -> tuple[float, str]:
       """
       Verify using my custom strategy.

       Args:
           input_wb: Initial workbook state
           golden_wb: Expected output
           agent_wb: Agent-generated output
           golden_diff: Description of expected changes

       Returns:
           (score, reason) where score is 0.0-10.0
       """
       score = 0.0
       reason = "Starting verification..."

       # Your verification logic here
       # Example: Check specific cells
       try:
           golden_value = golden_wb.get_cell("Sheet1", "A1")
           agent_value = agent_wb.get_cell("Sheet1", "A1")

           if golden_value == agent_value:
               score = 10.0
               reason = "Perfect match!"
           else:
               score = 5.0
               reason = f"Mismatch: expected {golden_value}, got {agent_value}"

       except Exception as e:
           score = 0.0
           reason = f"Verification failed: {str(e)}"

       return score, reason
   ```

3. **Register in __init__.py**
   ```python
   # In verifier_definitions/__init__.py
   from .verifier_my_strategy import verify_my_strategy

   VERIFIERS = {
       "accuracy": verify_accuracy,
       "spreadsheetbench": verify_spreadsheet_benchmark,
       "my_strategy": verify_my_strategy,  # Add this
   }
   ```

4. **Update tag mapping**
   ```python
   # In verification_core.py::determine_verification_type()
   def determine_verification_type(tags: list[str]) -> str:
       if "my_strategy" in tags:
           return "my_strategy"
       # ... rest of logic
   ```

5. **Add tests**
   ```python
   # In programmatic_verification/tests/test_my_strategy.py
   import pytest
   from programmatic_verification.verifier_definitions.verifier_my_strategy import verify_my_strategy

   def test_verify_my_strategy():
       # Setup test workbooks
       input_wb = ...
       golden_wb = ...
       agent_wb = ...

       score, reason = verify_my_strategy(input_wb, golden_wb, agent_wb, "")

       assert 0.0 <= score <= 10.0
       assert reason != ""
   ```

6. **Test end-to-end**
   ```bash
   # Create test case with your tag
   curl -X POST $API_URL/tests -d '{
     "test_id": "test_my_strategy",
     "tags": ["my_strategy"],
     ...
   }'

   # Run benchmark
   curl -X POST $API_URL/start-benchmark -d '{
     "request_id": "test_my_strategy_run",
     "test_ids": ["test_my_strategy"]
   }'
   ```

### Adding a New Frontend Component

1. **Create component file**
   ```bash
   touch benchmark_ui/components/devtools/MyNewComponent.tsx
   ```

2. **Implement React component**
   ```typescript
   import React from "react";
   import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";

   interface MyNewComponentProps {
     data: string;
     onAction?: () => void;
   }

   export const MyNewComponent: React.FC<MyNewComponentProps> = ({
     data,
     onAction,
   }) => {
     return (
       <Card>
         <CardHeader>
           <CardTitle>My New Component</CardTitle>
         </CardHeader>
         <CardContent>
           <p>{data}</p>
           {onAction && (
             <button onClick={onAction}>Action</button>
           )}
         </CardContent>
       </Card>
     );
   };
   ```

3. **Use in parent component**
   ```typescript
   import { MyNewComponent } from "@/components/devtools/MyNewComponent";

   export default function Dashboard() {
     return (
       <div>
         <MyNewComponent
           data="Hello World"
           onAction={() => console.log("Clicked")}
         />
       </div>
     );
   }
   ```

4. **Test locally**
   ```bash
   pnpm run dev
   # Navigate to http://localhost:3000
   ```

---

## Testing Strategy

### Backend Testing

#### Unit Tests

```python
# In programmatic_verification/tests/test_utils.py
import pytest
from programmatic_verification.verifier_utils.compare_cell_utils import compare_cells

def test_compare_cells_equal():
    assert compare_cells("100", "100") == (True, "")

def test_compare_cells_numeric_tolerance():
    assert compare_cells("100.001", "100.002", tolerance=0.01) == (True, "")

def test_compare_cells_mismatch():
    match, reason = compare_cells("100", "200")
    assert not match
    assert "mismatch" in reason.lower()
```

#### Integration Tests

```python
# In service/tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from service.app import benchmark_api

client = TestClient(benchmark_api())

def test_start_benchmark():
    response = client.post(
        "/start-benchmark",
        json={
            "request_id": "test_run",
            "test_ids": ["test_001"],
            "num_runs": 1,
        },
        headers={"Authorization": "Bearer test-token"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "started"
```

#### End-to-End Tests

```python
# In cli/test_e2e.py
import modal

def test_full_benchmark_workflow():
    # Start benchmark
    run_shortcut = modal.Function.from_name(
        "benchmark-service", "run_shortcut"
    )
    result = run_shortcut.remote(task_definition)

    assert result.success
    assert result.output_file is not None

    # Run verification
    run_programmatic_verification = modal.Function.from_name(
        "benchmark-service", "run_programmatic_verification"
    )
    verification_result = run_programmatic_verification.remote(
        task_definition=task_definition,
        output_file=result.output_file,
        input_file=task_definition.spreadsheet_template_file,
    )

    assert verification_result.score >= 0.0
    assert verification_result.score <= 10.0
```

### Frontend Testing

#### Component Tests

```typescript
// In components/devtools/__tests__/MyNewComponent.test.tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { MyNewComponent } from "../MyNewComponent";

describe("MyNewComponent", () => {
  it("renders data correctly", () => {
    render(<MyNewComponent data="Test Data" />);
    expect(screen.getByText("Test Data")).toBeInTheDocument();
  });

  it("calls onAction when button clicked", () => {
    const onAction = jest.fn();
    render(<MyNewComponent data="Test" onAction={onAction} />);

    fireEvent.click(screen.getByText("Action"));
    expect(onAction).toHaveBeenCalledTimes(1);
  });
});
```

### Running Tests

```bash
# Backend unit tests
cd benchmarking/
python -m pytest programmatic_verification/tests/ -v

# Backend integration tests
python -m pytest service/tests/ -v

# Frontend tests
cd benchmark_ui/
pnpm run test

# E2E tests
modal run cli/test_e2e.py
```

---

## Deployment Process

### Development Environment

```bash
# Backend
modal serve service/app.py

# Frontend
cd benchmark_ui/
pnpm run dev
```

### Staging Environment

```bash
# Backend
modal deploy service/app.py --env staging

# Frontend
cd benchmark_ui/
vercel --env staging
```

### Production Deployment

1. **Run tests**
   ```bash
   python -m pytest
   pnpm run test
   ```

2. **Code review** (require 2 approvals)

3. **Deploy backend**
   ```bash
   modal deploy service/app.py
   ```

4. **Deploy frontend**
   ```bash
   cd benchmark_ui/
   vercel --prod
   ```

5. **Verify deployment**
   ```bash
   # Check health
   curl https://your-api.modal.run/health

   # Run smoke test
   modal run cli/smoke_test.py
   ```

6. **Monitor for errors**
   - Check Modal dashboard for errors
   - Monitor Vercel logs
   - Check PostgreSQL connections

### Rollback Procedure

```bash
# Backend rollback
modal deploy service/app.py --version previous

# Frontend rollback
vercel rollback
```

---

## Performance Optimization

### Backend Optimization

#### 1. Use Async Operations

```python
# Bad - sequential
for file in files:
    download_file(file)

# Good - parallel
import asyncio
await asyncio.gather(*[download_file(file) for file in files])
```

#### 2. Cache Expensive Operations

```python
from functools import lru_cache

@lru_cache(maxsize=1000)
def load_verification_definition(verifier_id: str):
    # Expensive operation
    return load_from_disk(verifier_id)
```

#### 3. Use Batch Operations

```python
# Bad - N queries
for test_id in test_ids:
    test = await db.get_test(test_id)

# Good - 1 query
tests = await db.get_tests_batch(test_ids)
```

#### 4. Stream Large Responses

```python
from fastapi.responses import StreamingResponse

@app.get("/large-file")
async def download_large_file():
    async def file_generator():
        with open("large_file.xlsx", "rb") as f:
            while chunk := f.read(8192):
                yield chunk

    return StreamingResponse(file_generator())
```

### Frontend Optimization

#### 1. Memoize Components

```typescript
import React from "react";

export const ExpensiveComponent = React.memo(({ data }) => {
  // Expensive rendering
  return <div>{data}</div>;
});
```

#### 2. Lazy Load Components

```typescript
import { lazy, Suspense } from "react";

const HeavyComponent = lazy(() => import("./HeavyComponent"));

export default function Page() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <HeavyComponent />
    </Suspense>
  );
}
```

#### 3. Use Virtual Scrolling

```typescript
import { FixedSizeList } from "react-window";

export function LargeList({ items }) {
  return (
    <FixedSizeList
      height={600}
      itemCount={items.length}
      itemSize={50}
      width="100%"
    >
      {({ index, style }) => (
        <div style={style}>{items[index]}</div>
      )}
    </FixedSizeList>
  );
}
```

---

## Security Guidelines

### Authentication

- **Never log tokens**
- **Use short-lived tokens** (< 24 hours)
- **Verify tokens on every request**
- **Rotate secrets regularly**

### Authorization

```python
def require_altera_email(user: User):
    if not user.email.endswith("@altera.al"):
        raise HTTPException(status_code=403, detail="Forbidden")
```

### Input Validation

```python
from pydantic import BaseModel, validator

class TestInput(BaseModel):
    test_id: str

    @validator("test_id")
    def validate_test_id(cls, v):
        if not v.startswith("test_"):
            raise ValueError("test_id must start with 'test_'")
        return v
```

### SQL Injection Prevention

```python
# Always use parameterized queries
await conn.execute(
    "SELECT * FROM tests WHERE test_id = $1",
    test_id  # Automatically escaped
)
```

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [02-getting-started.md](./02-getting-started.md) - Setup guide
- [05-troubleshooting.md](./05-troubleshooting.md) - Troubleshooting

---

**Questions?** Contact the infrastructure team or file an issue.
