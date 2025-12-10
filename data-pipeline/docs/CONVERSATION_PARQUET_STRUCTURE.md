# Conversation Parquet Structure

This document describes the structure of conversation parquet files produced by the trace extraction pipeline.

## Overview

Conversation parquet files store extracted conversations from LangSmith traces in a flat, row-based format suitable for:
- Efficient querying with DuckDB
- Training data preparation
- Analysis and filtering

Each row represents a single message (turn) within a conversation.

## Output Location

Conversation parquet files are written to:
```
gs://conversation-traces-prod/production/{project_name}/conversations/{date}/{hour}.parquet
```

Example:
```
gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet
```

Success markers are written to:
```
gs://conversation-traces-prod/production/{project_name}/conversations_job/{date}/{hour}._SUCCESS
```

## Schema

### Field Descriptions

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `trace_id` | string | Original LangSmith trace ID | `"019aafb4-36c4-7110-93f5-2be2e06529cd"` |
| `conversation_id` | string | Unique conversation ID (trace_id + sequence number) | `"019aafb4-36c4-7110-93f5-2be2e06529cd_0"` |
| `turn_index` | int64 | Zero-based index of this message in the conversation | `0`, `1`, `2`, ... |
| `type` | string | Message type | `"system"`, `"human"`, `"ai"`, `"tool"` |
| `content` | string | JSON-encoded message content (string or list of content blocks) | `"[{\"type\": \"text\", \"text\": \"Hello\"}]"` or `"\"Hello\""` |
| `tool_calls` | string (nullable) | JSON-encoded list of tool calls (only on AI messages) | `"[{\"id\": \"toolu_123\", \"name\": \"execute_code\", ...}]"` |
| `tool_call_id` | string (nullable) | Tool call ID being responded to (only on tool messages) | `"toolu_123"` |
| `num_turns` | int64 | Total number of user-ai turn pairs in this conversation | `31` |
| `metadata` | string | JSON-encoded conversation metadata | `"{\"trace_id\": \"...\", \"total_tokens\": 1000}"` |

### Field Details

#### `content`
The content field is JSON-encoded and can contain:

**String content:**
```json
"\"Hello, how can I help?\""
```

**List of content blocks:**
```json
"[{\"type\": \"text\", \"text\": \"I'll examine the data\"}, {\"id\": \"toolu_123\", \"name\": \"execute_code\", \"type\": \"tool_use\", ...}]"
```

#### `tool_calls`
Only present on AI messages that make tool calls. Contains a JSON-encoded list:
```json
"[{\"name\": \"execute_code\", \"args\": {\"description\": \"Getting data\", \"code\": \"...\"}, \"id\": \"toolu_123\", \"type\": \"function\"}]"
```

Structure of each tool call:
- `name`: Tool function name
- `args`: Tool arguments (dict)
- `id`: Unique tool call ID
- `type`: Usually `"function"`

#### `tool_call_id`
Only present on tool response messages. Links the response back to the AI message's tool call:
```
AI message: tool_calls contains {"id": "toolu_123", ...}
Tool message: tool_call_id = "toolu_123"
```

#### `metadata`
JSON-encoded object with conversation-level metadata:
```json
{
  "trace_id": "019aafb4-36c4-7110-93f5-2be2e06529cd",
  "num_llm_calls": 15,
  "first_run_time": "2025-11-23T08:30:45.123Z",
  "last_run_time": "2025-11-23T08:35:12.456Z",
  "total_tokens": 172756586,
  "total_cost": 125.1707
}
```

## Message Types

### `system`
System prompt messages that set context for the conversation.
- Always first in conversation
- `content`: System prompt text or blocks

### `human`
User messages.
- `content`: User input text or blocks
- No `tool_calls` or `tool_call_id`

### `ai`
Assistant (AI) messages.
- `content`: AI response text or blocks
- May include `tool_calls` if the AI is invoking tools

