# LangSmith Parquet File Structure

Complete analysis of how LangSmith structures trace data in Parquet exports.

## Overview

LangSmith exports traces as Parquet files with a hierarchical structure of runs. Each trace is represented as a tree of runs with different types.

## Run Types

| Run Type | Count (%) | Description |
|----------|-----------|-------------|
| **chain** | 7,544 (66.6%) | Orchestration nodes - coordinate execution flow |
| **llm** | 1,936 (17.1%) | Language model calls (e.g., ChatAnthropic) |
| **tool** | 1,839 (16.2%) | Tool executions (e.g., execute_code, file_perception) |

**Total runs**: 11,319 across 23 Parquet files

## Hierarchical Structure

### Parent-Child Relationships

- **99.4%** of runs have a parent
- **66 root runs** (entry points to traces)
- **Common parent-child patterns**:
  - `chain` → `chain` (orchestration layers)
  - `chain` → `llm` (chain invokes LLM)
  - `chain` → `tool` (chain invokes tool)

### Typical Conversation Tree

```
Root: agent (chain)
├── tools (chain)
│   ├── execute_code (tool)
│   └── check_token_count (chain)
├── chat (chain)                    ← FULL CONVERSATION HERE!
│   ├── ChatAnthropic (llm)        ← ONLY SYSTEM MESSAGE
│   └── should_continue (chain)
├── tools (chain)
│   ├── todo_list (tool)
│   └── check_token_count (chain)
├── chat (chain)                    ← FULL CONVERSATION HERE!
│   └── ChatAnthropic (llm)
└── ... (continues)
```

## Key Data Locations

### Where to Find Full Conversations

**LLM runs** contain the complete conversation history:
- **CRITICAL**: Each LLM call receives the FULL conversation up to that point
- **Structure**: `inputs.messages = [[msg1, msg2, msg3, ...]]` (Note: double array!)
- **Format**: LangChain format with `kwargs.content` for each message
- **20-100+ messages** including:
  - System prompt (system)
  - All user queries (human)
  - All AI responses (ai)
  - Tool calls and results (tool)

**"chat" chains** contain orchestration data:
- Simple message format (not LangChain)
- Used for workflow coordination
- NOT the primary source for conversation extraction

### Run Type Details

#### 1. CHAIN Runs

**Purpose**: Orchestration and coordination

**Input Structure**:
```python
{
  "messages": [         # Full conversation history
    {
      "type": "human" | "ai" | "tool" | "system",
      "content": "..." or [{"type": "text", "text": "..."}, ...]
    },
    ...
  ],
  "file_uploads": [...],
  "selected_tools": [...],
  "todo_list": [...],
  "ai_rules": "...",
  "api_specs": {...},
  "citations": {...}
}
```

**Key Chains**:
- `agent`: Root orchestrator
- **`chat`**: **Contains full conversation** (most important!)
- `tools`: Tool execution coordinator
- `should_continue`: Decision logic
- `check_token_count`: Token counting

#### 2. LLM Runs

**Purpose**: Language model inference

**CRITICAL INPUT STRUCTURE**:
```python
{
  "messages": [[        # ← DOUBLE ARRAY! This is the key!
    {
      "lc": 1,
      "type": "constructor",
      "id": ["langchain", "schema", "messages", "SystemMessage"],
      "kwargs": {
        "content": [{"type": "text", "text": "System prompt..."}]
      }
    },
    {
      "lc": 1,
      "type": "constructor",
      "id": ["langchain", "schema", "messages", "HumanMessage"],
      "kwargs": {
        "content": [{"type": "text", "text": "User query..."}]
      }
    },
    {
      "lc": 1,
      "type": "constructor",
      "id": ["langchain", "schema", "messages", "AIMessage"],
      "kwargs": {
        "content": [
          {"type": "text", "text": "AI response..."},
          {"type": "tool_use", "id": "...", "name": "...", "input": {...}}
        ]
      }
    },
    {
      "lc": 1,
      "type": "constructor",
      "id": ["langchain", "schema", "messages", "ToolMessage"],
      "kwargs": {
        "content": "Tool result..."
      }
    }
    # ... 20-100+ messages representing FULL conversation history
  ]]
}
```

**Key Points**:
- `messages` is a **double array**: `[[...]]` - first index always gets inner array
- Each message has LangChain format with `kwargs.content`
- Message type determined by `id` field (e.g., `["langchain", "schema", "messages", "HumanMessage"]`)
- `kwargs.content` can be:
  - A list of content blocks: `[{"type": "text", "text": "..."}]`
  - A string: `"Tool result..."`

