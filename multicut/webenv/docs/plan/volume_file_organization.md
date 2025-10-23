# Volume File Organization Migration Plan

## Overview

Reorganize Modal Volume storage to use a flat directory structure with metadata tracking for easier session management and cleanup.

## Problem

**Current state:**
- Files scattered across inconsistent paths (`/data/YYYY/MM/DD/{session_id}/`, `/data/session_videos/`)
- No metadata tracking for sessions
- No way to query existing sessions or clean up old data

**Goal:**
- Flat structure: all session files in `/{session_id}/`
- Metadata files in `/YYYY/MM/DD/{session_id}.txt` for tracking
- Scripts to download and cleanup sessions

## Target Structure

```
webenv_volume:
├── {session_id}/                          # All session files (flat)
│   ├── session_recording.webm
│   ├── error_recording_*.webm
│   ├── checkpoint_*.xlsx
│   └── session.log
│
└── 2025/10/23/                           # Date-based metadata
    ├── debug-session-abc123.txt
    └── debug-session-def456.txt
```

**Metadata format** (`/YYYY/MM/DD/{session_id}.txt`):
```
session_id=debug-session-abc123
created_at=2025-10-23T14:32:10Z
status=completed
vm_id=sb-abc123xyz
spreadsheet_type=spreadjs
files=session_recording.webm,checkpoint_latest.xlsx
```

## Implementation Tasks

### 1. Change Session Storage to Flat Structure

**Files:** `multicut/webenv/server/spreadjs_env_app.py`, `error_utils.py`

**What to do:**
- Change `data_dir` from date-based path (`/data/YYYY/MM/DD/{session_id}/`) to flat (`/data/{session_id}/`)
- Verify all file writes go directly to session directory (no `/videos/` or `/checkpoints/` subdirs)
- Ensure error recordings also use flat structure

**Key locations:**
- `start_session()` function: session directory creation
- Video recording path setup
- Checkpoint save paths
- Error video save paths

### 2. Add Metadata Tracking

**File:** `multicut/webenv/server/spreadjs_env_app.py`

**What to do:**
- Create `write_session_metadata()` function that:
  - Writes to `/YYYY/MM/DD/{session_id}.txt`
  - Lists all files in session directory
  - Stores session info (created_at, status, vm_id, etc.) in key=value format
  - Calls `volume.commit()` to persist

- Add `/write_metadata` endpoint that calls the function above

### 3. Call Metadata Writer on Session Lifecycle Events

**File:** `multicut/webenv/server/session_api.py`

**What to do:**
- After successful session creation: call `/write_metadata` endpoint with status="active"
- Before session deletion: call `/write_metadata` endpoint with status="deleted"
- Handle failures gracefully (log warning, don't crash)

### 4. Create Download Script

**File:** `multicut/webenv/cli/download_session.py` (NEW)

**What to do:**
- Create Modal functions to list and download files from session directory
- Accept session_id and output directory as CLI args
- Download all files from `/{session_id}/` to local machine
- Show progress and file sizes

**Usage:**
```bash
python download_session.py <session_id> [--output-dir ./downloads]
```

### 5. Create Cleanup Script

**File:** `multicut/webenv/cli/cleanup_sessions.py` (NEW)

**What to do:**
- Scan `/YYYY/MM/DD/` directories for metadata files
- Parse each metadata file to get `created_at` timestamp
- Delete sessions older than specified days (with `--dry-run` option)
- Delete both session directory and metadata file
- Show summary of freed space

**Usage:**
```bash
python cleanup_sessions.py --days 30 --dry-run  # Preview
python cleanup_sessions.py --days 30            # Actually delete
python cleanup_sessions.py --date 2025/10/23    # Specific date
```

## Testing

**Key tests:**
1. Create session → verify flat structure in `/{session_id}/` (no subdirs)
2. Download session → verify all files retrieved locally
3. Cleanup dry-run → preview old sessions without deleting
4. Cleanup actual → verify sessions deleted, space freed
5. Video recording → verify saved directly to `/{session_id}/`
6. Error recording → verify saved directly to `/{session_id}/`
7. Metadata tracking → verify `.txt` files created correctly

**Edge cases:**
- Concurrent sessions (different IDs shouldn't conflict)
- Missing session in download script (handle gracefully)
- Corrupted metadata in cleanup script (skip, continue)
- Volume commit failures (log warning, don't crash)

## Timeline

~9 hours for junior engineer:
- Path updates: 1.5 hrs
- Metadata system: 2 hrs
- API integration: 1.5 hrs
- Scripts (download + cleanup): 3 hrs
- Testing: 2 hrs

## Success Criteria

✅ All files flat in `/{session_id}/` (no subdirs)
✅ Metadata files in `/YYYY/MM/DD/{session_id}.txt`
✅ Download script works
✅ Cleanup script works
✅ No data loss
✅ Existing APIs continue to work