### `tool`
Tool execution results.
- `content`: Tool output/result
- `tool_call_id`: Links to the tool call in the preceding AI message

## Conversation Structure

A typical conversation flow:

```
turn_index  type      tool_calls  tool_call_id
0           system    null        null
1           human     null        null
2           ai        [...]       null         <- Makes tool call
3           tool      null        "toolu_123"  <- Returns result
4           ai        null        null         <- Responds with result
5           human     null        null
6           ai        [...]       null         <- Makes tool call
7           tool      null        "toolu_456"  <- Returns result
...
```

## Usage Examples

### Reading with DuckDB

```python
import duckdb

con = duckdb.connect(':memory:')

# Configure for GCS (requires credentials)
con.execute(f"""
    SET s3_endpoint='storage.googleapis.com';
    SET s3_access_key_id='{access_key}';
    SET s3_secret_access_key='{secret_key}';
    SET s3_url_style='path';
    SET s3_use_ssl=true;
""")

# Read all conversations from an hour
df = con.execute("""
    SELECT * FROM read_parquet('s3://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet')
""").fetchdf()

print(f"Total messages: {len(df)}")
print(f"Unique conversations: {df['conversation_id'].nunique()}")
```

### Filtering Conversations

```python
# Find conversations with many messages
large_conversations = df.groupby('conversation_id').size()
large_conversations = large_conversations[large_conversations > 50]

# Find conversations with tool use
tool_conversations = df[df['tool_calls'].notna()]['conversation_id'].unique()

# Get a specific conversation
conv_id = "019aafb4-36c4-7110-93f5-2be2e06529cd_0"
conversation = df[df['conversation_id'] == conv_id].sort_values('turn_index')
```

### Reconstructing Conversation Object

```python
import json

def parquet_rows_to_conversation(conv_df):
    """Convert flat parquet rows back to conversation object."""
    turns = []
    for _, row in conv_df.sort_values('turn_index').iterrows():
        turn = {
            'type': row['type'],
            'content': json.loads(row['content']) if row['content'] else None,
        }

        if row['tool_calls'] and row['tool_calls'] != 'null':
            turn['tool_calls'] = json.loads(row['tool_calls'])

        if row['tool_call_id']:
            turn['tool_call_id'] = row['tool_call_id']

        turns.append(turn)

    return {
        'conversation_id': conv_df.iloc[0]['conversation_id'],
        'trace_id': conv_df.iloc[0]['trace_id'],
        'num_turns': int(conv_df.iloc[0]['num_turns']),
        'num_messages': len(turns),
        'turns': turns,
        'metadata': json.loads(conv_df.iloc[0]['metadata'])
    }

# Use it
conversation = parquet_rows_to_conversation(conversation_df)
```

## Conversion to JSON

Use the `parquet_to_json.py` script to extract conversations as JSON:

```bash
python data-pipeline/cli/conversion/parquet_to_json.py \
    --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \
    --output example.json
```

See `data-pipeline/cli/conversion/parquet_to_json.py` for more options.

## Statistics (Example Hour)

From `longcut-web/conversations/2025-11-23/00-01.parquet`:
- **Total messages**: 3,612 rows
- **Conversations**: 73
- **Messages with tool_calls**: 1,604 (AI messages invoking tools)
- **Messages with tool_call_id**: 1,619 (tool responses)
- **Average messages per conversation**: ~49

## Compatibility

This schema is designed to be compatible with:
- **`tokenize_conversations.py`**: Training data tokenization script
- **DuckDB**: Efficient querying and analysis
- **Pandas**: DataFrame operations
- **PyArrow**: Parquet reading/writing

## Related Documentation

- **Trace Parquet Structure**: See `TRACE_PARQUET_STRUCTURE.md` for the original LangSmith trace parquet format
- **Extraction Pipeline**: See `README.md` for the full extraction pipeline documentation
- **Tokenization**: See `data-pipeline/cli/tokenization/tokenize_conversations.py` for training data preparation
