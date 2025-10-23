### Progress Tracking

```bash
# Track completion percentage over time
#!/bin/bash
BENCHMARK_ID=$1
LOG_FILE="benchmark_progress.csv"

echo "timestamp,completed,total,percentage" > "$LOG_FILE"

while true; do
  STATUS=$(ocean benchmark status "$BENCHMARK_ID" --format json)
  COMPLETED=$(echo "$STATUS" | jq '.status_by_execution_id | to_entries | map(select(.value == "completed")) | length')
  TOTAL=$(echo "$STATUS" | jq '.status_by_execution_id | length')
  PERCENTAGE=$((COMPLETED * 100 / TOTAL))

  echo "$(date -Iseconds),$COMPLETED,$TOTAL,$PERCENTAGE" >> "$LOG_FILE"

  if [ "$PERCENTAGE" -eq 100 ]; then
    break
  fi

  sleep 60
done
```

### Benchmark Not Found

```bash
$ ocean benchmark status nonexistent_benchmark
❌ Benchmark run not found: nonexistent_benchmark
```

### Invalid Status Filter

```bash
$ ocean benchmark list --status invalid_status
❌ Error: Invalid status 'invalid_status'. Valid statuses: pending, running, completed, failed, cancelled, timeout, partial
```

## Performance Notes

- **Status queries**: Fast (~100ms)
- **List queries**: Fast (~200ms)
- **Monitor**: Updates every N seconds (configurable)

**Tip**: Use longer intervals for monitor when checking many benchmarks.

## Related Commands

- **[ocean db](./commands-db.md)** - Query benchmark execution data
- **[ocean analyze](./commands-analyze.md)** - Analyze completed benchmarks

## SDK Integration

All benchmark commands use the Ocean SDK:

**Implementation**: [commands_benchmark.py:42](../../cli/commands_benchmark.py#L42)

```python
with Ocean(profile=profile, config_path=config) as ocean:
    status = ocean.benchmark_runs.get_status(benchmark_run_id)
```

**See Also**:
- [BenchmarkRunsInterface](../core/ocean-class.md#benchmarkrunsinterface) - SDK benchmark operations
- [Benchmark Models](../../models.py) - Data models for benchmarks
