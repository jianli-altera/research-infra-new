import json
from typing import Any
import aiohttp
import modal
import os
import subprocess
import logging
import httpx
import time
from dotenv import load_dotenv

# Switch here: "dev" or "prod"
ENV = os.environ.get("ENV", "dev")

# Load environment variables from .env file
# Use ENV environment variable to determine which .env file to load
script_dir = os.path.dirname(os.path.abspath(__file__))
env_file = os.path.join(script_dir, "..", f".env.{ENV}")
if not os.path.exists(env_file):
    env_file = os.path.join(script_dir, "..", ".env.dev")  # Fallback to development
load_dotenv(env_file)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Define the Modal app
app = modal.App("roshni-vllm-inference")

# Get model name from environment variable after loading dotenv
MODEL_NAME = os.getenv("MODEL_NAME")

# Create a custom image with vLLM and dependencies
vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.0-devel-ubuntu22.04", add_python="3.12")
    .uv_pip_install(
        "vllm==0.10.1.1",
        "huggingface_hub[hf_transfer]==0.34.4",
        "flashinfer-python==0.2.8",
        "torch==2.7.1",
        "python-dotenv==1.0.1",
    )
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})  # faster model transfers
    .env({"VLLM_USE_V1": "1"})  # Use V1 engine
    .env({"HF_HUB_OFFLINE": "1"})  # Disable HuggingFace downloads
    .env({"TRANSFORMERS_OFFLINE": "1"})  # Disable transformers downloads
    .add_local_file("agent/.env.dev", "/.env.dev")
    .add_local_file("agent/.env.prod", "/.env.prod")
)

# Configuration constants
N_GPU = 1
MINUTES = 60  # seconds
VLLM_PORT = 8000
FAST_BOOT = True  # Set to False for better performance with multiple replicas

# Define GPU requirements
gpu_config = "A100-40GB"  # Adjust based on model size
# gpu_config = f"H100:{N_GPU}"  # Use H100 for better performance

CHECKPOINT_CONSOLIDATION_URL = "https://fairies-training2--checkpoint-consolidation-consolidate.modal.run"


# Pick dotenv file based on ENV
def get_secret(env: str):
    if env == "prod":
        return modal.Secret.from_dotenv("/.env.prod")
    else:
        return modal.Secret.from_dotenv("/.env.dev")

def load_model_path(model_name: str) -> str:
    """Load model path, handling checkpoint consolidation if needed."""
    # Ensure path starts with /checkpoints
    if not model_name.startswith("/checkpoints/"):
        model_name = f"/checkpoints/{model_name}"

    # Check if there is a config.json file in the directory model_name. If so, return right away.
    config_path = os.path.join(model_name, "config.json")
    if os.path.exists(config_path):
        logger.info(f"Found config.json in model directory, returning: {model_name}")
        return model_name

    # Look for a file called "latest_checkpointed_iteration.txt"
    latest_checkpoint_file = os.path.join(model_name, "latest_checkpointed_iteration.txt")
    if not os.path.exists(latest_checkpoint_file):
        logger.error("No model checkpoints are found - latest_checkpointed_iteration.txt not found")
        return model_name  # Return original path, let vLLM handle the error

    # Read the latest checkpoint number
    try:
        with open(latest_checkpoint_file, 'r') as f:
            latest_checkpoint = f.read().strip()
    except Exception as e:
        logger.error(f"Error reading latest checkpoint file: {e}")
        return model_name

    logger.info(f"Using latest checkpoint: {latest_checkpoint}")

    # Look for a directory called "global_step_<number>_consolidated"
    consolidated_dir = os.path.join(model_name, f"global_step_{latest_checkpoint}_consolidated")
    consolidated_config_path = os.path.join(consolidated_dir, "config.json")

    if os.path.exists(consolidated_config_path):
        logger.info(f"Found consolidated checkpoint, returning: {consolidated_dir}")
        return consolidated_dir

    # Look for a directory called "global_step_<number>"
    checkpoint_dir = os.path.join(model_name, f"global_step_{latest_checkpoint}")

    try:
        logger.info(f"Starting consolidation for checkpoint: {checkpoint_dir}")
        result = consolidate_checkpoint.remote(checkpoint_path=checkpoint_dir)
        if result:
            logger.info("Consolidation completed successfully")

            # Check if consolidated directory was created
            if os.path.exists(consolidated_config_path):
                return consolidated_dir
            else:
                logger.error("Consolidation completed but consolidated directory not found")
                return model_name
        else:
            logger.error("Consolidation failed")
            return model_name

    except subprocess.CalledProcessError as e:
        logger.error(f"Error running consolidation command: {e}")
        logger.error(f"stdout: {e.stdout}")
        logger.error(f"stderr: {e.stderr}")
        return model_name
    except Exception as e:
        logger.error(f"Unexpected error during consolidation: {e}")
        return model_name

    # No valid checkpoint found
    logger.error("No model checkpoints are found")
    return model_name

