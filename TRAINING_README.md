# SFT Training Setup Guide

> **📖 Related Documentation**:
> - **Complete codebase overview**: [AGENT_GUIDE.md](AGENT_GUIDE.md)
> - **Training architecture**: [ARCHITECTURE_DIAGRAM.md](ARCHITECTURE_DIAGRAM.md)
> - **Query training data**: [Ocean SDK](fundamental-ocean/fundamental_ocean/docs/README.md)

## Modal SFT Training (GCS-mounted)

This repo includes a Modal app (`modal_training_app.py`) that mirrors the SFT training launched in the shell script, mounts a Google Cloud Storage bucket into the container, and runs the SFT entrypoint via `torchrun -m verl.trainer.fsdp_sft_trainer` on H100 GPUs.

Reference: Modal Cloud Bucket Mounts docs: [Cloud bucket mounts](https://modal.com/docs/guide/cloud-bucket-mounts)

---

### 1) Prerequisites

Install uv:
`curl -LsSf https://astral.sh/uv/install.sh | sh`

Set up environment:

```
uv venv --python 3.12
source .venv/bin/activate
uv sync --extra all
```

You should now run `modal setup` and authenticate into the `fairies` workspace. You will need to run `source .venv/bin/activate` to activate the uv venv.

### 2) Example command

Note: use `--detach` so that the run can continue when you computer sleeps.

By default the model uses 14b model with 8 H200

```bash
modal run --detach --env training sft/orchestrator_sft_training.py
```

Run a SFT job for 05b model with 4 H100

```bash
modal run --detach --env training sft/orchestrator_sft_training.py --initial-model-path "Qwen/Qwen2.5-Coder-0.5B-Instruct" --gpu-spec "H100:4" --nproc-per-node 4
```


### 3) Evaluation

Deploy a checkpoint that matches the Orchestrator model. Run the following command to run the programatic eval

```bash
uv run -m agent.excel_agent.programmatic_tasks_eval
```

---

## Related Documentation

### Ocean SDK - Data Querying & Processing
For querying training data and creating datasets:
- **[Ocean SDK Documentation](fundamental-ocean/fundamental_ocean/docs/README.md)** - Complete SDK documentation
- **[Database Queries](fundamental-ocean/fundamental_ocean/docs/db/README.md)** - Query execution traces and tasks
- **[Processing](fundamental-ocean/fundamental_ocean/docs/processing/README.md)** - Transform traces into training data
- **[CLI Commands](fundamental-ocean/fundamental_ocean/docs/cli/README.md)** - Command-line data operations

### Project Documentation
- **[Agent Guide](AGENT_GUIDE.md)** - Complete codebase navigation and architecture
- **[README](README.md)** - Project overview and quick start
- **[Architecture Diagram](ARCHITECTURE_DIAGRAM.md)** - Deployment architecture
