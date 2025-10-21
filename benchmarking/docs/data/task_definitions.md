# Task Definitions

How benchmark tasks are defined, stored, and accessed.

## Task Model

**Source**: `type/event.py::TaskDefinition`

**Key fields**:
- `request_id` - Benchmark run ID (groups multiple tasks)
- `original_task_id` - Base task identifier
- `task_id` - Specific run ID (e.g., `task_001_run_0`)
- `task_description` - User query/prompt
- `trial_number` - Which trial of this task (0-indexed)
- `spreadsheet_template_file` - Input file path
- `reference_data_files` - Additional files (CSVs, etc.)
- `golden_file` - Expected output for verification
- `golden_query` - Cell range to verify (e.g., `Sheet1!A1:D10`)
- `golden_diff` - AI description of expected differences
- `model` - Claude model to use
- `tags` - Classification tags (determine verification type)
- `num_verification_runs` - How many verification trials
- `programmatic_only` - Skip AI verification if true
- `verification_script_path` - Custom verifier (optional)
- `agent_commit_id` - Git commit to checkout (optional)
- `agent_mode` - Agent mode for testing (optional)

## Storage Locations

### PostgreSQL ([`benchmark_test_cases`](schemas.md#benchmark_test_cases) table)
**Purpose**: Operational storage, fast queries

**Schema**: See [schemas.md](schemas.md#benchmark_test_cases) for the complete table definition with all fields and indices.

**Key fields**: task_id, user_query, golden_query, golden_diff, tags, verification_script_path, initial_file, reference_file, golden_query_hash, extracted_ranges, metadata

**Access**:
- `database.py::create_test_case()`
- `database.py::get_test_case(task_id)`
- `database.py::get_test_cases_paginated()` - With filtering by tags/search

### Ocean Database (`Task` model)
**Purpose**: Universal access, analytics

**Fields**: Similar to `TaskDefinition` but streamlined for storage

**Access**:
```python
with Ocean() as ocean:
    task = ocean.tasks.get(task_id="spreadsheet_basic_001")
```

### GCS (`/data/task/{request_id}/task_{task_id}.json`)
**Purpose**: Runtime context, includes execution metadata

**Additional fields**:
- `modal_url` - Link to Modal function logs
- Full `TaskDefinition` as submitted

## Task Lifecycle

1. **Creation**: Task defined in PostgreSQL `test_cases` table
   - Usually via API or CLI tools
   - Includes all metadata and file paths

2. **Submission**: Convert to `TaskDefinition` for execution
   - Fetch from PostgreSQL
   - Add runtime fields (request_id, trial_number, etc.)
   - Write to Ocean as `Task`

3. **Execution**: Write to GCS with modal_url
   - `/data/task/{request_id}/task_{task_id}.json`
   - Includes link to Modal logs

4. **Post-execution**: Referenced by results
   - `ShortcutRunnerResult` references task_id
   - Scores reference original_task_id

## Task ID Conventions

**Base task ID**: Fixed identifier (e.g., `spreadsheet_basic_001`)
- Stored in PostgreSQL `test_cases.task_id`
- Used for grouping and lookup

**Run-specific task ID**: Base + trial suffix (e.g., `spreadsheet_basic_001_run_0`)
- Format: `{base_task_id}_run_{trial_number}`
- Used for individual execution tracking
- Unique per trial attempt

**Rationale**: Allows multiple trials of same task while maintaining grouping

## Request ID Format

Format: `{prefix}_{timestamp}_{hash}`

Examples:
- `benchmark_20250115_103000_abc12345` - Regular benchmark
- `external_20250115_103000_xyz67890` - External submission
- `longcut_abc12345_20250115_103000` - AWS/longcut run

**Why hash prefix**: Enables GCS sharding for better performance

## Tags and Classification

**Purpose**: Determine verification type, filtering, analytics

**Common tags**:
- `accuracy` - Use accuracy verifier
- `spreadsheet_benchmark` - SpreadsheetBench protocol
- `root_cause` - Root cause tasks
- `placement` - Cell placement tasks
- `hardcodes` - Hardcoding detection
- Custom tags for organization

**Verification type mapping**: See `programmatic_verification/verification_core.py::determine_verification_type()`

## File Paths

**Input/Golden files**: Stored at `/data/tasks/{task_id}/`
```
/data/tasks/spreadsheet_basic_001/
├── input.xlsx      # Template file
├── golden.xlsx     # Expected output
└── reference.csv   # Additional data
```

**Paths in task definition**: Absolute paths starting with `/data/`

## Golden Files and Queries

**Golden file**: Expected output Excel file for verification
- Must be on GCS: `/data/tasks/{task_id}/golden.xlsx`
- If missing, verification is skipped

**Golden query**: Specific cell range to verify
- Format: `Sheet1!A1:D10` (Excel A1 notation)
- If omitted, entire workbook is verified
- Can specify multiple ranges (comma-separated)

**Golden diff**: AI description of expected differences
- Used by AI verifier to understand intentional variations
- Example: "Column headers may differ slightly"
- Optional but improves AI scoring accuracy

## Task Management

**Create task**:
```python
db = BenchmarkDatabase()
await db.create_test_case({
    "task_id": "spreadsheet_basic_001",
    "user_query": "Calculate average sales by region",
    "tags": ["accuracy"],
    "input_file": "/data/tasks/spreadsheet_basic_001/input.xlsx",
    "golden_file": "/data/tasks/spreadsheet_basic_001/golden.xlsx",
    "golden_query": "Sheet1!E2:E10",
    "metadata": {}
})
```

**Update task**:
```python
await db.update_test_case("spreadsheet_basic_001", {
    "tags": ["accuracy", "production"],
    "golden_diff": "Formatting may vary slightly"
})
```

**Query tasks**:
```python
# Paginated with filtering
tasks = await db.get_test_cases_paginated(
    page=1,
    page_size=50,
    tags=["accuracy"],  # OR mode - any tag matches
    search="sales"      # Search in task_id, user_query, tags
)

# By ID
task = await db.get_test_case("spreadsheet_basic_001")
```

**Manage tags**:
```python
# Set tags (replaces all)
await db.set_test_tags("spreadsheet_basic_001", ["accuracy", "v2"])

# Get all unique tags
all_tags = await db.get_all_tags()
```

## Verification Script Path

**Purpose**: Use custom verification logic instead of standard verifiers

**Format**: Python module path (e.g., `verifier_definitions.custom_verifier`)

**Requirements**:
- Module must have `verify(input_wb, golden_wb, agent_wb)` function
- Returns `(score: float, details: dict)`
- Follow input→golden→agent argument order

## Agent Commit ID

**Purpose**: Test specific agent versions

**Behavior**: If provided, checkout this git commit before execution
- Used for A/B testing
- Compare performance across agent versions
- Track regressions

**Format**: Git commit SHA (full or short)

## Related Files

- `type/event.py` - `TaskDefinition` model
- `service/database.py` - PostgreSQL operations
- `service/routes/test_handler_routes.py` - Task management API
- `cli/tag_manager.py` - CLI for tag operations
