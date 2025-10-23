# Validation Module

Automated data validation and cleanup system for maintaining database integrity in fundamental-ocean.

## Overview

The Validation module provides scheduled validators that ensure data quality and consistency across the database. It identifies and optionally removes invalid or orphaned records while maintaining referential integrity.

**Key Features**:
- ⏰ **Automated Validation** - Scheduled cron jobs run hourly/daily
- 📊 **Excel Trace Validation** - Ensures Excel executions have proper LangGraph traces
- 🔍 **LangGraph Validation** - Validates trace structure and content
- 🧹 **Orphan Cleanup** - Removes unreferenced database records safely
- 🔒 **Safe Deletion** - Maintains referential integrity during cleanup

## Why Validation is Needed

The database tracks AI agent execution traces across multiple related tables:
- **traces** - Main execution records (source of truth)
- **agent_traces** - Agent-specific trace data with LangGraph information
- **verification_results** - Task verification scores

Data integrity issues can arise over time:
1. **Missing relationships**: Excel executions without agent traces
2. **Invalid data**: LangGraph traces with malformed structure
3. **Orphaned records**: Records not referenced by the traces table

The Validation module **detects**, **reports**, and optionally **cleans up** these issues automatically.

## Quick Start

### Running Validators Locally

```bash
# Run validators (read-only)
uv run python fundamental_ocean/validation/excel_trace_validators.py
uv run python fundamental_ocean/validation/langgraph_validators.py
uv run python fundamental_ocean/validation/remove_orphans_validator.py

# Run with deletion
uv run python fundamental_ocean/validation/excel_trace_validators.py --delete
uv run python fundamental_ocean/validation/langgraph_validators.py --delete-invalid
uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete
```

### Running via Modal

```bash
# Test locally via Modal
modal run fundamental_ocean/validation/modal_app.py --validator excel

# Deploy to Modal (enables scheduled cron jobs)
modal deploy fundamental_ocean/validation/modal_app.py

# View logs
modal app logs fundamental-ocean-validation-cron
```

## Validators

### 1. Excel Trace Validator

**Purpose**: Validates Excel executions have corresponding longcut agent traces with LangGraph data.

**Criteria**:
- Every `code_execution_environment == 'excel'` trace must have `agent_trace_id`
- Agent trace must have `agent_name == 'longcut'`
- Agent trace must have `langgraph_trace != null`

**Schedule**: Hourly at :15 (1:15, 2:15, 3:15...)

**File**: [excel_trace_validators.py](../../validation/excel_trace_validators.py)

**Example Output**:
```
🔍 Found 1250 Excel execution traces
================================================================================
📊 Total Excel traces: 1250
✅ Valid traces: 1240
❌ Invalid traces: 10
  🚨 Traces without agent_trace: 5
  🚨 Traces without LangGraph data: 5
================================================================================
```

**Key Functions**:
- `validate_excel_executions()` - Main validation
- `run_excel_validation_cron()` - Cron job entry point

