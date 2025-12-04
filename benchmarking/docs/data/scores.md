# Scores and Verification

How benchmark outputs are verified and scored.

## Verification Flow

1. **Execution completes** → Agent produces output file(s)
2. **Verification spawns** → N parallel verification runs (configurable via `num_verification_runs`)
3. **Programmatic scoring** → Compare agent output vs golden file
4. **AI scoring** (optional) → Semantic analysis via Claude (skipped if `programmatic_only=true`)
5. **Results persist** → Save to PostgreSQL + Ocean

## Verification Types

Defined in `service/type/verification_models.py` (uses `VerificationType` enum from `fundamental_ocean.models`):

- `ACCURACY` - Cell-by-cell comparison (most common)
- `SPREADSHEET_BENCHMARK` - SpreadsheetBench protocol
- `ROOT_CAUSE` - Root cause analysis tasks (falls back to accuracy verifier)
- `PLACEMENT` - Cell placement verification
- `OVERWRITING` - Detect overwriting issues
- `HARDCODING` - Detect hardcoded values

**Type selection**: Automatically determined from task tags (see `determine_verification_type()` in `service/type/verification_models.py`)

## Programmatic Verification

**Entry point**: `service/verifier.py::run_verification_impl()`

**Process**:
1. Load three workbooks: input, golden, agent output
2. Select verifier function based on verification type
3. Run verifier: `verify(input_wb, golden_wb, agent_wb) -> (score, details)`
4. Generate annotated output (Excel with highlighted diffs)
5. Return score 0.0-10.0

**Argument order convention**: Always `input → golden → agent`

**Verifier implementations**: `data/src/core/verification/`
- `verifier_accuracy.py` - Cell-by-cell accuracy verification
- `verifier_placement.py` - Cell placement verification
- `verifier_hardcodes.py` - Hardcoded values detection
- `verifier_overwriting.py` - Overwriting detection
- `data/src/spreadsheetbench/verifier_spreadsheetbench.py` - SpreadsheetBench protocol
- Each verifier has a `verify()` function that returns a score (0.0-1.0, scaled to 0-10 by caller)

## Score Storage

### PostgreSQL ([`benchmark_programmatic_scores`](schemas.md#benchmark_programmatic_scores) table)
See [schemas.md](schemas.md#benchmark_programmatic_scores) for the complete table definition.

**Key fields**: score, original_task_id, run_id, trial_number, verification_type, timestamp, model, execution_time_ms, annotated_output_file, metadata

**Write**: `service/db/database.py::save_programmatic_score()`
**Read**: `service/db/database.py::get_programmatic_scores(run_id=...)`

### Ocean (`VerificationResult`)
```
verification_id, task_id, benchmark_run_id, type, score, reason,
ended_at, duration_ms, metadata
```

**Write**: `service/utils.py::write_programmatic_verification_to_ocean()`
**Attached to**: Parent `BenchmarkExecution` via `executions.add_verifications()`

## Verification Modes

### Full Verification (default)
- Programmatic scoring + AI analysis
- Multiple verification runs for robustness
- Example: `num_verification_runs=3`

### Programmatic Only
- Set `programmatic_only=true` in task definition
- Skips AI verification (faster, cheaper)
- Still runs programmatic verifier once

### Reverification
- Reuse outputs from existing run
- Skip stage 1 (execution), only run stage 2 (verification)
- Pass `existing_run_id` to `run_shortcut_impl()`

## Score Interpretation

**Scale**: 0.0 to 10.0

**Typical ranges**:
- 10.0 - Perfect match
- 9.0-9.9 - Minor differences (formatting, rounding)
- 7.0-8.9 - Some errors but mostly correct
- 5.0-6.9 - Significant errors
- 0.0-4.9 - Mostly incorrect

**Metadata fields**:
- `programmatic_details` - Cell-by-cell breakdown
- `details_share_link` - Link to annotated output visualization
- `verification_method` - Which verifier was used

## Annotated Outputs

**Purpose**: Visual diff showing agent errors vs expected output

**Location**: Stored on GCS, path in `annotated_output_file`

**Format**: Excel file with:
- Red highlights on incorrect cells
- Cell comments showing expected vs actual values
- Summary sheet with statistics

**Generation**: Created by verifier functions in `data/src/core/verification/` when `color_output=True`

## Multiple Verification Runs

**Why**: Reduce variance in AI-based scoring

**How**: Spawn N verification runs in parallel via Modal

**Results**: Saved to `task_{task_id}/verifications/` directory
```
verifications/
├── summary.json           # Aggregate results
├── verification_0/
│   ├── task.json
│   └── result.json
├── verification_1/...
└── verification_2/...
```

**Summary includes**:
- All individual scores
- Average score
- Success/failure status for each run

## Progress Tracking

**Atomic counters** in [`benchmark_runs`](schemas.md#benchmark_runs) table (see [schemas.md](schemas.md#benchmark_runs) for full definition):
- `completed_stage1` - Executions finished
- `failed_stage1` - Executions failed
- `completed_verifications` - AI verifications finished
- `completed_programmatic` - Programmatic verifications finished

**Check completion**:
```python
is_complete = (
    completed_stage1 + failed_stage1 == total_tasks and
    completed_programmatic >= expected_programmatic_per_task * completed_stage1 and
    completed_verifications >= expected_verifications_per_task * completed_stage1
)
```

**Updates**: Via `service/db/database.py::increment_*()` methods (thread-safe)

## Custom Verifiers

To add a new verification type:

1. Create verifier in `data/src/core/verification/verifier_{name}.py`
2. Implement: `def verify(input_path, golden_path, agent_path, task_metadata, color_output) -> float`
3. Register in `service/type/verification_models.py::VERIFICATION_TYPE_TO_VERIFIER`
4. Add corresponding `VerificationType` enum value to `fundamental_ocean.models`
5. Tag tasks with appropriate tag for auto-selection

## Querying Scores

**Get all scores for a run**:
```python
db = BenchmarkDatabase()
scores = await db.get_programmatic_scores(run_id="benchmark_20250115_103000")
```

**Get scores for specific task**:
```python
scores = await db.get_programmatic_scores(task_id="spreadsheet_basic_001")
```

**From Ocean** (includes full context):
```python
with Ocean() as ocean:
    execution = ocean.executions.get(execution_id=exec_id)
    verifications = execution.verifications  # List[VerificationResult]
    for v in verifications:
        print(f"Score: {v.score}, Type: {v.type}, Reason: {v.reason}")
```

## Related Files

- `service/verifier.py` - Verification orchestration (`run_verification_impl()`)
- `service/utils.py` - Score persistence helpers (`save_programmatic_verification()`, `write_programmatic_verification_to_ocean()`)
- `service/type/verification_models.py` - `VerificationResponse` model and verifier registry
- `service/type/event.py` - `ScoreDataPoint` model
- `data/src/core/verification/` - Verifier implementations
