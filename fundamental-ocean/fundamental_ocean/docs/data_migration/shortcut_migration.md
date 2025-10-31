### Migration Process

**Script workflow**:

1. **Connect to GCS and CloudSQL**
   ```python
   storage_client = create_gcs_client()
   conn = psycopg2.connect(database_url)
   ```

2. **List request folders**
   ```python
   folders = list_request_folders(bucket, cutoff_date)
   ```

3. **For each request folder**:
   - Read `metadata.json`, `task_{uuid}.json`, `task_{uuid}_result.json`
   - Extract task and result data
   - Check if trace already exists (idempotent)
   - Insert/update `traces` and `agent_traces`

4. **For each verification**:
   - Read `summary.json` and `verification_*/result.json`
   - Extract verification scores and reasoning
   - Insert `verification_results` and verifier `agent_traces`

5. **Commit transaction**
   ```python
   conn.commit()
   ```

**Implementation**: [shortcut_gcs_to_cloudsql.py:63-400](../../migration/shortcut_gcs_to_cloudsql.py#L63-L400)

## Verification ID Format

Shortcut verification IDs follow this pattern:

```
{request_id}_{task_id}_{verification_index}
```

### Check Verification Coverage

```sql
SELECT
  t.benchmark_run_id,
  COUNT(DISTINCT t.task_id) AS total_tasks,
  COUNT(DISTINCT vr.verification_id) AS total_verifications,
  AVG(vr.score) AS avg_score
FROM executions t
LEFT JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.code_execution_environment = 'spreadjs'
GROUP BY t.benchmark_run_id
ORDER BY t.benchmark_run_id;
```

### Find Tasks Without Verifications

```sql
SELECT
  t.benchmark_run_id,
  t.task_id,
  t.verification_ids
FROM executions t
WHERE t.code_execution_environment = 'spreadjs'
  AND (t.verification_ids IS NULL OR array_length(t.verification_ids, 1) = 0);
```

### Check Agent Trace Linkage

```sql
SELECT
  t.id AS trace_id,
  t.task_id,
  at.agent_name,
  at.trace_id AS external_trace_id
FROM executions t
JOIN agent_traces at ON t.agent_trace_id = at.id
WHERE t.code_execution_environment = 'spreadjs'
LIMIT 10;
```

## Next Steps

- **Longcut Migration**: Read [longcut_migration.md](./longcut_migration.md)
- **Programmatic Verification**: Read [programmatic_verification.md](./programmatic_verification.md)
- **Data Models**: Read [data_models.md](./data_models.md)
