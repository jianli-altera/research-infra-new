# Longcut Execution Details

**File**: `service/main.py:675-898` (`run_longcut_impl`)

## Purpose

Production benchmarking using native Excel Desktop on AWS EC2 for full compatibility and multi-turn workflows.

## Execution Phases

### 1. AWS Authentication (Lines 694-708)

- Get `MODAL_IDENTITY_TOKEN` from environment
- Assume IAM role: `arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner`
- Method: `sts.assume_role_with_web_identity()`
- Receive temporary credentials (AccessKeyId, SecretAccessKey, SessionToken)
- Used for SQS and DynamoDB access

### 2. Job Submission (Lines 709-747)

**SQS Message**:
- Queue: `longcut-zweihander-sqs.fifo` (FIFO for ordering)
- Region: `us-west-1`
- Message body: `{"files": [...], "prompts": [...]}`
- Attributes: `initial_sheet`, `be_id`, `task_id`, `api_url`
- Deduplication: Uses `run_id` as message ID

**DynamoDB Entry**:
- Table: `longcut-zweihander-ddb`
- Primary key: `run` (run_id)
- Initial status: `QUEUED`

**Output Directory**:
- Base: `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/`
- Created immediately for metadata storage

### 3. Status Polling Loop (Lines 759-842)

**Polling Strategy**:
- Query DynamoDB every 10 seconds
- No explicit timeout (relies on Modal function timeout of 6000s)
- Continues until terminal status reached

**Status States**:
- `QUEUED`: Waiting for EC2 worker, logs wait time
- `DEQUEUED`/`RUNNING`: Worker processing job, logs once
- `SUCCESS`: Break loop, proceed to verification
- `FAILED`/`ABANDONED`: Save failure metadata, write to Ocean, raise exception

**Error Handling**:
- Exception during polling → Save metadata with error
- Write failed BenchmarkExecution to Ocean
- Include error details in execution_context
- Re-raise exception to caller

### 4. Success Handling (Lines 844-898)

**Metadata**:
- Calculate elapsed time from timestamp
- Save `metadata.json` with status SUCCESS and timing

**Database**:
- Track success via `safe_track_benchmark(stage1, ...)`

**Early Exit**:
- If no golden file: Return immediately with output path

**Verification** (if golden file exists):
- Get task definition from Ocean
- Create BenchmarkExecution record with timing
- Spawn `num_verification_runs` parallel Modal functions
- Each verification compares `output.xlsx` against golden file
- Return success (don't wait for verifications)

## Multi-Turn Workflow

**LongcutRunDefinition** includes array of turns:
```
turns: [
  {user: "Load data and calculate", files: ["data.csv"]},
  {user: "Create pivot table", files: []},
  {user: "Add chart", files: []}
]
```

**Processing**:
- First turn's files sent in SQS message
- All prompts sent as array
- EC2 worker processes sequentially in single Excel session
- Maintains state between turns

## AWS Infrastructure

**EC2 Workers**:
- Windows Server with Excel Desktop
- Poll SQS queue continuously
- Process jobs by opening Excel, running automation
- Update DynamoDB status throughout execution
- Save output.xlsx to GCS bucket

**SQS Queue**:
- FIFO ensures ordering per task
- Message visibility timeout handles retries
- Dead-letter queue for persistent failures

**DynamoDB Table**:
- Simple key-value store for status
- Updated by workers: QUEUED → DEQUEUED → RUNNING → SUCCESS/FAILED
- Modal function only reads (never writes)

**IAM Permissions**:
- `sqs:SendMessage` on queue
- `dynamodb:GetItem` on table
- Workers have separate role with write permissions

## Output Files

**metadata.json**:
```
{
  timestamp: ISO datetime
  benchmark_id: string
  task_id: string
  run_id: string
  api_url: string
  status: "SUCCESS" | "FAILED"
  elapsed: float (seconds)
  modal_url: string
}
```

**output.xlsx**:
- Written by EC2 worker to GCS
- Path: `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/output.xlsx`
- Used directly by verification runs

## Error Handling

**Job Failures**:
- `FAILED` status: Worker encountered error during execution
- `ABANDONED` status: Worker crashed or timed out
- Both save metadata and raise exception

**Polling Errors**:
- DynamoDB access error → Save metadata, write to Ocean, raise
- Includes last known status in error message

**No Retry Logic**:
- Modal function doesn't retry on failure
- Caller responsible for retry if needed
- SQS handles redelivery if worker crashes

## Configuration

**LongcutRunDefinition** key fields:
- `timestamp`: Run start time for elapsed calculation
- `benchmark_id`: Top-level benchmark identifier
- `task_id`: Task within benchmark
- `run_id`: Unique run identifier (used for deduplication)
- `api_url`: AWS API endpoint for worker communication
- `run_index`: Trial number (0, 1, 2, ...)
- `turns`: Array of prompts with files
- `initial_sheet`: Starting Excel file path
- `num_verification_runs`: Parallel verification count

**Modal Function** (`service/app.py:181-202`):
- Timeout: 6000s (100 minutes)
- Max containers: 200
- Image: `image` (no Playwright needed)
- Secrets: gcs, shortcut, anthropic, vercel, better_auth

## Debugging

**Key data sources**:
1. **metadata.json**: Status, elapsed time, error details
2. **DynamoDB**: Current job status
3. **Ocean**: BenchmarkExecution with execution_context
4. **Modal logs**: Polling messages, timing

**Checking status manually**:
```python
import boto3
ddb = boto3.client("dynamodb", region_name="us-west-1")
item = ddb.get_item(
    TableName="longcut-zweihander-ddb",
    Key={"run": {"S": run_id}}
)
print(item["Item"]["status"]["S"])
```

**Common issues**:
- Long queue wait: Check EC2 worker fleet health
- ABANDONED status: Worker crashed, check AWS logs
- FAILED status: Execution error, check metadata.json
- Polling timeout: Modal function timeout (6000s), increase if needed

## Differences from Shortcut

**No Direct Control**:
- Can't inspect execution in real-time
- No video or console logs
- Limited to DynamoDB status updates

**Variable Latency**:
- Wait time depends on worker availability
- Can range from 30s to 10+ minutes
- No queue management like Shortcut

**Multi-Turn Support**:
- Unique to Longcut
- Allows iterative refinement
- Maintains Excel session state

**Production Focus**:
- Native Excel ensures compatibility
- Higher cost but exact feature parity
- Used for official benchmark scores
