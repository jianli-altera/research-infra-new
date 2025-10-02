#!/usr/bin/env python3
"""
Modal deployment script for Excel agent training.

This script DEPLOYS the training job - it does NOT implement the agent loop.
The agent loop is in training-infra/agent/excel_agent_loop/

SEPARATION OF CONCERNS:
- This file: Builds Modal image, mounts code, launches training
- Agent file: Implements agent loop logic (imported by verl)

NO IMPORTS from agent code - just mounts the directory!
"""

import os
import sys
from pathlib import Path
from typing import Optional

import modal
import modal.experimental
from modal import App, Image, Volume, CloudBucketMount

# Load environment variables
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        print(f"✅ Loaded .env from {env_path}")
except ImportError:
    print("⚠️  python-dotenv not available")

# Required environment variables
def get_required_env(var_name: str) -> str:
    """Get required environment variable or raise error."""
    value = os.getenv(var_name)
    if not value:
        raise ValueError(
            f"Missing required environment variable: {var_name}\n"
            f"Please create a .env file in the project root with:\n"
            f"{var_name}=your_value_here"
        )
    return value

WANDB_API_KEY = get_required_env("WANDB_API_KEY")
WANDB_ENTITY = os.getenv("WANDB_ENTITY", "your-entity")
WANDB_PROJECT = os.getenv("WANDB_PROJECT", "excel-agent-training")

# GCS secret for accessing training data
gcs_secret = modal.Secret.from_dict({
    "GOOGLE_ACCESS_KEY_ID": os.getenv("GOOGLE_ACCESS_KEY_ID"),
    "GOOGLE_ACCESS_KEY_SECRET": os.getenv("GOOGLE_ACCESS_KEY_SECRET"),
})

# Modal volumes
model_volume = Volume.from_name("excel-agent-checkpoints", create_if_missing=True)
data_volume = Volume.from_name("excel-training-data", create_if_missing=True)
oracle_volume = Volume.from_name("oracle", create_if_missing=True)

app = App("excel-agent-training")

# Build image with verl + dependencies
base_image = (
    Image.from_registry("verlai/verl:base-verl0.5-cu126-cudnn9.8-torch2.7.1-fa2.7.4")
    .apt_install("git-lfs")
    .pip_install(
        "modal==1.1.4",
        "httpx==0.28.1",
        "pydantic==2.11.7",
        "transformers>=4.55.0",
        "vllm>=0.10.0",
    )
    .env({
        "WANDB_API_KEY": WANDB_API_KEY,
        "WANDB_ENTITY": WANDB_ENTITY,
        "WANDB_PROJECT": WANDB_PROJECT,
    })
    # ✅ Mount agent code (NO import!)
    .add_local_dir(
        str(Path(__file__).parent.parent / "agent"),  # training-infra/agent
        remote_path="/workspace/agent"
    )
)

@app.function(
    image=base_image,
    gpu="H100:8",
    memory=128_000,
    timeout=86_400,
    volumes={
        "/mnt/checkpoints": model_volume,
        "/mnt/data": data_volume,
        "/mnt/oracles": oracle_volume,
    },
)
def run_training(
    config_path: str = "agent/excel_agent_loop/config.yaml",
    debug_mode: bool = False,
):
    """Run Excel agent training inside Modal.
    
    This function:
    1. Sets up environment
    2. Launches verl training
    3. verl imports the agent via registry
    
    NO direct imports of agent code!
    """
    import subprocess
    import os
    
    # Set PYTHONPATH so verl can find the agent
    os.environ["PYTHONPATH"] = "/workspace/agent:${PYTHONPATH}"
    
    # verl will import the agent via:
    # from verl.experimental.agent_loop.orchestrator_excel_agent_loop import OrchestratorExcelAgentLoop
    # OR via the registry lookup by name
    
    # Run verl training
    result = subprocess.run([
        "python", "-m", "verl.trainer.fsdp_sft_trainer",
        f"--config-path={config_path}"
    ])
    
    return {"success": result.returncode == 0}

@app.local_entrypoint()
def main(
    config_path: str = "agent/excel_agent_loop/config.yaml",
    debug_mode: bool = False,
):
    """Main entry point for local execution."""
    print("🚀 Deploying Excel agent training to Modal...")
    print("📦 This script does NOT import agent code - just mounts it!")
    
    result = run_training.remote(
        config_path=config_path,
        debug_mode=debug_mode,
    )
    
    print(f"📋 Training result: {result}")


if __name__ == "__main__":
    # Example usage:
    # modal run deployment/excel_agent_deployment.py
    main()
