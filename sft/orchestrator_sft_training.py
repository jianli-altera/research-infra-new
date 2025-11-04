import os
import shlex
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime
from getpass import getuser
from pathlib import Path

import modal

image = (
    modal.Image.from_registry(
        "verlai/verl:base-verl0.5-cu126-cudnn9.8-torch2.7.1-fa2.7.4"
    )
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
        "wandb",
    )
)

# App name is independent of Modal Environment. You'll deploy with --env training later.
app = modal.App(name="orchestrator-sft-training")


def _set_wandb_api_key_from_secret_if_present() -> None:
    """If WANDB_API_KEY is present (via Secret), set it as environment variable."""
    wandb_api_key = os.environ.get("WANDB_API_KEY")
    if wandb_api_key:
        print("WandB API key found and set")
    else:
        print("Warning: No WandB API key found in environment")


def _get_initiator_name() -> str:
    """Get the name of the computer/user that's starting the modal script."""
    try:
        # Try to get username first
        username = os.environ.get("USER") or os.environ.get("USERNAME") or getuser()
        # Get hostname
        hostname = socket.gethostname()

        if username and hostname:
            return f"{username}@{hostname}"
        elif hostname:
            return hostname
        elif username:
            return username
        else:
            return "unknown"
    except Exception:
        return "unknown"


def _build_experiment_name(
    initial_model_path: str,
    train_batch_size: int,
    max_length: int,
    total_epochs: int,
    train_file_rel: str,
    test_file_rel: str,
    initiator_name: str,
) -> str:
    """Build experiment name dynamically from training parameters."""
    # Extract model name from path (e.g., "Qwen/Qwen2.5-Coder-0.5B-Instruct" -> "Qwen2.5-Coder-0.5B-Instruct")
    model_name = (
        initial_model_path.split("/")[-1]
        if "/" in initial_model_path
        else initial_model_path
    )

    # Extract dataset name from train file path (get the filename without extension)
    train_file_name = Path(train_file_rel).stem

    # Create a shorter, cleaner experiment name
    experiment_name = (
        f"{model_name}_bs{train_batch_size}_len{max_length}_ep{total_epochs}_"
        f"{train_file_name[:30]}_{initiator_name.replace('@', '_').replace('.', '_')}"
    )

    return experiment_name


def _env_update_for_training(nproc_per_node: int) -> None:
    # Mirrors environment from the shell script for NCCL/CUDA/torch debug and stability
    os.environ.setdefault("HYDRA_FULL_ERROR", "1")
    os.environ.setdefault("NCCL_TIMEOUT", "1800")
    os.environ.setdefault("NCCL_ASYNC_ERROR_HANDLING", "1")
    os.environ.setdefault("NCCL_DEBUG", "INFO")
    os.environ.setdefault("NCCL_DEBUG_SUBSYS", "ALL")
    os.environ.setdefault("TORCH_DISTRIBUTED_DEBUG", "DETAIL")
    os.environ.setdefault("CUDA_LAUNCH_BLOCKING", "0")
    os.environ.setdefault("TORCH_CUDA_ARCH_LIST", "8.0;8.9;9.0")
    os.environ.setdefault("CC", "/usr/bin/gcc")
    os.environ.setdefault(
        "PYTORCH_CUDA_ALLOC_CONF",
        "max_split_size_mb:512,garbage_collection_threshold:0.8",
    )
    os.environ.setdefault("TORCH_CUDNN_V8_API_ENABLED", "1")


