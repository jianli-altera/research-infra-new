# Data Resources

This guide describes available data resources for research and training.

## Available Data

### 1. Shared Links Data (User Interactions)

**Location:** `gs://training-tianhang/shared_link_data/`

Real user interactions from Shortcut shared links, including:
- Original workbook states
- Conversation histories
- Final outputs

**Key Statistics:**
- 3,418 total share links
- 95.7% have original workbook state
- 89.6% have conversation history

**Documentation:** See `data/shared_links/` for:
- `README.md` - Overview and data structure
- `EXTRACTION_PROCESS.md` - How data was extracted
- `DATA_NOTES.md` - Quality notes and analysis findings
- `USAGE_GUIDE.md` - Code examples for loading data

### 2. Training Data Processing

**Location:** `data/training_processing/`

Documentation and tools for processing benchmark data into training format.

**Contents:**
- `README.md` - Detailed algorithms for:
  - LangSmith trace extraction
  - Maximal message sequence algorithm
  - Reference graph building with edge collapsing
  - Taxonomy building
- `prompts.md` - All LLM prompts used in processing
- `tokenize_conversations.py` - Script for tokenizing conversations

**Key Algorithms:**
1. **Trace → Conversation**: Extract maximal message sequences from LangSmith traces
2. **Edge Collapsing**: Reduce reference graphs by 95-99% (791K → 9.7K tokens)
3. **6-Dimension Taxonomy**: Categorize workbooks by structure, computation, domain, etc.
4. **Error Analysis**: Diagnose benchmark failures with root cause analysis

## Data Pipeline Overview

```
┌─────────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│  Run Benchmarks     │────▶│  Download Traces    │────▶│  Extract Convos     │
│  (benchmark API)    │     │  (LangSmith)        │     │  (maximal seqs)     │
└─────────────────────┘     └─────────────────────┘     └─────────────────────┘
                                                                   │
                                                                   ▼
┌─────────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│  Training Data      │◀────│  Filter & Score     │◀────│  Add Scores         │
│  (tokenized)        │     │  (quality filter)   │     │  (benchmark API)    │
└─────────────────────┘     └─────────────────────┘     └─────────────────────┘
```

## Quick Start

### Access Shared Links Data

```bash
# List available data
gsutil ls gs://training-tianhang/shared_link_data/

# Download specific link
gsutil -m cp -r gs://training-tianhang/shared_link_data/LINK_ID ./
```

### Process Benchmark Traces

See `data/training_processing/README.md` for full pipeline documentation.

```python
# Example: Tokenize conversations with score filter
python data/training_processing/tokenize_conversations.py \
    --input-root /path/to/conversations \
    --output-base /path/to/tokenized \
    --tokenizer-path /path/to/tokenizer \
    --score-threshold 8 \
    --workers 30
```

## Related Documentation

- **Benchmark Execution**: See `benchmark_execution.md` for running benchmarks
- **Task Management**: See `task_management.md` for managing tasks
- **Shared Links**: See `data/shared_links/` for detailed data documentation
- **Training Processing**: See `data/training_processing/` for processing algorithms
