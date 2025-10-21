# Verification System Overview

## Purpose

Automatically scores spreadsheet AI agent outputs by comparing them against golden reference files. Returns scores (0-10) and generates color-coded visual feedback.

## Core Concept

The system compares three files:
- **Input** (`initial.xlsx`): Starting state
- **Golden** (`golden.xlsx`): Expected correct output
- **Agent Output** (`output.xlsx`): Actual agent output

It identifies "diff cells" (cells that differ between input and golden), then checks if the agent's output matches the golden file for those cells.

## Architecture

```
API Entry (learning_routes.py)
    ↓
Orchestration (verifier.py::run_verification_impl)
    ↓
Type Determination (verification_core.py)
    ↓
Verifier Selection (verifier_models.py)
    ↓
Verification Execution (verifier_definitions/*.py)
    ↓
Database Persistence + Visual Coloring
    ↓
Optional AI Summary
```

## Entry Point

```
POST /learning/verify
{
  "output_path": "/path/to/output.xlsx",
  "task_id": "task_123",
  "verification_type": "accuracy",  # optional, inferred from task tags if not provided
  "summarize": true                  # optional, generates AI summary
}
```

**Returns:**
```
{
  "score": 8.5,                     # 0-10 scale
  "verification_type": "accuracy",
  "success": true,
  "annotated_output_path": "/path/to/output_colored_accuracy.xlsx",
  "details": "AI summary...",       # if summarize=true
  "error": null
}
```

## Verification Flow

### 1. File Resolution
- Normalize paths (GCS or local)
- Ensure OOXML format (.xlsx)
- Copy files to work directory

### 2. Type Determination
If not explicitly provided, infers from task tags:
- `spreadsheetbench` → SPREADSHEET_BENCHMARK
- `root-cause` → ROOT_CAUSE
- `placement` → PLACEMENT
- `hardcoding` → HARDCODING
- Default → ACCURACY

### 3. Workbook Loading
- **Modern verifiers** (accuracy, spreadsheetbench): pandas + calamine (fast)
- **Legacy verifiers** (fallback, root_cause): WorkbookProxy with dual loading (formulas + values)

### 4. Verification Logic
1. Identify diff cells: `diff_mask = (input != golden)`
2. Compare agent vs golden for diff cells
3. Calculate score based on matches
4. Generate mistake mask for coloring

### 5. Visual Annotation
Creates colored output file:
- **Green borders**: Diff cells (cells that should change)
- **Red/yellow fill**: Mistakes (cells agent got wrong)
- Saved as: `output_colored_{verification_type}.xlsx`

### 6. Result Persistence
Saves to PostgreSQL:
- Score, verification type, file paths
- Links to benchmark run record

### 7. AI Summary (Optional)
Calls Kraken Agent for semantic analysis of results.

## Key Components

### Core Files
- `service/verifier.py`: Main orchestrator (`run_verification_impl`)
- `programmatic_verification/verification_core.py`: Type determination, data models
- `programmatic_verification/verifier_models.py`: Verifier registry (maps types to functions)
- `programmatic_verification/verifier_definitions/`: Individual verifier implementations
- `programmatic_verification/verifier_utils/`: Shared utilities

### Utilities
- `dataframe_utils.py`: Fast loading, alignment, numeric comparison with tolerance
- `openpyxl_utils.py`: Color application to output files
- `workbook_proxy.py`: Dual-version wrapper (formulas + values)
- `compare_cell_utils.py`: Cell comparison helpers

## Scoring

- **Internal**: Verifiers return 0.0-1.0
- **External**: API returns 0-10 (multiplied by 10.0)
- **Special values**:
  - `-1.0`: Error occurred
  - `None`: No differences detected (cannot verify)

## Numeric Tolerance

When comparing numeric values:
- **Relative tolerance**: 1% for normal values
- **Absolute tolerance**: 0.001 for near-zero values

## Integration Points

- **PostgreSQL**: Stores verification results via `BenchmarkDatabase`
- **Modal**: Async execution and queue management
- **Kraken Agent**: AI-driven summaries (requires `ANTHROPIC_API_KEY`)
- **GCS**: File storage via Modal volumes
- **Ocean SDK**: Execution tracking and metadata

## File Organization

```
/data/
├── task/{request_id}/{task_id}/
│   └── outputs/
│       ├── output.xlsx
│       └── output_colored_{type}.xlsx
└── benchmarks/{task_name}/
    ├── initial.xlsx
    └── golden.xlsx
```

## Error Handling

### Common Issues
- **File not found**: Returns score=-1.0 with error message
- **Corrupt Excel file**: Returns score=-1.0 with error message
- **No diff detected**: Returns score=None (input == golden)
- **Type mismatch**: Attempts conversion, falls back to string comparison

### Recovery
All errors are caught and returned in response. Database persistence failures don't fail verification.

## Performance

Typical verification (100 diff cells):
- Pandas-based: ~1.7s
- With AI summary: ~5-7s
- Openpyxl-based: ~3-4s

Optimization:
- Use pandas + calamine for large files
- Vectorized NumPy operations
- Async AI summary generation
- Lazy sheet loading

## Testing

Integration tests in `tests/test_verification.py` cover:
- Full workflow end-to-end
- Individual verifier logic
- Error handling
- Database persistence

## Environment Variables

```bash
SHORTCUT_RUNNER_APP_NAME=benchmark-service
VERIFICATION_APP_NAME=verification-api
MODAL_ENV=longdev
ANTHROPIC_API_KEY=<key>          # For AI summaries
GCP_CREDENTIALS_JSON=<creds>     # For GCS
DATABASE_URL=postgresql://...
```

## Adding New Verifiers

1. Create `verifier_definitions/verifier_<name>.py` with `verify()` function
2. Add to `VerificationType` enum in `verifier_models.py`
3. Register in `VERIFICATION_TYPE_TO_VERIFIER` dict
4. Add tests

See [verifiers.md](verifiers.md) for details on existing verifier types.
