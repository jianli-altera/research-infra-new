# Task Definitions

How benchmark tasks are defined, stored, and accessed.

## Task Model

**Source**: `service/type/event.py::TaskDefinition`

**Key fields**: `request_id`, `original_task_id`, `task_id`, `task_description`, `trial_number`, `spreadsheet_template_file`, `reference_data_files`, `golden_file`, `golden_query`, `golden_diff`, `model`, `tags`, `num_verification_runs`, `programmatic_only`, `verification_script_path`, `agent_commit_id`, `agent_mode`, `trigger_analysis`

## Storage Locations

### PostgreSQL (`benchmark_test_cases` table)
**Purpose**: Operational storage, fast queries

**Key fields**: `task_id`, `uuid`, `user_query`, `golden_query`, `golden_diff`, `tags`, `verifiers_dict`, `verification_script_path`, `initial_file`, `reference_file`, `golden_query_hash`, `extracted_ranges`, `metadata`

**Access**: `service/db/database.py::get_test_case()`, `get_test_cases_paginated()`

See [schemas.md](schemas.md) for complete schema.

### Ocean Database (`Task` model)
**Purpose**: Universal access, analytics

```python
with Ocean() as ocean:
    task = ocean.tasks.get(task_id="task_001")
```

### GCS (`/data/task/{request_id}/task_{task_id}.json`)
**Purpose**: Runtime context with execution metadata (includes modal_url)

## Task Lifecycle

1. **Creation**: Defined in PostgreSQL
2. **Submission**: Convert to `TaskDefinition`, write to Ocean
3. **Execution**: Write to GCS with modal_url
4. **Post-execution**: Referenced by results

## Task ID Conventions

**Base task ID**: Fixed identifier (e.g., `task_001`)
- Stored in PostgreSQL `test_cases.task_id`
- Used for grouping and lookup

**Run-specific task ID**: Base + trial suffix (e.g., `task_001_run_0`)
- Format: `{base_task_id}_run_{trial_number}`
- Unique per trial attempt

## Request ID Format

Format: `{prefix}_{timestamp}_{hash}`

Examples: `benchmark_20250115_103000_abc12345`, `external_20250115_103000_xyz67890`

## Tags and Classification

**Purpose**: Determine verification type, filtering, analytics

**Common tags**: `accuracy`, `spreadsheet_benchmark`, `root_cause`, `placement`, `hardcodes`

**Verification mapping**: See `service/type/verification_models.py::determine_verification_type()`

## File Paths

**Input/Golden files**: `/data/tasks/{task_id}/`

```
/data/tasks/task_001/
├── input.xlsx      # Template
├── golden.xlsx     # Expected output
└── reference.csv   # Additional data
```

**Paths in task definition**: Absolute paths starting with `/data/`

## Golden Files and Queries

**Golden file**: Expected output Excel file (if missing, verification skipped)

**Golden query**: Specific cell range (e.g., `Sheet1!A1:D10`). If omitted, entire workbook verified.

**Golden diff**: AI description of expected differences (improves AI scoring)

## Task Management

```python
# Create
await db.create_test_case({
    "task_id": "task_001",
    "user_query": "Calculate average sales",
    "tags": ["accuracy"],
    "initial_file": "/data/tasks/task_001/input.xlsx",
    "reference_file": "/data/tasks/task_001/golden.xlsx",
    "golden_query": "Sheet1!E2:E10"
})

# Update
await db.update_test_case("task_001", {"tags": ["accuracy", "production"]})

# Query
tasks = await db.get_test_cases_paginated(page=1, page_size=50, tags=["accuracy"])
task = await db.get_test_case("task_001")

# Manage tags
await db.set_test_tags("task_001", ["accuracy", "v2"])
all_tags = await db.get_all_tags()
```

## Verification Script Path

**Purpose**: Use custom verification logic

**Format**: Python module path (e.g., `verifier_definitions.custom_verifier`)

**Requirements**: Module must have `verify(input_wb, golden_wb, agent_wb)` function returning `(score: float, details: dict)`

## Agent Commit ID

**Purpose**: Test specific agent versions

**Behavior**: If provided, checkout this git commit before execution (for A/B testing, regression tracking)

## Related Files

- `service/type/event.py` - `TaskDefinition` model
- `service/db/database.py` - PostgreSQL operations
- `service/routes/test_handler_routes.py` - Task management API
