### Input: benchmark_programmatic_scores

```sql
id: 123
run_id: 'benchmark_20241015_abc'
trial_number: NULL
original_task_id: 'task_spreadjs_01'
score: 10.0
output_file: '/data/task/benchmark_20241015_abc/task_spreadjs_01_run_1/output.xlsx'
created_at: '2024-10-15T10:05:00Z'
```

### Matching Trace

```sql
-- Find trace
SELECT id FROM executions
WHERE benchmark_run_id = 'benchmark_20241015_abc'
  AND task_id = 'task_spreadjs_01'
→ 550e8400-e29b-41d4-a716-446655440000
```

### Extract Trial Number

```python
# From output_file: "_run_1/"
trial_number = 1
```

### Output: verification_results

```sql
trace_id: 550e8400-e29b-41d4-a716-446655440000
verification_id: 'programmatic-verification-123'
verifier_trace_id: NULL
type: 'programmatic'
score: 10.0
reason: NULL
duration_ms: NULL
output_files: ['/data/task/benchmark_20241015_abc/task_spreadjs_01_run_1/output.xlsx']
metadata: {
  "trial_number": 1,
  "migration_source": "benchmark_programmatic_scores",
  "original_score_id": 123
}
```

### Updated Trace

```sql
-- Before
verification_ids: ['benchmark_20241015_abc_task_spreadjs_01_0']

-- After
verification_ids: [
  'benchmark_20241015_abc_task_spreadjs_01_0',
  'programmatic-verification-123'
]
```

## Validation Queries

### Count Programmatic Verifications

```sql
SELECT COUNT(*) AS total_programmatic
FROM verification_results
WHERE type = 'programmatic';
```

### Check Migration Coverage

```sql
SELECT
  COUNT(*) AS total_scores,
  COUNT(vr.verification_id) AS migrated_scores
FROM benchmark_programmatic_scores bps
LEFT JOIN verification_results vr ON vr.verification_id = 'programmatic-verification-' || bps.id::TEXT;
```

### Compare Agent vs Programmatic Scores

```sql
SELECT
  t.benchmark_run_id,
  t.task_id,
  AVG(CASE WHEN vr.type = 'agent' THEN vr.score END) AS avg_agent_score,
  AVG(CASE WHEN vr.type = 'programmatic' THEN vr.score END) AS avg_prog_score,
  COUNT(CASE WHEN vr.type = 'agent' THEN 1 END) AS agent_count,
  COUNT(CASE WHEN vr.type = 'programmatic' THEN 1 END) AS prog_count
FROM executions t
JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.trace_type = 'benchmark'
GROUP BY t.benchmark_run_id, t.task_id
HAVING COUNT(CASE WHEN vr.type = 'programmatic' THEN 1 END) > 0
ORDER BY t.benchmark_run_id, t.task_id;
```

### Find Traces with Only Programmatic Verification

```sql
SELECT
  t.id,
  t.benchmark_run_id,
  t.task_id,
  array_agg(vr.type) AS verification_types
FROM executions t
JOIN verification_results vr ON t.id = vr.trace_id
WHERE t.trace_type = 'benchmark'
GROUP BY t.id, t.benchmark_run_id, t.task_id
HAVING array_agg(vr.type) = ARRAY['programmatic'];
```

### Check Trial Number Distribution

```sql
SELECT
  vr.metadata->>'trial_number' AS trial_number,
  COUNT(*) AS count
FROM verification_results vr
WHERE vr.type = 'programmatic'
GROUP BY vr.metadata->>'trial_number'
ORDER BY trial_number;
```

### 1. Migrate in Order

Always run programmatic verification **after** benchmark migrations:
```bash
# 1. First: Migrate benchmarks
python shortcut_gcs_to_cloudsql.py
python longcut_gcs_to_cloudsql.py

# 2. Then: Migrate programmatic scores
python programmatic_verification_migration.py
```

### 2. Use Dry Run First

Always preview before migrating:
```bash
python programmatic_verification_migration.py --dry-run | tee migration_preview.txt
```

### 3. Process Recent Data First

Start with recent data to validate:
```bash
python programmatic_verification_migration.py --hours 24 --dry-run
```

### 4. Monitor Progress

Use batch processing for large datasets:
```bash
python programmatic_verification_migration.py --batch-size 500
```

### 5. Validate After Migration

Check coverage and scores:
```sql
SELECT
  'Total Programmatic' AS metric,
  COUNT(*) AS count
FROM verification_results
WHERE type = 'programmatic';
```

## Next Steps

- **Migration Workflow**: Read [migration_workflow.md](./migration_workflow.md)
- **Data Models**: Read [data_models.md](./data_models.md)
- **Common Patterns**: Read [common_patterns.md](./common_patterns.md)
