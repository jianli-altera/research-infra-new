# Training Data Processing Systems

This document provides detailed specifications for recreating the training data processing systems from Tianhang's `tianhang/training_processing` branch. The focus is on **logic and algorithms** that can be reimplemented cleanly.

---

## Table of Contents

1. [Training Data Pipeline](#1-training-data-pipeline)
2. [Conversation Tokenization](#2-conversation-tokenization)
3. [Excel Workbook Taxonomy System](#3-excel-workbook-taxonomy-system)
4. [Rediff Feedback System](#4-rediff-feedback-system)
5. [Key Design Patterns](#5-key-design-patterns)

---

## 1. Training Data Pipeline

**Goal:** Process LangSmith traces into training-ready tokenized data.

### Pipeline Overview

```
1. Download Traces → 2. Extract Conversations → 3. Add Scores → 4. Filter → 5. Tokenize
```

### Step 1: Download LangSmith Traces

**Purpose:** Fetch traces from LangSmith API by project ID or benchmark ID.

**Key Logic:**
- Query LangSmith API for traces within a time range
- Filter for specific LLM calls (e.g., Claude Sonnet 4.5 only)
- Save each trace as individual JSON file for resumability
- Store `trace_ids.json` to enable resume if interrupted

**Resume Capability:**
```python
# On restart:
# 1. Load trace_ids.json (list of all trace IDs to fetch)
# 2. Check which trace files already exist on disk
# 3. Only fetch remaining traces
```

**Output Structure:**
```
data/<project_name>/
├── metadata.json       # Project metadata
├── trace_ids.json      # For resume capability
├── trace_<id>.json     # Individual traces
└── ...
```

### Step 2: Extract Conversations

**Purpose:** Convert LangSmith traces to conversation format using "maximal message sequences."

**LangSmith Trace Structure:**

See [LangSmith docs](https://docs.langchain.com/langsmith/home) for full API details. Key structure used:

```python
# Each trace file contains:
{
    "trace_id": "abc123",
    "llm_calls": [
        {
            "inputs": {
                "messages": [[  # Nested list - first element is message list
                    {
                        "kwargs": {
                            "type": "human",  # or "ai", "tool", "system"
                            "content": [{"type": "text", "text": "..."}]
                        }
                    },
                    # ... more messages
                ]]
            },
            "outputs": {
                "generations": [[
                    {
                        "message": {
                            "kwargs": {
                                "type": "ai",
                                "content": [{"type": "text", "text": "..."}],
                                "tool_calls": [...]  # optional
                            }
                        }
                    }
                ]]
            }
        }
    ]
}
```

**Extract Messages from LLM Call:**

```python
def get_messages_from_llm_call(llm_call: Dict) -> List[Dict]:
    """
    Extract the messages list from an LLM call.
    Messages = inputs + output.
    Only extracts the 'kwargs' (core message content).
    """
    messages = []

    # Get inputs (conversation history before this call)
    inputs = llm_call.get("inputs", {}).get("messages", [[]])
    if inputs and len(inputs) > 0:
        for msg in inputs[0]:
            kwargs = msg.get("kwargs", {})
            if kwargs:
                messages.append(kwargs)

    # Add output as AI message
    outputs = llm_call.get("outputs", {})
    if outputs:
        generations = outputs.get("generations", [])
        if generations and len(generations) > 0 and len(generations[0]) > 0:
            output_msg = generations[0][0].get("message")
            if output_msg:
                kwargs = output_msg.get("kwargs", {})
                if kwargs:
                    messages.append(kwargs)

    return messages
```

**Algorithm: Maximal Message Sequences**

The key insight: Each LLM call contains the full conversation history up to that point.
Later calls contain earlier calls as prefixes. We only want the "maximal" (longest) sequences.

```python
def is_contained_in(smaller: List[Dict], larger: List[Dict]) -> bool:
    """
    Check if smaller messages list is contained as a prefix in larger.
    Returns True if smaller is a prefix of larger.
    """
    if len(smaller) > len(larger):
        return False

    for i in range(len(smaller)):
        # Compare message types
        if smaller[i].get("type") != larger[i].get("type"):
            return False

        # Also compare content length for robustness
        smaller_content = smaller[i].get("content", [])
        larger_content = larger[i].get("content", [])
        if isinstance(smaller_content, list) and isinstance(larger_content, list):
            if len(smaller_content) != len(larger_content):
                return False

    return True


def extract_maximal_conversations(llm_calls: List[Dict]) -> List[List[Dict]]:
    """
    Extract maximal message sequences from LLM calls.

    Algorithm:
    1. For each LLM call, extract its message sequence
    2. Check if it's contained in any existing maximal sequence
    3. If not, add it (and remove any sequences it contains)

    Example:
      LLM calls produce: [[A, B], [A, B, C], [A, B, C, D], [X, Y]]
      Result: [[A, B, C, D], [X, Y]]
    """
    # LLM calls are in reverse chronological order - reverse them
    llm_calls = list(reversed(llm_calls))

    maximal_messages = []

    for llm_call in llm_calls:
        messages_i = get_messages_from_llm_call(llm_call)

        # Check if messages_i is contained in any maximal sequence
        is_contained = False
        for max_msgs in maximal_messages:
            if is_contained_in(messages_i, max_msgs):
                is_contained = True
                break

        if not is_contained:
            # Remove any maximal sequences that are contained in messages_i
            to_remove = []
            for j, max_msgs in enumerate(maximal_messages):
                if is_contained_in(max_msgs, messages_i):
                    to_remove.append(j)

            for j in reversed(to_remove):
                maximal_messages.pop(j)

            # Add messages_i to maximal messages
            maximal_messages.append(messages_i)

    return maximal_messages
```

**Conversation Format:**
```json
{
  "conversation_id": 0,
  "num_turns": 12,
  "turns": [
    {
      "type": "human",
      "content": "Create a pivot table..."
    },
    {
      "type": "ai",
      "content": [{"type": "text", "text": "I'll help you..."}],
      "tool_calls": [
        {
          "id": "call_123",
          "name": "write_cell",
          "args": {"cell": "A1", "value": "Hello"}
        }
      ]
    },
    {
      "type": "tool",
      "content": "Success",
      "tool_call_id": "call_123"
    }
  ],
  "programmatic_score": {
    "score": 1.0,
    "verification_type": "cell_by_cell",
    "original_task_id": "task_name",
    "trial_number": 1
  }
}
```

**Turn Types:**
- `human` - User messages
- `ai` - Assistant messages (may include `tool_calls`)
- `tool` - Tool response messages (include `tool_call_id`)
- `system` - System messages

### Step 3: Add Scores

**Purpose:** Enrich conversations with programmatic verification scores from benchmark API.

**Logic:**
```python
# For each conversation:
# 1. Extract client_id from trace metadata
# 2. Fetch scores from benchmark API using client_id
# 3. Add programmatic_score field to conversation JSON
```

### Step 4: Filter Conversations

**Purpose:** Select high-quality conversations for training.

**Common Filters:**
- `score >= threshold` (e.g., score >= 8)
- `num_turns >= min_turns` (e.g., at least 4 turns)
- Exclude specific task_ids (e.g., test set tasks)

### Step 5: Tokenize

**Purpose:** Convert conversations to `input_ids` and `loss_mask` for training.

See [Section 2: Conversation Tokenization](#2-conversation-tokenization) for details.

---

## 2. Conversation Tokenization

**Goal:** Convert conversation JSONs to tokenized format with loss masks for training.

**File:** `tokenize_conversations.py` (included in this directory)

### Input/Output

**Input:** Conversation JSON files
```json
{
  "turns": [...],
  "programmatic_score": {"score": 10.0, ...}
}
```

**Output:** Tokenized JSON files
```json
{
  "input_ids": [1, 234, 567, ...],
  "loss_mask": [0, 0, 0, 1, 1, 1, 0, 0, 1, 1, ...]
}
```

### Role Mapping

| Source Turn Type | Target Role |
|------------------|-------------|
| `human` | `user` |
| `ai` | `assistant` |
| `tool` | `tool` |
| `system` | `system` |

### Content Processing

```python
def process_content(content):
    """
    Content can be:
    - String: use as-is
    - List of dicts with type="text": extract text items
    - Other: empty string
    """
    if isinstance(content, str):
        return content
    elif isinstance(content, list):
        text_items = [
            {"type": "text", "text": item.get("text", "")}
            for item in content
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        return text_items if text_items else ""
    return ""
```

### Tool Calls Format

AI messages may include tool calls:
```python
{
    "role": "assistant",
    "content": "I'll write to cell A1...",
    "tool_calls": [
        {
            "id": "call_123",
            "type": "function",
            "function": {
                "name": "write_cell",
                "arguments": "{\"cell\": \"A1\", \"value\": \"Hello\"}"
            }
        }
    ]
}
```

Tool responses include the call ID:
```python
{
    "role": "tool",
    "content": "Success",
    "tool_call_id": "call_123"
}
```

### Loss Mask Creation

**Key Principle:** Loss = 1 for assistant tokens only, 0 for everything else.

**Algorithm:**
```python
def create_loss_mask(messages, tokenizer):
    """
    Create interleaved loss mask: 00000 11111 0000 1111

    Process messages incrementally to track token boundaries.
    """
    all_input_ids = []
    all_loss_mask = []

    for i, message in enumerate(messages):
        # Tokenize conversation up to this message
        partial = messages[:i+1]
        text = tokenizer.apply_chat_template(partial, tokenize=False)
        current_ids = tokenizer.encode(text, add_special_tokens=False)

        # Calculate new tokens added by this message
        num_new = len(current_ids) - len(all_input_ids)

        # Mask: 1 for assistant, 0 for others
        mask_value = 1 if message["role"] == "assistant" else 0

        all_input_ids = current_ids
        all_loss_mask.extend([mask_value] * num_new)

    return all_input_ids, all_loss_mask
```

### Filtering

```python
def should_process(conversation, score_threshold=None, min_turns=None):
    # Check score
    if score_threshold:
        score = conversation.get("programmatic_score", {}).get("score")
        if score is None or score < score_threshold:
            return False

    # Check turns
    if min_turns:
        num_turns = len(conversation.get("turns", []))
        if num_turns < min_turns:
            return False

    return True
```

### Parallelization

```python
# Use multiprocessing Pool
# Each worker loads its own tokenizer instance
# Process files with imap_unordered for progress tracking

with Pool(processes=num_workers) as pool:
    results = pool.imap_unordered(process_file, tasks)
    for path, success, reason in results:
        # Track progress
```

**Known Issue:** Current implementation loads tokenizer for every file. Should load once per worker using initializer.

### CLI Usage

```bash
# Process all conversations with score >= 8
python tokenize_conversations.py \
    --input-root /path/to/conversations \
    --output-base /path/to/tokenized \
    --tokenizer-path /path/to/tokenizer \
    --score-threshold 8 \
    --workers 30

# Output directory auto-named: /path/to/tokenized_score8
```

---

## 3. Excel Workbook Taxonomy System

**Goal:** Build a data-driven taxonomy for Excel workbooks by discovering patterns from real data.

### Two-Step Architecture

#### Step 1: Rich Featurization (Per-Workbook)

For each Excel file, generate descriptions across 6 dimensions:

| Dimension | Description | Examples |
|-----------|-------------|----------|
| **STRUCTURAL** | Sheet organization, layout patterns | "3 sheets: Input, Calculations, Output; data flows left-to-right" |
| **COMPUTATIONAL** | Reference graphs, formula sophistication | "DAG with hub-and-spoke pattern; max depth 8; uses SUMIFS, VLOOKUP" |
| **HIDDEN_STATE** | Named ranges, validation, formatting | "12 named ranges for assumptions; dropdown validation on inputs" |
| **EXTERNAL** | Links, connections, dependencies | "Links to 3 external workbooks; Power Query connection to SQL" |
| **ROLE** | Primary function, workflow position | "Monthly reporting template; intermediate calculation step" |
| **DOMAIN** | Industry, functional area, content | "Financial modeling; DCF valuation; real estate focus" |

**Reference Graph Extraction:**

The key innovation is **edge collapsing** to reduce token count.

##### Formula Parsing (Extract References)

```python
def parse_formula_references(formula: str, current_sheet: str) -> List[str]:
    """
    Parse formula to extract cell references.
    Returns list of fully qualified addresses like "Sheet1!A1".
    """
    references = []

    # Pattern 1: Cross-sheet references (Sheet1!A1)
    cross_sheet_pattern = r"([A-Za-z0-9_]+)!([A-Z]+[0-9]+)"
    for match in re.finditer(cross_sheet_pattern, formula):
        sheet_name = match.group(1)
        cell_addr = match.group(2)
        references.append(f"{sheet_name}!{cell_addr}")

    # Pattern 2: Same-sheet references (A1, B2, etc.)
    same_sheet_pattern = r"(?<![A-Za-z0-9_!])([A-Z]+[0-9]+)(?![A-Za-z0-9_])"
    for match in re.finditer(same_sheet_pattern, formula):
        cell_addr = match.group(1)
        # Skip if already found as cross-sheet reference
        if not any(ref.endswith(cell_addr) for ref in references):
            references.append(f"{current_sheet}!{cell_addr}")

    return list(set(references))  # Deduplicate
```

##### Build Graph Structure

```python
def build_graph(formulas: List[Dict], workbook) -> Dict:
    """
    Build graph structure from formulas.

    Returns:
        {
            "nodes": [{"address": "Sheet1!A1", "formula": "=B1+C1", ...}, ...],
            "edges": [{"from": "Sheet1!B1", "to": "Sheet1!A1", "cross_sheet": False}, ...]
        }
    """
    nodes = []
    edges = []
    node_addresses = set()

    # Create nodes for all formula cells
    for f in formulas:
        nodes.append({
            "address": f["full_address"],  # e.g., "Sheet1!A1"
            "sheet": f["sheet"],
            "cell": f["address"],  # e.g., "A1"
            "formula": f["formula"],
            "has_formula": True
        })
        node_addresses.add(f["full_address"])

    # Parse formulas to find references and create edges
    for f in formulas:
        references = parse_formula_references(f["formula"], f["sheet"])

        for ref_addr in references:
            # Edge goes FROM referenced cell TO formula cell
            edges.append({
                "from": ref_addr,
                "to": f["full_address"],
                "cross_sheet": ref_addr.split("!")[0] != f["sheet"]
            })

            # Add referenced cell as node if not already present
            if ref_addr not in node_addresses:
                sheet_name, cell_addr = ref_addr.split("!")
                nodes.append({
                    "address": ref_addr,
                    "sheet": sheet_name,
                    "cell": cell_addr,
                    "formula": None,
                    "has_formula": False
                })
                node_addresses.add(ref_addr)

    return {"nodes": nodes, "edges": edges}
```

##### Edge Collapsing Algorithm (Key Innovation)

This reduces graph from 791K tokens to ~9.7K tokens (95-99% reduction):

```python
def collapse_edges(graph: Dict, formulas: List[Dict], threshold: int = 3) -> Dict:
    """
    Collapse edges that follow identical patterns.

    Before: B1→A1, B2→A2, B3→A3, ... (100 individual edges)
    After:  B1:B100 → A1:A100 (1 collapsed edge, count=100)

    Conditions for collapsing:
    1. Same formula template (e.g., all formulas are =B{row})
    2. BOTH source AND target cells form continuous ranges (no gaps)
    3. Count >= threshold (default: 3)
    """
    edges = graph["edges"]
    formula_lookup = {f["full_address"]: f for f in formulas}

    # Step 1: Compute pattern signature for each edge
    def compute_signature(from_addr, to_addr, formula):
        """
        Two edges have same pattern if:
        - Same relative offset between from/to cells
        - Same normalized formula (cell refs replaced with {REF})
        """
        from_col, from_row = parse_cell_address(from_addr.split("!")[1])
        to_col, to_row = parse_cell_address(to_addr.split("!")[1])

        col_offset = ord(to_col[0]) - ord(from_col[0])
        row_offset = to_row - from_row

        # Normalize formula: =B1*2 and =B2*2 both become ={REF}*2
        normalized = re.sub(r"([A-Z]+[0-9]+)", "{REF}", formula)

        from_sheet = from_addr.split("!")[0]
        to_sheet = to_addr.split("!")[0]

        return f"{from_sheet}:{to_sheet}|offset:{col_offset},{row_offset}|{normalized}"

    # Step 2: Group edges by signature
    pattern_groups = defaultdict(list)
    for edge in edges:
        formula_data = formula_lookup.get(edge["to"])
        if formula_data:
            sig = compute_signature(edge["from"], edge["to"], formula_data["formula"])
            pattern_groups[sig].append(edge)

    # Step 3: Try to collapse each group
    collapsed_edges = []

    for signature, group in pattern_groups.items():
        if len(group) < threshold:
            # Too few edges, keep as individual
            for edge in group:
                collapsed_edges.append({**edge, "type": "individual"})
            continue

        # Try column-based collapse (same columns, continuous rows)
        subgroups = find_continuous_subgroups(group, by="row")

        for subgroup in subgroups:
            if len(subgroup) >= threshold and is_both_ends_continuous(subgroup):
                # Collapse!
                collapsed_edges.append(create_collapsed_edge(subgroup))
            else:
                # Keep as individual
                for edge in subgroup:
                    collapsed_edges.append({**edge, "type": "individual"})

    return {**graph, "edges": collapsed_edges}


def is_both_ends_continuous(edges: List[Dict]) -> bool:
    """
    Check that BOTH source cells AND target cells form continuous ranges.
    This is critical - can't collapse if there are gaps on either end.
    """
    from_rows = sorted([parse_row(e["from"]) for e in edges])
    to_rows = sorted([parse_row(e["to"]) for e in edges])

    def is_continuous(rows):
        for i in range(len(rows) - 1):
            if rows[i + 1] - rows[i] != 1:
                return False
        return True

    return is_continuous(from_rows) and is_continuous(to_rows)


def create_collapsed_edge(edges: List[Dict]) -> Dict:
    """Create a single collapsed edge from multiple individual edges."""
    # Sort by row
    sorted_edges = sorted(edges, key=lambda e: parse_row(e["from"]))

    first = sorted_edges[0]
    last = sorted_edges[-1]

    return {
        "from": f"{first['from'].split('!')[0]}!{first['from'].split('!')[1]}:{last['from'].split('!')[1]}",
        "to": f"{first['to'].split('!')[0]}!{first['to'].split('!')[1]}:{last['to'].split('!')[1]}",
        "count": len(edges),
        "type": "collapsed",
        "cross_sheet": first.get("cross_sheet", False)
    }
```

##### Compute Graph Metrics

```python
def compute_metrics(graph: Dict, formulas: List[Dict]) -> Dict:
    """Compute all metrics from the graph."""
    nodes = graph["nodes"]
    edges = graph["edges"]

    # Build adjacency lists
    outgoing = defaultdict(list)  # node -> [nodes it references]
    incoming = defaultdict(list)  # node -> [nodes that reference it]

    for edge in edges:
        outgoing[edge["to"]].append(edge["from"])
        incoming[edge["from"]].append(edge["to"])

    # Calculate depth using BFS from root nodes (no outgoing refs)
    roots = [n["address"] for n in nodes if n["address"] not in outgoing]
    max_depth = calculate_max_depth_bfs(roots, incoming)

    # Find hub nodes (highly referenced)
    hub_nodes = sorted(
        [(addr, len(refs)) for addr, refs in incoming.items()],
        key=lambda x: x[1], reverse=True
    )[:10]

    # Cross-sheet metrics
    cross_sheet_edges = [e for e in edges if e.get("cross_sheet")]

    # Classify graph type
    avg_edges = len(edges) / len(nodes) if nodes else 0
    if avg_edges < 1.2:
        graph_type = "linear"
    elif max_depth > 5 and avg_edges < 2:
        graph_type = "tree"
    elif avg_edges > 3:
        graph_type = "complex"
    else:
        graph_type = "dag"

    return {
        "total_nodes": len(nodes),
        "total_edges": len(edges),
        "max_reference_depth": max_depth,
        "hub_nodes": [{"address": a, "count": c} for a, c in hub_nodes],
        "cross_sheet_edges": len(cross_sheet_edges),
        "cross_sheet_percentage": len(cross_sheet_edges) / len(edges) * 100 if edges else 0,
        "graph_type": graph_type
    }
```

**Metrics Extracted Programmatically:**
- Formula count, unique functions, max nesting depth
- Hidden sheets, named ranges, validation rules
- Merged cells, data density, used range
- External links, Power Query connections

**LLM Analysis:**
- Input: Reference graph (collapsed) + programmatic metrics
- Output: Natural language descriptions for each dimension
- Model: Claude Sonnet 4.5, ~17K tokens input, ~30K tokens output

#### Step 2: Pattern Discovery (Taxonomy Building)

**Algorithm:**
```python
def build_taxonomy(workbook_descriptions, batch_size=30):
    """
    Iteratively discover taxonomy patterns.

    1. Bootstrap: Analyze first batch, discover initial patterns
    2. Iterate: For each new batch:
       - Try to classify using existing taxonomy
       - Create new tags if patterns don't fit
       - Update taxonomy with new discoveries
    """
    taxonomy = []

    # Bootstrap with first batch
    first_batch = workbook_descriptions[:batch_size]
    patterns = llm_discover_patterns(first_batch)
    taxonomy.extend(patterns)

    # Iterate through remaining batches
    for batch in chunks(workbook_descriptions[batch_size:], batch_size):
        # Classify using existing taxonomy, discover new patterns
        classifications, new_patterns = llm_classify_and_expand(
            batch,
            existing_taxonomy=taxonomy
        )
        taxonomy.extend(new_patterns)

    return taxonomy
```

**Adaptive Batching:**
```python
def create_batch(workbooks, token_budget=120000):
    """
    Add workbooks until token budget is reached.
    Include FULL descriptions (no truncation) for accuracy.
    """
    batch = []
    current_tokens = base_prompt_tokens

    for wb in workbooks:
        wb_tokens = estimate_tokens(wb.descriptions)
        if current_tokens + wb_tokens > token_budget:
            break
        batch.append(wb)
        current_tokens += wb_tokens

    return batch
```

**Output Schema:**
```python
# taxonomy table
{
    "taxonomy_id": 1,
    "dimension": "DOMAIN",
    "sub_area": "financial_modeling",
    "tag": "three_statement_DCF_model",
    "description": "Workbook containing integrated income statement, balance sheet, cash flow with DCF valuation"
}

# workbook_tags table
{
    "workbook_id": 42,
    "taxonomy_id": 1,
    "reasoning": "Contains all three financial statements linked together with terminal value calculation"
}
```

---

## 4. Rediff Feedback System

**Goal:** Automated error analysis for Excel benchmark runs.

### Three-Stage Architecture

#### Stage 1: Rediff Generation (Visual Error Highlighting)

**Algorithm:**
```python
def generate_rediff(init_file, golden_file, agent_output):
    """
    Compare files and create colored Excel with error highlighting.

    Returns: accuracy_score, colored_excel_file
    """
    # Load as DataFrames
    init_df = load_excel(init_file)
    golden_df = load_excel(golden_file)
    agent_df = load_excel(agent_output)

    # Find cells that should change (init vs golden)
    diff_mask = compare_cells(init_df, golden_df)  # True = cell should change

    # Find cells with errors (agent vs golden)
    error_mask = compare_cells(agent_df, golden_df)  # True = agent got it wrong

    # Only count errors in cells that were supposed to change
    mistake_mask = diff_mask & error_mask

    # Calculate accuracy
    total_required = diff_mask.sum()
    mistakes = mistake_mask.sum()
    accuracy = (total_required - mistakes) / total_required

    # Apply colors to agent output
    colored = apply_colors(agent_output, diff_mask, mistake_mask)
    # Green border: diff_mask (required changes)
    # Red fill: mistake_mask (actual errors)

    return accuracy, colored
```

**Cell Comparison Logic:**
```python
def compare_cells(df1, df2):
    """
    Hybrid comparison:
    - Numeric: relative tolerance 1% (1.0 vs 1.01 = match)
    - String: exact match (case-sensitive)
    """
    def cells_match(a, b):
        if is_numeric(a) and is_numeric(b):
            return abs(a - b) / max(abs(a), abs(b), 1e-10) < 0.01
        return str(a) == str(b)
```

#### Stage 2: LLM Error Analysis

**Context Provided to LLM:**

| Component | Size | Purpose |
|-----------|------|---------|
| User query | ~1K tokens | Task requirements |
| Reference graph | ~4K tokens | Structural understanding (dependencies, hubs) |
| Conversation timeline | ~20K tokens | Chronological agent actions |
| Task metrics | ~2K tokens | Expected changes, actual errors, accuracy |

**Conversation Timeline Format:**
```
[00:00] USER: Create formulas in column B...
[00:05] AGENT: Analyzing task requirements...
[00:10] TOOL: get_sheet("Sheet1") → Success
[00:15] TOOL: read_range("A1:A100") → Retrieved 100 cells
[00:20] AGENT: Creating formula in B1: =SUM(A1:A10)
[00:25] TOOL: fill_down("B1","B100") → ERROR: Invalid range
[00:30] AGENT: Trying alternative approach...
```

**LLM Output:**
```json
{
  "error_cells": [
    {
      "cell": "B5",
      "expected": "=SUM(A1:A5)",
      "actual": "=SUM(A1:A4)",
      "root_cause": "Off-by-one error in range expansion",
      "conversation_moment": "[00:25] fill_down failed, agent used incorrect range"
    }
  ],
  "propagation_analysis": {
    "root_errors": ["B5"],
    "cascading_errors": ["C5", "D5", "E5"],
    "explanation": "B5 error propagated through dependent formulas"
  },
  "difficulty_factors": [
    "Cross-sheet references",
    "Dynamic range requirements"
  ]
}
```

#### Stage 3: Pattern Discovery

**Algorithm:**
```python
def discover_difficulty_patterns(all_analyses):
    """
    Aggregate error analyses to find patterns.
    """
    # Group by error types
    error_types = defaultdict(list)
    for analysis in all_analyses:
        for error in analysis["error_cells"]:
            error_types[error["root_cause"]].append(error)

    # Find common difficulty factors
    difficulty_counts = Counter()
    for analysis in all_analyses:
        for factor in analysis["difficulty_factors"]:
            difficulty_counts[factor] += 1

    # Build difficulty taxonomy
    return {
        "common_error_patterns": dict(error_types),
        "difficulty_factors_ranked": difficulty_counts.most_common(),
        "hardness_predictors": extract_predictors(all_analyses)
    }
```

---

## 5. Key Design Patterns

### Token Budget Management

```python
# Constants
INPUT_BUDGET = 120_000  # tokens
OUTPUT_BUDGET = 32_000  # tokens
THINKING_BUDGET = 10_000  # tokens (for extended thinking)

# Adaptive batching
def create_batch(items, budget):
    batch = []
    tokens = 0
    for item in items:
        item_tokens = estimate_tokens(item)
        if tokens + item_tokens > budget:
            break
        batch.append(item)
        tokens += item_tokens
    return batch

# Edge collapsing for graphs (95-99% reduction)
# Automatic summarization when threshold exceeded
```

### Database-First Design

```python
# Immediate writes for resumability
def process_item(item):
    result = analyze(item)
    db.insert_or_replace(result)  # Atomic, immediate
    db.commit()

# Resume by checking what's already done
def get_pending():
    return db.query("SELECT * FROM items WHERE processed = 0")
```

### Robustness to Failures

```python
# Multi-strategy loading
def load_excel(path):
    strategies = [
        lambda: load(path, data_only=False, keep_vba=True),   # Full
        lambda: load(path, data_only=False, keep_vba=False),  # No VBA
        lambda: load(path, data_only=True),                    # Values only
    ]
    for strategy in strategies:
        try:
            return strategy()
        except Exception:
            continue
    raise LoadError(f"All strategies failed for {path}")

# Error isolation
def process_all(items):
    for item in items:
        try:
            process(item)
        except Exception as e:
            log_error(item, e)
            continue  # Don't stop on individual failures
```

### Pattern Discovery vs Pre-defined Categories

```python
# BAD: Pre-defined categories
CATEGORIES = ["financial", "hr", "sales"]  # Limiting

# GOOD: Discover from data
def discover_patterns(items):
    """
    Let LLM find patterns that appear in ≥2 items.
    Create maximally specific tags.
    """
    # "three_statement_DCF_model" not "financial"
    # "employee_onboarding_tracker" not "hr"
```

---

## File Structure

```
data/training_processing/
├── README.md                    # This file (algorithms and logic)
├── prompts.md                   # All LLM prompts (critical for behavior)
├── tokenize_conversations.py    # Conversation tokenization script
└── (future scripts)
```

## References

- Original branch: `tianhang/training_processing` in research-infra repo
- Paths in original:
  - `data/scripts/api/traces/excel_taxonomy_system/`
  - `data/scripts/api/traces/reddiff_feedback_system/`
  - `data/scripts/api/traces/training_data_processing_scripts/`

## Related Documentation

- **prompts.md** - Contains all LLM prompts for:
  - 6-Dimension workbook description
  - Taxonomy bootstrap and expansion
  - Error analysis
  - Difficulty pattern discovery
