# Frontend Integration Guide

**Last Updated:** 2025-01-20
**Target Audience:** Frontend Engineers

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Authentication Flow](#authentication-flow)
4. [API Integration](#api-integration)
5. [State Management](#state-management)
6. [Component Patterns](#component-patterns)
7. [Adding New Features](#adding-new-features)
8. [Best Practices](#best-practices)

---

## Overview

The benchmark UI is a Next.js 15 application that provides a dashboard for:
- Viewing benchmark results
- Manually grading agent outputs
- Managing test cases
- Searching and filtering runs

### Tech Stack

- **Framework:** Next.js 15 (App Router)
- **UI:** React 19 + TypeScript
- **Components:** Radix UI primitives
- **Styling:** Tailwind CSS 4
- **Auth:** JWT via Shortcut OAuth
- **State:** React hooks + URL params
- **Database:** PostgreSQL (for grading)
- **API:** Modal FastAPI backend

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Browser (Client)                          │
│  ┌────────────────────────────────────────────────────┐    │
│  │  React Components                                   │    │
│  │  ├─ BenchmarkDashboard (main orchestrator)        │    │
│  │  ├─ ConsistentUnifiedCard (result display)        │    │
│  │  ├─ SimpleGradingForm (manual grading)            │    │
│  │  └─ CreateTestDialog (test management)            │    │
│  └────────────────────────────────────────────────────┘    │
│                         ↕                                    │
│  ┌────────────────────────────────────────────────────┐    │
│  │  AuthProvider (JWT authentication)                 │    │
│  └────────────────────────────────────────────────────┘    │
└─────────────────────┬───────────────────────────────────────┘
                      │ REST API
                      ▼
┌─────────────────────────────────────────────────────────────┐
│              Next.js Server (Server-side)                    │
│  ┌────────────────────────────────────────────────────┐    │
│  │  API Routes                                         │    │
│  │  ├─ /api/auth/verify-token (JWT verification)     │    │
│  │  └─ /api/benchmark/grading (DB CRUD)              │    │
│  └────────────────────────────────────────────────────┘    │
│                         ↕                                    │
│  ┌────────────────────────────────────────────────────┐    │
│  │  PostgreSQL (Cloud SQL)                            │    │
│  │  └─ benchmark_grading table                        │    │
│  └────────────────────────────────────────────────────┘    │
└─────────────────────┬───────────────────────────────────────┘
                      │ REST API
                      ▼
┌─────────────────────────────────────────────────────────────┐
│             Modal Benchmarking Service                       │
│  ┌────────────────────────────────────────────────────┐    │
│  │  FastAPI Endpoints                                  │    │
│  │  ├─ GET /benchmarks (fetch runs)                   │    │
│  │  ├─ POST /start-benchmark (start new run)         │    │
│  │  ├─ GET /tasks (fetch test cases)                 │    │
│  │  └─ GET /scores (fetch verification scores)       │    │
│  └────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

---

## Authentication Flow

### Overview

The frontend uses JWT-based authentication with an OAuth-style popup flow.

### Flow Diagram

```
1. User clicks "Sign In"
   ↓
2. Frontend opens popup: {SHORTCUT_AUTH_URL}/auth-popup?returnOrigin={origin}
   ↓
3. User authenticates in popup
   ↓
4. Auth service posts message: window.opener.postMessage({type:'auth-success',token})
   ↓
5. Frontend receives message
   ↓
6. Frontend calls /api/auth/verify-token with token
   ↓
7. Server verifies JWT using JWT_SECRET_BACKEND_AUTH
   ↓
8. Server extracts user info: {id, email, name}
   ↓
9. Frontend stores token + user in localStorage
   ↓
10. Dashboard renders
```

### Implementation

#### AuthProvider Component

**File:** `lib/auth/AuthProvider.tsx`

```typescript
interface AuthContextValue {
  user: User | null;
  authToken: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: () => Promise<void>;
  logout: () => void;
  verifyToken: () => Promise<boolean>;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // Restore from localStorage on mount
    const storedToken = localStorage.getItem("benchmark_auth_token");
    const storedUser = localStorage.getItem("benchmark_user");

    if (storedToken && storedUser) {
      setAuthToken(storedToken);
      setUser(JSON.parse(storedUser));
      verifyToken();
    } else {
      setIsLoading(false);
    }
  }, []);

  const login = async () => {
    const popup = window.open(
      `${process.env.NEXT_PUBLIC_SHORTCUT_AUTH_URL}/auth-popup?returnOrigin=${window.location.origin}`,
      "auth-popup",
      "width=500,height=600"
    );

    return new Promise((resolve, reject) => {
      const messageHandler = async (event: MessageEvent) => {
        if (event.data.type === "auth-success") {
          const token = event.data.token;

          // Verify token
          const response = await fetch("/api/auth/verify-token", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token }),
          });

          if (response.ok) {
            const userData = await response.json();
            setAuthToken(token);
            setUser(userData);
            localStorage.setItem("benchmark_auth_token", token);
            localStorage.setItem("benchmark_user", JSON.stringify(userData));
            popup?.close();
            resolve();
          } else {
            reject(new Error("Token verification failed"));
          }

          window.removeEventListener("message", messageHandler);
        }
      };

      window.addEventListener("message", messageHandler);

      // Timeout after 5 minutes
      setTimeout(() => {
        window.removeEventListener("message", messageHandler);
        reject(new Error("Authentication timeout"));
      }, 300000);
    });
  };

  const logout = () => {
    setUser(null);
    setAuthToken(null);
    localStorage.removeItem("benchmark_auth_token");
    localStorage.removeItem("benchmark_user");
  };

  const verifyToken = async () => {
    if (!authToken) return false;

    try {
      const response = await fetch("/api/auth/verify-token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: authToken }),
      });

      if (response.ok) {
        const userData = await response.json();
        setUser(userData);
        return true;
      } else {
        logout();
        return false;
      }
    } catch (error) {
      logout();
      return false;
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        authToken,
        isLoading,
        isAuthenticated: !!user,
        login,
        logout,
        verifyToken,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
```

#### Token Verification API Route

**File:** `app/api/auth/verify-token/route.ts`

```typescript
import { NextRequest, NextResponse } from "next/server";
import * as jose from "jose";

export async function POST(request: NextRequest) {
  try {
    const { token } = await request.json();

    if (!token) {
      return NextResponse.json(
        { error: "Token required" },
        { status: 400 }
      );
    }

    // Verify JWT
    const secret = new TextEncoder().encode(
      process.env.JWT_SECRET_BACKEND_AUTH
    );

    const { payload } = await jose.jwtVerify(token, secret, {
      audience: "longcut-backend",
    });

    // Extract user info
    const user = {
      id: payload.sub,
      email: payload.email as string,
      name: payload.name as string,
    };

    return NextResponse.json(user);
  } catch (error) {
    console.error("Token verification failed:", error);
    return NextResponse.json(
      { error: "Invalid token" },
      { status: 401 }
    );
  }
}
```

---

## API Integration

### Fetching Data from Modal API

#### Configuration

```typescript
// lib/config.ts
export const MODAL_API_BASE_URL =
  process.env.NEXT_PUBLIC_MODAL_API_BASE_URL ||
  "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run";
```

#### Fetch Recent Runs

```typescript
// In app/page.tsx or component
async function fetchRecentRuns(hours: number = 12) {
  const response = await fetch(
    `${MODAL_API_BASE_URL}/runs-light?hours=${hours}`
  );

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${await response.text()}`);
  }

  const data = await response.json();
  return data.runs;
}
```

#### Fetch Test Cases (Paginated)

```typescript
async function fetchTests(
  page: number = 1,
  pageSize: number = 100,
  tags?: string,
  search?: string
) {
  const params = new URLSearchParams({
    page: page.toString(),
    page_size: pageSize.toString(),
  });

  if (tags) params.append("tags", tags);
  if (search) params.append("search", search);

  const response = await fetch(
    `${MODAL_API_BASE_URL}/benchmark/tasks?${params}`
  );

  if (!response.ok) {
    throw new Error("Failed to fetch tests");
  }

  return await response.json();
}
```

#### Start Benchmark

```typescript
async function startBenchmark(
  requestId: string,
  testIds: string[],
  numRuns: number = 1
) {
  const response = await fetch(`${MODAL_API_BASE_URL}/start-benchmark`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      request_id: requestId,
      test_ids: testIds,
      num_runs: numRuns,
      num_verification_runs: 1,
    }),
  });

  if (!response.ok) {
    throw new Error("Failed to start benchmark");
  }

  return await response.json();
}
```

#### Fetch Programmatic Scores

```typescript
async function fetchProgrammaticScores(benchmarkId: string) {
  const response = await fetch(
    `${MODAL_API_BASE_URL}/runs/${benchmarkId}/programmatic-scores`
  );

  if (!response.ok) {
    throw new Error("Failed to fetch scores");
  }

  const data = await response.json();
  return data.programmatic_scores;
}
```

### Saving Grading Data

#### Save/Update Grading

```typescript
async function saveGrading(gradingData: GradingData) {
  const response = await fetch("/api/benchmark/grading", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(gradingData),
  });

  if (!response.ok) {
    throw new Error("Failed to save grading");
  }

  return await response.json();
}
```

#### Fetch Grading Records

```typescript
async function fetchGrading(
  benchmarkId: string,
  taskId?: string,
  runNumber?: number,
  testerName?: string
) {
  const params = new URLSearchParams({ benchmark_id: benchmarkId });

  if (taskId) params.append("task_id", taskId);
  if (runNumber !== undefined) params.append("run_number", runNumber.toString());
  if (testerName) params.append("tester_name", testerName);

  const response = await fetch(`/api/benchmark/grading?${params}`);

  if (!response.ok) {
    throw new Error("Failed to fetch grading");
  }

  return await response.json();
}
```

---

## State Management

### URL as State

The dashboard uses URL search parameters as the source of truth for filters:

```typescript
"use client";