**Output Structure**:
```python
{
  "generations": [[{
    "message": {
      "kwargs": {
        "content": [
          {"type": "text", "text": "..."},
          {"type": "tool_use", "id": "...", "name": "...", "input": {}, "partial_json": "..."}
        ]
      }
    }
  }]],
  "llm_output": {...}
}
```

**Key Fields**:
- `partial_json`: Contains actual tool parameters (not `input`!)
- `generations`: The AI's response

#### 3. TOOL Runs

**Purpose**: Tool execution (execute_code, file_perception, etc.)

**Input Structure**:
```python
{
  "input": "JSON string of tool parameters"
}
```

**Output Structure**:
```python
{
  "output": "Tool result as string"
}
```

## Message Format in Chat Chains

Messages in chat chains use a simple format:

```python
{
  "type": "human" | "ai" | "tool" | "system",
  "content": "string" or [
    {"type": "text", "text": "..."},
    {"type": "tool_use", "id": "...", "name": "...", "input": {...}},
    ...
  ],
  "id": "message-id",
  "additional_kwargs": {...},
  "response_metadata": {...}
}
```

**Message Types**:
- `human`: User queries
- `ai`: Assistant responses (with tool calls)
- `tool`: Tool execution results
- `system`: System prompts (rare in chat chains)

## Extraction Strategy

### ✅ CORRECT Approach

Extract from **LLM runs** using maximal sequence detection:

1. **Filter to LLM runs**: `df[df['run_type'] == 'llm']`

2. **Parse the double array structure**:
   ```python
   inputs = json.loads(llm_run['inputs'])
   messages_array = inputs.get('messages', [[]])
   actual_messages = messages_array[0]  # Get inner array!
   ```

3. **Extract from LangChain format**:
   ```python
   for msg in actual_messages:
       msg_type = msg['id'][-1]  # e.g., "HumanMessage"
       content = msg['kwargs']['content']
       # Map: HumanMessage → human, AIMessage → ai, etc.
   ```

4. **Use maximal sequence detection**:
   - Multiple LLM calls in same trace have overlapping conversation history
   - Find the longest (maximal) conversation to avoid duplicates
   - Algorithm: Keep sequences that aren't prefixes of other sequences

5. **Aggregate metadata from LLM runs**:
   - Sum tokens across all LLM calls in trace
   - Sum costs across all LLM calls in trace
   - Track timing from first to last LLM call

### ❌ WRONG Approach

Extract from chat chains:
- ✗ Simple format is easier but incomplete
- ✗ Missing the full conversation flow
- ✗ Would need to link to LLM children for responses
- ✗ More complex orchestration logic required

## Data Flow Example

```
User Query → Root Chain (agent)
             ↓
         Chat Chain (chat)
         - Orchestration only
             ↓
         LLM Run (ChatAnthropic)
         - inputs.messages = [[system, human, ai, tool, ai, ...]] (22 messages)
         - THIS IS THE FULL CONVERSATION HISTORY!
         - generations: [Latest AI response]
             ↓
         Tool Run
         - Execute tool
             ↓
         Chat Chain (chat) - next iteration
             ↓
         LLM Run (ChatAnthropic)
         - inputs.messages = [[system, human, ai, tool, ai, tool, ai, ...]] (28 messages)
         - CONVERSATION GROWS with each LLM call!
```

## Conversion Implications

### How Maximal Sequence Detection Works

Given a trace with 3 LLM calls:

**LLM Call 1**:
```
messages[[0]]: [system, human, ai]  (3 messages)
```

**LLM Call 2**:
```
messages[[0]]: [system, human, ai, tool, ai]  (5 messages)
```

**LLM Call 3**:
```
messages[[0]]: [system, human, ai, tool, ai, tool, ai]  (7 messages)
```

**Maximal sequence detection**:
- Call 1's sequence `[system, human, ai]` is a PREFIX of Call 3's sequence → Discard
- Call 2's sequence is a PREFIX of Call 3's sequence → Discard
- **Keep only Call 3's sequence** (the maximal/longest one)

**Result**: One complete conversation with 7 messages ✅

### Correct Extraction Output

```json
{
  "conversation_id": 0,
  "num_turns": 3,
  "num_messages": 7,
  "turns": [
    {"type": "system", "content": [{"type": "text", "text": "..."}]},
    {"type": "human", "content": [{"type": "text", "text": "Can you help me..."}]},
    {"type": "ai", "content": [{"type": "text", "text": "..."}, {"type": "tool_use", ...}]},
    {"type": "tool", "content": "Tool result..."},
    {"type": "ai", "content": [...]},
    {"type": "tool", "content": "..."},
    {"type": "ai", "content": [...]}
  ],
  "metadata": {
    "trace_id": "...",
    "num_llm_calls": 3,
    "total_tokens": 15234,
    "total_cost": 0.0523
  }
}
```

