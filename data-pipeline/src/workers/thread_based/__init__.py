"""
Thread-based workers for organizing LangSmith trace data by thread_id.

This module provides workers that extract and organize data by thread_id
(conversation session) rather than individual trace_id (single API call).

Key difference from trace-based:
- trace_id: Unique identifier for a single LangSmith run (one request/response)
- thread_id: Groups multiple traces that belong to the same conversation session

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            ├── thread_info.json           (thread-level summary with first query)
            ├── initial.xlsx               (initial file from first trace in thread)
            ├── attachments/               (ALL attachments from ALL traces)
            │   └── {file_id}.{ext}
            └── traces/                    (per-trace data if needed)
                └── {trace_id}/
                    ├── first_query.json
                    ├── checkpoint_*.xlsx
                    └── attachments/

    gs://shortcut-training-data/langsmith-traces/thread_conversation/
    └── {project}/
        └── {date}/
            └── {hour}.parquet             (conversation turns by thread)

Workers:

THREAD-LEVEL (aggregated data for the entire thread):
- thread_init_worker: Creates thread_info.json with first query, downloads
                      initial.xlsx and ALL attachments for the thread
- thread_metadata_worker: Extract thread metadata parquet with user plans
- thread_conversation_worker: Extract full conversations grouped by thread

PER-TRACE (organized by thread but stored per-trace):
- thread_first_query_worker: Extract first queries per trace, organized by thread
- thread_checkpoint_downloader: Download checkpoints per trace, organized by thread
- thread_attachment_downloader: Download attachments per trace, organized by thread

Typical usage for thread-level data:
    # Get thread_info.json + initial.xlsx + all attachments per thread
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_init_worker.py --date 2025-11-24

    # Get thread metadata parquet with user plans
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_metadata_worker.py --date 2025-11-24

    # Get conversation parquet grouped by thread
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py --date 2025-11-24
"""

__version__ = "0.1.0"