import { useSearchParams, useRouter, usePathname } from "next/navigation";

export function BenchmarkDashboard() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  // Read state from URL
  const hours = parseInt(searchParams.get("hours") || "12");
  const search = searchParams.get("search") || "";

  // Update URL when state changes
  const updateFilters = (newHours: number, newSearch: string) => {
    const params = new URLSearchParams();
    params.set("hours", newHours.toString());
    if (newSearch) params.set("search", newSearch);

    router.push(`${pathname}?${params.toString()}`);
  };

  return (
    <div>
      <input
        type="number"
        value={hours}
        onChange={(e) => updateFilters(parseInt(e.target.value), search)}
      />
      <input
        type="text"
        value={search}
        onChange={(e) => updateFilters(hours, e.target.value)}
      />
    </div>
  );
}
```

**Benefits:**
- Shareable URLs
- Browser back/forward works
- State persists across page reloads

### Component-Level State

For transient UI state, use React hooks:

```typescript
export function SimpleGradingForm() {
  // Transient state (not in URL)
  const [isOpen, setIsOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  // Form state
  const [accuracyScores, setAccuracyScores] = useState({
    completeness: 5,
    cellContents: 5,
    cellPlacement: 5,
  });

  const handleSave = async () => {
    setIsSaving(true);
    try {
      await saveGrading({ ...accuracyScores });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      {/* Form UI */}
    </Dialog>
  );
}
```

### Lifting State Up

For shared state between components, lift to common ancestor:

```typescript
// app/page.tsx
export default function DevToolsPage() {
  // Shared state
  const [tests, setTests] = useState<Test[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Fetch data once
    Promise.all([
      fetchTests().then(setTests),
      fetchRecentRuns().then(setRuns),
    ]).finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <TestList tests={tests} />
      <RunList runs={runs} />
    </div>
  );
}
```

---

## Component Patterns

### Memoization for Performance

```typescript
import React from "react";

export const BenchmarkDashboard = React.memo(function BenchmarkDashboard({
  runs,
  tests,
}: {
  runs: Run[];
  tests: Test[];
}) {
  // Only re-renders if runs or tests change
  return <div>{/* Complex rendering */}</div>;
});
```

### Suspense for Loading States

```typescript
import { Suspense } from "react";

export default function Page() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <AsyncComponent />
    </Suspense>
  );
}

