# Data Notes and Analysis

This document contains important notes about data quality, edge cases, and analysis findings.

## Original File Overlap Analysis

### Background

There are multiple sources for "original" workbook data:
1. `original_file.xlsx` - Downloaded from Supabase storage (user's upload)
2. `original_state_converted.xlsx` - Converted from ssjson (session starting state)
3. `original_file_inferred.xlsx` - Generated empty xlsx for empty-sheet placeholders

### Overlap Distribution

| Category | Count |
|----------|-------|
| Both converted + downloaded | 1,281 |
| Converted only | 87 |
| Downloaded only | 287 |
| Inferred only (empty sheet) | 445 |
| Converted + inferred overlap | 1,175 |

### Key Finding: "Conversion Failures" Are Not Failures

Of the 1,281 cases with both converted and downloaded files, 456 (35.6%) have empty converted files but non-empty downloaded files. 

**Root Cause Analysis:**

These are NOT conversion failures. The SpreadJS conversion worked correctly. The pattern is:

1. User opens Shortcut → gets default empty `Sheet1`
2. User uploads their Excel file during the session
3. AI processes the data, creates new sheets, etc.
4. User shares the session
5. `initial_state.ssjson` captures the **empty** starting state (correct!)
6. `original_file.xlsx` is the **uploaded** file stored separately

**Breakdown of 456 "empty conversion" cases:**

| Category | Count | % |
|----------|-------|---|
| Started empty, then uploaded | 253 | 55.5% |
| Started empty, no upload mention | 201 | 44.1% |
| Other | 2 | 0.4% |

### Comparison Results (1,281 overlap cases)

| Classification | Count | % | Meaning |
|---------------|-------|---|---------|
| IDENTICAL | 248 | 19.4% | Both files have same content |
| VERY_SIMILAR | 28 | 2.2% | Minor differences |
| SAME_SHEETS_DIFF_CONTENT | 44 | 3.4% | Same structure, different data |
| SAME_COUNT_DIFF_NAMES | 33 | 2.6% | Same sheet count, different names |
| DIFFERENT_STRUCTURE | 458 | 35.8% | Different sheets entirely |
| CONVERTED_EMPTY | 456 | 35.6% | Converted empty, downloaded has data |
| DOWNLOADED_EMPTY | 1 | 0.1% | Rare edge case |
| BOTH_EMPTY | 13 | 1.0% | Both files empty |

## Conversation History Analysis

### Coverage
- Total share links: 3,418
- With conversation history: 3,064 (89.6%)
- Empty conversations: 354 (10.4%)

### Empty Conversation Cases

Investigation of 354 empty conversation cases:

| Category | Count |
|----------|-------|
| Genuinely empty (messages: []) | 318 |
| No conversation field | 36 |

These represent sessions where users shared without AI interaction.

### Message Types Extracted

```python
INCLUDE_TYPES = {
    'user:chat': True,           # User messages
    'assistant:chat': True,       # Assistant responses
    'assistant:code_generated': True,  # Code written
    'assistant:code_result': True,     # Code execution results
    'assistant:code_summary': True,    # Code change summaries
    'assistant:error_message': True,   # Error messages
    'assistant:disclaimer': True,      # Disclaimers
    'assistant:tool_description': True,  # Tool descriptions
    'assistant:web_search': True,      # Web search results
}
```

## Data Quality Recommendations

### Priority Order for Original Files

When selecting which "original" file to use:

```
1. original_file.xlsx (downloaded) - Most reliable, user's actual upload
2. original_state_converted.xlsx - Only if #1 missing, represents session start
3. original_file_inferred.xlsx - For empty sheet cases only
4. final_file.xlsx - Fallback when no original exists
```

### Understanding the Two "Originals"

| Attribute | original_file.xlsx | original_state_converted.xlsx |
|-----------|-------------------|------------------------------|
| Source | Supabase storage | ssjson conversion |
| Represents | User's uploaded file | AI session starting state |
| When different | User started empty, then uploaded | - |
| Use case | Raw user input | Context for AI decisions |

### Known Issues

1. **openpyxl compatibility**: Some xlsx files fail to load with errors like:
   - `DefinedName.__init__() got an unexpected keyword argument 'isReadOnly'`
   - `expected <class 'int'>`
   
   These are openpyxl version compatibility issues, not file corruption.

2. **Large files**: Some files have 800K+ cells and may need special handling.

3. **Non-English content**: Many files contain non-English text (Arabic, French, Italian, etc.).
