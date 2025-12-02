# Data Extraction Process

This document describes how the shared links data was extracted from Supabase.

## Overview

The extraction involved:
1. Querying Supabase `share_links` table for all public share links
2. Downloading snapshots from Supabase storage
3. Converting SpreadJS JSON (ssjson) files to Excel format
4. Downloading original uploaded files from user storage
5. Extracting conversation histories

## Step 1: Share Links Metadata

**Source**: Supabase `share_links` table

Query all public share links from the database, paginating through results with limit/offset. For each share link, save the metadata (id, content_id, user_id, original_file_id, is_public, created_at) to `metadata.json`.

## Step 2: Snapshot Download

**Source**: Supabase storage bucket `shortcut.assets.private`

Path pattern: `share-links/{share_link_id}/snapshot.json`

For each share link ID, download the snapshot JSON file from storage. The snapshot contains:
- Conversation history (`conversation.messages`)
- Workbook state (`workbookHistory`)
- Share metadata

## Step 3: Initial State Extraction

Extract `initial_state.ssjson` from the snapshot:
1. Check if `snapshot.json → workbookHistory → originalState` exists
2. If `originalState` is a JSON string (common), parse it first
3. Save as `initial_state.ssjson`

**Note**: The `originalState` in workbookHistory is often stored as a serialized JSON string that needs double-parsing.

## Step 4: SSJSON to XLSX Conversion

**Method**: Headless browser with Playwright + SpreadJS library

The conversion process:
1. Launch a headless Chromium browser using Playwright
2. Load an HTML page that includes the SpreadJS library (GrapeCity Spread.Sheets)
3. For each ssjson file:
   - Read the ssjson content
   - Initialize a SpreadJS Workbook instance
   - Call `workbook.fromJSON(ssjsonData)` to load the spreadsheet data
   - Use SpreadJS ExcelIO to export: `excelIO.save(workbook.toJSON(), callback)`
   - Save the resulting blob as `original_state_converted.xlsx`

This approach is necessary because ssjson is SpreadJS's proprietary JSON format that requires the SpreadJS library to properly convert to standard Excel format.

**Output**: `original_state_converted.xlsx`

## Step 5: Original File Download

**Source**: Supabase storage bucket `workbooks`

Path pattern: `{storage_uuid}/{original_file_id}`

The process to download original uploaded files:
1. **Build filename→path mapping**: 
   - List all user folders (storageUuids) in the workbooks bucket
   - For each folder, list all files
   - Create a mapping: `filename → {path, storage_uuid, id, created_at, size}`
   - Save mapping incrementally every 50 folders to avoid data loss

2. **Download files**:
   - For each share link, look up its `original_file_id` in the mapping
   - Download the file from `workbooks/{storage_uuid}/{filename}`
   - URL-encode filenames with special characters (spaces, parentheses)
   - Save as `original_file.xlsx`
   - Save storage metadata to `original_file_source.json`

**Output**: `original_file.xlsx`, `original_file_source.json`

## Step 6: Empty Sheet Handling

For share links where `original_file_id` contains "empty-sheet" (indicating user started with a blank workbook):
1. Identify these cases by checking metadata
2. Create an empty Excel file using openpyxl:
   - Create a new Workbook
   - Set active sheet title to "Sheet1"
   - Save the file
3. Output as `original_file_inferred.xlsx`

## Step 7: Conversation Extraction

Extract human-readable conversation history from snapshots:

1. **Primary source**: `snapshot.json → conversation → messages`
   - Sort messages by timestamp
   - For each message, extract: role, type, text, timestamp, attachments
   - Format as `[ROLE:TYPE] timestamp (attachments)\ntext\n`

2. **Fallback source**: `snapshot.json → vercelMessages` (for older format)
   - Used when primary source yields no messages
   - Handle content that may be string or list of parts
   - Extract tool_calls information if present

3. **Message types included**:
   - `user:chat` - User messages
   - `assistant:chat` - Assistant responses
   - `assistant:code_generated` - Generated code
   - `assistant:code_result` - Code execution results
   - `assistant:code_summary` - Code change summaries
   - `assistant:error_message` - Error messages
   - `assistant:disclaimer` - Disclaimers
   - `assistant:web_search` - Web search results

**Output**: `conversation_history.txt`

## Data Quality Notes

### Conversion vs Downloaded Files

When both `original_state_converted.xlsx` and `original_file.xlsx` exist (1,281 cases):

| Relationship | Count | % |
|--------------|-------|---|
| Identical/Very Similar | 276 | 21.5% |
| Different Structure | 458 | 35.8% |
| Converted Empty | 456 | 35.6% |
| Other | 91 | 7.1% |

**Root Cause of "Converted Empty" cases**: These are NOT conversion failures. The pattern is:
1. User started with empty Sheet1 (default state)
2. User uploaded a file during the session
3. The ssjson captures the empty starting state (correct behavior)
4. The downloaded file is the uploaded file (separate data)

These represent DIFFERENT data sources with DIFFERENT purposes.

### Recommendations

For training data:
1. Use `original_file.xlsx` for the user's original input
2. Use `original_state_converted.xlsx` for AI session starting state
3. Use `final_file.xlsx` only as fallback when no original exists