async function AsyncComponent() {
  const data = await fetchData();
  return <div>{data}</div>;
}
```

### Error Boundaries

```typescript
"use client";

import { Component, ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  { hasError: boolean }
> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, errorInfo: any) {
    console.error("Error caught by boundary:", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback || <div>Something went wrong</div>;
    }

    return this.props.children;
  }
}
```

### Unified Adapter Pattern

The UI uses an adapter pattern to normalize different data formats:

```typescript
// lib/types/unified-types.ts
export interface UnifiedRun {
  id: string;
  type: "shortcut" | "longcut";
  status: string;
  createdAt: string;
  groups: UnifiedGroup[];
}

export interface UnifiedGroup {
  id: string;
  items: UnifiedItem[];
}

export interface UnifiedItem {
  id: string;
  taskId: string;
  status: string;
  outputFile?: string;
  verifications: UnifiedVerification[];
}

// components/devtools/unified-adapter.ts
export function adaptShortcutRun(run: ShortcutRun): UnifiedRun {
  return {
    id: run.benchmark_id,
    type: "shortcut",
    status: run.status,
    createdAt: run.created_at,
    groups: [
      {
        id: "default",
        items: run.tasks.map((task) => ({
          id: task.task_id,
          taskId: task.task_id,
          status: task.status,
          outputFile: task.output_file,
          verifications: task.verification_results.map(adaptVerification),
        })),
      },
    ],
  };
}

