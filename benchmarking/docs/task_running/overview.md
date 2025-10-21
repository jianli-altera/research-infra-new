# Task Running Overview

The benchmarking system executes tasks in two modes: **Shortcut** (Modal + Playwright) and **Longcut** (AWS + Excel Desktop).

## Entry Points

| Mode | Function | Location |
|------|----------|----------|
| Shortcut | `run_shortcut_impl()` | `service/main.py:290` |
| Longcut | `run_longcut_impl()` | `service/main.py:675` |
| Verification | `run_verification_impl()` | `service/verifier.py` |

Both are Modal functions defined in `service/app.py`.

## Shortcut Flow

**Purpose**: Fast iteration with browser automation and rich debugging

**Platform**: Modal containers with Playwright/Chromium

**Key Behavior**:
1. **Setup**: Get/renew auth cookie, create directories under `/data/task/{request_id}/task_{task_id}/`
2. **Queue**: Acquire slot from Modal queue (max 300 concurrent) to limit browser instances
3. **Execute**: ShortcutRunner launches Chromium, navigates to `/benchmark`, uploads files, submits query
4. **Monitor**: Tracks message history, console logs, network trace, records video
5. **Download**: Saves output Excel file to `outputs/` directory
6. **Verify**: If golden file exists, spawns N parallel verification runs via Modal
7. **Cleanup**: Releases queue slot, marks done, writes to Ocean database

**Reverify Mode**: When `existing_run_id` provided, copies outputs from previous run instead of re-executing

**Output Structure**:
```
/data/task/{request_id}/
├── task_{task_id}.json           # Task definition
├── task_{task_id}_result.json    # Execution result
└── task_{task_id}/
    ├── outputs/output_*.xlsx
    ├── video/recording.webm
    └── verifications/summary.json
```

**Debugging**: Video recordings, full message history, share links, network traces

## Longcut Flow

**Purpose**: Production benchmarking with native Excel Desktop

**Platform**: AWS EC2 (Windows) + SQS/DynamoDB orchestration

**Key Behavior**:
1. **Auth**: Assume AWS role via Modal identity token
2. **Submit**: Send SQS message to `longcut-zweihander-sqs.fifo` with turns and files
3. **Track**: Create DynamoDB entry with status `QUEUED`
4. **Poll**: Check DynamoDB every 10s for status changes (QUEUED → RUNNING → SUCCESS/FAILED)
5. **Wait**: EC2 worker picks up job, runs Excel automation, updates status
6. **Complete**: Save metadata.json with elapsed time and status
7. **Verify**: If golden file exists, spawns N parallel verification runs via Modal

**Multi-turn**: Supports multiple conversation turns processed sequentially by worker

**Output Structure**:
```
/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/
├── output.xlsx
├── metadata.json
└── run.json (optional)
```

**Debugging**: Limited to DynamoDB status, metadata.json, Ocean execution records

## Verification (Unified)

Both modes converge on the same verification flow:

1. Check if `golden_file` exists in task definition
2. Spawn `num_verification_runs` parallel Modal functions
3. Each verification:
   - **Programmatic**: Cell-by-cell comparison via verifier definitions
   - **AI-based**: Semantic evaluation using Claude (unless `programmatic_only=True`)
4. Wait for all to complete, calculate average score
5. Write results to Ocean as `Verification` records
6. Save summary with scores array

**Location**: `run_verification_impl()` in `service/verifier.py`

## Key Differences

| Aspect | Shortcut | Longcut |
|--------|----------|---------|
| **Start Time** | Immediate (queue permitting) | Variable (worker availability) |
| **Environment** | SpreadJS web | Excel Desktop |
| **Observability** | Video, logs, traces | Status polling only |
| **Multi-turn** | ❌ Single task | ✅ Multiple turns |
| **Output Path** | `/data/task/` | `/data/benchmark_runs/` |
| **Cost** | ~$0.05-0.50/task | ~$0.50-3.00/task |

## Concurrency Control

**Shortcut**: Modal Queue with 300 tokens
- Initialize: `modal run service/app.py::initialize_playwright_queue`
- Acquire slot before execution, release after (even on error)
- Prevents resource exhaustion from too many browsers

**Longcut**: AWS SQS FIFO queue
- EC2 workers poll queue, process jobs sequentially
- Concurrency limited by worker fleet size
- DynamoDB tracks job state

## Common Patterns

### Stage 1: Task Execution
- Shortcut: Direct browser automation via Playwright
- Longcut: Async polling waiting for EC2 worker

### Stage 2: Verification
- Both: Spawn N Modal functions in parallel
- Wait for all with `handle.get()`
- Write results to Ocean database

### Error Handling
- Shortcut: Auto-renew expired cookies, preserve video on failure
- Longcut: Save metadata.json with error, write failed execution to Ocean

### Data Flow
1. Task definition → Execution → Output files
2. Output files → Verification runs → Scores
3. Scores → Ocean database → API/Dashboard

## File References

**Core Implementation**:
- `service/main.py` - run_shortcut_impl, run_longcut_impl
- `service/app.py` - Modal function definitions
- `runners/playwright_runner.py` - Browser automation
- `service/verifier.py` - Verification logic
- `type/event.py` - TaskDefinition, LongcutRunDefinition models

**Related Docs**:
- `programmatic_verification/README.md` - Verification strategies
- `../benchmark_management/` - API endpoints for managing runs
