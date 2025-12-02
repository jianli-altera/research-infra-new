# Shortcut Shared Links Data

This document describes the shared links data dump from Shortcut, including data location, extraction process, and usage guidelines.

## Data Location

The data is stored in Google Cloud Storage:
```
gs://training-tianhang/shared_link_data/
```

### Directory Structure

Each shared link has its own folder named by UUID:
```
shared_link_data/
├── {share-link-uuid}/
│   ├── metadata.json              # Share link metadata from Supabase
│   ├── snapshot.json              # Full snapshot including conversation, workbook state
│   ├── conversation_history.txt   # Extracted conversation in readable format
│   ├── initial_state.ssjson       # SpreadJS JSON format of workbook at share time
│   ├── original_state_converted.xlsx  # Converted from ssjson (AI session starting state)
│   ├── original_file.xlsx         # Downloaded from storage (user's uploaded file)
│   ├── original_file_inferred.xlsx    # Empty xlsx for "empty-sheet" cases
│   ├── original_file_source.json  # Storage metadata for downloaded file
│   └── final_file.xlsx            # Final workbook state (fallback)
├── ...
```

## Data Statistics (as of extraction)

| Metric | Count |
|--------|-------|
| Total share links | 3,418 |
| With original state | 3,272 (95.7%) |
| With original OR final | 3,413 (99.9%) |
| With conversation history | 3,064 (89.6%) |
| Empty conversations | 354 (10.4%) |

## File Descriptions

### metadata.json
Contains share link metadata from Supabase `share_links` table:
- `id`: Share link UUID
- `content_id`: Content UUID
- `user_id`: User identifier
- `original_file_id`: Reference to uploaded file in storage
- `is_public`: Visibility flag
- `created_at`: Creation timestamp

### snapshot.json
Full snapshot data including:
- `conversation`: Message history with timestamps
- `vercelMessages`: Alternative message format
- `workbookHistory`: Contains `originalState` and `commits`
- `shareVersion`: Version indicator

### conversation_history.txt
Human-readable conversation extraction with format:
```
[USER] 2025-01-15 10:30:00 (attached: file.xlsx)
User message text...

[ASSISTANT:CHAT] 2025-01-15 10:30:15
Assistant response...

[ASSISTANT:CODE_GENERATED] 2025-01-15 10:30:30
async function execute() { ... }
```

### Original File Types

| File | Source | Description |
|------|--------|-------------|
| `original_file.xlsx` | Supabase storage | User's raw uploaded file |
| `original_state_converted.xlsx` | ssjson conversion | Workbook state at AI session start |
| `original_file_inferred.xlsx` | Generated | Empty xlsx for empty-sheet placeholders |

**Important**: These files may represent different things:
- `original_file.xlsx` = User's uploaded Excel file
- `original_state_converted.xlsx` = Workbook state when AI session started (may be empty if user started fresh)

See [DATA_NOTES.md](./DATA_NOTES.md) for detailed analysis.

## Extraction Process

See [EXTRACTION_PROCESS.md](./EXTRACTION_PROCESS.md) for the complete extraction methodology.

## Usage Guidelines

See [USAGE_GUIDE.md](./USAGE_GUIDE.md) for recommended approaches to using this data.
