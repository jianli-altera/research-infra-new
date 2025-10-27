# VerificationClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [Understanding Scores](#understanding-scores)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`VerificationClient`](../../sheet_env_sdk/clients/verification.py) handles programmatic verification of spreadsheet outputs against golden files, providing detailed scoring and feedback.

**Key capabilities:**
- Verify output files against expected results
- Get similarity scores (0.0-1.0)
- Generate annotated files with differences highlighted
- Optional AI-powered summaries

## Quick Start

**[basic_usage.py](../../examples/clients/verification/basic_usage.py)** - This example demonstrates:
- Verifying an output file against a golden file
- Interpreting the verification score (0.0 to 1.0)
- Checking the success status
- Understanding verification types

The example includes configuration constants for the verification service URL, task ID, and output file path.

## Core Methods

### verify_with_file()

Verify output file against golden file. See [implementation](../../sheet_env_sdk/clients/verification.py:98).

**Parameters:**
- `task_id` - Task to verify against
- `file_path` - Path to output file to verify
- `benchmark_id` - Optional tracking ID
- `summarize` - Generate AI summary (default: False, slow & expensive)
- `annotate_file_path` - Optional path to save annotated file with differences

**Returns:** [`VerificationResponse`](../../sheet_env_sdk/models.py) with `score`, `success`, `verification_type`, `error`

### verify_with_bytes()

Verify in-memory file bytes (no disk I/O). See [implementation](../../sheet_env_sdk/clients/verification.py:26).

**Parameters:**
- `task_id` - Task to verify against
- `file_bytes` - File bytes to verify
- `benchmark_id` - Optional tracking ID
- `summarize` - Generate AI summary (default: False)
- `annotate_file_path` - Optional path to save annotated file

**Returns:** [`VerificationResponse`](../../sheet_env_sdk/models.py)

## Understanding Scores

### Score Ranges

- **1.0**: Perfect match with golden file
- **0.8-0.99**: Very close, minor differences
- **0.5-0.79**: Partial match, significant differences
- **0.0-0.49**: Major differences or failure
- **0.0**: Complete failure or error

### Success Threshold

`success` field indicates whether score meets the threshold (typically `score >= 0.8` or similar, depends on service config).

### Verification Types

- `"cell_by_cell"`: Compares cell values across sheets
- `"formula_aware"`: Considers formulas and calculated values
- `"structure_only"`: Checks sheet structure and layout
- `"error"`: Verification encountered an error

## Common Patterns

### 1. Complete Task Workflow

See [complete_task_workflow.py](../../examples/clients/workflows/complete_task_workflow.py) for a complete runnable example.

### 2. Verify with Annotation

**[with_annotation.py](../../examples/clients/verification/with_annotation.py)** - This example demonstrates:
- Generating an annotated file highlighting differences
- Saving the annotated output for manual review
- Using the `annotate_file_path` parameter

Useful for debugging why verification scores are not 1.0.

### 3. Verify Checkpoint from Agent

**[with_checkpoint.py](../../examples/clients/verification/with_checkpoint.py)** - This example demonstrates:
- Fetching a checkpoint directly from AgentClient
- Verifying in-memory bytes without saving to disk
- Using `verify_with_bytes()` for efficiency

Useful for immediate verification without intermediate file I/O.

### 4. Batch Verification

**[batch.py](../../examples/clients/verification/batch.py)** - This example demonstrates:
- Verifying multiple tasks concurrently
- Calculating aggregate metrics (average score, success rate)
- Handling verification errors gracefully
- Displaying results in a summary table

Useful for evaluating agent performance across multiple tasks.

## Error Handling

The SDK provides `VerificationError` for verification failures. Always check the `result.error` field for verification-specific errors. File not found errors will raise `FileNotFoundError`.

## Best Practices

1. **Check file existence** - Ensure files exist before calling `verify_with_file()`
2. **Handle errors** - Check `result.error` field for verification errors
3. **Use verify_with_bytes()** - When working with in-memory data
4. **Save annotated files** - Use `annotate_file_path` to see differences
5. **Use summarize sparingly** - AI summarization is slow and expensive
6. **Track benchmarks** - Use `benchmark_id` to organize runs
7. **Retry on errors** - Implement retry logic for transient failures
8. **Close the client** - Call `await verification.close()` when done

## Related Documentation

- [AgentClient](./agent_client.md) - Generate outputs to verify
- [BenchmarkClient](./benchmark_client.md) - Get task definitions
- [SheetSessionClient](./session_client.md) - Manage sessions
- [Back to Client Docs](./README.md)
