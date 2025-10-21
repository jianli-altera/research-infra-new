# Shortcut Benchmark Workflow

End-to-end flow for Shortcut benchmarks (Modal + Playwright).

## Overview

**Purpose**: Fast iteration with browser automation and rich debugging

**Duration**: 2-5 minutes per task

**Environment**: Modal containers running Playwright + Chromium

**Output Location**: `/data/task/{request_id}/task_{task_id}/`

## Workflow Phases

### 1. Create Run (UI)

**User Actions**:
- Opens "Create New Run" dialog in dashboard
- Selects test cases (by tags, search, or manual selection)
- Configures parameters:
  - Target URL (e.g., `https://dev.tryshortcut.ai`)
  - Model (e.g., `claude-sonnet-4`)
  - Trial count (typically 3-5 runs per test)
- Clicks "Start Benchmark"

**API Call**: `POST /run` with `{ tests, targetUrl, model, agentMode: "shortcut" }`

**Response**: `{ request_id, spawned_tasks }`

### 2. Backend Request Handling

**Endpoint**: `POST /start-benchmark` in `service/routes/benchmark_routes.py`

**Processing**:
1. Generate unique `request_id` (timestamp + UUID)
2. Query PostgreSQL for test case data (queries, files, tags)
3. Create directory: `/data/task/{request_id}/`
4. Save metadata.json with request details
5. Insert record in `benchmark_runs` table
6. For each test × trial count:
   - Create `TaskDefinition` with unique `task_id` (e.g., `task_123_run_1`)
   - Spawn Modal function: `run_shortcut.spawn(task_def)`
   - Store function ID in database metadata
7. Return `request_id` and spawned task list

**Result**: N Modal functions running in parallel

### 3. Task Execution (Backend)

**Function**: `run_shortcut_impl()` in `service/main.py`

**Stage 1: Agent Execution**

**Setup**:
- Create task directory: `/data/task/{request_id}/task_{task_id}/`
- Check/renew authentication cookie (BetterAuth if expired)
- Save task definition JSON

**Queue Management**:
- Acquire slot from Modal queue (max 300 concurrent browsers)
- Queue blocks if full, waits for slot availability
- Always releases slot on completion or error

**Browser Automation** (`runners/playwright_runner.py`):
1. Launch Chromium with cookies
2. Navigate to `{target_url}/benchmark`
3. Upload initial spreadsheet file
4. Upload supplementary files
5. Submit user query to agent
6. Monitor execution (polls for completion, 45-min timeout)
7. Download output Excel file
8. Collect debugging data:
   - Video recording (WebM)
   - Share link for viewing in UI
   - Console errors/warnings
   - Network trace with timing
9. Close browser, release queue slot

**Save Results**:
- `task_{task_id}_result.json` with success, timing, output file, share link, video
- Write `BenchmarkExecution` to Ocean database

**Stage 2: Verification**

**Triggered if**: `golden_file` exists in task definition

**Process**:
1. Spawn N verification runs in parallel (typically 3-5)
   - Each calls `run_verification.spawn()` with input, golden, agent output
2. Each verification:
   - Loads three Excel files
   - Determines verification type from task tags
   - Runs programmatic comparison (diff cells only)
   - Generates colored output (green = expected, red = mistakes)
   - Optionally runs AI summary (first verification only)
   - Saves score to PostgreSQL `programmatic_scores` table
3. Wait for all verifications to complete
4. Calculate average score across all attempts
5. Save `verifications/summary.json` with scores array

**Completion**:
- Touch `done` marker file
- Update result.json with average score
- Ocean database updated with final status

### 4. Status Polling (UI)

**Strategy**: Poll `/runs-light?hours=24` every 5 seconds during active runs

**Backend Response** (`GET /runs-light`):
- Database query only (no file reads)
- Returns array of runs with counts:
  - `run_id`, `created_at`, `target_url`, `model`
  - `total_tasks`, `completed_stage1`, `failed_stage1`, `completed_programmatic`

**UI Behavior**:
- Display run cards with basic info
- Show task counts and status badges
- Update in real-time as tasks complete
- Stop polling when all tasks have results

### 5. View Details (UI)

**Trigger**: User clicks "View Details" on a run

**API Calls** (parallel):
- `GET /runs/{request_id}` - Full run data with all tasks
- `GET /runs/{request_id}/programmatic-scores` - Verification scores

