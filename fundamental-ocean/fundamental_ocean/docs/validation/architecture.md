# Validation Module Architecture

Detailed technical architecture of the automated data validation and cleanup system.

## Table of Contents

- [Component Architecture](#component-architecture)
- [Validation Logic](#validation-logic)
- [Database Schema](#database-schema)
- [Deletion System](#deletion-system)
- [Modal Execution](#modal-execution)
- [Performance Considerations](#performance-considerations)

## Component Architecture

### Excel Trace Validator

**File**: [excel_trace_validators.py](../../validation/excel_trace_validators.py)

Ensures Excel executions have proper agent traces with LangGraph data.

**Validation Query**:
```sql
-- Find all Excel executions
SELECT t.id, t.agent_trace_id, t.trace_type, t.source
FROM traces t
WHERE t.code_execution_environment = 'excel'
ORDER BY t.created_at DESC
```

**Agent Trace Check**:
```sql
-- For each Excel trace, verify agent trace
SELECT agent_name, trace_id, langgraph_trace IS NOT NULL as has_langgraph
FROM agent_traces
WHERE id = %s  -- agent_trace_id from traces
```

**Validation Categories**:

1. **No Agent Trace**: Excel trace has NULL `agent_trace_id` or record doesn't exist
2. **Wrong Agent Name**: Agent trace exists but `agent_name != 'longcut'`
3. **No LangGraph Data**: Agent trace exists but `langgraph_trace` is NULL

**Key Functions**:
- `validate_excel_executions()` ([line 33-174](../../validation/excel_trace_validators.py#L33-L174)) - Main validation
- `validate_single_excel_trace()` ([line 218-289](../../validation/excel_trace_validators.py#L218-L289)) - Single trace validation
- `run_excel_validation_cron()` ([line 292-330](../../validation/excel_trace_validators.py#L292-L330)) - Cron entry point

### LangGraph Validator

**File**: [langgraph_validators.py](../../validation/langgraph_validators.py)

Validates LangGraph trace structure and content.

**Validation Query**:
```sql
-- Get all longcut traces with LangGraph data
SELECT trace_id, langgraph_trace IS NOT NULL as has_langgraph_data
FROM agent_traces
WHERE agent_name = 'longcut'
ORDER BY created_at DESC
```

**Four Validation Checks**:

1. **Structure** ([line 51-80](../../validation/langgraph_validators.py#L51-L80)) - Is dict with non-empty 'runs' array?
2. **Fields** ([line 83-112](../../validation/langgraph_validators.py#L83-L112)) - Each run has 'node_name', 'inputs', 'outputs'?
3. **Sequence** ([line 115-140](../../validation/langgraph_validators.py#L115-L140)) - First two nodes are 'agent' → 'tool_selector'?
4. **Node Types** ([line 143-173](../../validation/langgraph_validators.py#L143-L173)) - Only valid nodes: agent, tool_selector, chat, tools, should_continue?

**Validation Pipeline**:
```python
def validate_single_trace(conn, trace_id: str) -> List[ValidationResult]:
    validations = []

    # 1. Structure (if fails, stop here)
    validations.append(validate_langgraph_trace_structure(...))
    if not validations[-1].is_valid:
        return validations

    # 2. Fields
    validations.append(validate_run_fields(...))

    # 3. Sequence
    validations.append(validate_node_sequence(...))

    # 4. Node types
    validations.append(validate_node_types(...))

    return validations
```

**Key Functions**:
- `validate_all_longcut_traces()` ([line 225-316](../../validation/langgraph_validators.py#L225-L316)) - Main validation
- `validate_single_trace()` ([line 176-222](../../validation/langgraph_validators.py#L176-L222)) - Single trace validation
- `run_langgraph_validation_cron()` ([line 349-387](../../validation/langgraph_validators.py#L349-L387)) - Cron entry point

### Orphan Cleanup Validator

**File**: [remove_orphans_validator.py](../../validation/remove_orphans_validator.py)

Removes orphaned records not referenced by the `traces` table (source of truth).

**Orphan Detection Queries**:

```sql
-- Find orphaned agent_traces
SELECT at.id, at.agent_name, at.trace_id, at.created_at
FROM agent_traces at
LEFT JOIN traces t ON t.agent_trace_id = at.id
WHERE t.id IS NULL
ORDER BY at.created_at DESC

-- Find orphaned verification_results
SELECT vr.verification_id, vr.trace_id, vr.task_id
FROM verification_results vr
LEFT JOIN traces t ON t.id = vr.trace_id
WHERE t.id IS NULL
ORDER BY vr.created_at DESC
```

**Safety Features**:

1. **Environment Check**: Only deletes in production
   ```python
   delete_orphans = os.environ.get("MODAL_ENVIRONMENT") == "production"
   ```

2. **Referential Integrity**: Deletes children before parents
   ```python
   # First: Delete verification_results referencing orphaned agent_traces
   DELETE FROM verification_results WHERE verifier_trace_id = ANY(orphan_ids)

   # Then: Delete orphaned agent_traces
   DELETE FROM agent_traces WHERE id IN (orphan_ids)
   ```

3. **Dry-Run by Default**:
   ```python
   def delete_orphaned_agent_traces(conn, dry_run: bool = True):
       if dry_run:
           return len(orphaned)  # Just count, don't delete
   ```

**Key Functions**:
- `find_orphaned_agent_traces()` ([line 237-264](../../validation/utils/trace_deletion.py#L237-L264))
- `find_orphaned_verification_results()` ([line 267-297](../../validation/utils/trace_deletion.py#L267-L297))
- `delete_orphaned_agent_traces()` ([line 300-385](../../validation/utils/trace_deletion.py#L300-L385))
- `run_orphan_cleanup_cron()` ([line 183-247](../../validation/remove_orphans_validator.py#L183-L247))

### Modal App Orchestrator

**File**: [modal_app.py](../../validation/modal_app.py)

Orchestrates all validators as scheduled Modal functions.

```python
app = modal.App("fundamental-ocean-validation-cron", image=base_image)

@app.function(
    schedule=modal.Cron("15 * * * *"),  # Every hour at :15
    secrets=[POSTGRES_SECRET],
    timeout=1800,  # 30 minutes
    retries=modal.Retries(max_retries=2, backoff_coefficient=2.0, initial_delay=60),
)
def excel_validation_cron():
    return run_excel_validation_cron(delete_invalid=True)

@app.function(schedule=modal.Cron("30 * * * *"), ...)  # Every hour at :30
def langgraph_validation_cron():
    return run_langgraph_validation_cron(delete_invalid=True)

@app.function(schedule=modal.Cron("0 2 * * *"), ...)  # Daily at 2 AM
def orphan_cleanup_cron():
    delete_orphans = os.environ.get("MODAL_ENVIRONMENT") == "production"
    return run_orphan_cleanup_cron(delete_orphans=delete_orphans)
```

**Local Testing**:
```python
@app.local_entrypoint()
def main(validator: str = "all"):
    if validator == "excel":
        excel_validation_cron.remote()
    elif validator == "langgraph":
        langgraph_validation_cron.remote()
    elif validator == "orphans":
        orphan_cleanup_cron.remote()
```

## Validation Logic

### Excel Trace Validation Flow

```
1. QUERY EXCEL TRACES
   SELECT * FROM traces WHERE code_execution_environment='excel'
   → [trace1, trace2, ...]

2. FOR EACH TRACE: CHECK AGENT TRACE

   ✓ Has agent_trace_id?
      → No: Invalid ("no_agent_trace")

   ✓ Agent trace record exists?
      → No: Invalid ("agent_trace_not_found")

   ✓ agent_name == 'longcut'?
      → No: Invalid ("wrong_agent_name")

   ✓ Has langgraph_trace data?
      → No: Invalid ("no_langgraph_data")
      → Yes: Valid

3. COLLECT RESULTS
   valid_traces: 1240
   invalid_traces: 10

4. OPTIONAL: DELETE INVALID
   if delete_invalid:
       batch_delete_traces(invalid_trace_ids)
```

### LangGraph Validation Flow

```
1. QUERY LONGCUT TRACES
   SELECT trace_id, langgraph_trace
   FROM agent_traces
   WHERE agent_name = 'longcut' AND langgraph_trace IS NOT NULL
   → [trace1, trace2, ...]

2. FOR EACH TRACE: RUN VALIDATIONS

   Validation 1: Structure
     ✓ Is dict with 'runs' key?
     ✓ 'runs' is non-empty list?

   Validation 2: Required Fields
     ✓ Each run has 'node_name', 'inputs', 'outputs'?

   Validation 3: Node Sequence
     ✓ runs[0].node_name == 'agent'?
     ✓ runs[1].node_name == 'tool_selector'?

   Validation 4: Node Types
     ✓ All node_names in {agent, tool_selector, chat, tools, should_continue}?

   → All pass: Valid
   → Any fail: Invalid

3. COLLECT RESULTS
   valid_traces: 843
   invalid_traces: 7

4. OPTIONAL: DELETE INVALID
   if delete_invalid:
       delete_trace_by_external_id(trace_id)
```

### Orphan Detection Flow

```
SOURCE OF TRUTH: traces table

1. FIND ORPHANED AGENT TRACES
   SELECT at.* FROM agent_traces at
   LEFT JOIN traces t ON t.agent_trace_id = at.id
   WHERE t.id IS NULL
   → Orphaned: 15 records

2. FIND ORPHANED VERIFICATION RESULTS
   SELECT vr.* FROM verification_results vr
   LEFT JOIN traces t ON t.id = vr.trace_id
   WHERE t.id IS NULL
   → Orphaned: 8 records

3. FIND DEPENDENT VERIFICATION RESULTS
   SELECT * FROM verification_results
   WHERE verifier_trace_id IN (orphaned_agent_trace_ids)
   → Dependent: 3 records

4. DELETION ORDER (if delete_orphans=True)
   Step 1: Delete dependent verification_results (3 records)
   Step 2: Delete orphaned agent_traces (15 records)
   Step 3: Delete orphaned verification_results (8 records)
   → Total deleted: 26 records
```

## Database Schema

### Tables and Relationships

```
traces (source of truth)
├─ id (UUID, PK)
├─ agent_trace_id (UUID, FK → agent_traces.id)
├─ task_id (VARCHAR)
├─ code_execution_environment (VARCHAR)
├─ avg_verification_score (FLOAT)
└─ created_at (TIMESTAMP)
      ↓ references
agent_traces
├─ id (UUID, PK)
├─ trace_id (VARCHAR, external ID)
├─ agent_name (VARCHAR)
├─ langgraph_trace (JSONB)
└─ created_at (TIMESTAMP)
      ↑ referenced by
verification_results
├─ verification_id (UUID, PK)
├─ trace_id (UUID, FK → traces.id)
├─ verifier_trace_id (UUID, FK → agent_traces.id)
├─ task_id (VARCHAR)
└─ score (FLOAT)
```

### Foreign Keys & Data Flow

**Foreign Key Constraints**: All tables have CASCADE on DELETE for referential integrity.

**Data Flow**: Agent execution creates `agent_traces` first → `traces` references it → `verification_results` references both.

**Integrity Rules**:
1. Every trace should reference a valid agent_trace
2. Every verification_result should reference a valid trace
3. `traces` table is the source of truth for validation

## Deletion System

### Deletion Utilities

**File**: [utils/trace_deletion.py](../../validation/utils/trace_deletion.py)

### Key Deletion Functions

**`delete_trace_by_uuid()`** - Delete by UUID from traces table ([line 14-84](../../validation/utils/trace_deletion.py#L14-L84))
- Deletes verification_results, traces, and optionally agent_traces
- Checks if agent_trace is still referenced before deletion

**`delete_trace_by_external_id()`** - Delete by external ID from agent_traces ([line 87-165](../../validation/utils/trace_deletion.py#L87-L165))
- Handles case where one agent_trace is referenced by multiple traces
- Deletes all associated traces and their verification_results

**`batch_delete_traces()`** - Batch deletion with error handling ([line 168-234](../../validation/utils/trace_deletion.py#L168-L234))
- Processes in batches of 100
- Commits after each batch
- Continues on error, returns failed trace IDs

### Deletion Safety

**Deletion Order** (maintains referential integrity):
```
1. verification_results (no dependencies)
   ↓
2. traces (depends on agent_traces)
   ↓
3. agent_traces (only if no traces reference it)
```

**Transaction Management**:
```python
try:
    # Perform deletions
    cur.execute("DELETE ...")
    conn.commit()
except Exception as e:
    conn.rollback()
    raise
```

**Referential Integrity Checks**:
```python
# Before deleting agent_trace, check references
ref_count = query("SELECT COUNT(*) FROM traces WHERE agent_trace_id = %s")
if ref_count == 0:
    # Safe to delete
    DELETE FROM agent_traces WHERE id = %s
```

## Modal Execution

### Cron Schedules

```python
# Excel validation: Every hour at :15
@app.function(schedule=modal.Cron("15 * * * *"))
# Runs at: 00:15, 01:15, 02:15, ..., 23:15

# LangGraph validation: Every hour at :30
@app.function(schedule=modal.Cron("30 * * * *"))
# Runs at: 00:30, 01:30, 02:30, ..., 23:30

# Orphan cleanup: Daily at 2 AM
@app.function(schedule=modal.Cron("0 2 * * *"))
# Runs at: 02:00 every day
```

**Why These Schedules?**
- **Hourly** (Excel & LangGraph): Frequent validation catches issues quickly
- **Staggered**: 15-minute offset prevents overlap
- **Daily** (Orphan cleanup): Less frequent, runs during off-peak hours

### Retry Configuration

```python
retries=modal.Retries(
    max_retries=2,           # Try up to 2 times after initial failure
    backoff_coefficient=2.0, # Double wait time between retries
    initial_delay=60,        # Wait 60 seconds before first retry
)

# Retry sequence:
# Initial: T=0 (fails)
# Retry 1: T+60s
# Retry 2: T+180s (60 * 2.0)
```

## Performance Considerations

### Query Optimization

**Indexed Lookups**:
```sql
-- Ensure indexes on foreign keys
CREATE INDEX idx_traces_agent_trace_id ON traces(agent_trace_id);
CREATE INDEX idx_traces_code_execution_environment ON traces(code_execution_environment);
CREATE INDEX idx_verification_results_trace_id ON verification_results(trace_id);
CREATE INDEX idx_agent_traces_trace_id ON agent_traces(trace_id);
```

**LEFT JOIN for Orphan Detection**:
```sql
-- Efficient orphan detection
SELECT at.id
FROM agent_traces at
LEFT JOIN traces t ON t.agent_trace_id = at.id
WHERE t.id IS NULL;  -- Index scan on t.id
```

### Batch Processing

```python
# Process in batches of 100
batch_size = 100
for i in range(0, len(trace_uuids), batch_size):
    batch = trace_uuids[i:i + batch_size]
    process_batch(batch)
    conn.commit()  # Commit after each batch
```

**Benefits**:
- Smaller transactions reduce lock contention
- Faster commit per batch
- Better error recovery

### Database Load Management

**Staggered Schedules**:
- Excel: :15 (e.g., 1:15, 2:15)
- LangGraph: :30 (e.g., 1:30, 2:30)
- Prevents simultaneous queries

**Off-Peak Cleanup**:
- Orphan cleanup at 2 AM
- Minimizes production impact

### Expected Execution Times

- Excel validation: ~5-10 minutes for 1000+ traces
- LangGraph validation: ~10-15 minutes for 800+ traces
- Orphan cleanup: ~2-5 minutes

30-minute timeout provides buffer for large datasets and slow queries.

## Next Steps

- 📖 Read [README](./README.md) for usage guide and quick start
- 💻 Explore validator implementations in [validation/](../../validation/)
- 🔍 Check [utils/trace_deletion.py](../../validation/utils/trace_deletion.py) for deletion utilities
