# Shortcut Execution Details

**File**: `service/main.py:290-673` (`run_shortcut_impl`)

## Purpose

Fast, Modal-based execution using Playwright browser automation for rapid iteration and debugging.

## Execution Phases

### 1. Setup (Lines 290-344)

**Cookie Management**:
- Check for existing cookie in `/data/metadata/cookie/cookie.json`
- Auto-renew if missing via `renew_cookie_impl()` using BetterAuth

**Directory Structure**:
- Base: `/data/task/{request_id}/`
- Task: `/data/task/{request_id}/task_{task_id}/`
- Subdirs: `outputs/`, `video/`, `verifications/`

**Metadata**:
- Save TaskDefinition JSON with Modal URL for tracking

### 2. Stage 1 - Execution (Lines 348-493)

**Two Modes**:

**A. Reverify Mode** (when `existing_run_id` provided):
- Find original run directory: `/data/task/{existing_run_id}/`
- Copy `outputs/` directory and result JSON
- Skip browser automation entirely
- Jump to verification phase

**B. Normal Mode**:
- **Queue**: Acquire Playwright slot (blocks if 300 concurrent limit reached)
- **Initialize**: Create ShortcutRunner with session cookie, enable video/network capture
- **Run**: Execute `runner.run()` with 45-minute timeout
  - Playwright launches Chromium, navigates to `/benchmark?model=X`
  - Uploads input file and supplementary files
  - Enters user query, submits
  - Waits for completion monitoring status indicators
  - Downloads output Excel file
- **Save**: Store result JSON with success/failure, timing, message history
- **Track**: Write BenchmarkExecution to Ocean with agent trace
- **Release**: Return queue slot for next task

### 3. Stage 2 - Verification (Lines 574-669)

**Only runs if `golden_file` exists**

**Programmatic-Only Mode**:
- Spawn 1 verification with programmatic comparison only
- Fast path for cell-by-cell accuracy checking

**Normal Mode** (default):
- Spawn `num_verification_runs` parallel verifications (typically 3-5)
- Each runs both programmatic + AI evaluation
- Use Modal `Function.spawn()` for non-blocking execution
- Wait with `handle.get()` to collect all results
- Calculate average score and save `verifications/summary.json`

### 4. Cleanup (Lines 661-668)

- Write `done` marker file
- Optionally report to event server

## Playwright Runner Details

**File**: `runners/playwright_runner.py`

**Queue Management**:
- Imports `acquire_playwright_slot()` and `release_playwright_slot()` from main
- Uses try/finally to ensure slot released even on error
- 60-minute timeout to acquire slot

**Automation Workflow**:
1. Launch Chromium with sandbox disabled (Modal containers)
2. Create browser context with video recording
3. Navigate to `/benchmark` with query params
4. Check authentication (if redirected to `/home`, auth failed)
5. Locate and interact with file inputs (`#inputFile`, `#supplementaryFile`)
6. Enter query via text area
7. Monitor completion via status indicators
8. Download output file when ready
9. Close browser and save video

**Observability**:
- Console logs captured via `page.on("console")`
- Network traces via `page.on("request")` and `page.on("response")`
- Message history tracked from console events
- Share links extracted from page
- VercelLoop timing data

## Output Files

**Result JSON** (`task_{task_id}_result.json`):
```
{
  success: bool
  output_file: string | null
  total_time_ms: float
  error: string | null
  conversation_parts: array of message objects
  share_link: string
  video_file: string | null
}
```

**Verification Summary** (`verifications/summary.json`):
```
{
  num_verification_runs: int
  results: array of verification results
  scores: array of numbers
  average_score: float
}
```

## Error Handling

**Authentication**:
- Expired cookie → Auto-renew transparently
- Redirected to /home → Raise exception with clear message

**Execution**:
- Browser crash → Captured in result.error
- Timeout → Mark as failed but attempt download anyway
- Download failure → Error but video preserved for debugging

**Verification**:
- Individual failure → Continue with others, mark as failed in summary
- All fail → Still save partial results

## Configuration

**TaskDefinition** key fields:
- `request_id`: Benchmark run identifier
- `task_id`: Specific task run (includes `_run_N` suffix)
- `task_description`: User query passed to agent
- `model`: AI model for query params
- `num_verification_runs`: Parallel verification count
- `golden_file`: Expected output for verification
- `programmatic_only`: Skip AI verification if true

**Modal Function** (`service/app.py:150-177`):
- Timeout: 6000s (100 minutes)
- Max containers: 1500
- Image: `image_with_playwright` (includes Chromium)
- Secrets: anthropic, gcs, shortcut, vercel, better_auth

## Debugging

**Key artifacts**:
1. Video: `{TASK_DIR}/video/recording.webm` - Full session recording
2. Result JSON: Message history, timing, error details
3. Modal logs: Real-time execution logs with function call ID
4. Share link: Replay session in Shortcut UI

**Common issues**:
- Auth failure: Check cookie file, renew manually
- Queue timeout: Increase max_containers or check queue depth
- Download failure: Check output directory permissions
- Verification errors: Check golden file path exists