def _install_verl_and_flash_attn() -> None:
    script_content = """
if ! command -v uv &> /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    # Add uv to PATH for current session
    export PATH="$HOME/.cargo/bin:$PATH"
else
    echo "uv already installed"
fi

# Login to wandb
wandb login $WANDB_KEY

source $HOME/.local/bin/env
echo "pwd: $(pwd)"
echo "Creating venv..."
uv venv
source .venv/bin/activate

echo "Cloning verl package from public repository..."
# Clone the specific branch from the public repository
git clone -b trainworks https://github.com/lyfegame/verl.git /tmp/verlrollv2_local

echo "Installing verl from cloned repository..."
uv pip install -e /tmp/verlrollv2_local

echo "Installing verl requirements..."
if [ -f /tmp/verlrollv2_local/requirements.txt ]; then
    # Install hf_transfer first for faster HuggingFace downloads
    echo "Installing hf_transfer"
    uv pip install hf_transfer
    
    # Use the torch version already in the Modal image by installing with --no-build-isolation
    # This allows flash-attn to find the existing torch during its build process
    echo "Installing requirements with --no-build-isolation to use existing torch..."
    uv pip install -r /tmp/verlrollv2_local/requirements.txt --no-build-isolation
else
    echo "No requirements.txt found in verl package"
fi

echo "Verifying installation..."
python -c "import verl"
    """
    # Put this script in a temporary file
    with open("/tmp/install_verl.sh", "w") as f:
        f.write(script_content)
    # Run the script
    subprocess.run(["bash", "/tmp/install_verl.sh"], check=True)
    # Clean up the temporary file
    os.remove("/tmp/install_verl.sh")
    # Add verl to PYTHONPATH (still reference the local copy)
    os.environ["PYTHONPATH"] = "/tmp/verlrollv2_local/verl:$PYTHONPATH"
    print(f"PYTHONPATH: {os.environ['PYTHONPATH']}")


def _sync_checkpoints_to_gcs(
    local_checkpoint_dir: str, gcs_checkpoint_dir: str
) -> None:
    """Sync checkpoints from local volume to GCS mount.

    Args:
        local_checkpoint_dir: Path to local checkpoint directory on Modal volume
        gcs_checkpoint_dir: Path to GCS mount directory
    """
    if not os.path.exists(local_checkpoint_dir):
        print(f"Local checkpoint directory {local_checkpoint_dir} does not exist yet")
        return

    print(f"Syncing checkpoints from {local_checkpoint_dir} to {gcs_checkpoint_dir}")

    # Ensure GCS directory exists
    os.makedirs(gcs_checkpoint_dir, exist_ok=True)

    try:
        # Copy all files and directories from local to GCS
        for item in os.listdir(local_checkpoint_dir):
            src_path = os.path.join(local_checkpoint_dir, item)
            dst_path = os.path.join(gcs_checkpoint_dir, item)

            if os.path.isdir(src_path):
                # For directories, use shutil.copytree but handle existing directories
                if os.path.exists(dst_path):
                    shutil.rmtree(dst_path)
                shutil.copytree(src_path, dst_path)
                print(f"Synced directory: {item}")
            else:
                # For files, use shutil.copy2 to preserve metadata
                shutil.copy2(src_path, dst_path)
                print(f"Synced file: {item}")

        print("Checkpoint sync completed successfully")
    except Exception as e:
        print(f"Warning: Failed to sync checkpoints to GCS: {e}")


def _periodic_sync_worker(
    local_checkpoint_dir: str, gcs_checkpoint_dir: str, sync_interval: int = 600
) -> None:
    """Background worker that periodically syncs checkpoints to GCS.

    Args:
        local_checkpoint_dir: Path to local checkpoint directory
        gcs_checkpoint_dir: Path to GCS checkpoint directory
        sync_interval: Sync interval in seconds (default: 10 minutes)
    """
    print(f"Starting periodic sync worker with {sync_interval}s interval")
    while True:
        time.sleep(sync_interval)
        _sync_checkpoints_to_gcs(local_checkpoint_dir, gcs_checkpoint_dir)