See [Architecture](./architecture.md#excel-trace-validator) for validation logic details.

### 2. LangGraph Validator

**Purpose**: Validates LangGraph trace structure and content.

**Criteria**:
- **Structure**: Dict with non-empty 'runs' array
- **Fields**: Each run has 'node_name', 'inputs', 'outputs'
- **Sequence**: First two nodes are 'agent' → 'tool_selector'
- **Nodes**: Only valid nodes: `agent`, `tool_selector`, `chat`, `tools`, `should_continue`

**Schedule**: Hourly at :30 (1:30, 2:30, 3:30...)

**File**: [langgraph_validators.py](../../validation/langgraph_validators.py)

**Example Output**:
```
🔍 Found 850 longcut traces
🔍 Validating trace: longcut-trace-123
  ✅ Structure valid: 12 runs
  ✅ All 12 runs have required fields
  ✅ Valid node sequence: ['agent', 'tool_selector']
  ✅ All node types valid
================================================================================
📊 Total traces: 850 | ✅ Valid: 843 | ❌ Invalid: 7
================================================================================
```

**Key Functions**:
- `validate_all_longcut_traces()` - Main validation
- `validate_single_trace()` - Single trace validation
- `run_langgraph_validation_cron()` - Cron job entry point

See [Architecture](./architecture.md#langgraph-validator) for validation checks details.

### 3. Orphan Cleanup Validator

**Purpose**: Removes orphaned records not referenced by the `traces` table.

**Cleanup Targets**:
- **Orphaned agent_traces**: Not referenced by any trace
- **Orphaned verification_results**: Reference non-existent traces

**Schedule**: Daily at 2:00 AM

**File**: [remove_orphans_validator.py](../../validation/remove_orphans_validator.py)

**Safety**: Only deletes in production (`MODAL_ENVIRONMENT == "production"`)

**Example Output**:
```
================================================================================
🔍 DATABASE ORPHANED RECORDS CLEANUP
================================================================================
📊 ORPHANED AGENT TRACES
Found 15 orphaned agent_traces
  - longcut: 12
  - shortcut: 3

📊 ORPHANED VERIFICATION RESULTS
Found 8 orphaned verification_results

📊 SUMMARY
Total records deleted: 23
✅ All orphaned records cleaned up
================================================================================
```

**Important**: When deleting orphaned agent_traces, verification_results that reference them (via `verifier_trace_id`) are deleted first to maintain referential integrity.

**Key Functions**:
- `find_orphaned_agent_traces()` - Find unreferenced agent traces
- `find_orphaned_verification_results()` - Find unreferenced verification results
- `run_orphan_cleanup_cron()` - Cron job entry point

See [Architecture](./architecture.md#orphan-cleanup-validator) for deletion order details.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                   Validation Architecture                    │
└─────────────────────────────────────────────────────────────┘

Modal Cron Scheduler
  │
  ├─→ Excel Validator (hourly :15)
  │     - Validate Excel → Agent trace links
  │     - Check LangGraph data exists
  │
  ├─→ LangGraph Validator (hourly :30)
  │     - Validate trace structure
  │     - Check node sequence & types
  │
  └─→ Orphan Cleanup (daily 2 AM)
        - Find orphaned agent_traces
        - Find orphaned verification_results
        - Delete (production only)

Each validator:
  1. Queries database
  2. Runs validation checks
  3. Generates report
  4. Optionally deletes invalid records
```

**Database Relationships** (source of truth: `traces` table):
```
traces
  ├─→ references agent_traces (via agent_trace_id)
  └─→ referenced by verification_results (via trace_id)
```

See [Architecture Documentation](./architecture.md) for detailed component architecture, validation logic, and deletion system.

## Modal Configuration

All validators run with:
- **Timeout**: 30 minutes (1800 seconds)
- **Retries**: Max 2, exponential backoff (60s, 180s)
- **Secrets**: PostgreSQL credentials via `POSTGRES_SECRET`

**Schedule Summary**:

| Time | Validator | Deletes? |
|------|-----------|----------|
| :15 every hour | Excel Trace | Yes |
| :30 every hour | LangGraph | Yes |
| 2:00 AM daily | Orphan Cleanup | Production only |

**File**: [modal_app.py](../../validation/modal_app.py)

## Utility Functions

### Safe Deletion

**File**: [utils/trace_deletion.py](../../validation/utils/trace_deletion.py)

Provides functions for safely deleting traces while maintaining referential integrity:

```python
# Delete by UUID (from traces table)
delete_trace_by_uuid(conn, trace_uuid, verbose=True)

# Delete by external ID (from agent_traces table)
delete_trace_by_external_id(conn, trace_id, agent_name="longcut")

# Batch delete multiple traces
deleted_count, failed = batch_delete_traces(conn, trace_uuids, batch_size=100)

# Find and delete orphaned records
orphaned = find_orphaned_agent_traces(conn)
deleted = delete_orphaned_agent_traces(conn, dry_run=False)
```

**Deletion Order** (maintains referential integrity):
1. `verification_results` (children)
2. `traces` (execution records)
3. `agent_traces` (parent, only if no other traces reference it)

See [Architecture](./architecture.md#deletion-system) for detailed deletion logic.

## Use Cases

### 1. Continuous Monitoring

Deploy validators to Modal for automated monitoring:
```bash
modal deploy fundamental_ocean/validation/modal_app.py
# Validators now run on schedule automatically
```

### 2. Pre-Processing Validation

Check data quality before creating training manifests:
```bash
uv run python fundamental_ocean/validation/excel_trace_validators.py
uv run python fundamental_ocean/validation/langgraph_validators.py
```

### 3. Debug Specific Traces

Validate individual traces:
```bash
uv run python fundamental_ocean/validation/excel_trace_validators.py --trace-id <uuid>
uv run python fundamental_ocean/validation/excel_trace_validators.py --output results.json
```

### 4. Database Cleanup

Clean up orphaned records:
```bash
# Dry run (see what would be deleted)
uv run python fundamental_ocean/validation/remove_orphans_validator.py

# Delete orphaned records
uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete
```

## CLI Reference

### Excel Trace Validator
```bash
uv run python fundamental_ocean/validation/excel_trace_validators.py [--delete] [--trace-id ID] [--output FILE]
```

### LangGraph Validator
```bash
uv run python fundamental_ocean/validation/langgraph_validators.py [--delete-invalid]
```

### Orphan Cleanup
```bash
uv run python fundamental_ocean/validation/remove_orphans_validator.py [--delete] [--agent-traces-only] [--verification-only]
```

### Modal Commands
```bash
# Test locally
modal run fundamental_ocean/validation/modal_app.py --validator {excel|langgraph|orphans}

# Deploy (enables cron jobs)
modal deploy fundamental_ocean/validation/modal_app.py

# View logs
modal app logs fundamental-ocean-validation-cron

# Stop validators
modal app stop fundamental-ocean-validation-cron
```

## Environment Variables

- **`DATABASE_URL`**: PostgreSQL connection string (required)
- **`MODAL_ENVIRONMENT`**: Set to "production" to enable deletion in orphan cleanup

## Troubleshooting

### High Error Rates

If validators report >10% error rate:
```
⚠️  WARNING: High Excel error rate: 15.3%
```

**Actions**:
1. Check recent data ingestion pipeline changes
2. Verify agent execution creates proper traces
3. Review LangGraph trace creation logic

### Connection Timeouts

```bash
# Verify database connection
psql $DATABASE_URL -c "SELECT 1"

# Check Modal secrets
modal secret list

# View logs
modal app logs fundamental-ocean-validation-cron
```

### Deletion Not Working

**For orphan cleanup**: Check `MODAL_ENVIRONMENT` is set to "production"

**For validators**: Verify `--delete` or `--delete-invalid` flag is passed

### Modal Deployment Issues

```bash
# Re-authenticate
modal token set --token-id <id> --token-secret <secret>

# Force redeploy
modal deploy fundamental_ocean/validation/modal_app.py --force
```

## Best Practices

1. **Use Dry-Run First**: Always run without deletion flags to preview changes
2. **Monitor Error Rates**: Set up alerts for >10% error rates
3. **Backup Before Large Cleanups**: Create database backup before deleting many records
4. **Review Logs Regularly**: Check Modal logs for validation failures
5. **Schedule Appropriately**: Stagger validators to prevent database contention

## Module Structure

```
validation/
├── README.md                      # This file
├── __init__.py                    # Module exports
├── excel_trace_validators.py     # Excel execution validation
├── langgraph_validators.py       # LangGraph trace validation
├── remove_orphans_validator.py   # Orphan cleanup
├── modal_app.py                   # Modal cron orchestration
└── utils/
    └── trace_deletion.py          # Safe deletion utilities
```

## Documentation

- **[Architecture](./architecture.md)** - Detailed component architecture, validation logic, and deletion system

## Performance Notes

- **Query Optimization**: Uses indexed lookups and LEFT JOINs for efficiency
- **Batch Processing**: Deletion in batches of 100 to reduce transaction overhead
- **Staggered Schedules**: Validators run at different times to avoid database contention
- **Off-Peak Cleanup**: Orphan cleanup runs at 2 AM to minimize production impact

See [Architecture](./architecture.md#performance-considerations) for optimization details.

## Next Steps

- 📖 Read [Architecture Documentation](./architecture.md) for detailed design
- 💻 Explore validator scripts in [validation/](../../validation/)
- 🔍 Check [utils/trace_deletion.py](../../validation/utils/trace_deletion.py) for deletion utilities
