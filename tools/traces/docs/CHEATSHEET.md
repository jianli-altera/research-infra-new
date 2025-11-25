# LangSmith Trace Tools - Cheat Sheet

Quick reference for common operations.

## 🚀 Export Traces to S3

```bash
# Basic export
export LANGSMITH_API_KEY='lsv2_pt_...'
./export_benchmark.sh \
  --benchmark-id benchmark_20251123_060004_fd128b73 \
  --start-time 2025-11-23T04:00:00Z \
  --end-time 2025-11-23T07:00:00Z

# Export without waiting
./export_benchmark.sh ... --no-wait

# Custom location
./export_benchmark.sh ... --bucket my-bucket --region us-east-1 --prefix custom/path
```

## 📖 Read Traces from S3

```python
from read_exported_traces import load_benchmark_traces, query_traces

# Load all traces
df = load_benchmark_traces("benchmark_20251123_060004_fd128b73")

# Load specific trace
trace = load_trace_by_id("trace_id", "benchmark_id")
```

## 🔍 Query Traces

```python
# Find errors
errors = query_traces(df, status="error")

# Find slow runs (>5s)
slow = query_traces(df, min_duration_ms=5000)

# Find LLM calls
llm = query_traces(df, run_type="llm")

# Combine filters
slow_llm_errors = query_traces(df, run_type="llm", status="error", min_duration_ms=1000)

# Search by name
agents = query_traces(df, name_contains="Agent")

# Runs with errors
has_errors = query_traces(df, has_error=True)
```

## 📊 Summary Statistics

```python
from read_exported_traces import get_trace_summary

summary = get_trace_summary(df)
print(f"Total runs: {summary['total_runs']}")
print(f"Error rate: {summary['error_rate']:.2%}")
print(f"Mean duration: {summary['duration_stats']['mean_ms']:.0f}ms")
```

## 🌳 Trace Tree

```python
from read_exported_traces import get_trace_tree, print_trace_tree

trace = load_trace_by_id("trace_id", "benchmark_id")
tree = get_trace_tree(trace)
print_trace_tree(tree)
```

## 💾 Export Results

```python
from read_exported_traces import export_to_json, export_to_csv

# Export to JSON
export_to_json(errors, "errors.json")

# Export to CSV
export_to_csv(df[["name", "status", "duration_ms"]], "summary.csv")
```

## 📈 Quick Analysis

```python
# Error breakdown
df['status'].value_counts()

# Duration stats
df['duration_ms'].describe()

# By run type
df.groupby('run_type')['duration_ms'].mean()

# Top 10 slowest
df.nlargest(10, 'duration_ms')[['name', 'duration_ms']]

# Error rate by type
df.groupby('run_type')['status'].apply(lambda x: (x == 'error').mean())
```

## 🐛 Common Issues

```bash
# AWS credentials
aws sso login

# Install dependencies
./setup_read_traces.sh

# Check S3
aws s3 ls s3://shortcut-trace-staging/benchmarks/ --region us-west-1

# Verify export
aws s3 ls s3://shortcut-trace-staging/benchmarks/benchmark_id/ --recursive --region us-west-1
```

## 📁 File Reference

- `export_benchmark_traces.py` - Export script
- `export_benchmark.sh` - AWS SSO wrapper
- `read_exported_traces.py` - Reading module
- `example_read_traces.py` - Example usage
- `USAGE_GUIDE.md` - Complete guide
- `README_BATCH_EXPORT.md` - Export docs
- `README_READ_TRACES.md` - Reading docs

## 💡 Pro Tips

```python
# Cache for faster access
df.to_parquet("cache.parquet")
df = pd.read_parquet("cache.parquet")

# Memory-efficient loading
df = load_benchmark_traces(benchmark_id, export_id="specific_export")

# Pandas power
df[df['duration_ms'] > df['duration_ms'].quantile(0.95)]  # Top 5% slowest
df.groupby(['run_type', 'status']).size()  # Cross-tabulation
```

## 🎯 Common Workflows

**Daily Export:**
```bash
TODAY=$(date -u +%Y-%m-%d)
./export_benchmark.sh --benchmark-id "benchmark_$TODAY" --start-time "${TODAY}T00:00:00Z" --end-time "${TODAY}T23:59:59Z"
```

**Error Analysis:**
```python
errors = query_traces(df, status="error")
errors.groupby('name').size().sort_values(ascending=False)
```

**Performance Report:**
```python
summary = get_trace_summary(df)
llm = query_traces(df, run_type="llm")
print(f"LLM calls: {len(llm)}, Avg: {llm['duration_ms'].mean():.0f}ms")
```

**Trace Debugging:**
```python
trace = load_trace_by_id("trace_id", "benchmark_id")
tree = get_trace_tree(trace)
print_trace_tree(tree)
```