def _build_torchrun_cmd(
    nproc_per_node: int,
    train_file: str,
    test_file: str,
    max_length: int,
    lr: float,
    micro_batch_size_per_gpu: int,
    train_batch_size: int,
    initial_model_path: str,
    default_local_dir: str,
    experiment_name: str,
    project_name: str,
    total_epochs: int,
) -> list:
    # Entrypoint: verl.trainer.fsdp_sft_trainer as seen in the shell script
    args = [
        "torchrun",
        "--standalone",
        "--nnodes=1",
        f"--nproc_per_node={nproc_per_node}",
        "-m",
        "verl.trainer.fsdp_sft_trainer",
        f"data.train_files={train_file}",
        f"data.val_files={test_file}",
        f"data.max_length={max_length}",
        f"optim.lr={lr}",
        f"data.micro_batch_size_per_gpu={micro_batch_size_per_gpu}",
        f"data.train_batch_size={train_batch_size}",
        f"model.partial_pretrain={initial_model_path}",
        "model.use_liger=True",
        "model.fsdp_config.model_dtype=bfloat16",
        f"trainer.total_epochs={total_epochs}",
        "model.enable_gradient_checkpointing=True",
        "trainer.save_freq=5",
        "trainer.seed=11",
        "trainer.test_freq=100",
        f"trainer.default_local_dir={default_local_dir}",
        f"trainer.project_name={project_name}",
        f"trainer.experiment_name={experiment_name}",
        "trainer.logger=['console','wandb']",
        'trainer.resume_mode="auto"',
        "++trainer.use_sudo_for_checkpoint=True",
        "ulysses_sequence_parallel_size=1",
        "use_remove_padding=true",
    ]
    return args


# TODO: Update to pulling data from fundamental-ocean
GCS_BUCKET = os.environ.get("GCS_BUCKET", "training-tianhang")
GCS_PREFIX = os.environ.get("GCS_PREFIX", "home/tianhangzhu/")  # must end with '/'

gcs_secret = modal.Secret.from_name("googlecloud-secret", required_keys=["GOOGLE_ACCESS_KEY_ID", "GOOGLE_ACCESS_KEY_SECRET", "POSTGRES_PASSWORD"])
wandb_secret = modal.Secret.from_name("wandb-secret", required_keys=[])
hf_secret = modal.Secret.from_name("huggingface-secret", required_keys=[])

# Create a Modal volume for local checkpoint storage
checkpoint_volume = modal.Volume.from_name(
    "training-checkpoints", create_if_missing=True
)