# Build a vLLM engine and serve it
@app.function(
    image=vllm_image,
    gpu=gpu_config,
    scaledown_window=15 * MINUTES,  # how long should we stay up with no requests?
    timeout=10 * MINUTES,  # how long should we wait for container start?
    volumes={
        "/checkpoints": modal.Volume.from_name("training-checkpoints")
    },
    secrets=[modal.Secret.from_dict({"ENV": ENV})],
)
@modal.concurrent(  # how many requests can one replica handle? tune carefully!
    max_inputs=32
)
@modal.web_server(port=VLLM_PORT, startup_timeout=10 * MINUTES)
def serve():
    import subprocess
    from dotenv import load_dotenv

    # Load dotenv file based on ENV environment variable
    env = os.environ.get("ENV", "dev")

    if env == "prod":
        env_file = "/.env.prod"
    else:
        env_file = "/.env.dev"

    # Load environment variables from dotenv file
    load_dotenv(env_file)

    # Get model name from environment variables
    model_name = os.environ.get("MODEL_NAME")

    if model_name is None:
        raise ValueError("MODEL_NAME environment variable is not set")

    # Load the model path (handle checkpoint consolidation)
    model_path = load_model_path(model_name)
    logger.info(f"Starting to serve model from path: {model_path}")

    # Validate that the model path exists and contains required files
    if not os.path.exists(model_path):
        raise RuntimeError(f"Model path does not exist: {model_path}")

    config_path = os.path.join(model_path, "config.json")
    if not os.path.exists(config_path):
        raise RuntimeError(f"config.json not found in model path: {model_path}")

    # Check for model weights (pytorch_model.bin or model.safetensors)
    weights_found = False
    for weight_file in ["pytorch_model.bin", "model.safetensors", "pytorch_model-00001-of-00001.bin"]:
        if os.path.exists(os.path.join(model_path, weight_file)):
            weights_found = True
            break

    if not weights_found:
        logger.warning(f"No standard weight files found in {model_path}, but proceeding anyway")

    logger.info(f"Model validation passed for path: {model_path}")

    cmd = [
        "vllm",
        "serve",
        "--uvicorn-log-level=info",
        model_path,
        "--served-model-name",
        model_name,
        "llm",
        "--host",
        "0.0.0.0",
        "--port",
        str(VLLM_PORT),
        # Force local model loading, disable HuggingFace downloads
        "--trust-remote-code",
        "--disable-log-requests",
        # Additional flags to ensure local loading
        "--download-dir", "/tmp",  # Use local temp directory
    ]

    # enforce-eager disables both Torch compilation and CUDA graph capture
    # default is no-enforce-eager. see the --compilation-config flag for tighter control
    cmd += ["--enforce-eager" if FAST_BOOT else "--no-enforce-eager"]

    # assume multiple GPUs are for splitting up large matrix multiplications
    cmd += ["--tensor-parallel-size", str(N_GPU)]

    print(cmd)

    subprocess.Popen(" ".join(cmd), shell=True)

# Testing the server
@app.local_entrypoint()
async def test(test_timeout=10 * MINUTES, content=None, twice=True):

    url = serve.get_web_url()

    system_prompt = {
        "role": "system",
        "content": "You are a helpful AI assistant.",
    }
    if content is None:
        content = "Hello, how are you?"

    messages = [  # OpenAI chat format
        system_prompt,
        {"role": "user", "content": content},
    ]

    async with aiohttp.ClientSession(base_url=url) as session:
        print(f"Running health check for server at {url}")
        async with session.get("/health", timeout=test_timeout - 1 * MINUTES) as resp:
            up = resp.status == 200
        assert up, f"Failed health check for server at {url}"
        print(f"Successful health check for server at {url}")

        print(f"Sending messages to {url}:", *messages, sep="\n\t")
        await _send_request(session, MODEL_NAME, messages)
        if twice:
            messages[0]["content"] = "You are a coding assistant."
            print(f"Sending messages to {url}:", *messages, sep="\n\t")
            await _send_request(session, MODEL_NAME, messages)


async def _send_request(
    session: aiohttp.ClientSession, model: str, messages: list
) -> None:
    # `stream=True` tells an OpenAI-compatible backend to stream chunks
    payload: dict[str, Any] = {"messages": messages, "model": model, "stream": True}

    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}

    async with session.post(
        "/v1/chat/completions", json=payload, headers=headers, timeout=1 * MINUTES
    ) as resp:
        async for raw in resp.content:
            resp.raise_for_status()
            # extract new content and stream it
            line = raw.decode().strip()
            if not line or line == "data: [DONE]":
                continue
            if line.startswith("data: "):  # SSE prefix
                line = line[len("data: ") :]

            chunk = json.loads(line)
            assert (
                chunk["object"] == "chat.completion.chunk"
            )  # or something went horribly wrong
            print(chunk["choices"][0]["delta"]["content"], end="")
    print()