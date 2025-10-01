import modal
from vllm import SamplingParams
import os
import subprocess
import logging
import httpx
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Define the Modal app
app = modal.App("vllm-inference")

# Create a custom image with vLLM and dependencies
vllm_image = (
    modal.Image.debian_slim(python_version="3.10")
    .pip_install(
        "vllm==0.5.3",  # or latest version
        "torch==2.3.1",
        "transformers",
        "accelerate",
        "ray",
        "fastapi[standard]",
        "modal",
        "httpx",
    )
)
# Define GPU requirements
gpu_config = "A100-40GB"  # Adjust based on model size

CHECKPOINT_CONSOLIDATION_URL = "https://fairies-training2--checkpoint-consolidation-consolidate.modal.run"

DEFAULT_MODEL_NAME = "Qwen2.5-Coder-14B-Instruct_bs512_len22000_ep8_leader_train_multiturn_mapper1_roshni_Roshnis-MBP_attlocal_net"

DEFAULT_SAMPLING_PARAMS = SamplingParams(
    temperature=0.7,
    top_p=0.9,
    max_tokens=512,
)

@app.cls(
    image=vllm_image,
    gpu=gpu_config,
    secrets=[modal.Secret.from_name("huggingface-secret")],  # If needed
    scaledown_window=300,  # Keep warm for 5 minutes
    volumes={
        "/checkpoints": modal.Volume.from_name("training-checkpoints")
    }
)
class VLLMInference:
    model_name: str = modal.parameter(default=DEFAULT_MODEL_NAME)

    @modal.enter()
    def setup(self):
        from vllm import LLM, SamplingParams

        # Ensure path starts with /checkpoints
        if not self.model_name.startswith("/checkpoints/"):
            self.model_name = f"/checkpoints/{self.model_name}"
        logger.info(f"Model name: {self.model_name}")

        model_path = self.load_model()
        if model_path is None:
            raise RuntimeError("Failed to load model - no valid checkpoint found")

        logger.info(f"Starting to load model from path: {model_path}")
        self.llm = LLM(
            model=model_path,
            tensor_parallel_size=1,  # Adjust for multi-GPU
            dtype="float16",  # or "bfloat16" for newer GPUs
            max_model_len=2048,  # Adjust based on your needs
        )

    def load_model(self):
        # Check if there is a config.json file in the directory model_name. If so, return right away.
        config_path = os.path.join(self.model_name, "config.json")
        if os.path.exists(config_path):
            return self.model_name

        # Look for a file called "latest_checkpointed_iteration.txt"
        latest_checkpoint_file = os.path.join(self.model_name, "latest_checkpointed_iteration.txt")
        if not os.path.exists(latest_checkpoint_file):
            logger.error("No model checkpoints are found - latest_checkpointed_iteration.txt not found")
            return None

        # Read the latest checkpoint number
        try:
            with open(latest_checkpoint_file, 'r') as f:
                latest_checkpoint = f.read().strip()
        except Exception as e:
            logger.error(f"Error reading latest checkpoint file: {e}")
            return None

        logger.info(f"Using latest checkpoint: {latest_checkpoint}")

        # Look for a directory called "global_step_<number>_consolidated"
        consolidated_dir = os.path.join(self.model_name, f"global_step_{latest_checkpoint}_consolidated")
        consolidated_config_path = os.path.join(consolidated_dir, "config.json")

        if os.path.exists(consolidated_config_path):
            return consolidated_dir

        # Look for a directory called "global_step_<number>"
        checkpoint_dir = os.path.join(self.model_name, f"global_step_{latest_checkpoint}")

        try:
            logger.info(f"Starting consolidation for checkpoint: {checkpoint_dir}")
            with httpx.Client() as client:
                result = client.post(CHECKPOINT_CONSOLIDATION_URL, json={"checkpoint_path": checkpoint_dir})

            if result.status_code == 200:
                logger.info("Consolidation request sent successfully, waiting for completion...")

                # Poll for consolidated directory to appear
                max_wait_time = 300  # 5 minutes max wait
                poll_interval = 5    # Check every 5 seconds
                elapsed_time = 0

                while elapsed_time < max_wait_time:
                    if os.path.exists(consolidated_config_path):
                        logger.info("Consolidation completed successfully")
                        return consolidated_dir

                    logger.info(f"Waiting for consolidation... ({elapsed_time}s elapsed)")
                    time.sleep(poll_interval)
                    elapsed_time += poll_interval

                logger.error(f"Consolidation timed out after {max_wait_time} seconds")
                return None
            else:
                logger.error(f"Consolidation request failed with status code: {result.status_code}")
                return None

        except subprocess.CalledProcessError as e:
            logger.error(f"Error running consolidation command: {e}")
            logger.error(f"stdout: {e.stdout}")
            logger.error(f"stderr: {e.stderr}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during consolidation: {e}")
            return None

        # No valid checkpoint found
        logger.error("No model checkpoints are found")
        return None

    @modal.method()
    def generate(self, prompt: str, **kwargs):
        from vllm import SamplingParams

        # Override default sampling params if provided
        sampling_params = SamplingParams(
            temperature=kwargs.get("temperature", DEFAULT_SAMPLING_PARAMS.temperature),
            top_p=kwargs.get("top_p", DEFAULT_SAMPLING_PARAMS.top_p),
            max_tokens=kwargs.get("max_tokens", DEFAULT_SAMPLING_PARAMS.max_tokens),
        )

        outputs = self.llm.generate([prompt], sampling_params)
        return outputs[0].outputs[0].text

    @modal.method()
    def batch_generate(self, prompts: list, **kwargs):
        from vllm import SamplingParams

        sampling_params = SamplingParams(
            temperature=kwargs.get("temperature", DEFAULT_SAMPLING_PARAMS.temperature),
            top_p=kwargs.get("top_p", DEFAULT_SAMPLING_PARAMS.top_p),
            max_tokens=kwargs.get("max_tokens", DEFAULT_SAMPLING_PARAMS.max_tokens),
        )

        outputs = self.llm.generate(prompts, sampling_params)
        return [output.outputs[0].text for output in outputs]

# Create an HTTP endpoint
@app.function(image=vllm_image, gpu=gpu_config)
@modal.fastapi_endpoint(method="POST")
def inference_endpoint(request: dict):
    prompt = request.get("prompt", "")
    model_name = request.get("model_name", DEFAULT_MODEL_NAME)
    temperature = request.get("temperature", DEFAULT_SAMPLING_PARAMS.temperature)
    top_p = request.get("top_p", DEFAULT_SAMPLING_PARAMS.top_p)
    max_tokens = request.get("max_tokens", DEFAULT_SAMPLING_PARAMS.max_tokens)

    model = VLLMInference(model_name=model_name)
    response = model.generate.remote(
        prompt,
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens
    )

    return {"generated_text": response}

# CLI interface for testing
@app.local_entrypoint()
def main(prompt: str = modal.parameter(default="Hello, how are you?"), model_name: str = modal.parameter(default=DEFAULT_MODEL_NAME)):
    model = VLLMInference(model_name=model_name)
    response = model.generate.remote(prompt)
    logger.info(f"Prompt: {prompt}")
    logger.info(f"Response: {response}")