# Create a parametrized Modal class for dynamic GPU configuration
@app.cls(
    image=image,
    timeout=60 * 60 * 24,  # up to 24h
    secrets=[gcs_secret, wandb_secret, hf_secret],
    volumes={
        "/gcs": modal.CloudBucketMount(
            bucket_name=GCS_BUCKET,
            bucket_endpoint_url="https://storage.googleapis.com",
            key_prefix=GCS_PREFIX,
            secret=gcs_secret,
        ),
        "/checkpoints": checkpoint_volume,
    },
)
class TrainingRunner:
    gpu_spec: str = modal.parameter()

    @modal.method()
    def run_training(
        self,
        # Defaults mirror the provided shell script; override as needed at invocation time
        initial_model_path: str = "Qwen/Qwen2.5-Coder-14B-Instruct",
        lr: float = 4e-4,
        micro_batch_size_per_gpu: int = 1,
        train_batch_size: int = 512,
        max_length: int = 22000,
        total_epochs: int = 8,
        nproc_per_node: int = 8,
        # Map your dataset paths to the GCS mount under /gcs
        train_file_rel: str = "leader_shortcut_data_full_parallel/compacted_1b1/leader_train_multiturn_mapper10x_explore10x_systools10x_sysmain10x_nodes10x_init10x_chat1x_selector10x_toolnode1x_optimized.jsonl",
        test_file_rel: str = "leader_shortcut_data_full_parallel/compacted_1b1/leader_test_multiturn_mapper10x_explore10x_systools10x_sysmain10x_nodes10x_init10x_chat1x_selector10x_toolnode1x_optimized.jsonl",
        project_name: str = "leadersftv4",
        experiment_name: str | None = None,
        initiator_name: str | None = None,
        output_root: str = "/gcs/output_new",
    ) -> None:
        """Launch SFT training via torchrun using the given config.

        Notes:
        - This function assumes the `verl` training package is available in the container image
          or discoverable on PYTHONPATH.
        - We mount your GCS bucket at /gcs using CloudBucketMount for reading datasets.
        - Checkpoints are saved to a local Modal volume (/checkpoints) to avoid CloudBucketMount
          limitations with write operations, and periodically synced to GCS for backup.
        - The training uses a dual-storage approach: fast local volume for active checkpoints
          and GCS for persistent backup and sharing.
        """
        print(f"Initiator: {initiator_name}")
        print(f"GPU specification: {self.gpu_spec}")
        print(f"Number of processes per node: {nproc_per_node}")

        _install_verl_and_flash_attn()

        _set_wandb_api_key_from_secret_if_present()
        _env_update_for_training(nproc_per_node)

        # Resolve dataset files within the /gcs mount
        train_file = os.path.join("/gcs", train_file_rel)
        test_file = os.path.join("/gcs", test_file_rel) if test_file_rel else ""

        # initiator_name is now captured at the local level as a default parameter

        # Compose experiment name if not provided
        if not experiment_name:
            experiment_name = _build_experiment_name(
                initial_model_path=initial_model_path,
                train_batch_size=train_batch_size,
                max_length=max_length,
                total_epochs=total_epochs,
                train_file_rel=train_file_rel,
                test_file_rel=test_file_rel,
                initiator_name=initiator_name,
            )

        # Use local volume for checkpoints to avoid CloudBucketMount limitations
        local_checkpoint_dir = os.path.join("/checkpoints", experiment_name)
        os.makedirs(local_checkpoint_dir, exist_ok=True)

        # GCS backup directory (for periodic syncing)
        gcs_checkpoint_dir = os.path.join(output_root, experiment_name)

        print(f"Local checkpoint directory: {local_checkpoint_dir}")
        print(f"GCS backup directory: {gcs_checkpoint_dir}")

        # Log a few environment details
        print("========================================")
        print(f"Training started at: {datetime.utcnow().isoformat()}Z")
        print(f"Initiator: {initiator_name}")
        print(f"Experiment Name: {experiment_name}")
        print(f"Model: {initial_model_path}")
        print(f"Sequence Length: {max_length}")
        print(f"Batch Size: {train_batch_size}")
        print(f"Micro Batch Size: {micro_batch_size_per_gpu}")
        print(f"GPUs: {nproc_per_node}")
        print(f"Learning Rate: {lr}")
        print(f"Train File: {train_file}")
        print(f"Val File: {test_file}")
        print("========================================")

        import torch

        print(f"PyTorch version: {torch.__version__}")
        print(f"CUDA version: {torch.version.cuda}")
        print(f"CUDA available: {torch.cuda.is_available()}")
        print(
            f"GPU: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'None'}"
        )

        cmd = _build_torchrun_cmd(
            nproc_per_node=nproc_per_node,
            train_file=train_file,
            test_file=test_file,
            max_length=max_length,
            lr=lr,
            micro_batch_size_per_gpu=micro_batch_size_per_gpu,
            train_batch_size=train_batch_size,
            initial_model_path=initial_model_path,
            default_local_dir=local_checkpoint_dir,
            experiment_name=experiment_name,
            project_name=project_name,
            total_epochs=total_epochs,
        )

        print("Launching:")
        print(" ".join(shlex.quote(p) for p in cmd))

        # Create a script that activates the venv and runs torchrun
        training_script = (
            """#!/bin/bash
set -e
source .venv/bin/activate
exec """
            + " ".join(shlex.quote(p) for p in cmd)
            + """
"""
        )

        with open("/tmp/run_training.sh", "w") as f:
            f.write(training_script)

        # Make the script executable
        subprocess.run(["chmod", "+x", "/tmp/run_training.sh"], check=True)

        # Start background sync worker thread
        print("Starting background checkpoint sync worker...")
        sync_thread = threading.Thread(
            target=_periodic_sync_worker,
            args=(
                local_checkpoint_dir,
                gcs_checkpoint_dir,
                600,
            ),  # Sync every 10 minutes
            daemon=True,
        )
        sync_thread.start()

        # Run the script
        proc = subprocess.Popen(["/tmp/run_training.sh"])
        ret = proc.wait()

        # Clean up
        os.remove("/tmp/run_training.sh")

        # Perform final sync of checkpoints to GCS
        print("Performing final checkpoint sync to GCS...")
        _sync_checkpoints_to_gcs(local_checkpoint_dir, gcs_checkpoint_dir)

        # Commit the volume to ensure checkpoints are persisted
        checkpoint_volume.commit()
        print("Committed checkpoint volume")

        if ret != 0:
            raise SystemExit(f"Training failed with exit code {ret}")

        print("Training completed successfully! Checkpoints are available at:")
        print(f"  - Local volume: {local_checkpoint_dir}")
        print(f"  - GCS backup: {gcs_checkpoint_dir}")


