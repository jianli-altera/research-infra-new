# Validation System

Data validators and cleanup utilities for the fundamental-ocean database.

## Validators

| Validator | Description | Schedule | Function |
|-----------|-------------|----------|----------|
| **Excel Trace** | Validates Excel executions have corresponding longcut traces with LangGraph data | Hourly at :15 | `run_excel_validation_cron()` |
| **LangGraph** | Validates LangGraph trace structure and content for longcut agent | Hourly at :30 | `run_langgraph_validation_cron()` |
| **Orphan Cleanup** | Removes orphaned database records (see note below) | Daily at 2 AM | `run_orphan_cleanup_cron()` |
| **Combined** | Runs all validators together | Hourly at :45 | `run_all_validators()` |

### Orphan Cleanup Details

The orphan cleanup removes records not referenced by the `traces` table (source of truth):
- **Orphaned agent_traces**: Not referenced by any trace
- **Orphaned verification_results**: Reference non-existent traces OR reference orphaned agent_traces

⚠️ **Important**: When deleting orphaned agent_traces, any verification_results that reference them (via `verifier_trace_id`) are deleted first to maintain referential integrity.

## Usage

### Local Testing
```bash
# Run specific validator
uv run python fundamental_ocean/validation/excel_trace_validators.py
uv run python fundamental_ocean/validation/langgraph_validators.py --delete-invalid
uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete

# Run via Modal
modal run fundamental_ocean/validation/modal_app.py --validator excel
```

### Deploy to Modal
```bash
modal deploy fundamental_ocean/validation/modal_app.py
modal app logs fundamental-ocean-validation-cron
```

## Adding a New Validator

1. Create a Python file with validation logic and a `run_*_validation_cron()` function
2. Add Modal function to `modal_app.py` with schedule and configuration
3. (Optional) Add to `validate_data.py` for combined runs

## Environment Variables

- `DATABASE_URL`: PostgreSQL connection string
- `MODAL_ENVIRONMENT`: Set to "production" to enable deletion in orphan cleanup