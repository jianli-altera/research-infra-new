# Volume File Organization Migration Plan

## Overview

Reorganize Modal Volume storage to use a flat directory structure with metadata tracking for easier session management and cleanup.

## 🎯 Implementation Summary

**Status:** ✅ Core functionality implemented (Steps 1-3 complete)

**What was implemented:**
- Flat directory structure for session files (`/data/{session_id}/`)
- JSON-based metadata tracking (`/data/YYYY/MM/DD/{session_id}.txt`)
- Session lifecycle metadata integration (creation/deletion)
- Global HTTP client for improved performance
- UTC timezone consistency fix

**What remains (future work):**
- Download script (`download_session.py`)
- Cleanup script (`cleanup_sessions.py`)

**Pull Request:** [#282](https://github.com/lyfegame/research-infra/pull/282)

---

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
```json
{
  "session_id": "debug-session-abc123",
  "created_at": "2025-10-23T14:32:10Z",
  "status": "active",
  "vm_id": "sb-abc123xyz",
  "spreadsheet_type": "spreadjs",
  "api_url": "https://pr-sc-2442.shortcut.ai",
  "agent_url": "https://longcut-xkfx.onrender.com",
  "init_file_url": "",
  "files": ["session_recording.webm", "checkpoint_latest.xlsx"],
  "metadata_written_at": "2025-10-23T15:00:00Z"
}
```

## Implementation Status

### ✅ 1. Change Session Storage to Flat Structure

**Files:** `shortcut_webenv/webenv/server/spreadjs_env_app.py`, `error_utils.py`

**Completed:**
- ✅ Changed `data_dir` from date-based path to flat (`/data/{session_id}/`)
- ✅ Verified all file writes go directly to session directory
- ✅ Error recordings use flat structure
- ✅ Used UTC timestamps consistently (fixed timezone bug)

**Implementation:**
- `start_session()` line 210-214: Creates flat directory structure
- `error_utils.py` lines 120, 168: Already used flat paths correctly

### ✅ 2. Add Metadata Tracking

**File:** `shortcut_webenv/webenv/server/spreadjs_env_app.py`

**Completed:**
- ✅ Created `write_session_metadata()` function (lines 54-110)
  - Writes to `/YYYY/MM/DD/{session_id}.txt` using UTC date
  - Lists all files in session directory
  - Stores session info in **JSON format** (not key=value)
  - Does NOT call volume.commit() (left for caller if needed)

- ✅ Added `/write_metadata` endpoint (lines 584-611)
  - POST endpoint that calls write_session_metadata()
  - Includes comprehensive docstring explaining purpose
  - Returns success status with metadata file path

### ✅ 3. Call Metadata Writer on Session Lifecycle Events

**File:** `shortcut_webenv/webenv/server/session_api.py`

**Completed:**
- ✅ After successful session creation: calls `/write_metadata` with status="active" (lines 319-332)
- ✅ Before session deletion: calls `/write_metadata` with status="deleted" (lines 460-474)
- ✅ Failures handled gracefully (try/except with warning logs, non-blocking)
- ✅ Uses global HTTP client for better performance (lines 33-51)

**Additional improvements:**
- Added lifespan context manager for HTTP client lifecycle
- Replaced all per-request HTTP client instantiations with global client
- Improved performance by reusing connections

### ⏳ 4. Create Download Script (NOT IMPLEMENTED - Future Work)

**File:** `shortcut_webenv/webenv/cli/download_session.py` (TO BE CREATED)

**What to do:**
- Create Modal functions to list and download files from session directory
- Accept session_id and output directory as CLI args
- Download all files from `/{session_id}/` to local machine
- Show progress and file sizes
- Parse JSON metadata files

**Usage:**
```bash
python download_session.py <session_id> [--output-dir ./downloads]
```

**Note:** CLI tools will be implemented by other developers.

### ⏳ 5. Create Cleanup Script (NOT IMPLEMENTED - Future Work)

**File:** `shortcut_webenv/webenv/cli/cleanup_sessions.py` (TO BE CREATED)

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
