"""
Utility scripts for debugging and inspecting trace data.

These are NOT production workers - they are diagnostic tools for:
- Counting traces in trace_init_data
- Checking metadata parquet contents
- Finding missing/mismatched traces

Usage:
    modal run --env longdev data-pipeline/src/workers/utils/count_traces.py --date 2025-12-04
    modal run --env longdev data-pipeline/src/workers/utils/check_metadata_parquet.py --date 2025-12-04
    modal run --env longdev data-pipeline/src/workers/utils/find_missing_traces.py --date 2025-12-04
"""
