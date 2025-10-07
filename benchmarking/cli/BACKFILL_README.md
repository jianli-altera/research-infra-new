# Benchmark Runs Database Backfill Guide

## Overview

This guide helps you backfill historical benchmark run data from GCS buckets and filesystem storage into your PostgreSQL database. This enables the fast `/runs-light` endpoint that queries the database instead of scanning GCS/filesystem.

## Background

- **New data**: Goes directly into the `benchmark_runs` table in PostgreSQL
- **Old data**: Stored in GCS bucket `gs://shortcut_bg_task/`:
  - `task/` - shortcut runs (benchmark_*)
  - `benchmark_runs/` - longcut runs ({hash}_longcut_{timestamp}_{uid})
- **Goal**: Migrate old data into PostgreSQL for faster access

## Prerequisites

### 1. Database Connection

You need a PostgreSQL connection string with write access:

```bash
export DATABASE_URL="postgresql://postgres:<password>@<ip>:5432/postgres"
```

Replace `<password>` and `<ip>` with your actual credentials.

### 2. Required Permissions

- **GCS Access**: Read access to `gs://shortcut_bg_task/` bucket (required for both shortcut and longcut)
- **Database Access**: INSERT and SELECT permissions on `benchmark_runs` table


### Table Structure

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | VARCHAR(255) | Unique identifier (PRIMARY KEY) |
| `benchmark_type` | VARCHAR(20) | Type: 'shortcut', 'longcut', or 'external' |
| `target_url` | TEXT | Target automation URL |
| `api_url` | TEXT | API URL (for longcut runs) |
| `agent_commit_id` | VARCHAR(64) | Git commit ID of the agent |
| `created_at` | TIMESTAMP WITH TIME ZONE | When the run was created |
| `total_tasks` | INTEGER | Total number of tasks |
| `expected_verifications_per_task` | INTEGER | Expected verifications per task |
| `expected_programmatic_per_task` | INTEGER | Expected programmatic checks per task |
| `completed_stage1` | INTEGER | Tasks successfully completed |
| `failed_stage1` | INTEGER | Tasks that failed |
| `completed_verifications` | INTEGER | Total verification runs completed |
| `completed_programmatic` | INTEGER | Total programmatic validations completed |
| `fully_complete` | BOOLEAN | True when all tasks are done |
| `completed_at` | TIMESTAMP WITH TIME ZONE | When the run completed |
| `metadata` | JSONB | Additional metadata |

## Usage

### Basic Usage

Backfill all historical data:

```bash
python backfill_benchmark_runs.py
```

### Dry Run (Recommended First)

See what would be backfilled without actually inserting:

```bash
python backfill_benchmark_runs.py --dry-run
```

### Custom Database URL

Override the DATABASE_URL environment variable:

```bash
python backfill_benchmark_runs.py --database-url "postgresql://user:pass@host:5432/db"
```
