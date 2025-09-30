#!/usr/bin/env python3
"""
Modal script to consolidate FSDP checkpoints.

    modal run --detach --env training training/consolidate.py --checkpoint-path "/checkpoints/path/to/checkpoint_dir"
"""
import sys
import subprocess
from pathlib import Path
import modal
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Create Modal app
app = modal.App("checkpoint-consolidation")

# Define the image with required dependencies
image = (
    modal.Image.from_registry("verlai/verl:base-verl0.5-cu126-cudnn9.8-torch2.7.1-fa2.7.4")
    .apt_install("git-lfs")
    .pip_install(
        "modal==0.65.66",
        "httpx==0.28.1",
        "pydantic==2.11.7",
        "python-dotenv==1.0.1",
        "psutil==5.9.8",
        "packaging==24.1",
        "nest-asyncio==1.6.0",
        "protobuf==3.20.3",
        "transformers==4.55.4",
        "vllm==0.10.0",
        "verl==0.5.0",  # Install verl package
    )
)

# Define the Modal volume - adjust the name as needed
volume = modal.Volume.from_name("training-checkpoints", create_if_missing=True)

def consolidate_fsdp_checkpoint(checkpoint_path: str) -> str:
    """Consolidate FSDP checkpoint to HuggingFace format in the same directory."""
    logger = logging.getLogger(__name__)
    checkpoint_path = Path(checkpoint_path).absolute()

    # Create consolidated directory in the same parent directory
    consolidated_dir = checkpoint_path.parent / f"{checkpoint_path.name}_consolidated"

    # Check if already consolidated
    if consolidated_dir.exists():
        # Check if it has actual model files
        model_files = list(consolidated_dir.glob("*.safetensors")) + list(consolidated_dir.glob("*.bin"))
        if model_files:
            logger.info(f"Checkpoint already consolidated (found {len(model_files)} model files in {consolidated_dir})")
            return str(consolidated_dir)

    logger.info("Detected FSDP checkpoint format. Starting consolidation...")
    logger.info(f"Source checkpoint: {checkpoint_path}")
    logger.info(f"Target directory: {consolidated_dir}")

    # Create the consolidated directory
    consolidated_dir.mkdir(exist_ok=True)

    # Run the FSDP model merger
    cmd = [
        sys.executable, "-m", "verl.model_merger", "merge",
        "--backend", "fsdp",
        "--local_dir", str(checkpoint_path),
        "--target_dir", str(consolidated_dir)
    ]

    logger.info("Running FSDP model merger...")
    logger.info(f"Command: {' '.join(cmd)}")

    # Stream output in real-time
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    # Log output as it comes
    for line in process.stdout:
        line = line.strip()
        if line:
            logger.info(f"[verl] {line}")

    process.wait()

    if process.returncode != 0:
        logger.error(f"FSDP consolidation failed with return code {process.returncode}")
        raise Exception(f"FSDP consolidation failed with return code {process.returncode}")

    logger.info(f"FSDP checkpoint successfully consolidated to: {consolidated_dir}")
    return str(consolidated_dir)

@app.function(
    image=image,
    volumes={"/checkpoints": volume},
    timeout=3600 * 4,  # 4 hour timeout
    gpu="A100:1",  # GPU required for checkpoint consolidation
    memory=65536,  # 64GB memory for large model checkpoints
)
def consolidate_checkpoint(checkpoint_path: str):
    """
    Modal function to consolidate FSDP checkpoint.

    Args:
        checkpoint_path: Path to the FSDP checkpoint (relative to /checkpoints mount)
    """
    logger = logging.getLogger(__name__)
    checkpoint_name = Path(checkpoint_path).name

    try:
        logger.info(f"[MODAL] Starting consolidation for checkpoint: {checkpoint_name}")
        logger.info(f"[MODAL] Checkpoint path: {checkpoint_path}")
        logger.info(f"[MODAL] Available disk space:")
        import shutil
        total, used, free = shutil.disk_usage(checkpoint_path)
        logger.info(f"[MODAL]   Total: {total // (2**30)} GB")
        logger.info(f"[MODAL]   Used: {used // (2**30)} GB")
        logger.info(f"[MODAL]   Free: {free // (2**30)} GB")

        # Consolidate the checkpoint
        logger.info(f"[MODAL] Starting consolidation process...")
        consolidated_path = consolidate_fsdp_checkpoint(checkpoint_path)
        logger.info(f"[MODAL] Consolidation completed: {consolidated_path}")

        # Commit the volume changes
        logger.info(f"[MODAL] Committing volume changes...")
        volume.commit()
        logger.info(f"[MODAL] Volume changes committed successfully")

        return True

    except Exception as e:
        logger.error(f"[MODAL] Task failed for checkpoint {checkpoint_name}: {str(e)}")
        import traceback
        logger.error(f"[MODAL] Traceback:\n{traceback.format_exc()}")
        return False

@app.local_entrypoint()
def main(checkpoint_path: str = None):
    """
    Local entrypoint to trigger the consolidation job.

    Usage:
        modal run training/consolidate.py --checkpoint-path path/to/checkpoint
        modal run --detach training/consolidate.py --checkpoint-path path/to/checkpoint
        modal run --env=training training/consolidate.py --checkpoint-path path/to/checkpoint

    Note: Modal logs are available in the Modal dashboard at https://modal.com
          or via CLI: modal app logs checkpoint-consolidation
    """
    logger = logging.getLogger(__name__)

    if checkpoint_path is None:
        logger.error("[LOCAL] Error: checkpoint_path is required")
        print("Usage: modal run training/consolidate.py --checkpoint-path /checkpoints/path/to/checkpoint")
        sys.exit(1)

    # Ensure path starts with /checkpoints
    if not checkpoint_path.startswith("/checkpoints/"):
        checkpoint_path = f"/checkpoints/{checkpoint_path}"

    logger.info(f"[LOCAL] Starting Modal job for checkpoint consolidation")
    logger.info(f"[LOCAL] Checkpoint: {checkpoint_path}")
    logger.info(f"[LOCAL] View logs at: https://modal.com/apps or run 'modal app logs checkpoint-consolidation'")

    result = consolidate_checkpoint.remote(checkpoint_path=checkpoint_path)

    if result:
        logger.info(f"[LOCAL] Consolidation completed successfully")
    else:
        logger.error(f"[LOCAL] Consolidation failed")
        sys.exit(1)