@app.local_entrypoint()
def main(
    # Defaults mirror the provided shell script; override as needed at invocation time
    initial_model_path: str = "Qwen/Qwen2.5-Coder-14B-Instruct",
    lr: float = 4e-4,
    micro_batch_size_per_gpu: int = 1,
    train_batch_size: int = 512,
    max_length: int = 22000,
    total_epochs: int = 8,
    # GPU configuration parameters
    gpu_spec: str = "H200:8",
    nproc_per_node: int = 8,
    # Map your dataset paths to the GCS mount under /gcs
    train_file_rel: str = "leader_shortcut_data_full_parallel/compacted_1b1/leader_train_multiturn_mapper10x_explore10x_systools10x_sysmain10x_nodes10x_init10x_chat1x_selector10x_toolnode1x_optimized.jsonl",
    test_file_rel: str = "leader_shortcut_data_full_parallel/compacted_1b1/leader_test_multiturn_mapper10x_explore10x_systools10x_sysmain10x_nodes10x_init10x_chat1x_selector10x_toolnode1x_optimized.jsonl",
    project_name: str = "leadersftv4",
    experiment_name: str | None = None,
    output_root: str = "/gcs/output_new",
) -> None:
    """Local entrypoint for SFT training with dynamic GPU specification.

    This function runs locally and creates a Modal function with the specified
    GPU configuration, then runs the training remotely.
    """
    # Get initiator name locally (before sending to Modal)
    initiator_name = _get_initiator_name()

    print("Starting training with configuration:")
    print(f"  GPU specification: {gpu_spec}")
    print(f"  Number of processes per node: {nproc_per_node}")
    print(f"  Model: {initial_model_path}")
    print(f"  Initiator: {initiator_name}")

    # Create a TrainingRunner instance with the specified GPU configuration
    training_runner = TrainingRunner.with_options(gpu=gpu_spec)(gpu_spec=gpu_spec)

    # Run the training method remotely
    training_runner.run_training.remote(
        initial_model_path=initial_model_path,
        lr=lr,
        micro_batch_size_per_gpu=micro_batch_size_per_gpu,
        train_batch_size=train_batch_size,
        max_length=max_length,
        total_epochs=total_epochs,
        nproc_per_node=nproc_per_node,
        train_file_rel=train_file_rel,
        test_file_rel=test_file_rel,
        project_name=project_name,
        experiment_name=experiment_name,
        initiator_name=initiator_name,
        output_root=output_root,
    )

    print("Training job started successfully!")
