### Multi-Turn Conversation

**Input**: 7-step trace with multiple chat/tool cycles
**Output**: Notebook showing complete chat → tools → chat loop
**See**: [Architecture - Data Flow](./architecture.md#data-flow)

### Summarization Flow

**Input**: Trace with check_token_count → summarize → chat
**Output**: Notebook showing summarization step
**See**: [Graph Definition](../../processing/scripts/orchestrator_processor/graph.py)

## Processing Workflow

**Complete End-to-End**:

```python
# 1. Select high-quality traces
manifest_uri = ocean.manifests.from_executions(
    dataset="sft-training",
    min_score=9.0,
    agent_name="longcut",
    sample=5000
)

# 2. Transform to training format
job = ocean.process.submit(
    manifest=manifest_uri,
    script="scripts/orchestrator_processor/process_graph_io_data_v2.py"
)

# 3. Download training data
ocean.process.retrieve(
    run_id=job['run_id'],
    dataset="sft-training",
    output_dir="./training_data"
)

# 4. Load and format for fine-tuning
conversations = load_training_data("./training_data")
format_for_finetuning(conversations, "training.jsonl")
```

## Output Organization

**Directory Structure** (after processing):
```
processed/{run_id}/
├── notebook/
│   ├── notebook_trace_1.ipynb
│   ├── notebook_trace_2.ipynb
│   └── ...
└── conversation/
    ├── conversation_trace_1.json
    ├── conversation_trace_2.json
    └── ...
```

**Files**:
- One notebook per trace
- One conversation per trace
- Parallel structure (same trace IDs)

## Next Steps

- 📖 **Overview**: [README.md](./README.md) for quick start
- 🏗️ **Architecture**: [architecture.md](./architecture.md) for system design
- 📚 **API**: [api-reference.md](./api-reference.md) for API docs
- 💻 **Code**: Explore [orchestrator_processor/](../../processing/scripts/orchestrator_processor/) scripts
- 🎯 **Examples**: Study [process_graph_io_data_v2.py](../../processing/scripts/orchestrator_processor/process_graph_io_data_v2.py) for batch processing
