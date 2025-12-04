# Verification System Overview

## Purpose

Automatically scores spreadsheet AI agent outputs by comparing against golden reference files. Returns scores (0-10) and generates color-coded visual feedback.

## Core Concept

Compare three files:
- **Input** (`initial.xlsx`): Starting state
- **Golden** (`golden.xlsx`): Expected correct output
- **Agent Output** (`output.xlsx`): Actual agent output

Identify "diff cells" (input ≠ golden), then check if agent matches golden for those cells.

## Architecture

```
API Entry (service/routes/learning_routes.py)
    ↓
Orchestration (service/verifier.py::run_verification_impl)
    ↓
Type Determination + Verifier Selection (service/type/verification_models.py)
    ↓
Verification Execution (data/src/core/verification/verifier_*.py)
    ↓
Database Persistence + Visual Coloring
    ↓
Optional AI Summary
```

## Entry Point

```
POST /learning/verify
{
  "output_file": "/path/to/output.xlsx",
  "task_id": "task_123",
  "verification_type": "accuracy",  # optional, inferred from tags
  "summarize": false,               # optional, AI summary
  "benchmark_id": null              # optional, tracking
}
```

**Returns:**
```json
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

1. **File Resolution**: Normalize paths, ensure OOXML format, copy to work directory
2. **Type Determination**: Infer from task tags (spreadsheetbench, root-cause, placement, hardcoding, or default accuracy)
3. **Workbook Loading**: Modern verifiers (pandas + calamine, fast) or legacy (WorkbookProxy, slow)
4. **Verification Logic**:
   - Identify diff cells: `diff_mask = (input != golden)`
   - Compare agent vs golden for diff cells
   - Calculate score based on matches
   - Generate mistake mask for coloring
5. **Visual Annotation**: Create colored output (green borders=diff cells, red/yellow fill=mistakes)
6. **Result Persistence**: Save to PostgreSQL
7. **AI Summary** (optional): Call Kraken Agent for semantic analysis

## Key Components

### Core Files
- `service/verifier.py`: Main orchestrator (`run_verification_impl`)
- `service/type/verification_models.py`: Type determination, verifier registry
- `data/src/core/verification/verifier_accuracy.py`: Accuracy verifier (default)
- `data/src/core/verification/verifier_hardcodes.py`: Hardcoding verifier
- `data/src/core/verification/verifier_placement.py`: Placement verifier
- `data/src/core/verification/verifier_overwriting.py`: Overwriting verifier
- `data/src/spreadsheetbench/verifier_spreadsheetbench.py`: SpreadsheetBench verifier

### Utilities
- `data/src/core/verification/verifier_utils/`: dataframe_utils.py (fast loading, alignment, comparison), openpyxl_utils.py (color application)
- `data/src/core/verification/workbook_proxy.py`: Dual-version wrapper (formulas + values)

## Scoring

- **Internal**: Verifiers return 0.0-1.0
- **External**: API returns 0-10 (multiplied by 10.0)
- **Special values**: -1.0 (error), None (no differences)

## Numeric Tolerance

- **Relative**: 1% for normal values
- **Absolute**: 0.001 for near-zero values

## Integration Points

- **PostgreSQL**: Stores verification results via `BenchmarkDatabase`
- **Modal**: Async execution and queue management
- **Kraken Agent**: AI summaries (requires `ANTHROPIC_API_KEY`)
- **GCS**: File storage via Modal volumes
- **Ocean SDK**: Execution tracking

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

**Common Issues**:
- File not found: Returns score=-1.0 with error
- Corrupt Excel: Returns score=-1.0 with error
- No diff detected: Returns score=None (input == golden)
- Type mismatch: Attempts conversion, falls back to string

**Recovery**: All errors caught and returned. Database failures don't fail verification.

## Performance

Typical verification (100 diff cells):
- Pandas-based: ~1.7s
- With AI summary: ~5-7s
- Openpyxl-based: ~3-4s

**Optimization**: Use pandas + calamine for large files, vectorized NumPy ops, async AI summary, lazy sheet loading

## Testing

Integration tests in `tests/test_verification.py` cover full workflow, individual verifiers, error handling, database persistence.

## Environment Variables

```bash
SHORTCUT_RUNNER_APP_NAME=<override>   # Defaults to benchmark-service-{env}
VERIFICATION_APP_NAME=<override>      # Defaults to verification-api-{env}
MODAL_ENV=longdev                     # Modal environment
ANTHROPIC_API_KEY=<key>               # For AI summaries
DATABASE_URL=postgresql://...         # PostgreSQL connection
```

## Adding New Verifiers

1. Create `data/src/core/verification/verifier_<name>.py` with `verify()` function
2. Add to `VerificationType` enum in `fundamental-ocean/fundamental_ocean/models.py`
3. Register in `VERIFICATION_TYPE_TO_VERIFIER` dict in `service/type/verification_models.py`
4. Add tag mapping in `determine_verification_type()` if needed
5. Add tests

See [verifiers.md](verifiers.md) for existing verifier types.