**Backend Processing** (`GET /runs/{id}`):
1. Check memory cache for completed runs
2. If not cached, read from filesystem:
   - Load all `task_*.json` files
   - Load `task_*_result.json` files
   - Load `verifications/summary.json` files
3. Aggregate into `BenchmarkRun` object with tasks array
4. Cache if all tasks complete
5. Return full data

**Data Transformation** (`unified-adapter.ts`):
- `adaptShortcutRun()` converts to `UnifiedRun`
- Groups tasks by base name (removes `_run_N` suffix)
  - Example: `task_123_run_1`, `task_123_run_2` → group "task_123" with 2 items
- Associates programmatic scores with items
- Normalizes state values

### 6. Display Results (UI)

**Component**: `ConsistentUnifiedCard.tsx`

**Display Hierarchy**:
```
Run Card
  ├─ Header: request_id, timestamp, model, target_url
  ├─ Summary: Total tasks, completed, failed counts
  └─ Task Groups (collapsible)
      ├─ Group Name: Base task name
      ├─ Group Stats: X/Y successful
      └─ Individual Items (run_1, run_2, run_3...)
          ├─ Success/Failure Badge
          ├─ Execution Time
          ├─ Output File Link (Excel download)
          ├─ Share Link (view in Shortcut UI)
          ├─ Video Link (recording download)
          └─ Verifications (expandable)
              ├─ Score Badge (0-10, color-coded)
              ├─ Colored Output Link (visual diff)
              ├─ Verification Details (if AI summary)
              └─ "Grade" Button
```

**Badge Colors**:
- Green: Score >= 8
- Yellow: Score 5-7
- Red: Score < 5
- Gray: No score/running

**Collapsible Sections**:
- Task groups start collapsed
- Click to expand/collapse individual groups
- Items within groups visible when expanded

### 7. Manual Grading (UI)

**Trigger**: User clicks "Grade" button on a verification

**Form** (`SimpleGradingForm.tsx`):
- Displays test case reference file link
- Displays agent output file link
- Input fields:
  - **Accuracy Scores** (0-10): Completeness, contents, placement
  - **Format Scores** (0-10): Column widths, alignment, decimals, colors, fonts, etc.
  - **Comments**: Free text

**Submission**:
- `POST /api/benchmark/grading` (Next.js API route, not Modal)
- Body: `{ benchmark_id, task_id, run_number, tester_name, accuracy_scores, format_scores, comments }`
- Next.js API route connects directly to PostgreSQL
- UPSERT into `benchmark_grading` table (updates if exists)
- No Modal backend involvement

**Display**:
- Saved grades appear alongside programmatic scores
- Shows both automatic and manual evaluations
- Can be re-graded (updates existing record)

## Special Features

### Reverify Mode

**Purpose**: Re-run verification without re-executing agent (saves time/cost)

**Trigger**: Include `existing_run_id` in task definition

**Behavior**:
- Copies output files from existing run
- Skips browser automation entirely
- Runs fresh verification with new parameters (e.g., testing new verifier logic)
- Useful for verifier development

### Debugging Tools

All saved to GCS and accessible via UI links:

- **Video Recording**: Full browser session as WebM file
- **Share Links**: Open execution in Shortcut web UI to see full conversation
- **Console Logs**: JavaScript errors and warnings from browser
- **Network Trace**: All HTTP requests with timing and payloads
- **Message History**: Complete agent conversation in Ocean database

## Key Characteristics

**Concurrency**: 300 concurrent browser limit (queue), parallel task execution, parallel verifications

**Observability**: High - video, share links, console logs, network traces, all saved to GCS

**Reliability**: Auto-renews cookies, always releases queue slots, failed tasks don't block others

**Cost**: ~$0.05-0.50 per task

**Typical Timeline** (3 tasks × 3 trials): UI request (T+0) → Backend spawns 9 functions (T+1s) → Tasks execute (T+2-5min) → UI detects completion (T+5min) → User views details → Manual grading

## Related Documentation

- [overview.md](overview.md) - System architecture
- [workflow_longcut.md](workflow_longcut.md) - Longcut comparison
- [../task_running/shortcut_details.md](../task_running/shortcut_details.md) - Execution internals
- [../verification/overview.md](../verification/overview.md) - Verification system