export function adaptLongcutRun(run: LongcutRun): UnifiedRun {
  return {
    id: run.benchmark_id,
    type: "longcut",
    status: run.status,
    createdAt: run.created_at,
    groups: run.task_groups.map((group) => ({
      id: group.task_id,
      items: group.runs.map((r) => ({
        id: r.run_id,
        taskId: group.task_id,
        status: r.status,
        outputFile: r.output_file,
        verifications: r.verifications.map(adaptVerification),
      })),
    })),
  };
}
```

---

## Adding New Features

### Adding a New Page

1. **Create page file**
   ```bash
   mkdir benchmark_ui/app/my-new-page
   touch benchmark_ui/app/my-new-page/page.tsx
   ```

2. **Implement page component**
   ```typescript
   // app/my-new-page/page.tsx
   export default function MyNewPage() {
     return (
       <div>
         <h1>My New Page</h1>
       </div>
     );
   }
   ```

3. **Add navigation link**
   ```typescript
   // In app/layout.tsx or navigation component
   <Link href="/my-new-page">My New Page</Link>
   ```

### Adding a New API Route

1. **Create route file**
   ```bash
   mkdir -p benchmark_ui/app/api/my-feature
   touch benchmark_ui/app/api/my-feature/route.ts
   ```

2. **Implement route handler**
   ```typescript
   // app/api/my-feature/route.ts
   import { NextRequest, NextResponse } from "next/server";

   export async function GET(request: NextRequest) {
     try {
       // Your logic here
       const data = await fetchData();
       return NextResponse.json(data);
     } catch (error) {
       return NextResponse.json(
         { error: "Internal server error" },
         { status: 500 }
       );
     }
   }

   export async function POST(request: NextRequest) {
     try {
       const body = await request.json();
       // Process body
       return NextResponse.json({ success: true });
     } catch (error) {
       return NextResponse.json(
         { error: "Invalid request" },
         { status: 400 }
       );
     }
   }
   ```

### Adding a New UI Component

1. **Use existing Radix UI primitives** from `components/ui/`
2. **Create feature component** in `components/devtools/`
3. **Follow naming convention**: `PascalCase.tsx`
4. **Export named component**:
   ```typescript
   export function MyNewComponent() {
     return <div>...</div>;
   }
   ```

---

## Best Practices

### DO's ✅

- **Use TypeScript strictly** - Enable all strict flags
- **Memoize expensive components** - Use `React.memo`
- **Use URL for shareable state** - Filters, pagination
- **Handle loading and error states** - Suspense, ErrorBoundary
- **Keep components small** - < 200 lines
- **Extract reusable hooks** - Custom hooks for logic
- **Use Radix UI primitives** - Don't reinvent accessibility
- **Test with real data** - Use production-like datasets

### DON'Ts ❌

- **Don't use global state unnecessarily** - Prefer lifting state
- **Don't fetch data in components** - Use server components or API routes
- **Don't ignore TypeScript errors** - Fix, don't ignore
- **Don't hardcode URLs** - Use environment variables
- **Don't skip error handling** - Always try-catch async operations
- **Don't store secrets client-side** - Use server-side API routes

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [02-getting-started.md](./02-getting-started.md) - Setup guide
- [03-api-reference.md](./03-api-reference.md) - API documentation

---

**Questions?** Contact the frontend team or file an issue.