Full conversation with all context! ✅

## Column Reference

**Key Columns**:
- `id`: Unique run identifier
- `run_type`: "chain", "llm", or "tool"
- `name`: Specific run name (e.g., "chat", "ChatAnthropic")
- `parent_run_id`: Parent run ID
- `is_root`: Boolean, true for root runs
- `status`: "success" or "error"
- `inputs`: JSON string of input data
- `outputs`: JSON string of output data
- `start_time`, `end_time`: Timestamps
- `trace_id`: Trace identifier (groups related runs)
- `total_tokens`, `prompt_tokens`, `completion_tokens`: Token usage
- `total_cost`, `prompt_cost`, `completion_cost`: Cost tracking

**All 29 columns**:
start_time, tenant_id, is_root, id, name, end_time, extra, error, inputs, outputs, events, tags, run_type, session_id, parent_run_id, trace_id, dotted_order, status, parent_run_ids, feedback_stats, reference_example_id, total_tokens, prompt_tokens, completion_tokens, total_cost, prompt_cost, completion_cost, first_token_time, trace_tier

## Statistics

From benchmark_20251123_060004_fd128b73:

- **Total runs**: 11,319
- **Root chains**: 66
- **Chat chains with 100+ messages**: ~100
- **LLM runs**: 1,936
- **Tool runs**: 1,839
- **Average tokens per LLM call**: 63,530
- **Average cost per LLM call**: $0.038

## Implementation Notes

### Finding Full Conversations

```python
# Get LLM runs (have full conversation history)
llm_runs = df[df['run_type'] == 'llm'].copy()

# Parse inputs
llm_runs['parsed_inputs'] = llm_runs['inputs'].apply(
    lambda x: json.loads(x) if isinstance(x, str) else x
)

# Extract messages from each LLM run
for idx, llm_run in llm_runs.iterrows():
    inputs = llm_run['parsed_inputs']

    # CRITICAL: messages is [[...]], get inner array
    messages_array = inputs.get('messages', [[]])
    if not messages_array or len(messages_array) == 0:
        continue

    actual_messages = messages_array[0]  # Get the conversation!

    # Parse each LangChain message
    for msg in actual_messages:
        msg_type = msg['id'][-1]  # e.g., "HumanMessage"
        kwargs = msg.get('kwargs', {})
        content = kwargs.get('content', '')

        # Map to simple types
        type_map = {
            'HumanMessage': 'human',
            'AIMessage': 'ai',
            'ToolMessage': 'tool',
            'SystemMessage': 'system'
        }
        simple_type = type_map.get(msg_type, msg_type.lower())

        # Extract message
        message = {
            'type': simple_type,
            'content': content  # Can be list or string
        }
```

### Message Parsing

LLM run messages use LangChain format:
```python
{
  "lc": 1,
  "type": "constructor",
  "id": ["langchain", "schema", "messages", "HumanMessage"],
  "kwargs": {
    "content": [{"type": "text", "text": "..."}]  # or just "string"
  }
}
```

**Key extraction steps**:
1. Access `messages[0]` to get actual message list (double array!)
2. Get message type from `id[-1]`
3. Extract content from `kwargs['content']`
4. Map LangChain types to simple types (HumanMessage → human)

## Visualization

Use the Parquet reader to explore:

```bash
# Summary
./visualization/read_parquet.py trace.parquet --summary

# Find chat chains
./visualization/read_parquet.py trace.parquet --run-type chain --limit 10

# Check specific chain
./visualization/read_parquet.py trace.parquet --run-id <chat_chain_id> --full
```

## Next Steps

1. ✅ **COMPLETED**: Updated extraction to use LLM runs (correct source!)
2. ✅ **COMPLETED**: Parse LangChain format from `inputs.messages[[0]]`
3. ✅ **COMPLETED**: Implement maximal sequence detection to avoid duplicates
4. ✅ **COMPLETED**: Extract full conversations with all message types
5. ✅ **COMPLETED**: Aggregate metadata (tokens, costs) from all LLM calls

**See**: `data-pipeline/cli/conversion/extract_production_conversations.py` and `extract_benchmark_conversations.py`

---

**Key Takeaway**: The full conversation is in **LLM runs** (`inputs.messages[[0]]`), not in chat chains!

**Critical Structure**: `messages = [[msg1, msg2, ...]]` - Always access `messages[0]` to get the actual conversation!
